"""Review helpers for the cloud translation: a reading sheet per clip, and the prompt behind one line.

  python qa/cloud_review.py sheet <clip dir>          writes <clip dir>/sheet.txt
  python qa/cloud_review.py prompt <clip dir> <n>     prints every request whose answer has line n (1-based)

A clip dir holds translation.json (+ .final-bible.json) and trace.jsonl from a run with DUB_CLOUD_TRACE set.
"""
import json
from pathlib import Path
import re
import sys

ROW = re.compile(r"^\s*(\d+)\s*[|｜]", re.M)


def load(folder):
    folder = Path(folder)
    rows = json.loads((folder / "translation.json").read_text(encoding="utf-8"))
    bible_path = folder / "translation.json.final-bible.json"
    bible = json.loads(bible_path.read_text(encoding="utf-8")) if bible_path.is_file() else {}
    trace = []
    if (folder / "trace.jsonl").is_file():
        trace = [json.loads(line) for line in (folder / "trace.jsonl").read_text(encoding="utf-8").splitlines() if line]
    return rows, bible, trace


def heard(row):
    return " / ".join(str(x) for x in row.get("subtitle_asr") or [] if x) or row.get("asr_zh") or ""


def sheet(folder):
    rows, bible, _ = load(folder)
    out = []
    bible = bible.get("bible", bible)
    out.append("SUMMARY: " + str(bible.get("summary", "")))
    out.append("GENRE: " + str(bible.get("genre", "")) + "  PROFILE: " + json.dumps(bible.get("profile", ""), ensure_ascii=False))
    out.append("CHARACTERS: " + "; ".join(f"{c.get('zh')}={c.get('vi')} ({c.get('gender', '')}, {c.get('role', '')})"
                                          for c in bible.get("characters") or []))
    out.append("GLOSSARY: " + "; ".join(f"{g.get('zh')}={g.get('vi')}" for g in bible.get("glossary") or []))
    out.append("ADDRESS: " + "; ".join(f"{r.get('pair')}: {r.get('self_vi')}/{r.get('other_vi')}"
                                        for r in bible.get("relationships") or []))
    out.append("")
    for n, row in enumerate(rows, 1):
        s = row["start_ms"] // 1000
        gender = "F" if row.get("gender") == "female" else "M"
        hint = heard(row)
        zh = row.get("zh_corrected") or row.get("zh", "")
        extra = f"  (ASR: {hint})" if hint and hint != zh else ""
        out.append(f"{n} [{s // 60:02d}:{s % 60:02d}][{gender}] {zh}{extra}\n   -> ({row.get('speaker_guess', '')}) {row.get('vi', '')}")
    path = Path(folder) / "sheet.txt"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(path)


def prompt(folder, number):
    _, _, trace = load(folder)
    hits = [t for t in trace if number in {int(x) for x in ROW.findall(t.get("answer") or "")}]
    if not hits:
        print("no request answered this line")
    for k, item in enumerate(hits, 1):
        print(f"===== request {k}/{len(hits)} (temperature {item.get('temperature')}) =====")
        print("----- user -----")
        print(item["user"])
        print("----- answer -----")
        print(item["answer"])
    if hits:
        print("===== system (last request) =====")
        print(hits[-1]["system"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "sheet":
        sheet(sys.argv[2])
    else:
        prompt(sys.argv[2], int(sys.argv[3]))
