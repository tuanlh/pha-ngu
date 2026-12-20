"""Read subtitles over approved source intervals for a Film Bible build."""

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from common import read_json, write_json  # noqa: E402
from subtitles import run  # noqa: E402
from subtitle_timeline import compact  # noqa: E402


def announce(**event):
    print(json.dumps(event, ensure_ascii=False), flush=True)


def scan(manifest, plan, output, chunk_ms):
    sources = {row["id"]: row for row in manifest["sources"]}
    for item in plan:
        source = sources[item["id"]]
        first, stop = item["start_ms"], item["end_ms"]
        if source["id"] != source["canonical_id"] or not 0 <= first < stop <= source["duration_ms"]:
            raise ValueError(f"Cần mốc hợp lệ trên video gốc: {item}")
        folder = output / source["id"]
        folder.mkdir(parents=True, exist_ok=True)
        combined = folder / "subtitles.json"
        elapsed = 0
        kind = "none"
        merged = []
        for start in range(first, stop, chunk_ms):
            end = min(start + chunk_ms, stop)
            path = folder / f"{start:09}-{end:09}.json"
            started = time.monotonic()
            pulse = [0.0]

            def progress(frames):
                seconds = time.monotonic() - started
                if seconds >= pulse[0] + 20:
                    pulse[0] = seconds
                    announce(id=source["id"], start_ms=start, end_ms=end, frames=frames,
                             wall_seconds=round(seconds, 1))

            if not path.exists():
                run(Path(source["media"]), path, progress, start_ms=start, end_ms=end)
            chunk = read_json(path)
            if chunk["kind"] != "none":
                if kind not in ("none", chunk["kind"]):
                    raise ValueError(f"Nguồn phụ đề thay đổi giữa các đoạn của {source['id']}")
                kind = chunk["kind"]
            elapsed += chunk["elapsed_ms"]
            cues = list(chunk["cues"])
            if (merged and cues and 0 <= start - merged[-1]["end_ms"] <= 400
                    and 0 <= cues[0]["start_ms"] - start <= 400
                    and compact(merged[-1]["text"]) == compact(cues[0]["text"])):
                before, after = merged.pop(), cues.pop(0)
                merged.append({**before, "end_ms": after["end_ms"],
                               "samples": before["samples"] + after["samples"],
                               "confidence": max(before["confidence"], after["confidence"])})
            merged.extend(cues)
            announce(id=source["id"], start_ms=start, end_ms=end, cues=len(chunk["cues"]), done=True)
        if not merged:
            raise ValueError(f"Chưa trích được lời nào từ {source['id']}.")
        write_json(combined, {"kind": kind, "cues": merged, "elapsed_ms": elapsed,
                              "start_ms": first, "end_ms": stop})
        announce(id=source["id"], total_cues=len(merged), wall_seconds=round(elapsed / 1000, 2), complete=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chunk-minutes", type=int, default=20, choices=range(5, 61))
    args = parser.parse_args()
    scan(read_json(args.manifest), read_json(args.plan), args.out, args.chunk_minutes * 60_000)
