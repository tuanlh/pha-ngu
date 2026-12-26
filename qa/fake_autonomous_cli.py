"""Synthetic CLI for offline Windows job integration. No service calls."""
import json
import os
from pathlib import Path
import sys

assert "--input-format" not in sys.argv and "-p" in sys.argv
assert "--dangerously-skip-permissions" in sys.argv
assert sys.argv[sys.argv.index("--output-format")+1] == "stream-json"
model = sys.argv[sys.argv.index("--model")+1]
if model != os.environ.get("DUB_QA_MODEL", "gemini-helium-medium"):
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
for index, name in enumerate(["AGENTS.md", "TASK.md", ".agents/skills/clip-dialogue-qa/SKILL.md",
                              "Bible.json", "confirmed.json", "context.tsv"]):
    read(index, name)
rows = read(6, "thoại.tsv").splitlines()[1:]
tsv = "".join("\t".join(row.split("\t")[:3] + ["甲", "?", "Xin chào."]) + "\n" for row in rows)
Path("out/draft.tsv").write_text(tsv, encoding="utf8")
read(7, "out/draft.tsv")
Path("out/summary.txt").write_text("synthetic summary", encoding="utf8")
Path("out/review.txt").write_text("synthetic review", encoding="utf8")
Path("out/final.tsv").write_text(tsv, encoding="utf8")
emit(event="result", result=dict(status="SUCCESS", conversation_id="offline", usage={
    "input_tokens":11, "cache_read_tokens":7, "output_tokens":6, "thinking_tokens":2, "total_tokens":17}))
