"""Check a fused Chinese transcript (asr.json) against the subtitles read from the pictures.

    python qa/transcript_check.py <dir>   # <dir>/<clip>/asr.json for the clips of qa/ocr_claude.py

Every picture Claude read (work/qa-ocr-claude/truth) that shows dialogue must appear in the transcript line(s)
spoken at that moment. Writes <dir>/transcript-check.json with the misses and the lines no picture backs
(heard only: no subtitle on screen when they were read)."""
import sys
from pathlib import Path

from ocr_claude import BANDS, FPS, OUT, dump, edit_distance, load, norm, parse_truth

SLACK_MS = 400


def closest(want, text):
    """Smallest edit distance between `want` and any stretch of `text`."""
    if want in text:
        return 0
    lengths = range(max(1, len(want) - 1), len(want) + 2)
    return min((edit_distance(want, text[k:k + n]) for n in lengths for k in range(max(1, len(text) - n + 1))),
               default=len(want))


def readings(clip):
    """[(first_ms, last_ms, dialogue text)] of every picture read as showing dialogue."""
    items = load(OUT / "items" / f"{clip}.json")
    truth = parse_truth(clip, items)
    result = []
    for item in items:
        read = truth.get(item["n"], "?")
        if read == "-" or read.startswith(("#", "?")):
            continue
        ms = item["frame"] * 1000 // FPS
        first, last = ((item["first"] * 1000 // FPS, (item["last"] + 1) * 1000 // FPS) if item["kind"] == "gap"
                       else (ms, ms))
        result.append((first, last, norm(read)))
    return result


def check(clip, rows):
    misses, backed = [], set()
    for first, last, want in readings(clip):
        near = [i for i, r in enumerate(rows) if r["start_ms"] - SLACK_MS <= last and r["end_ms"] + SLACK_MS >= first]
        backed.update(near)
        text = "".join(norm(rows[i]["zh"]) for i in near)
        distance = closest(want, text) if text else len(want)
        if distance:
            misses.append({"clip": clip, "ms": first, "truth": want, "have": text, "distance": distance,
                           "lines": [i + 1 for i in near]})
    heard_only = [{"clip": clip, "line": i + 1, "ms": r["start_ms"], "zh": r["zh"],
                   "subtitle": bool(r.get("subtitle_primary"))} for i, r in enumerate(rows) if i not in backed]
    return misses, heard_only


def main(folder):
    all_misses, all_heard, total, chars = [], [], 0, 0
    for clip in BANDS:
        rows = load(folder / clip / "asr.json")
        misses, heard_only = check(clip, rows)
        reads = readings(clip)
        total += len(reads)
        chars += sum(len(t) for _, _, t in reads)
        all_misses += misses
        all_heard += heard_only
        print(f"{clip}: lines {len(rows)}, pictures {len(reads)}, missing or wrong {len(misses)}, "
              f"lines without a picture {len(heard_only)}")
    errors = sum(m["distance"] for m in all_misses)
    print(f"total: {len(all_misses)}/{total} pictures differ, {errors}/{chars} characters ({100 * errors / chars:.3f}%)")
    dump(folder / "transcript-check.json", {"misses": all_misses, "heard_only": all_heard})


if __name__ == "__main__":
    main(Path(sys.argv[1]))
