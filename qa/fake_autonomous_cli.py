"""Synthetic CLI for offline Windows job integration. No service calls."""
import json
import os
from pathlib import Path
import sys
import time

if sys.argv[1:] in (["login", "--status"], ["usage"]):
    sys.exit(0)
if sys.argv[1:] == ["models"]:
    print("gemini-helium-medium Offline")
    print("gemini-helium-high Offline")
    sys.exit(0)
if "--input-format" in sys.argv:
    # Normal runtime readiness check only. A chat translation is a test failure.
    probe = sys.stdin.readline()
    assert "Reply with one Vietnamese word only." in probe or "你好" in probe
    print(json.dumps(dict(event="init", conversation_id="offline-probe")), flush=True)
    print(json.dumps(dict(event="result", result=dict(status="SUCCESS", conversation_id="offline-probe",
                                                       response="Chào", usage={}))), flush=True)
    sys.exit(0)

assert "--input-format" not in sys.argv and "-p" in sys.argv
assert "--dangerously-skip-permissions" in sys.argv
assert sys.argv[sys.argv.index("--output-format")+1] == "stream-json"
model = sys.argv[sys.argv.index("--model")+1]
if model != os.environ.get("DUB_QA_MODEL", "gemini-helium-high"):
    raise ValueError("Fake CLI received the wrong model")
assert sys.stdin.read() == ""


def emit(**data):
    print(json.dumps(data), flush=True)


def read(index, name):
    data = Path(name).read_text(encoding="utf8")
    emit(event="step_update", step_update=dict(step_type="tool", step_index=index,
         conversation_id="offline", tool_name="read_file", state="DONE", tool_info={"parameters":{"Path":name}}))
    return data


emit(event="init", conversation_id="offline", init=dict(model=model, cwd=str(Path.cwd())))
if os.getenv("DUB_GRID4") == "1" and not os.getenv("DUB_QA_LOCKED"):
    rules, task = read(0, "AGENTS.md"), read(1, "TASK.md")
    assert "Bible" not in rules + task and "biên tập viên" in task
    assert not Path("Bible.json").exists()
    rows = read(2, "thoại.tsv").splitlines()[1:]
    Path("out/final.tsv").write_text("".join(f"{i}\tXin chào.\n" for i in range(1, len(rows)+1)), encoding="utf8")
    emit(event="result", result=dict(status="SUCCESS", conversation_id="offline", usage={}))
    sys.exit(0)

for index, name in enumerate(["AGENTS.md", "TASK.md", ".agents/skills/clip-dialogue-qa/SKILL.md",
                              "Bible.json", "confirmed.json", "context.tsv"]):
    read(index, name)
rows = read(6, "thoại.tsv").splitlines()[1:]
accumulating = "out/bible-update.json" in Path("TASK.md").read_text(encoding="utf8")
if accumulating:
    ref = list(map(int, rows[0].split("\t")[:3]))
    updates = dict(characters=[], relationships=[], glossary=[], uncertain=[], summary_refs=[ref])
    if "林河" in rows[0]:
        updates["characters"].append(dict(zh="林河", vi="Lâm Hà", aliases=[], titles=[], role="", refs=[ref]))
tsv = "".join("\t".join(row.split("\t")[:3] + ["甲", "?", "Xin chào."]) + "\n" for row in rows)
if not accumulating:
    Path("out/draft.tsv").write_text(tsv, encoding="utf8")
    read(7, "out/draft.tsv")
summary = "Lâm Hà đến." if "林河" in rows[0] else "Xin chào."
Path("out/summary.txt").write_text(summary if accumulating else "synthetic summary", encoding="utf8")
if not accumulating:
    Path("out/review.txt").write_text("synthetic review", encoding="utf8")
Path("out/final.tsv").write_text(tsv, encoding="utf8")
if accumulating:
    Path("out/bible-update.json").write_text(json.dumps(updates), encoding="utf8")
emit(event="result", result=dict(status="SUCCESS", conversation_id="offline", usage={
    "input_tokens":11, "cache_read_tokens":7, "output_tokens":6, "thinking_tokens":2, "total_tokens":17}))
