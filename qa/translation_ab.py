"""Blind before/after review of two translations of the same lines.

  python qa/translation_ab.py sheets <before dir> <after dir>   # <after>/review/<clip>.txt + key.json
  # a Claude reader writes <after>/review/<clip>.verdict.txt: "idx|A|B|note", one line per [AB] block,
  #   A and B = 0 (no error) 1 (severe) 2 (medium) 3 (minor); the reader never opens key.json
  python qa/translation_ab.py score <after dir>                 # unblind: errors before/after, new errors

The order of the two versions is random per line, so the reader cannot tell which run is which.
"""
import json
from pathlib import Path
import random
import re
import sys

CLIPS = ("p1t1", "p1t2", "p2t1", "coc", "luu", "van")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def words(text):
    return re.sub(r"[\W_]+", "", (text or "").lower())


def zh(row):
    return row.get("zh_corrected") or row.get("zh_punctuated") or row["zh"]


def sheets(before, after):
    out = after / "review"
    out.mkdir(parents=True, exist_ok=True)
    key = {}
    for clip in CLIPS:
        old, new = load(before / clip / "translation.json"), load(after / clip / "translation.json")
        if [r["zh"] for r in old] != [r["zh"] for r in new]:
            raise ValueError(f"{clip}: the two runs do not share their source lines")
        bible = load(before / clip / "translation.json.final-bible.json")["bible"]
        names = "; ".join(f"{e['zh']}={e['vi']}" + (f" ({e['gender']})" if e.get("gender") else "")
                          for group in ("characters", "glossary") for e in bible.get(group) or [] if e.get("vi"))
        text = [f"# {clip}: bảng tên/thuật ngữ của phim (chỉ để tham khảo, có mục có thể sai): {names}", ""]
        rng = random.Random(f"ab-{clip}")
        swapped = {}
        for i, (a, b) in enumerate(zip(old, new)):
            voice = "nữ" if a.get("gender") == "female" else "nam"
            asr = " / ".join(a.get("subtitle_asr") or [])
            heard = f"  (ASR nghe: {asr})" if asr and words(asr) != words(zh(a)) else ""
            if words(a["vi"]) == words(b["vi"]):
                text.append(f"{i} {voice} {zh(a)}{heard} => {a['vi']}")
                continue
            swapped[i] = rng.random() < 0.5
            first, second = (b["vi"], a["vi"]) if swapped[i] else (a["vi"], b["vi"])
            text.append(f"{i} {voice} {zh(a)}{heard}\n    [AB] A: {first}\n    [AB] B: {second}")
        (out / f"{clip}.txt").write_text("\n".join(text) + "\n", encoding="utf-8")
        key[clip] = {"swapped": swapped, "before": str(before / clip), "after": str(after / clip)}
        print(clip, len(old), "lines,", len(swapped), "to judge")
    (out / "key.json").write_text(json.dumps(key), encoding="utf-8")


def score(after):
    out = after / "review"
    key = load(out / "key.json")
    totals = {name: {1: 0, 2: 0, 3: 0} for name in ("before", "after")}
    rows = []
    for clip, data in key.items():
        verdicts = {}
        for line in (out / f"{clip}.verdict.txt").read_text(encoding="utf-8").splitlines():
            if line.strip():
                index, a, b, *note = line.split("|")
                verdicts[index.strip()] = (int(a), int(b), "|".join(note).strip())
        missing = sorted(set(data["swapped"]) - set(verdicts), key=int)
        if missing:
            raise ValueError(f"{clip}: {len(missing)} lines without a verdict, e.g. {missing[:8]}")
        old, new = load(Path(data["before"]) / "translation.json"), load(Path(data["after"]) / "translation.json")
        for index, swapped in data["swapped"].items():
            a, b, note = verdicts[index]
            first, second = (b, a) if swapped else (a, b)  # (before, after)
            i = int(index)
            rows.append({"clip": clip, "i": i, "before": first, "after": second, "zh": zh(old[i]),
                         "vi_before": old[i]["vi"], "vi_after": new[i]["vi"], "note": note})
            for name, severity in (("before", first), ("after", second)):
                if severity:
                    totals[name][severity] += 1
    rank = {0: 0, 3: 1, 2: 2, 1: 3}
    better = [r for r in rows if rank[r["after"]] < rank[r["before"]]]
    worse = [r for r in rows if rank[r["after"]] > rank[r["before"]]]
    summary = {"judged": len(rows), "errors": totals, "better": len(better), "worse": len(worse),
               "same_severity": len(rows) - len(better) - len(worse)}
    (out / "result.json").write_text(json.dumps({"summary": summary, "better": better, "worse": worse},
                                                ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    for clip in key:
        print(clip, "better", sum(r["clip"] == clip for r in better), "worse", sum(r["clip"] == clip for r in worse))


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "sheets":
        sheets(Path(sys.argv[2]), Path(sys.argv[3]))
    elif len(sys.argv) == 3 and sys.argv[1] == "score":
        score(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
