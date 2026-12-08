"""Freeze the gold Chinese transcripts that the translation tests run on.

  python qa/gold.py build <dir>   # <dir>/<clip>/{asr.json,subtitles.json} of an ASR run -> qa/gold/<clip>/
  python qa/gold.py check         # compare qa/gold with the subtitles read from the pictures (work/qa-ocr-claude)

A gold line is the app's own output, corrected only where the picture shows otherwise. Every correction is
listed in qa/gold/corrections.json, so a better app run can be frozen again with the same fixes:
  {"clip", "ms", "find", "replace"}   rewrite text in the line spoken around ms
  {"clip", "ms", "add"}               a subtitle card the app left out
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "qa" / "gold"
NEAR_MS = 2500
CARD_MS = 500


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def correct(rows, fix):
    """Apply one correction in place. A correction that no longer fits stops the build."""
    ms = fix["ms"]
    if "add" in fix:
        if any(fix["add"] in r["zh"] and r["start_ms"] - 300 <= ms <= r["end_ms"] + 300 for r in rows):
            return False
        before = [r for r in rows if r["start_ms"] <= ms]
        after = rows[len(before):]
        start = max(ms, before[-1]["end_ms"]) if before else ms
        end = min(start + CARD_MS, after[0]["start_ms"]) if after else start + CARD_MS
        if end - start < 100:                       # the line before runs into this card: cut it short
            start, end = ms, ms + CARD_MS
            before[-1]["end_ms"] = start
            end = min(end, after[0]["start_ms"]) if after else end
        neighbour = (before or after)[-1]
        rows.insert(len(before), {"start_ms": start, "end_ms": end, "zh": fix["add"], "subtitle_primary": "ocr",
                                  "gender": neighbour.get("gender", "male")})
        return True
    find, replace = fix["find"], fix["replace"]
    near = [r for r in rows if r["start_ms"] - NEAR_MS <= ms <= r["end_ms"] + NEAR_MS]
    for row in sorted(near, key=lambda r: abs(r["start_ms"] - ms)):
        if find in row["zh"] and not (find in replace and replace in row["zh"]):
            row["zh"] = row["zh"].replace(find, replace)
            if "zh_punctuated" in row:
                row["zh_punctuated"] = row["zh_punctuated"].replace(find, replace)
                if replace not in row["zh_punctuated"]:
                    del row["zh_punctuated"]             # punctuation split the words: drop the stale copy
            return True
    if any(replace in r["zh"] for r in near):
        return False                                    # the app now reads it right
    raise SystemExit(f"correction does not apply: {json.dumps(fix, ensure_ascii=False)}")


def build(folder):
    fixes = load(GOLD / "corrections.json")
    for clip in load(GOLD / "clips.json"):
        rows = load(Path(folder) / clip / "asr.json")
        applied = sum(correct(rows, fix) for fix in fixes if fix["clip"] == clip)
        save(GOLD / clip / "asr.json", rows)
        save(GOLD / clip / "subtitles.json", load(Path(folder) / clip / "subtitles.json"))
        shown = sum(1 for r in rows if r.get("subtitle_primary"))
        print(f"{clip}: {len(rows)} lines, {shown} from subtitles, {len(rows) - shown} heard only, {applied} corrected")


def check():
    sys.path.insert(0, str(ROOT / "qa"))
    from transcript_check import check as compare, readings
    total = pictures = errors = chars = 0
    for clip in load(GOLD / "clips.json"):
        misses, _ = compare(clip, load(GOLD / clip / "asr.json"))
        reads = readings(clip)
        total += len(misses)
        pictures += len(reads)
        errors += sum(m["distance"] for m in misses)
        chars += sum(len(t) for _, _, t in reads)
        for m in misses:
            print(f"{clip} {m['ms'] // 1000}s picture={m['truth']} gold={m['have'][:40]}")
    print(f"total: {total}/{pictures} pictures differ, {errors}/{chars} characters ({100 * errors / chars:.3f}%)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["build"] and len(sys.argv) == 3:
        build(sys.argv[2])
    elif sys.argv[1:] == ["check"]:
        check()
    else:
        raise SystemExit(__doc__)
