"""Blind three-way sheet (original job, sequential rerun, parallel parts) for a Claude reader.

  python qa/parallel_parts_blind.py sheet <job> <seq> <parts> <out dir>   # out/sheet.txt + out/key.json
  python qa/parallel_parts_blind.py score <out dir> <verdicts.txt>        # verdict lines: idx|label|severity|note

Only lines where the versions differ in more than wording are shown (difflib ratio under 0.8 for some pair); the
order of the three versions is random per line. Severity: 1 severe (wrong meaning, wrong person, wrong name),
2 medium (wrong xưng hô, lost nuance, unnatural), 3 minor."""
import difflib
import json
from pathlib import Path
import random
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import cloud_translate as ct  # noqa: E402


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def norm(text):
    return re.sub(r"[\W_]+", " ", (text or "").lower()).strip()


def sheet(job, seq, parts, out):
    versions = {"job": load(Path(job) / "translation.json"), "seq": load(Path(seq) / "translation.json"),
                "parts": load(Path(parts) / "translation.json")}
    lines = ct.normalize_dialogue(load(Path(job) / "asr.json"))
    rng = random.Random(7)
    rows, key = [], {}
    names = list(versions)
    for i, line in enumerate(lines):
        texts = {n: versions[n][i]["vi"] for n in names}
        low = min(difflib.SequenceMatcher(None, norm(texts[a]), norm(texts[b])).ratio()
                  for a in names for b in names if a < b)
        if low >= 0.8:
            continue
        order = names[:]
        rng.shuffle(order)
        key[i + 1] = dict(zip("XYZ", order))
        before = "" if i == 0 else f"   (before) {ct.mandarin(lines[i - 1])}"
        rows.append(f"[{i + 1}] {ct.mandarin(line)}   <{versions['job'][i].get('speaker_guess', '')}>\n{before}\n"
                    + "\n".join(f"   {label}: {texts[name]}" for label, name in zip("XYZ", order)))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "sheet.txt").write_text("\n\n".join(rows), encoding="utf-8")
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False), encoding="utf-8")
    print(len(rows), "lines on the sheet of", len(lines))


def score(out, verdicts):
    key = load(Path(out) / "key.json")
    tally = {n: {1: 0, 2: 0, 3: 0} for n in ("job", "seq", "parts")}
    for row in Path(verdicts).read_text(encoding="utf-8").splitlines():
        parts = row.split("|")
        if len(parts) < 3 or not parts[0].strip().isdigit():
            continue
        index, labels, severity = parts[0].strip(), parts[1].strip(), int(parts[2])
        for label in labels:
            if label in "XYZ" and index in key:
                tally[key[index][label]][severity] += 1
    for name, counts in tally.items():
        print(name, counts, "weighted", counts[1] * 3 + counts[2] * 2 + counts[3])


if __name__ == "__main__":
    if sys.argv[1] == "sheet":
        sheet(*sys.argv[2:6])
    else:
        score(*sys.argv[2:4])
