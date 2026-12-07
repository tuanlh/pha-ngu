"""Ground truth for the OCR stage: pick frames from the pre-cut samples, a person (or Claude) reads the
on-screen subtitle text into truth.json, then `score` compares it with what the app's OCR produced.

  python qa/ocr_truth.py extract   # frames + manifest.json (no OCR text in it, so the reader is not primed)
  python qa/ocr_truth.py score     # needs work/qa-ocr/truth.json: {"<id>": "text read on screen", ...}

Frames come from two pools per clip: OCR cues (is the text right?) and moments where ASR heard speech but
OCR has no cue (did OCR miss a subtitle?). Seeded, so the sample is reproducible.
"""
import json
from pathlib import Path
import random
import subprocess
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
JOBS = ROOT / "work" / "qa-profiles-30min"
OUT = ROOT / "work" / "qa-ocr"
CLIPS = ("coc", "luu", "p1t1", "p1t2", "p2t1", "van")
PER_CLIP_CUES = 20
PER_CLIP_GAPS = 5


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def asr_segments(clip):
    """Raw ASR (before fusion with OCR), so a gap is speech the OCR never matched."""
    return [(int(s["start_ms"]), int(s["end_ms"])) for s in load(JOBS / clip / "asr.raw.json")]


def extract():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261207)
    manifest = []
    for clip in CLIPS:
        cues = load(JOBS / clip / "subtitles.json")["cues"]
        picks = [("cue", c["start_ms"] + (c["end_ms"] - c["start_ms"]) * 2 // 5) for c in rng.sample(cues, PER_CLIP_CUES)]
        gaps = []
        for start, end in asr_segments(clip):
            mid = (start + end) // 2
            if end - start >= 800 and not any(c["start_ms"] - 300 <= mid <= c["end_ms"] + 300 for c in cues):
                gaps.append(mid)
        picks += [("gap", ms) for ms in rng.sample(gaps, min(PER_CLIP_GAPS, len(gaps)))]
        for n, (pool, ms) in enumerate(sorted(picks, key=lambda p: p[1])):
            frame_id = f"{clip}-{n:02d}"
            image = OUT / f"{frame_id}.jpg"
            if not image.exists():
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{ms / 1000:.3f}", "-i", str(JOBS / clip / f"{clip}.mp4"),
                                "-frames:v", "1", "-vf", "scale='if(gt(iw,ih),1280,-2)':'if(gt(iw,ih),-2,1280)'",
                                "-q:v", "3", str(image)], check=True)
            manifest.append({"id": frame_id, "clip": clip, "ms": ms, "pool": pool})
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(manifest)} frames in {OUT}")


def han(text):
    return "".join(ch for ch in text or "" if unicodedata.category(ch) == "Lo")


def edit_distance(a, b):
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1]


def app_text(cues, ms):
    """Text the app's OCR shows at this moment (cues overlapping the time, joined)."""
    return "".join(c["text"] for c in cues if c["start_ms"] <= ms <= c["end_ms"])


def score():
    manifest = load(OUT / "manifest.json")
    truth = load(OUT / "truth.json")
    rows, chars, errors = [], 0, 0
    for item in manifest:
        if item["id"] not in truth or truth[item["id"]].startswith("?"):
            continue  # "?" marks a frame the reader could not read with confidence
        cues = load(JOBS / item["clip"] / "subtitles.json")["cues"]
        want, got = han(truth[item["id"]]), han(app_text(cues, item["ms"]))
        distance = edit_distance(want, got)
        chars += len(want)
        errors += distance
        kind = ("ok" if distance == 0 else "missed" if want and not got else "phantom" if got and not want
                else "wrong")
        rows.append({**item, "truth": want, "app": got, "distance": distance, "kind": kind})
    by_kind = {}
    for row in rows:
        by_kind[row["kind"]] = by_kind.get(row["kind"], 0) + 1
    summary = {"frames": len(rows), "truth_chars": chars, "char_errors": errors,
               "cer": round(errors / chars, 4) if chars else 0.0, "by_kind": by_kind}
    (OUT / "score.json").write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1),
                                    encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    for row in rows:
        if row["kind"] != "ok":
            print(f"{row['id']} {row['pool']} {row['ms'] / 1000:.1f}s {row['kind']}: truth={row['truth']} app={row['app']}")


if __name__ == "__main__":
    {"extract": extract, "score": score}[sys.argv[1]]()
