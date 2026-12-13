"""T093: score speaker labels against Tuan's listening answers (same or different speaker for two adjacent lines).

  python qa/vision/score_pairs.py <answers.txt> <run folder> [<run folder> ...]

The answers come from the T092 listening pages (qa/e5_voice on branch claude/project-thread-7pgrj2): `item[a-b]=C`
(same person) or `=K` (different). The pages number lines from 1 (qa/e5_voice/jobs.py: idx = i + 1); they are
turned into 0-based indices of translation.json here. For every run folder this counts how
often the translation's speaker_guess, and the frame labels (translation.json.vision-labels.json, any confidence),
agree with the ear. A pair where a label is missing or ? is counted as unknown.
"""
import json
from pathlib import Path
import re
import sys


def answers(path):
    text = Path(path).read_text(encoding="utf-8")
    return {(int(a) - 1, int(b) - 1): v for a, b, v in re.findall(r"\[(\d+)-(\d+)\]=([CK])", text)}


def speaker(label):
    who = (label or "").split(">")[0].strip()
    return None if who in {"", "?", "？"} else who


def score(truth, labels):
    right = wrong = unknown = 0
    for (a, b), value in truth.items():
        x, y = speaker(labels.get(a)), speaker(labels.get(b))
        if x is None or y is None:
            unknown += 1
        elif (x == y) == (value == "C"):
            right += 1
        else:
            wrong += 1
    return {"right": right, "wrong": wrong, "unknown": unknown}


def main():
    truth = answers(sys.argv[1])
    for folder in map(Path, sys.argv[2:]):
        rows = json.loads((folder / "translation.json").read_text(encoding="utf-8"))
        result = {"run": folder.name, "pairs": len(truth),
                  "translation": score(truth, {i: r.get("speaker_guess") for i, r in enumerate(rows)})}
        seen = folder / "translation.json.vision-labels.json"
        if seen.is_file():
            data = json.loads(seen.read_text(encoding="utf-8"))
            result["frames"] = score(truth, {int(i): v["seen"] for i, v in data.items()})
            result["frames_sure"] = score(truth, {int(i): v["seen"] for i, v in data.items() if v["sure"] in ("h", "m")})
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
