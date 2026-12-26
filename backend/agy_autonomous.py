"""Single-task CLI transport. Persistent chat uses AgySession instead."""
from collections import Counter
import hashlib
import json
from pathlib import Path, WindowsPath
from queue import Empty, Queue
import subprocess
import threading
import time

from agy_client import install_dialogue_rules


def slim(value):
    if isinstance(value, dict):
        return {k: slim(v) for k, v in value.items() if k not in
                {"thought", "thoughts", "thinking", "reasoning", "thought_text", "reasoning_content"}}
    if isinstance(value, list):
        return [slim(item) for item in value]
    return value


def command_signature(step):
    kind = str(step.get("step_type", ""))
    if "tool" not in kind and kind not in {"view_file", "edit_file", "write_file", "list_directory", "grep_search"}:
        return None
    tool = step.get("tool_info") or {}
    name = step.get("tool_name") or step.get("name") or kind
    arguments = tool.get("parameters")
    if arguments is None:
        arguments = next((step[key] for key in ("arguments", "input", "parameters", "tool_args", "path")
                          if step.get(key) is not None), None)
    if arguments is None or any(term in kind for term in ("result", "response", "update")):
        return None
    return hashlib.sha256(json.dumps([name, arguments], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def check_stop(root):
    if (root / "STOP").exists():
        raise RuntimeError("Owner requested STOP")


PROMPT = ("Đọc trực tiếp AGENTS.md và TASK.md bằng read_file trước khi làm. "
          "Tuân thủ AGENTS.md và hoàn thành đúng nhiệm vụ trong TASK.md.")


def _record(path, data):
    with path.open("x", encoding="utf8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)


def same_receipt_path(expected, observed):
    """Windows CLI may omit the extended-length prefix of the launch directory."""
    if expected == observed:
        return True
    if not isinstance(expected, WindowsPath):
        return False

    def ordinary(path):
        value = str(path)
        if value.startswith("\\\\?\\UNC\\"):
            return Path("\\\\" + value[8:])
        return Path(value.removeprefix("\\\\?\\"))

    try:
        return ordinary(expected) == ordinary(observed) and expected.samefile(observed)
    except OSError:
        return False


def launch_directory(workspace, executable):
    # cmd.exe silently changes extended-length and UNC paths to %WINDIR%.
    if not isinstance(workspace, WindowsPath) or Path(executable).suffix.lower() not in {".cmd", ".bat"}:
        return workspace
    local = Path(str(workspace).removeprefix("\\\\?\\"))
    if len(local.drive) != 2 or len(str(local)) >= 248 or not same_receipt_path(workspace, local):
        raise ValueError("Use a shorter local drive path for a Windows batch CLI")
    return local


AGENT_PROMPT = "Hoàn thành mục tiêu trong TASK.md theo AGENTS.md. Bạn tự chọn cách làm và công cụ."


def run_task(root, workspace, goal, *, executable, model, timeout, allow_subagent=False,
             stop_root=None, require_draft=False, agent_led=False, rules=None):
    """One fresh, explicitly authorized workspace and evidence directory per invocation."""
    root, workspace = Path(root).resolve(), Path(workspace).resolve()
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError("Empty autonomous task")
    if any((root / name).exists() for name in ("process.json", "events.jsonl", "stderr.log", "goal.json")):
        raise ValueError("Existing autonomous checkpoint")
    def check_cancel():
        check_stop(root)
        if stop_root is not None:
            check_stop(stop_root)

    started = time.perf_counter()
    check_cancel()
    if (workspace / "TASK.md").exists():
        raise ValueError("Existing task file")
    if rules is None:
        install_dialogue_rules(workspace)
    else:
        with (workspace / "AGENTS.md").open("x", encoding="utf8") as stream:
            stream.write(rules)
    with (workspace / "TASK.md").open("x", encoding="utf8", newline="") as task:
        task.write(goal)
    prompt = AGENT_PROMPT if agent_led else PROMPT
    required = set() if agent_led else {workspace / "AGENTS.md", workspace / "TASK.md"}
    if require_draft:
        required.update(workspace / name for name in (
            "out/draft.tsv", ".agents/skills/clip-dialogue-qa/SKILL.md", "Bible.json", "thoại.tsv"))
        if (workspace / "context.tsv").stat().st_size:
            required.add(workspace / "context.tsv")
    _record(root / "goal.json", {"prompt": prompt, "task": goal})
    argv = [executable, "--no-server", "--dangerously-skip-permissions",
            "--model", model, "--output-format", "stream-json", "-p", prompt]
    tool_counts, seen = Counter(), set()
    process = None
    reader = None
    conversation = ""
    with (
        (root / "stderr.log").open("x", encoding="utf8") as errors,
        (root / "events.jsonl").open("x", encoding="utf8", buffering=1) as log,
    ):
        try:
            process = subprocess.Popen(argv, cwd=launch_directory(workspace, executable), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=errors, text=True, encoding="utf8", errors="replace",
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            _record(root / "process.json", {"pid": process.pid, "argv": argv})
            events = Queue()

            def receive():
                try:
                    for line in process.stdout:
                        events.put(line)
                finally:
                    events.put(None)

            reader = threading.Thread(target=receive, daemon=True)
            reader.start()
            # A busy harness can work longer than a single chat turn. Repeated
            # heartbeats with the same step/state are not evidence of progress.
            last_progress = time.perf_counter()
            milestones = set()
            while True:
                check_cancel()
                elapsed = time.perf_counter() - started
                remaining = timeout - (time.perf_counter() - last_progress if agent_led else elapsed)
                if remaining <= 0:
                    raise TimeoutError("Autonomous turn exceeded the time gate")
                try:
                    line = events.get(timeout=min(1, remaining))
                except Empty:
                    continue
                check_cancel()
                if line is None:
                    raise RuntimeError("AGY ended without a result event")
                try:
                    event = json.loads(line)
                except ValueError:
                    print(json.dumps({"elapsed": elapsed, "unparsed_size": len(line)}), file=log)
                    continue
                event_type = event.get("event")
                step = event.get("step_update") or {}
                kind = str(step.get("step_type", ""))
                data = slim(event)
                if "thought" in kind or "thinking" in kind:
                    data = {"event": event_type, "step_update": {"step_type": kind, "usage": step.get("usage")}}
                print(json.dumps({"elapsed": elapsed, "event": data}, ensure_ascii=False), file=log)
                ids = [event.get("conversation_id"), step.get("conversation_id")]
                if conversation and any(cid and cid != conversation for cid in ids):
                    raise RuntimeError("AGY event came from a different conversation")
                name = step.get("tool_name")
                if not (allow_subagent or agent_led) and (name in {"define_subagent", "invoke_subagent"}
                                           or (step.get("subagent_info") or {}).get("subagents")):
                    raise RuntimeError("Unexpected autonomous delegation")
                if name == "read_file" and step.get("state") == "DONE" and conversation and conversation in ids:
                    params = (step.get("tool_info") or {}).get("parameters") or {}
                    path = params.get("Path") or params.get("FilePath")
                    if isinstance(path, str):
                        observed = (workspace / path).resolve()
                        required = {p for p in required if not same_receipt_path(p, observed)}
                sign = command_signature(step)
                step_id = next((step[k] for k in ("step_id", "id", "step_index")
                                if step.get(k) not in (None, "")), None)
                marker = (step_id, sign)
                if agent_led and step_id is not None:
                    milestone = (step_id, kind, step.get("state"), name)
                    if milestone not in milestones:
                        milestones.add(milestone)
                        last_progress = time.perf_counter()
                if sign and (step_id is None or marker not in seen):
                    seen.add(marker)
                    tool_counts[sign] += 1
                    if tool_counts[sign] > 4:
                        raise RuntimeError("AGY repeated an identical tool call more than four times")
                if event_type == "init":
                    info = event.get("init") or {}
                    if (info.get("model") != model or not info.get("cwd")
                            or not same_receipt_path(workspace, Path(info["cwd"]).resolve())):
                        raise RuntimeError("AGY started with an unexpected model or workspace")
                    new_id = event.get("conversation_id") or ""
                    if conversation and new_id and new_id != conversation:
                        raise RuntimeError("AGY switched conversations during the autonomous turn")
                    conversation = new_id or conversation
                if event_type == "result":
                    result = event.get("result") or {}
                    if (result.get("status") not in {"SUCCESS", "DONE", "COMPLETED"}
                            or result.get("is_error") or result.get("error")):
                        raise RuntimeError("AGY reported unsuccessful autonomous task")
                    if not conversation or required:
                        raise RuntimeError("Missing AGY initialization or required file reads: " +
                                           ", ".join(sorted(p.name for p in required)))
                    if conversation and result.get("conversation_id") not in (None, "", conversation):
                        raise RuntimeError("AGY result came from a different conversation")
                    exit_start = time.perf_counter() if agent_led else started
                    while process.poll() is None:
                        check_cancel()
                        remaining = timeout - (time.perf_counter() - exit_start)
                        if remaining <= 0:
                            raise TimeoutError("Autonomous turn exceeded the time gate")
                        try:
                            process.wait(timeout=min(remaining, 0.25))
                        except subprocess.TimeoutExpired:
                            continue
                    if process.returncode:
                        raise RuntimeError(f"AGY exited with code {process.returncode}")
                    return result | {"conversation_id": result.get("conversation_id") or conversation}
        finally:
            if process is not None and process.poll() is None:
                # Terminate only this isolated CLI and descendants.
                subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                               capture_output=True, timeout=10, check=False)
                process.wait(timeout=10)
            if reader is not None:
                reader.join(timeout=1)
            if process is not None and (reader is None or not reader.is_alive()):
                process.stdout.close()
