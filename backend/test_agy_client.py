"""Unit tests for backend/agy_client.py (no live agy calls required)."""

import base64
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from PIL import Image

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))

import agy_client
import cloud


def _make_jpeg_b64(color=(120, 80, 60), size=(320, 180)):
    buf = BytesIO()
    Image.new("RGB", size, color).save(buf, format="JPEG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


class AgyClientTests(unittest.TestCase):
    def test_parse_models_output(self):
        raw = (
            "Fetching available models...\n"
            "gemini-helium-medium\tGemini Helium (Medium)\n"
            "gemini-4-neon-high\tGemini Neon (High)\n"
            "\n"
        )
        models = agy_client.parse_models_output(raw)
        self.assertEqual(models, [
            ("gemini-helium-medium", "Gemini Helium (Medium)"),
            ("gemini-4-neon-high", "Gemini Neon (High)"),
        ])

    def test_parse_usage_output(self):
        raw = (
            "Gemini Models\tWeekly Limit Remaining\t57%\t2026-12-28T04:23:49Z\n"
            "Gemini Models\tFive Hour Limit Remaining\t94%\t2026-12-23T17:12:45Z\n"
            "Claude and GPT models\tFive Hour Limit Remaining\t100%\t\n"
        )
        items = agy_client.parse_usage_output(raw)
        self.assertEqual(len(items), 3)
        self.assertEqual(items[0]["remaining_pct"], 57.0)
        self.assertEqual(items[1]["remaining_pct"], 94.0)
        self.assertEqual(items[2]["reset_at"], "")

    def test_usage_delta_and_context_size(self):
        turn1 = {"input_tokens": 15030, "output_tokens": 25, "thinking_tokens": 23, "cache_read_tokens": 0, "total_tokens": 15055}
        turn2 = {"input_tokens": 17352, "output_tokens": 52, "thinking_tokens": 48, "cache_read_tokens": 12828, "total_tokens": 17404}
        d1 = agy_client.usage_delta(turn1, {})
        d2 = agy_client.usage_delta(turn2, turn1)
        self.assertEqual(d1["input_tokens"], 15030)
        self.assertEqual(d2, {
            "input_tokens": 2322,
            "output_tokens": 27,
            "thinking_tokens": 25,
            "cache_read_tokens": 12828,
            "total_tokens": 2349,
        })
        self.assertEqual(agy_client.context_size_from_usage(d2), 2322 + 12828 + 27)

    def test_usage_delta_preserves_missing_and_regressed_counters(self):
        previous = {"input_tokens": 100, "output_tokens": 30, "thinking_tokens": 21}
        current = {"input_tokens": 140, "output_tokens": 25, "cache_read_tokens": 0}
        self.assertEqual(agy_client.usage_delta(current, previous), {
            "input_tokens": 40,
            "cache_read_tokens": 0,
        })

    def test_load_settings_from_sqlite_and_migrates_legacy_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "pha-ngu.sqlite3"
            conn = sqlite3.connect(str(db))
            conn.execute("CREATE TABLE settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
            conn.execute(
                "INSERT INTO settings VALUES ('cloud_api', ?)",
                (json.dumps({
                    "format": "openai",
                    "base_url": "https://legacy.invalid",
                    "api_key": "sk-legacy",
                    "model": "deepseek-v4.1-flash",
                    "max_concurrent": 8,
                }),),
            )
            conn.commit()
            conn.close()
            with patch.dict(os.environ, {"DUB_SETTINGS_DB": str(db)}, clear=False):
                os.environ.pop("DUB_AGY_MODEL", None)
                os.environ.pop("DUB_CLOUD_MODEL", None)
                os.environ.pop("DUB_AGY_MAX_CONCURRENT", None)
                os.environ.pop("DUB_CLOUD_MAX_CONCURRENT", None)
                cfg = agy_client.load_settings()
                self.assertEqual(cfg["format"], "agy")
                self.assertEqual(cfg["model"], "gemini-helium-medium")
                self.assertEqual(cfg["max_concurrent"], 4)

            with patch.dict(os.environ, {
                "DUB_SETTINGS_DB": str(db),
                "DUB_AGY_MODEL": "gemini-4-neon-medium",
                "DUB_AGY_MAX_CONCURRENT": "2",
            }, clear=False):
                cfg = agy_client.load_settings()
                self.assertEqual(cfg["model"], "gemini-4-neon-medium")
                self.assertEqual(cfg["max_concurrent"], 2)

    def test_session_recycles_only_at_max_context_tokens(self):
        # Emit a fake stream-json python script acting as `agy`
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "fake_agy.py"
            script.write_text(
                "import json, sys\n"
                "turn = 0\n"
                "for line in sys.stdin:\n"
                "    if not line.strip(): continue\n"
                "    turn += 1\n"
                "    content = json.loads(line)['message']['content']\n"
                "    conv = '' if 'missing-identity' in content else 'conv-2' if 'rotate-identity' in content else 'conv-1'\n"
                "    ctx = (120000, 150000, 210000)[turn - 1]\n"
                "    if turn == 1:\n"
                "        print(json.dumps({'event':'init','conversation_id':'conv-1'}), flush=True)\n"
                "    step_u = {'input_tokens': ctx - 1000, 'cache_read_tokens': 900, 'output_tokens': 100, 'thinking_tokens': 50, 'total_tokens': ctx}\n"
                "    print(json.dumps({'event':'step_update','step_update':{'step_type':'agent_response','state':'DONE','usage':step_u}}), flush=True)\n"
                "    result_u = {**step_u, 'output_tokens': 100 * turn}\n"
                "    if turn == 2: del result_u['output_tokens']\n"
                "    print(json.dumps({'event':'result','result':{'conversation_id':conv,'status':'SUCCESS','response':f'ok-{turn}','num_turns':turn,'usage':result_u}}), flush=True)\n",
                encoding="utf-8",
            )
            wrapper = Path(tmp) / ("fake_agy.cmd" if os.name == "nt" else "fake_agy.sh")
            if os.name == "nt":
                wrapper.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
            else:
                wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
                wrapper.chmod(0o755)

            session = agy_client.AgySession("gemini-helium-medium", max_context_tokens=200_000, executable=str(wrapper))
            try:
                task = ("A detailed translation policy. " * 50, "translate these rows", False)
                full_prompt = agy_client.prepare_text_prompt(*task)
                t1, _, m1 = session.send_turn(full_prompt, timeout=15, text_task=task)
                self.assertEqual(t1, "ok-1")
                self.assertFalse(m1["recycled"])
                self.assertEqual(m1["context_tokens"], 120_000)
                self.assertFalse(m1["reused_text_policy"])
                self.assertEqual(m1["prompt_chars"], len(full_prompt))

                # Below 200K -> stays in same session (turn 2, not recycled)
                t2, d2, m2 = session.send_turn(full_prompt, timeout=15, text_task=task)
                self.assertEqual(t2, "ok-2")
                self.assertFalse(m2["recycled"])
                self.assertEqual(m2["session_turn"], 2)
                self.assertEqual(m2["context_tokens"], 150_000)
                self.assertNotIn("output_tokens", d2)
                self.assertTrue(m2["reused_text_policy"])
                self.assertLess(m2["prompt_chars"], len(full_prompt))

                changed = ("A different policy.", "review these rows", False)
                t3, d3, m3 = session.send_turn(agy_client.prepare_text_prompt(*changed), timeout=15, text_task=changed)
                self.assertEqual(t3, "ok-3")
                self.assertEqual(d3["output_tokens"], 200)
                self.assertEqual(m3["usage_span_turns"]["output_tokens"], 2)
                self.assertEqual(m3["context_tokens"], 210_000)
                self.assertFalse(m3["reused_text_policy"])

                # At/above 200K -> recycles before turn 4 and starts a new ledger.
                t4, d4, m4 = session.send_turn(agy_client.prepare_text_prompt(*changed), timeout=15, text_task=changed)
                self.assertEqual(t4, "ok-1")
                self.assertTrue(m4["recycled"])
                self.assertEqual(m4["session_turn"], 1)
                self.assertEqual(d4["output_tokens"], 100)
                self.assertEqual(m4["usage_span_turns"]["output_tokens"], 1)
                self.assertFalse(m4["reused_text_policy"])

                rotated = (changed[0], "rotate-identity", False)
                text, delta, meta = session.send_turn(agy_client.prepare_text_prompt(*rotated), timeout=15,
                                                      text_task=rotated)
                self.assertEqual(text, "")
                self.assertTrue(meta["policy_reset"])
                self.assertEqual(meta["conversation_id"], "conv-2")
                self.assertEqual(delta["input_tokens"], 149_000)

                text, _, meta = session.send_turn(agy_client.prepare_text_prompt(*changed), timeout=15, text_task=changed)
                self.assertEqual(text, "ok-1")
                self.assertFalse(meta["reused_text_policy"])
                unknown = (changed[0], "missing-identity", False)
                text, delta, meta = session.send_turn(agy_client.prepare_text_prompt(*unknown), timeout=15,
                                                      text_task=unknown)
                self.assertEqual(text, "")
                self.assertTrue(meta["policy_reset"])
                self.assertEqual(meta["conversation_id"], "")
                self.assertEqual(delta, {})
            finally:
                session.close()

    def test_prepare_multimodal_prompt_packs_contact_sheets(self):
        b64 = _make_jpeg_b64()
        parts = [
            {"type": "text", "text": "Film context: test"},
            {"type": "text", "text": "User-confirmed portrait of 张三."},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
            {"type": "text", "text": "Label these lines:"},
        ]
        for idx in range(1, 8):
            parts.append({"type": "text", "text": f"{idx}|{idx}.0s 你好"})
            parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})

        with tempfile.TemporaryDirectory() as tmp:
            prompt, created = agy_client.prepare_multimodal_prompt("SYS", parts, tmp)
            names = [p.name for p in created]
            self.assertEqual(names, ["ref_01.jpg", "grid_01.jpg", "grid_02.jpg"])
            for p in created:
                self.assertTrue(p.is_file())
            self.assertIn("grid_01.jpg", prompt)
            self.assertIn("#1, #2, #3, #4, #5, #6", prompt)
            self.assertIn("grid_02.jpg", prompt)
            self.assertIn("#7", prompt)

    def test_timeout_also_bounds_a_blocked_stdin_write(self):
        popen = agy_client.subprocess.Popen

        def start_without_reading(cmd, **kwargs):
            return popen([sys.executable, "-c", "import time; time.sleep(20)"], **kwargs)

        session = agy_client.AgySession("gemini-helium-medium")
        try:
            with patch.object(agy_client.subprocess, "Popen", side_effect=start_without_reading):
                started = time.monotonic()
                with self.assertRaisesRegex(agy_client.AgyError, "quá thời gian"):
                    session.send_turn("a" * 500_000, timeout=0.2)
                self.assertLess(time.monotonic() - started, 6)
                self.assertIsNone(session.proc)
        finally:
            session.close()

    def test_client_shim_and_retry(self):
        calls = []
        timeouts = []

        class FakeSession:
            def __init__(self, model, max_context_tokens=200_000, executable=None):
                self.workspace = Path(tempfile.mkdtemp(prefix="fake-agy-"))
                self.max_context_tokens = max_context_tokens

            def send_turn(self, prompt_text, timeout=300):
                calls.append(prompt_text)
                timeouts.append(timeout)
                if len(calls) == 1:
                    raise agy_client.AgyError("transient boom")
                return "1|Xin chào", {
                    "input_tokens": 100,
                    "output_tokens": 20,
                    "thinking_tokens": 5,
                    "cache_read_tokens": 80,
                    "total_tokens": 120,
                }, {
                    "conversation_id": "cid-1",
                    "session_turn": 1,
                    "num_turns": 1,
                    "context_tokens": 200,
                    "recycled": False,
                    "elapsed_s": 0.5,
                    "error": "",
                }

            def close(self):
                import shutil
                shutil.rmtree(self.workspace, ignore_errors=True)

        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "reqs.jsonl"
            env = {
                "DUB_AGY_MODEL": "gemini-helium-medium",
                "DUB_AGY_MAX_CONCURRENT": "2",
                "DUB_CLOUD_LOG": str(log_file),
                "DUB_AGY_TIMING": str(Path(tmp) / "timing.jsonl"),
            }
            with patch.dict(os.environ, env, clear=False), patch.object(agy_client, "AgySession", FakeSession):
                client = cloud.Client()
                self.assertIsInstance(client, agy_client.AgyClient)
                self.assertEqual(client.model, "gemini-helium-medium")
                self.assertEqual(client.max_concurrent, 2)
                self.assertEqual(client.max_context_tokens, 200_000)
                text, truncated = client.chat("sys", "user", timeout=60, attempts=2, tag={"kind": "test"})
                self.assertEqual(text, "1|Xin chào")
                self.assertFalse(truncated)
                self.assertEqual(len(calls), 2)
                self.assertEqual(timeouts, [60, 60])
                self.assertEqual(client.usage["requests"], 1)
                self.assertEqual(client.usage["retries"], 1)
                self.assertEqual(client.usage["input_tokens"], 100)
                self.assertEqual(client.usage["cached_tokens"], 80)
                client.close()
            rows = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertFalse(rows[0]["ok"])
            self.assertTrue(rows[1]["ok"])
            self.assertEqual(rows[1]["context_tokens"], 200)
            self.assertEqual(rows[1]["ms"], 500)
            self.assertGreaterEqual(rows[1]["queue_ms"], 0)
            self.assertGreaterEqual(rows[1]["wall_ms"], rows[1]["queue_ms"])
            timing = [json.loads(x) for x in (Path(tmp) / "timing.jsonl").read_text().splitlines()]
            self.assertEqual([r["ok"] for r in timing], [False, True])
            self.assertEqual(timing[0]["request_id"], timing[1]["request_id"])
            self.assertLess(timing[0]["retry_begin"], timing[0]["retry_end"])
            self.assertLessEqual(timing[0]["end"], timing[1]["start"])
            self.assertNotIn("prompt", str(timing))

    def test_agent_preflight_avoids_chat_and_checks_quota(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {"DUB_TRANSLATION_MODE": "autonomous", "DUB_AGY_MODEL": "gemini-helium-high"}), \
                patch.object(agy_client, "authentication_status"), \
                patch.object(agy_client, "list_models", return_value=[("gemini-helium-high", "High")]), \
                patch.object(agy_client, "get_usage") as usage, \
                patch.object(agy_client, "AgyClient", side_effect=AssertionError("unexpected chat probe")):
            for pct, expected in [(45, "ready"), (0, "quota_exhausted")]:
                usage.return_value = [{"pool": "Gemini Models", "remaining_pct": pct}]
                out = Path(tmp)/"check.json"
                cloud.check(out)
                self.assertEqual(json.loads(out.read_text(encoding="utf8"))["state"], expected)

    def test_check_report_schema(self):
        class FakeClient:
            def __init__(self, model=None):
                self.model = model or "gemini-helium-medium"

            def chat(self, *args, **kwargs):
                return "Chào", False

            def close(self):
                pass

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "check.json"
            with patch.dict(os.environ, {"DUB_AGY_MODEL": "gemini-helium-medium"}, clear=False), \
                    patch.object(agy_client, "authentication_status"), \
                    patch.object(agy_client, "list_models", return_value=[("gemini-helium-medium", "Gemini Helium (Medium)")]), \
                    patch.object(agy_client, "get_usage", return_value=[{"pool": "Gemini Models", "label": "Five Hour Limit Remaining", "remaining_pct": 85.0, "reset_at": ""}]), \
                    patch.object(agy_client, "AgyClient", FakeClient):
                cloud.check(out)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(data["ok"])
            self.assertEqual(data["format"], "agy")
            self.assertEqual(data["models"], ["gemini-helium-medium"])
            self.assertEqual(data["model_labels"], [["gemini-helium-medium", "Gemini Helium (Medium)"]])
            self.assertEqual(data["state"], "ready")
            self.assertEqual(data["usage"][0]["remaining_pct"], 85.0)
            self.assertIn("85%", data["message"])

    def test_authentication_status_distinguishes_missing_login_and_expiration(self):
        for state, effect, status in [
            ("missing_cli", FileNotFoundError(), None),
            ("login_required", None, subprocess.CompletedProcess([], 1, "Not signed in", "")),
            ("session_expired", None, subprocess.CompletedProcess([], 1, "", "invalid_grant")),
        ]:
            with self.subTest(state=state), \
                    patch.object(agy_client.subprocess, "run", side_effect=effect, return_value=status), \
                    self.assertRaises(agy_client.AgyError) as caught:
                agy_client.authentication_status()
            self.assertEqual(caught.exception.state, state)

    def test_account_failure_stops_retries_and_queued_requests(self):
        self.assertEqual(
            agy_client.failure_state("Error 401: Request is missing authentication credential"),
            "session_expired",
        )
        self.assertIsNone(agy_client.failure_state("Message line 401 mismatched"))
        for message, state in (("401 Unauthorized", "session_expired"),
                               ("Individual quota reached. Resets in 10m.", "quota_exhausted")):
            with self.subTest(state=state), patch.object(agy_client, "AgySession") as session, \
                    patch.object(agy_client.AgyClient, "_record"):
                session.return_value.send_turn.side_effect = agy_client.AgyError(message)
                client = agy_client.AgyClient(config={})
                try:
                    for _ in range(2):
                        with self.assertRaisesRegex(agy_client.AgyError, f"agy:{state}"):
                            client.chat("system", "text", attempts=3)
                    self.assertEqual(session.return_value.send_turn.call_count, 1)
                finally:
                    client.close()

    def test_setup_uses_official_actions_and_skips_login_if_logout_failed(self):
        with patch.object(agy_client, "agy_bin", return_value="official-agy"), \
                patch.object(agy_client.subprocess, "call", side_effect=[0, 0, 0, 1]) as call:
            self.assertEqual(agy_client.setup("login"), 0)
            self.assertEqual(agy_client.setup("reauth"), 0)
            self.assertEqual(agy_client.setup("reauth"), 1)
        self.assertEqual([args.args[0] for args in call.call_args_list], [
            ["official-agy", "login"], ["official-agy", "logout"],
            ["official-agy", "login"], ["official-agy", "logout"],
        ])
        with patch.object(agy_client.subprocess, "call", side_effect=[0, 0]) as call:
            self.assertEqual(agy_client.setup("install"), 0)
        download, install = call.call_args_list
        self.assertIn("https://antigravity.google/cli/install.ps1", download.args[0][-1])
        self.assertEqual(install.args[0][-2:], ["--skip-path", "--skip-aliases"])

    @unittest.skipUnless(os.name == "nt", "Windows installer location")
    def test_discovers_windows_installer_without_path_change(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.dict(os.environ, {"DUB_AGY_BIN": "", "LOCALAPPDATA": folder}), \
                patch.object(agy_client.shutil, "which", return_value=None):
            installed = Path(folder) / "agy" / "bin" / "agy.exe"
            installed.parent.mkdir(parents=True)
            installed.touch()
            self.assertEqual(Path(agy_client.agy_bin()), installed)

    def test_check_reports_invalid_model_and_quota_separately(self):
        for model_slugs, error, state in [
            ([("other", "Other")], None, "model_error"),
            ([(agy_client.DEFAULT_MODEL, "Default")], agy_client.AgyError("Quota has been exceeded"),
             "quota_exhausted"),
            ([(agy_client.DEFAULT_MODEL, "Default")], agy_client.AgyError("Individual quota reached. Resets in 10m20s."),
             "quota_exhausted"),
        ]:
            with self.subTest(state=state), tempfile.TemporaryDirectory() as folder, \
                    patch.object(agy_client, "authentication_status"), \
                    patch.object(agy_client, "default_model", return_value=agy_client.DEFAULT_MODEL), \
                    patch.object(agy_client, "list_models", return_value=model_slugs), \
                    patch.object(agy_client, "get_usage", return_value=[]), \
                    patch.object(agy_client, "AgyClient") as client:
                client.return_value.chat.side_effect = error
                out = Path(folder) / "check.json"
                agy_client.check(out)
                self.assertEqual(json.loads(out.read_text(encoding="utf8"))["state"], state)


if __name__ == "__main__":
    unittest.main()
