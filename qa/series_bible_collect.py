"""Assemble time-stamped dialogue from cached and scanned intervals."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from common import read_json, write_json  # noqa: E402
import cloud_translate as ct  # noqa: E402
from subtitle_timeline import compact, collapse_unvoiced_ocr_echoes, is_sound_effect  # noqa: E402
from translate import mandarin  # noqa: E402


def transcript(source):
    ocr = ct.load_evidence(source.get("ocr"))
    if source.get("asr"):
        rows = ct.normalize_dialogue(read_json(Path(source["asr"])))
        return collapse_unvoiced_ocr_echoes(ct.apply_evidence(rows, ocr) if ocr else rows)
    if not ocr:
        return []
    kind = ocr["kind"]
    rows = []
    for cue in ocr["cues"]:
        words = compact(cue["text"])
        if not words or is_sound_effect(words):
            continue
        if kind == "ocr" and (cue["confidence"] < 0.95 or cue["samples"] < 2):
            continue
        rows.append({"start_ms": cue["start_ms"], "end_ms": cue["end_ms"], "zh": cue["text"],
                     "subtitle_primary": kind})
    return sorted(rows, key=lambda row: row["start_ms"])


def gaps(intervals, duration):
    cursor = 0
    missing = []
    for start, end in sorted(intervals):
        if cursor < start:
            missing.append([cursor, start])
        cursor = max(cursor, end)
    if cursor < duration:
        missing.append([cursor, duration])
    return missing


def collect(manifest, ranges, scan_roots, output, audio_root=None, span_ms=1_800_000):
    output.mkdir(parents=True, exist_ok=True)
    canonical = [row for row in manifest["sources"] if row["id"] == row["canonical_id"]]
    by_id = {s["id"]: s for s in manifest["sources"]}
    layout = []
    parts = []
    uncertain_audio = []
    approval_path = audio_root / "verified.json" if audio_root else None
    approved = (read_json(approval_path) if approval_path and approval_path.exists() else [])
    verified_audio = {(row["source"], row["start_ms"], compact(row["zh"])) for row in approved}
    for source in canonical:
        source_id = source["id"]
        duration = source["duration_ms"]
        records = []
        spans = []
        priority = []
        scanned_cues = []
        cached = [(source, 0, duration)] if source.get("asr") else []
        cached += [(by_id[clip], interval["start_ms"], interval["end_ms"]) for clip, interval in ranges.items()
                   if by_id[clip]["canonical_id"] == source_id and by_id[clip].get("asr")]
        for episode, start, end in cached:
            rows = transcript(episode)
            records.extend({**r, "start_ms": r["start_ms"] + start, "end_ms": min(end, r["end_ms"] + start)}
                           for r in rows if r["start_ms"] + start < end)
            spans.append([start, end])
            priority.append((start, end))
        inputs = [Path(episode["asr"]).as_posix() for episode, _, _ in cached]
        for root in scan_roots:
            folder = root / source_id
            aggregate = folder / "subtitles.json"
            if aggregate.exists():
                files = [aggregate]
            else:
                files = sorted(folder.glob("[0-9]*-[0-9]*.json"))
            for f in files:
                cue_file = read_json(f)
                if "start_ms" in cue_file:
                    start, end = cue_file["start_ms"], cue_file["end_ms"]
                elif f == aggregate:
                    start, end = 0, duration
                else:
                    start, end = map(int, f.stem.split("-"))
                if not cue_file["cues"]:
                    continue
                for r in transcript({"ocr": str(f)}):
                    midpoint = (r["start_ms"] + r["end_ms"]) // 2
                    if not any(a <= midpoint < b for a, b in priority):
                        records.append(r)
                scanned_cues.extend(cue_file["cues"])
                spans.append([start, end])
                priority.append((start, end))
                inputs.append(str(f))
        recovered = audio_root / source_id / "recovered.json" if audio_root else None
        if recovered and recovered.exists():
            for row in read_json(recovered):
                lo, hi = row["start_ms"], row["end_ms"]
                words = compact(mandarin(row))
                matching = [cue for cue in scanned_cues
                            if min(hi, cue["end_ms"]) > max(lo, cue["start_ms"])
                            and words == compact(cue["text"])]
                overlaps = [r for r in records if min(hi, r["end_ms"]) > max(lo, r["start_ms"])]
                if matching and not overlaps:
                    card = matching[0]
                    records.append({"start_ms": card["start_ms"], "end_ms": card["end_ms"], "zh": card["text"],
                                    "subtitle_primary": "ocr", "subtitle_asr": [mandarin(row)]})
                elif (source_id, lo, words) in verified_audio and not overlaps:
                    records.append({**row, "evidence_origin": "asr-gap"})
                elif not matching:
                    uncertain_audio.append({"source": source_id, "start_ms": lo, "end_ms": hi, "zh": mandarin(row)})
            inputs.append(str(recovered))
        missing = gaps(spans, duration)
        layout.append({"id": source_id, "title": source["title"], "duration_ms": duration,
                       "inputs": inputs, "gaps_ms": missing})
        records.sort(key=lambda r: (r["start_ms"], r["end_ms"]))
        for start in range(0, duration, span_ms):
            end = min(start + span_ms, duration)
            rows = [r for r in records if start <= r["start_ms"] < end]
            if not rows:
                continue
            asset = f"{source_id}-{start:09}"
            path = (output / f"{asset}.json").resolve()
            write_json(path, rows)
            parts.append({**source, "id": asset, "title": f"{source['title']} · {start // 60000}–{(end+59999)//60000} phút",
                          "start_ms": start, "end_ms": end, "asr": str(path), "ocr": None,
                          "coverage": "partial" if missing else "full"})
    write_json(output / "inputs.json", {**manifest, "sources": parts, "canonical_coverage": layout})
    write_json(output / "unconfirmed-audio.json", uncertain_audio)
    return layout


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("cached_ranges", type=Path)
    p.add_argument("--scan", type=Path, action="append", default=[])
    p.add_argument("--audio", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    coverage = collect(read_json(args.manifest), read_json(args.cached_ranges), args.scan, args.out, args.audio)
    print(f"{sum(not x['gaps_ms'] for x in coverage)}/{len(coverage)} video đủ mốc quét.")
