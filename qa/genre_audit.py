"""Compare both translation profiles on matched turns from an existing stage run."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from common import read_json, write_json
from translate import HISTORICAL_TERMS, mandarin, server, translate_line


def audit(opener, endpoint, job, limit_ms):
    cues = read_json(job / "subtitles.json")["cues"]
    lines = [dict(row) for row in read_json(job / "translation.json") if row["end_ms"] <= limit_ms]
    for row in lines:
        row.pop("vi", None)
    bible = read_json(job / "translation.json.bible.json")["bible"]
    paired = []
    for part in range(3):
        candidates = [i for i, row in enumerate(lines)
                      if part * limit_ms / 3 <= row["start_ms"] < (part + 1) * limit_ms / 3]
        if not candidates:
            continue
        center = (part + 0.5) * limit_ms / 3
        def rank(i):
            source = mandarin(lines[i])
            return (any(term in source for term in HISTORICAL_TERMS),
                    any(term in source for term in ("师父", "大人", "娘娘", "县令", "你", "我")),
                    -abs(lines[i]["start_ms"] - center))
        i = max(candidates, key=rank)
        row = lines[i]
        mid = (row["start_ms"] + row["end_ms"]) / 2
        paired.append({
            "time_ms": round(mid),
            "context": [mandarin(r) for r in lines[max(0, i-2):i+3]],
            "ocr": [c["text"] for c in cues if c["start_ms"] <= mid <= c["end_ms"]],
            "asr": row.get("subtitle_asr"), "zh": mandarin(row),
            "auto": translate_line(opener, endpoint, lines, i, bible)["vi"],
            "historical": translate_line(opener, endpoint, lines, i,
                                         {**bible, "profile": "historical-v1", "setting": "historical"})["vi"],
        })
    return {"lines": len(lines), "subtitle_primary": sum(bool(r.get("subtitle_primary")) for r in lines),
            "paired": paired}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("jobs", type=Path, nargs="+")
    args = parser.parse_args()
    results = {}
    with server(args.output.with_suffix(".log"), 1) as (opener, endpoint):
        for job in args.jobs:
            results[job.name] = audit(opener, endpoint, job, 600000)
            write_json(args.output, results)
