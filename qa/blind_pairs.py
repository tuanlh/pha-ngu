"""Blind A/B sheet for two translations of the same transcript.

  python qa/blind_pairs.py <A translation.json> <B translation.json> <out dir> [min syllable difference]

Writes <out>/sheet.md (Chinese, voice seconds, then the two Vietnamese versions as X and Y in a random order per
line) and <out>/key.json (which of X, Y is A). Only lines whose Vietnamese differs by at least the given number of
syllables (default 2) are listed, so the reader spends time where the versions really differ.
"""
import json
from pathlib import Path
import random
import sys


def main(first, second, out, margin=2):
    a = json.loads(Path(first).read_text(encoding="utf-8"))
    b = json.loads(Path(second).read_text(encoding="utf-8"))
    assert len(a) == len(b) and all(x["start_ms"] == y["start_ms"] for x, y in zip(a, b))
    rng = random.Random(7)
    key, rows = {}, []
    for i, (x, y) in enumerate(zip(a, b)):
        if abs(len(x["vi"].split()) - len(y["vi"].split())) < margin:
            continue
        swap = rng.random() < 0.5
        key[i + 1] = "XY" if not swap else "YX"  # which letter is A, which is B
        left, right = (y, x) if swap else (x, y)
        seconds = (x["end_ms"] - x["start_ms"]) / 1000
        rows.append(f"{i + 1} [{seconds:.1f}s] {x['zh']}\n   X: {left['vi']}\n   Y: {right['vi']}")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "sheet.md").write_text("\n\n".join(rows), encoding="utf-8")
    (out / "key.json").write_text(json.dumps(key), encoding="utf-8")
    print(f"{len(rows)} of {len(a)} lines differ by at least {margin} syllables")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 2)
