from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import os
import io
import subprocess
import sys
import json
from unittest.mock import Mock, patch

import autonomous_project_trial as trial
from autonomous_project_trial import command_signature, validate
from agy_client import AgyClient
from agy_autonomous import AGENT_PROMPT, PROMPT, run_task, same_receipt_path


class AutonomousTrialTest(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows extended paths")
    def test_extended_receipt_requires_same_file_and_location(self):
        with TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            normal = base / "thoại.tsv"
            extended = Path("\\\\?\\" + str(normal))
            self.assertFalse(same_receipt_path(extended, normal))
            normal.touch()
            self.assertTrue(same_receipt_path(extended, normal))
            self.assertTrue(same_receipt_path(normal, extended))
            other = base / "nested" / normal.name
            other.parent.mkdir()
            other.touch()
            self.assertFalse(same_receipt_path(extended, other))

    def test_exact_source_timecodes_and_full_ids(self):
        lines = [{"start_ms": 20, "end_ms": 500, "zh": "你好"}]
        with TemporaryDirectory() as workspace:
            file = Path(workspace) / "final.tsv"
            file.write_text("1\t20\t500\t甲\t?\tXin chào.\n", encoding="utf8")
            self.assertEqual(validate(file, lines)[0]["speaker_guess"], "甲>?")
            file.write_text("1\t21\t500\t甲\t?\tXin chào.\n", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "timecode"):
                validate(file, lines)
            file.write_text("", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "Missing"):
                validate(file, lines)

    def test_tool_signature_counts_requests_not_results(self):
        step = {"step_type": "tool_call", "name": "view_file", "arguments": {"path": "Bible.json"}}
        self.assertEqual(command_signature(step), command_signature(step | {"step_id": "2"}))
        self.assertNotEqual(command_signature(step), command_signature(step | {"arguments": {"path": "frames/001.jpg"}}))
        self.assertIsNone(command_signature(step | {"step_type": "tool_result"}))
        self.assertEqual(command_signature({"step_type": "tool", "tool_info": {"parameters": {"Path": "Bible.json"}},
                                           "tool_name": "read_file", "state": "ACTIVE"}),
                         command_signature({"step_type": "tool", "tool_info": {"parameters": {"Path": "Bible.json"}},
                                           "tool_name": "read_file", "state": "DONE"}))

    def replay(self, calls, stop=False, limit=347.51, result_id="abc",
               reads=("AGENTS.md", "TASK.md"), status="DONE", exit_code=0, step_id="abc", outer_id="abc", agent_led=False):
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            workspace = root / "workspace"
            workspace.mkdir()
            if stop is True:
                (root / "STOP").touch()
            events = [{"event": "init", "init": {"cwd": str(workspace), "model": trial.MODEL},
                       "conversation_id": "abc"}]
            calls = [("read_file", {"Path": name}) for name in reads] + calls
            for index, (name, params) in enumerate(calls):
                for state in ("ACTIVE", "DONE"):
                    events.append({"event": "step", "step_update": {
                        "conversation_id": step_id, "step_type": "tool", "step_index": index, "state": state,
                        "tool_name": name, "tool_info": {"parameters": params}}})
            events.append({"event": "result", "conversation_id": outer_id, "result": {"conversation_id": result_id, "status": status}})
            proc = Mock(pid=123, stdin=io.StringIO(), stdout=io.StringIO(
                "".join(json.dumps(e) + "\n" for e in events)))
            proc.poll.return_value = None
            proc.returncode = exit_code
            def exit_process(timeout):
                proc.poll.return_value = exit_code
                return exit_code
            proc.wait.side_effect = exit_process
            with patch.object(trial, "agy_bin", return_value="fake"), \
                    patch.object(trial.subprocess, "Popen", return_value=proc) as launch, \
                    patch.object(trial.subprocess, "run") as kill, patch.object(trial, "LIMIT", limit):
                if stop == "during":
                    def started(*args, **kwargs):
                        (root / "STOP").touch()
                        return proc
                    launch.side_effect = started
                try:
                    if agent_led:
                        result = run_task(root, workspace, trial.GOAL, executable="fake", model=trial.MODEL,
                                          timeout=limit, agent_led=True)
                    else:
                        result = trial.run_agent(root, workspace)
                finally:
                    if stop is True:
                        launch.assert_not_called()
                    else:
                        self.assertEqual(launch.call_args.args[0][:3],
                                         ["fake", "--no-server", "--dangerously-skip-permissions"])
                        self.assertEqual(launch.call_args.kwargs["stdin"], subprocess.DEVNULL)
                        self.assertEqual(launch.call_args.args[0][3:],
                                         ["--model", trial.MODEL, "--output-format", "stream-json", "-p", AGENT_PROMPT if agent_led else PROMPT])
                        self.assertEqual((workspace / "TASK.md").read_bytes(), trial.GOAL.encode())
                        for flag in ("--sandbox", "--settings", "--mode", "--input-format"):
                            self.assertNotIn(flag, launch.call_args.args[0])
                        if sys.exc_info()[0] and not exit_code:
                            self.assertEqual(kill.call_args.args[0], ["taskkill.exe", "/PID", "123", "/T", "/F"])
                        else:
                            kill.assert_not_called()
                        self.assertTrue(proc.stdout.closed)
            self.assertEqual(len((root / "events.jsonl").read_text(encoding="utf8").splitlines()), len(events))
            self.assertEqual(result["status"], "DONE")

    def test_agent_chooses_tools_in_one_session(self):
        self.replay([("run_command", {"CommandLine": "inspect"})], reads=(), agent_led=True)
        for tool in ("invoke_subagent", "define_subagent"):
            with self.assertRaisesRegex(RuntimeError, "delegation"):
                self.replay([(tool, {"name": "review"})], reads=(), agent_led=True)
        with self.assertRaisesRegex(RuntimeError, "repeated"):
            self.replay([("run_command", {"CommandLine": "same"})]*5, reads=(), agent_led=True)
        with self.assertRaisesRegex(RuntimeError, "different conversation"):
            self.replay([], reads=(), agent_led=True, outer_id="other")

    def test_active_agent_can_run_longer_than_idle_timeout(self):
        # Large gaps between milestones are allowed provided each is below the idle timeout.
        import itertools
        with patch("agy_autonomous.time.perf_counter", side_effect=itertools.count(0, 1)):
            self.replay([("run_command", {"CommandLine": str(i)}) for i in range(8)],
                        reads=(), limit=20, agent_led=True)
        with patch("agy_autonomous.time.perf_counter", side_effect=itertools.count(0, 100)):
            with self.assertRaises(TimeoutError):
                self.replay([], reads=(), limit=20, agent_led=True)

    def test_required_reads_and_failure(self):
        for reads in [(), ("TASK.md",), ("AGENTS.md", "../TASK.md")]:
            with self.assertRaisesRegex(RuntimeError, "required file reads"):
                self.replay([], reads=reads)
        with self.assertRaisesRegex(RuntimeError, "unsuccessful"):
            self.replay([], status="ERROR")
        with self.assertRaisesRegex(RuntimeError, "exited with code 3"):
            self.replay([], exit_code=3)
        with self.assertRaisesRegex(RuntimeError, "delegation"):
            self.replay([("invoke_subagent", {})])

    def test_app_and_trial_with_fake_cli(self):
        real_popen = subprocess.Popen
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            script = root / "fake.py"
            script.write_text("""
import json, sys
from pathlib import Path
assert sys.stdin.read() == ''
assert '--input-format' not in sys.argv and '-p' in sys.argv
assert sys.argv[sys.argv.index('--output-format')+1] == 'stream-json'
assert 'TASK.md' in sys.argv[-1] and 'AGENTS.md' in sys.argv[-1]
assert 'SECRET_MARKER' not in str(sys.argv)
def emit(**data): print(json.dumps(data), flush=True)
emit(event='init', conversation_id='fake', init=dict(cwd=str(Path.cwd()), model='gemini-helium-medium'))
for i, name in enumerate(['AGENTS.md','TASK.md']):
    text = Path(name).read_text(encoding='utf8')
    assert text and (i == 0 or 'SECRET_MARKER' in text)
    emit(event='step_update', conversation_id='fake', step_update=dict(step_type='tool', step_index=i, tool_name='read_file',
         state='DONE',tool_info=dict(parameters=dict(Path=str(Path(name).resolve())))))
emit(event='result', result=dict(status='SUCCESS',conversation_id='fake',usage=dict(total_tokens=17)))
""", encoding="utf8")

            def launch(argv, **kwargs):
                if argv[0] == "fake":
                    argv = [sys.executable, str(script), *argv[1:]]
                return real_popen(argv, **kwargs)

            client = AgyClient(config={}, model=trial.MODEL, executable="fake")
            self.addCleanup(client.close)
            with patch.dict(os.environ, {"DUB_CLOUD_LOG": str(root / "usage.log")}), \
                    patch.object(trial.subprocess, "Popen", side_effect=launch), patch.object(trial, "agy_bin", return_value="fake"):
                for i, runner in enumerate([client.run_autonomous_task, trial.run_agent]):
                    ws = root / f"task {i}"
                    ws.mkdir()
                    goal = f"SECRET_MARKER {i} 你好 dịch thử\nDòng hai"
                    result = runner(ws, ws, goal)
                    self.assertEqual(result["usage"]["total_tokens"], 17)
                    self.assertEqual((ws / "TASK.md").read_bytes(), goal.encode())
                    with self.assertRaisesRegex(ValueError, "checkpoint"):
                        runner(ws, ws, "another")

    def test_cross_session(self):
        with self.assertRaisesRegex(RuntimeError, "different conversation"):
            self.replay([], outer_id="other")
        with self.assertRaisesRegex(RuntimeError, "different conversation"):
            self.replay([], step_id="other")

    def test_queue_deadline_and_stop(self):
        with TemporaryDirectory() as folder:
            client = AgyClient(config={}, executable="fake", max_concurrent=1)
            self.addCleanup(client.close)
            root = Path(folder)
            with client._semaphore, patch.object(subprocess, "Popen") as launch:
                with self.assertRaises(TimeoutError):
                    client.run_autonomous_task(root, root, "test", timeout=0.01)
                (root / "STOP").touch()
                with self.assertRaisesRegex(RuntimeError, "STOP"):
                    client.run_autonomous_task(root, root, "test")
                launch.assert_not_called()

    def test_session_tools(self):
        self.replay([("run_command", {"CommandLine": "Get-ChildItem"}),
                     ("write_file", {"TargetFile": r"C:\fake\scratch\build_final.py"}),
                     ("write_file", {"Path": "../outside.tsv"}), ("read_file", {"FilePath": "../external"}),
                     ("edit_file", {"Path": "draft.tsv"}), ("mcp_fake", {}), ("read_url", {})])

    def test_stop_during_turn(self):
        with self.assertRaisesRegex(RuntimeError, "STOP"):
            self.replay([], stop="during")

    def test_guards(self):
        call = ("run_command", {"CommandLine": "Get-ChildItem"})
        self.replay([call] * 4)
        with self.assertRaisesRegex(RuntimeError, "four"):
            self.replay([call] * 5)
        with self.assertRaisesRegex(RuntimeError, "STOP"):
            self.replay([], stop=True)
        with self.assertRaisesRegex(TimeoutError, "time gate"):
            self.replay([], limit=0)
        with self.assertRaisesRegex(RuntimeError, "different conversation"):
            self.replay([], result_id="other")
