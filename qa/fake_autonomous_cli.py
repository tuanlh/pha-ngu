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
if os.getenv("DUB_GRID4") == "1":
    rules, task = read(0, "AGENTS.md"), read(1, "TASK.md")
    assert "Bible" not in rules + task and "biên tập viên" in task
    assert not Path("Bible.json").exists()
    rows = read(2, "thoại.tsv").splitlines()[1:]
    assert "subagent" not in task and "draft.tsv" not in task
    assert all(term in task for term in ("chủ động phản biện", "bổ sung ý nghĩa", "hiểu trọn lời nhân vật"))
    final = "".join(f"{i}\tXin chào.\n" for i in range(1, len(rows)+1))
    Path("out/final.tsv").write_text(final, encoding="utf8")
    usage = dict(input_tokens=20, output_tokens=10, total_tokens=30)
    emit(event="result", result=dict(status="SUCCESS", conversation_id="offline", usage=usage))
    sys.exit(0)
raise ValueError("Unexpected workflow")
