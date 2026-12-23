"""Cloud client and cloud translation tests (fake servers and fake clients, no network).

Run with python -m unittest discover -s backend."""

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
from unittest import mock
import time
import unittest
from unittest.mock import patch

BACKEND_DIR = str(Path(__file__).resolve().parent)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import cloud  # noqa: E402
import cloud_translate as ct  # noqa: E402
from common import read_json, write_json  # noqa: E402
from profiles import load_profile  # noqa: E402

KEY = "sk-test-secret"


class FakeApi(BaseHTTPRequestHandler):
    """Speaks one format; records requests; can fail the first N chat calls with a status."""
    server_version = "fake"

    def log_message(self, *args):
        pass

    def _send(self, status, body):
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.server.requests.append(("GET", self.path, dict(self.headers), None))
        if self.path.endswith("/v1/models"):
            return self._send(200, {"data": [{"id": "model-b"}, {"id": "model-a"}]})
        self._send(404, {"error": "no"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append(("POST", self.path, dict(self.headers), body))
        kind = self.server.kind
        if self.path.endswith("/v1/chat/completions") and kind == "openai":
            if self.headers.get("Authorization") != "Bearer " + KEY:
                return self._send(401, {"error": "bad key"})
            if self.server.fail_first > 0:
                self.server.fail_first -= 1
                return self._send(429, {"error": "slow down"})
            if self.server.error_400:
                return self._send(400, {"error": {"message": self.server.error_400}})
            if "reasoning_effort" in body and self.server.reject_reasoning:
                return self._send(400, {"error": "unknown field reasoning_effort"})
            return self._send(200, {"id": "chatcmpl-test", "choices": [{"message": {"content": "Xin chào"},
                                                                         "finish_reason": "stop"}],
                                    "usage": {"prompt_tokens": 5, "completion_tokens": 2,
                                              "prompt_tokens_details": {"cached_tokens": 3},
                                              "completion_tokens_details": {"reasoning_tokens": 1}}})
        if self.path.endswith("/v1/messages") and kind == "anthropic":
            if self.headers.get("x-api-key") != KEY or not self.headers.get("anthropic-version"):
                return self._send(401, {"error": "bad key"})
            return self._send(200, {"content": [{"type": "text", "text": "Xin chào"}], "stop_reason": "end_turn",
                                    "usage": {"input_tokens": 5, "output_tokens": 2}})
        self._send(404, {"error": "not found"})


class FakeServer:
    def __init__(self, kind, fail_first=0, reject_reasoning=False):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeApi)
        self.server.kind = kind
        self.server.fail_first = fail_first
        self.server.reject_reasoning = reject_reasoning
        self.server.error_400 = ""
        self.server.requests = []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


def config(url, fmt="auto", **extra):
    return {"format": fmt, "base_url": url, "api_key": KEY, "model": "model-a", "max_concurrent": 3, **extra}


class CloudClientTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.env = patch.dict(os.environ, {"DUB_CLOUD_LOCK_DIR": self.temp.name,
                                           "DUB_SETTINGS_DB": str(Path(self.temp.name) / "none.sqlite3")})
        self.env.start()
        for name in ("DUB_CLOUD_BASE_URL", "DUB_CLOUD_API_KEY", "DUB_CLOUD_MODEL", "DUB_CLOUD_FORMAT",
                     "DUB_CLOUD_MAX_CONCURRENT", "DUB_CLOUD_REASONING"):
            os.environ.pop(name, None)

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_settings_come_from_the_app_database_and_env_overrides(self):
        db = Path(self.temp.name) / "pha-ngu.sqlite3"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.execute("INSERT INTO settings VALUES ('cloud_api', ?)", (json.dumps(config("https://x/v1/", "openai")),))
        conn.commit()
        conn.close()
        loaded = cloud.load_config(db)
        self.assertEqual((loaded["base_url"], loaded["format"], loaded["model"]), ("https://x/v1", "openai", "model-a"))
        with patch.dict(os.environ, {"DUB_CLOUD_MODEL": "other", "DUB_CLOUD_FORMAT": "auto"}):
            self.assertEqual(cloud.load_config(db)["model"], "other")
            self.assertEqual(cloud.load_config(db)["format"], "auto")
        # Nothing saved: blank settings and a clear Vietnamese error when a client is needed.
        self.assertEqual(cloud.load_config(Path(self.temp.name) / "missing.sqlite3")["api_key"], "")
        with self.assertRaises(cloud.CloudError):
            cloud.Client()

    def test_settings_database_path_with_windows_verbatim_prefix(self):
        # Rust's canonicalize hands the worker `\\?\C:\...`; a file: URI built from it fails with "invalid uri authority".
        self.assertEqual(str(cloud.strip_verbatim_prefix("\\\\?\\C:\\work\\a.sqlite3")), "C:\\work\\a.sqlite3")
        self.assertEqual(str(cloud.strip_verbatim_prefix("\\\\?\\UNC\\srv\\share\\a.sqlite3")),
                         "\\\\srv\\share\\a.sqlite3")
        plain = Path(self.temp.name) / "plain.sqlite3"
        self.assertEqual(cloud.strip_verbatim_prefix(plain), plain)
        db = Path(self.temp.name) / "pha-ngu.sqlite3"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.execute("INSERT INTO settings VALUES ('cloud_api', ?)", (json.dumps(config("https://x/v1/", "openai")),))
        conn.commit()
        conn.close()
        shown = "\\\\?\\" + str(db) if os.name == "nt" else str(db)
        with patch.dict(os.environ, {"DUB_SETTINGS_DB": shown}):
            self.assertEqual(cloud.load_config()["base_url"], "https://x/v1")

    def test_endpoint_does_not_double_the_version(self):
        self.assertEqual(cloud.endpoint("https://a.com/v1", "/v1/models"), "https://a.com/v1/models")
        self.assertEqual(cloud.endpoint("https://a.com/", "/v1/messages"), "https://a.com/v1/messages")

    def test_detects_openai_and_retries_transient_errors(self):
        with FakeServer("openai", fail_first=1) as server:
            client = cloud.Client(config(server.url))
            with patch("cloud.time.sleep"):
                text, truncated = client.chat("sys", "user", max_tokens=10)
            self.assertEqual((text, truncated, client.format), ("Xin chào", False, "openai"))
            post = [r for r in server.server.requests if r[0] == "POST"][-1]
            self.assertEqual(post[3]["messages"][0], {"role": "system", "content": "sys"})
            self.assertEqual(post[3]["reasoning_effort"], "low")  # translation thinks by default
            self.assertGreaterEqual(client.usage["retries"], 1)

    def test_detects_anthropic_messages_format(self):
        with FakeServer("anthropic") as server:
            client = cloud.Client(config(server.url))
            self.assertEqual(client.detect_format(), "anthropic")
            text, _ = client.chat("sys", "user", max_tokens=10)
            self.assertEqual(text, "Xin chào")
            post = [r for r in server.server.requests if r[0] == "POST" and r[1].endswith("/v1/messages")][-1]
            self.assertEqual(post[3]["system"], "sys")
            self.assertEqual(post[3]["messages"], [{"role": "user", "content": "user"}])
            self.assertEqual(post[3]["max_tokens"], 10 + cloud.THINKING_BUDGET["low"])
            self.assertNotIn("reasoning_effort", post[3])

    def test_thinking_is_on_by_default_and_can_be_turned_off(self):
        self.assertEqual(cloud.reasoning_effort(), "low")
        with FakeServer("openai") as server, patch.dict(os.environ, {"DUB_CLOUD_REASONING": "none"}):
            cloud.Client(config(server.url, "openai")).chat("s", "u", max_tokens=100)
            body = server.server.requests[-1][3]
            self.assertEqual((body["reasoning_effort"], body["max_tokens"]), ("none", 100))

    def test_thinking_effort_is_configurable_and_never_used_by_probes(self):
        with FakeServer("openai") as server, patch.dict(os.environ, {"DUB_CLOUD_REASONING": "medium"}):
            client = cloud.Client(config(server.url))
            client.chat("s", "u", max_tokens=100)
            probe, call = [r[3] for r in server.server.requests if r[0] == "POST"]
            self.assertEqual((probe["reasoning_effort"], probe["max_tokens"]), ("none", 16))
            self.assertEqual(call["reasoning_effort"], "medium")
            self.assertEqual(call["max_tokens"], 100 + cloud.THINKING_BUDGET["medium"])  # room to think and answer
            client.chat("s", "u", max_tokens=100, reasoning="none")
            self.assertEqual(server.server.requests[-1][3]["reasoning_effort"], "none")
        with FakeServer("anthropic") as server, patch.dict(os.environ, {"DUB_CLOUD_REASONING": "low"}):
            client = cloud.Client(config(server.url, "anthropic"))
            client.chat("s", "u", max_tokens=100)
            body = server.server.requests[-1][3]
            self.assertEqual(body["thinking"], {"type": "enabled", "budget_tokens": cloud.THINKING_BUDGET["low"]})
            self.assertEqual(body["max_tokens"], 100 + cloud.THINKING_BUDGET["low"])
            self.assertNotIn("temperature", body)
        with patch.dict(os.environ, {"DUB_CLOUD_REASONING": "max"}), self.assertRaises(cloud.CloudError):
            cloud.reasoning_effort()

    def test_drops_an_unsupported_reasoning_field(self):
        with FakeServer("openai", reject_reasoning=True) as server:
            client = cloud.Client(config(server.url, "openai"))
            self.assertEqual(client.chat("s", "u")[0], "Xin chào")
            self.assertFalse(client.reasoning_param)

    def test_an_upstream_400_is_retried_and_a_real_400_is_not(self):
        for message, posts in (("openai_error", 3), ("bad request: max_tokens", 1)):
            with FakeServer("openai") as server, patch("cloud.time.sleep"):
                server.server.error_400 = message
                client = cloud.Client(config(server.url, "openai"))
                with self.assertRaises(cloud.CloudError):
                    client.chat("s", "u")
                self.assertEqual(len([r for r in server.server.requests if r[0] == "POST"]), posts, message)

    def test_a_bare_bad_request_is_retried_until_it_goes_through(self):
        # The proxy answers `Bad Request` with no reason for roughly one request in five; the retry must absorb it.
        with FakeServer("openai") as server, patch("cloud.time.sleep"):
            server.server.error_400 = "Bad Request"
            client = cloud.Client(config(server.url, "openai"))
            with self.assertRaises(cloud.CloudError):
                client.chat("s", "u")
            self.assertEqual(len([r for r in server.server.requests if r[0] == "POST"]), cloud.ATTEMPTS)
            server.server.requests.clear()
            replies = iter(["Bad Request", "Bad Request", ""])
            original = FakeApi.do_POST

            def flaky(handler):
                server.server.error_400 = next(replies, "")
                original(handler)

            with patch.object(FakeApi, "do_POST", flaky):
                self.assertEqual(client.chat("s", "u")[0], "Xin chào")
            self.assertEqual(len([r for r in server.server.requests if r[0] == "POST"]), 3)

    def test_bad_key_fails_fast_without_leaking_it(self):
        with FakeServer("openai") as server:
            client = cloud.Client({**config(server.url, "openai"), "api_key": "sk-wrong"})
            with self.assertRaises(cloud.CloudError) as raised:
                client.chat("s", "u")
            self.assertIn("API key", str(raised.exception))
            self.assertNotIn("sk-wrong", str(raised.exception))
            client = cloud.Client({**config(server.url), "api_key": "sk-wrong"})
            with self.assertRaises(cloud.CloudError):
                client.detect_format()

    def test_check_reports_format_and_models(self):
        with FakeServer("anthropic") as server, TemporaryDirectory() as folder:
            out = Path(folder) / "check.json"
            env = {"DUB_CLOUD_BASE_URL": server.url, "DUB_CLOUD_API_KEY": KEY, "DUB_CLOUD_MODEL": "model-a",
                   "DUB_CLOUD_FORMAT": "auto"}
            with patch.dict(os.environ, env):
                cloud.check(out)
            report = read_json(out)
            self.assertTrue(report["ok"])
            self.assertEqual(report["format"], "anthropic")
            self.assertEqual(report["models"], ["model-a", "model-b"])

    def test_check_with_known_format_sends_one_probe(self):
        with FakeServer("openai") as server, TemporaryDirectory() as folder:
            out = Path(folder) / "check.json"
            env = {"DUB_CLOUD_BASE_URL": server.url, "DUB_CLOUD_API_KEY": KEY, "DUB_CLOUD_MODEL": "model-a",
                   "DUB_CLOUD_FORMAT": "openai"}
            with patch.dict(os.environ, env):
                cloud.check(out)
            report = read_json(out)
            self.assertTrue(report["ok"])
            self.assertEqual(report["format"], "openai")
            posts = [r for r in server.server.requests if r[0] == "POST"]
            self.assertEqual(len(posts), 1)

    def test_translate_runs_on_the_cloud_only(self):
        import translate
        with patch.object(ct, "run", return_value="cloud") as cloud_run:
            with patch.dict(os.environ, {"DUB_TRANSLATE_BACKEND": ""}):
                os.environ.pop("DUB_TRANSLATE_BACKEND")
                self.assertEqual(translate.run(Path("in.json"), Path("out.json")), "cloud")
            with patch.dict(os.environ, {"DUB_TRANSLATE_BACKEND": "cloud"}):
                self.assertEqual(translate.run(Path("in.json"), Path("out.json")), "cloud")
            self.assertEqual(cloud_run.call_count, 2)
            with patch.dict(os.environ, {"DUB_TRANSLATE_BACKEND": "local"}):
                with self.assertRaisesRegex(RuntimeError, "cục bộ"):
                    translate.run(Path("in.json"), Path("out.json"))
            self.assertEqual(cloud_run.call_count, 2)

    def test_slot_lock_caps_requests_across_processes(self):
        # Another process holds the only slot for a moment: this process waits for it.
        holder = subprocess.Popen([sys.executable, "-c", (
            "import sys, time; sys.path.insert(0, sys.argv[1]); import cloud\n"
            "with cloud.SlotLock(1, sys.argv[2]).hold():\n"
            "    print('held', flush=True); time.sleep(1.5)\n"), BACKEND_DIR, self.temp.name],
            stdout=subprocess.PIPE, text=True)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        started = time.monotonic()
        with cloud.SlotLock(1, self.temp.name).hold():
            waited = time.monotonic() - started
        holder.wait(timeout=10)
        self.assertGreater(waited, 0.5)


def line(start, zh, gender="male", end=None, asr=None):
    row = {"start_ms": start, "end_ms": end or start + 1500, "zh": zh, "gender": gender}
    if asr:
        row["subtitle_asr"] = [asr]
    return row


class ExtraKeyTests(unittest.TestCase):
    """A second API key doubles the requests in flight; each key keeps its own concurrency limit."""

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.env = patch.dict(os.environ, {"DUB_CLOUD_LOCK_DIR": self.temp.name,
                                           "DUB_SETTINGS_DB": str(Path(self.temp.name) / "none.sqlite3")})
        self.env.start()
        for name in ("DUB_CLOUD_EXTRA_API_KEYS", "DUB_CLOUD_MAX_CONCURRENT"):
            os.environ.pop(name, None)

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_extra_keys_are_trimmed_unique_and_never_the_primary(self):
        self.assertEqual(cloud.extra_keys(" b , a,b,,primary ", "primary"), ["b", "a"])
        self.assertEqual(cloud.extra_keys("", "primary"), [])
        with patch.dict(os.environ, {"DUB_CLOUD_EXTRA_API_KEYS": "k2"}):
            self.assertEqual(cloud.load_config(Path(self.temp.name) / "none.sqlite3")["extra_api_keys"], ["k2"])

    def test_total_concurrency_and_slot_to_key_mapping(self):
        client = cloud.Client(config("http://127.0.0.1:9", "openai", extra_api_keys=["second", "third"]))
        self.assertEqual(client.max_concurrent, 9)
        self.assertEqual(client.slots.count, 9)
        self.assertEqual([client._key_for_slot(slot) for slot in (0, 2, 3, 5, 6, 8)],
                         [KEY, KEY, "second", "second", "third", "third"])
        self.assertEqual(cloud.Client(config("http://127.0.0.1:9", "openai")).max_concurrent, 3)

    def test_requests_use_both_keys_and_each_key_stays_within_its_limit(self):
        second = "sk-second-key"
        with FakeServer("openai") as server:
            lock = threading.Lock()
            live, peak = {}, {}
            original = FakeApi.do_POST

            def slow_post(handler):
                token = handler.headers.get("Authorization", "")[7:]
                with lock:
                    live[token] = live.get(token, 0) + 1
                    peak[token] = max(peak.get(token, 0), live[token])
                time.sleep(0.15)
                try:
                    handler.headers.replace_header("Authorization", "Bearer " + KEY)  # the fake only knows one key
                    original(handler)
                finally:
                    with lock:
                        live[token] -= 1

            with patch.object(FakeApi, "do_POST", slow_post):
                client = cloud.Client(config(server.url, "openai", max_concurrent=2, extra_api_keys=[second]))
                client.config["format"] = "openai"
                with ThreadPoolExecutor(max_workers=8) as pool:
                    list(pool.map(lambda i: client.chat("s", f"u{i}", reasoning="none"), range(16)))
            self.assertEqual(set(peak), {KEY, second})
            self.assertLessEqual(peak[KEY], 2)
            self.assertLessEqual(peak[second], 2)
            self.assertEqual(peak[KEY] + peak[second], 4)

    def test_scrub_hides_every_key(self):
        client = cloud.Client(config("http://127.0.0.1:9", "openai", extra_api_keys=["sk-extra"]))
        self.assertEqual(client._scrub(f"bad {KEY} and sk-extra"), "bad *** and ***")


class RequestLogTests(unittest.TestCase):
    """Every request leaves one JSON line: status, masked key, slot, latency. Never a whole key or a prompt."""

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.log = Path(self.temp.name) / "requests.jsonl"
        self.env = patch.dict(os.environ, {"DUB_CLOUD_LOCK_DIR": self.temp.name, "DUB_CLOUD_LOG": str(self.log),
                                           "DUB_SETTINGS_DB": str(Path(self.temp.name) / "none.sqlite3")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_a_flaky_400_and_the_retry_that_follows_are_both_logged(self):
        with FakeServer("openai") as server, patch("cloud.time.sleep"):
            replies = iter(["Bad Request", ""])
            original = FakeApi.do_POST

            def flaky(handler):
                server.server.error_400 = next(replies, "")
                original(handler)

            with patch.object(FakeApi, "do_POST", flaky):
                client = cloud.Client(config(server.url, "openai", extra_api_keys=["sk-second-key-0000"]))
                client.config["format"] = "openai"
                client.chat("SECRET PROMPT", "SECRET USER TEXT", reasoning="low",
                            tag={"kind": "main", "block": "1-80", "block_lines": 80, "lines": 80})
        text = self.log.read_text(encoding="utf-8")
        events = [json.loads(line) for line in text.splitlines()]
        self.assertEqual([e["status"] for e in events], [400, 200])
        self.assertEqual([e["attempt"] for e in events], [1, 2])
        self.assertEqual([e["retries"] for e in events], [0, 1])
        first, second = events
        self.assertFalse(first["ok"])
        self.assertTrue(first["key"].startswith("..."))
        self.assertEqual(first["reasoning"], "low")
        self.assertIn("Bad Request", first["body"])
        self.assertTrue(first["t"].endswith("+07:00"))
        self.assertTrue(first["t_start"].endswith("+07:00"))
        self.assertIsInstance(first["busy_slots"], int)
        self.assertIsNotNone(first["ms"])
        self.assertEqual((first["kind"], first["block"], first["lines"]), ("main", "1-80", 80))
        self.assertEqual((second["kind"], second["block_lines"]), ("main", 80))
        for secret in (KEY, "SECRET PROMPT", "SECRET USER TEXT", "sk-second-key-0000"):
            self.assertNotIn(secret, text)

    def test_a_good_answer_logs_tokens_split_finish_reason_and_first_byte_time(self):
        with FakeServer("openai") as server:
            client = cloud.Client(config(server.url, "openai"))
            client.config["format"] = "openai"
            client.chat("s", "u", reasoning="low", tag={"kind": "review"})
        event = json.loads(self.log.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual((event["input_tokens"], event["cached_tokens"], event["output_tokens"],
                          event["reasoning_tokens"]), (5, 3, 2, 1))
        self.assertEqual((event["finish_reason"], event["truncated"], event["response_id"], event["kind"]),
                         ("stop", False, "chatcmpl-test", "review"))
        self.assertIsNotNone(event["ttfb_ms"])
        self.assertLessEqual(event["ttfb_ms"], event["ms"])
        self.assertIn("tokens_per_s", event)  # None when the clock did not tick (a local fake answers at once)
        self.assertIsInstance(event["headers"], dict)
        self.assertGreater(event["max_tokens"], 0)

    def test_job_metrics_keep_usage_without_key_headers_or_text(self):
        with FakeServer("openai") as server, patch.dict(os.environ, {
                "DUB_JOB_METRICS": self.temp.name, "DUB_JOB_STAGE": "translate"}):
            client = cloud.Client(config(server.url, "openai"))
            client.chat("secret prompt", "dialogue", tag={"kind": "review", "private": "no"})
        event = json.loads((Path(self.temp.name) / "cloud-usage.jsonl").read_text(encoding="utf8"))
        self.assertEqual((event["stage"], event["kind"], event["input_tokens"], event["cached_tokens"],
                          event["output_tokens"], event["usage_reported"]), ("translate", "review", 5, 3, 2, True))
        self.assertFalse({"key", "private", "headers", "body", "response_id"} & event.keys())

    def test_a_broken_log_path_never_fails_a_request(self):
        with FakeServer("openai") as server, patch.dict(os.environ, {"DUB_CLOUD_LOG": str(Path(self.temp.name))}):
            client = cloud.Client(config(server.url, "openai"))
            client.config["format"] = "openai"
            self.assertEqual(client.chat("s", "u")[0], "Xin chào")

    def test_the_report_flags_a_slow_request_and_an_error(self):
        rows = [{"t": f"2026-12-11T10:0{i}:00.000+07:00", "status": 200, "ok": True, "ms": 10000, "kind": "main",
                 "output_tokens": 1600, "key": "...abcd", "in_flight_proc": 2} for i in range(8)]
        rows.append({**rows[0], "t": "2026-12-11T10:09:00.000+07:00", "ms": 100000, "output_tokens": 1600})  # 16 tok/s
        rows.append({"t": "2026-12-11T10:09:30.000+07:00", "status": 502, "ok": False, "ms": 500, "kind": "review",
                     "body": "bad gateway", "headers": {"x-request-id": "r1"}, "key": "...abcd"})
        log = Path(self.temp.name) / "report.jsonl"
        log.write_text("\n".join(json.dumps(r) for r in rows) + "\ndamaged{\n", encoding="utf-8")
        qa = str(Path(__file__).resolve().parent.parent / "qa")
        sys.path.insert(0, qa)
        try:
            import cloud_400_report
        finally:
            sys.path.remove(qa)
        out = subprocess.run([sys.executable, "-X", "utf8", cloud_400_report.__file__, str(log)],
                             capture_output=True, text=True, encoding="utf-8", check=True).stdout
        self.assertIn("1 abnormally slow requests", out)
        self.assertIn("16 tok/s", out)
        self.assertIn("502 x1", out)
        self.assertIn("bad gateway", out)

    def test_translation_requests_are_tagged_with_their_kind_and_block(self):
        lines = [line(i * 2000, f"第{i}句话。") for i in range(10)]
        fake = FakeCloud({}, lambda n: f"Câu {n}.", labels=False)
        run_batch(fake, lines, start=2, end=10)
        kinds = [tag["kind"] for tag in fake.tags]
        self.assertEqual(kinds[:2], ["main", "label"])  # no labels: asked once more
        self.assertIn("review", kinds)
        self.assertEqual({(t["block"], t["block_lines"]) for t in fake.tags}, {("3-10", 8)})
        self.assertEqual(fake.tags[0]["lines"], 8)


class FakeCloud:
    """Answers bible and batch prompts from simple rules, records every prompt."""
    model = "fake-model"
    max_concurrent = 3

    def __init__(self, bible, translate, drop_once=(), review=None, labels=True):
        self.config = {"format": "openai"}
        self.review = review or (lambda user: "OK")
        self.labels = labels
        self.usage = {"requests": 0}
        self.bible = bible
        self.translate = translate
        self.drop_once = set(drop_once)
        self.prompts = []
        self.tags = []
        self.lock = threading.Lock()

    def chat(self, system, user, **kwargs):
        with self.lock:
            self.prompts.append((system, user))
            self.tags.append(kwargs.get("tag"))
            self.usage["requests"] += 1
        if "film bible" in user.lower():
            return json.dumps(self.bible, ensure_ascii=False), False
        if "Lines to review" in user:
            return self.review(user), False
        block = user.split("Translate these lines", 1)[1]
        out = []
        for number in [int(n) for n in __import__("re").findall(r"^(\d+)\|", block, __import__("re").M)]:
            with self.lock:
                if number in self.drop_once:
                    self.drop_once.discard(number)
                    continue
            out.append(f"{number}|甲>乙|{self.translate(number)}" if self.labels else f"{number}|{self.translate(number)}")
        return "\n".join(out), False


class CloudTranslateTests(unittest.TestCase):
    def test_future_rank_claim_keeps_present_form_of_address(self):
        from cloud_dialogue_checks import future_rank_inversion

        previous = line(0, "林师姐！")
        current = line(1500, "迟早你得叫我一声师兄。")
        pair = "赵甲>林乙"
        self.assertTrue(future_rank_inversion(
            previous, current, "Có ngày đệ phải gọi ta là sư huynh.", pair, pair
        ))
        self.assertFalse(future_rank_inversion(
            previous, current, "Có ngày tỷ phải gọi đệ là sư huynh.", pair, pair
        ))
        self.assertFalse(future_rank_inversion(
            previous, current, "Có ngày đệ phải gọi ta là sư huynh.", "赵甲>王丙", pair
        ))

    def test_ambush_must_not_become_a_bare_completed_killing(self):
        self.assertTrue(any(
            "ambush" in problem
            for problem in ct.line_problems(line(0, "他们在山中截杀我。"), "Họ đã giết ta.", {})
        ))
        for vi in ("Họ chặn đường định giết ta.", "Bọn họ phục kích hòng giết ta."):
            self.assertFalse(any(
                "ambush" in problem
                for problem in ct.line_problems(line(0, "他们在山中截杀我。"), vi, {})
            ))
        self.assertFalse(any(
            "ambush" in problem
            for problem in ct.line_problems(line(0, "他们杀死了他。"), "Họ đã giết hắn.", {})
        ))

    def test_past_experience_must_not_be_shortened_into_a_ban(self):
        input_line = line(0, "藏书阁没进过陌生人。")
        bad = ct.line_problems(input_line, "Cấm người lạ vào.", {})
        self.assertTrue(any("past experience" in problem for problem in bad))
        self.assertGreater(ct._score(bad), ct._score(["too long"]))
        self.assertEqual(
            ct.line_problems(input_line, "Thư các chưa từng có người lạ vào.", {}), []
        )
        self.assertEqual(
            ct.line_problems(line(0, "不要让陌生人进来。"), "Cấm người lạ vào.", {}), []
        )
        self.assertFalse(any(
            "past experience" in problem
            for problem in ct.line_problems(
                line(0, "费用没超过限额，别再加钱。"), "Phí trong hạn mức, đừng trả thêm.", {}
            )
        ))

    def test_batches_cut_at_scene_gaps_and_streams_stay_contiguous(self):
        lines = [line(i * 2000, "你好") for i in range(60)] + [line(140_000 + i * 2000, "你好") for i in range(140)]
        batches = ct.plan_batches(lines)
        self.assertEqual(batches[0], (0, 60))  # the 20 s silence after line 60 ends the first scene
        self.assertTrue(all(end - start <= ct.BATCH_MAX for start, end in batches))
        self.assertEqual([b for b in batches], sorted(batches))
        self.assertEqual(batches[-1][1], 200)
        streams = ct.plan_streams(batches, 3)
        self.assertLessEqual(len(streams), 3)
        self.assertEqual([b for s in streams for b in s], batches)

    def test_vision_and_translation_reject_self_pairs_including_aliases(self):
        import vision_speakers as vs

        cast = {"characters": [{"zh": "李明", "aliases": ["小李"], "gender": "male"}]}
        lines = [{"zh": "你过来"}, {"zh": "你是谁"}, {"zh": "我来看看"}]
        self.assertEqual(vs.parse("1|李明>李明|h\n2|李明>小李|h\n3|李明>?|m", 0, 3),
                         {1: ("李明>小李", "h"), 2: ("李明>?", "m")})
        self.assertEqual(ct.sanitize_seen(lines, {0: "李明>李明", 1: "李明>小李", 2: "李明>?"}, cast),
                         {2: "李明>?"})
        self.assertTrue(ct.speaker_notes(lines[1], "李明>小李", ct.characters_by_name(cast)))
        self.assertFalse(ct.speaker_notes(lines[2], "李明>?", ct.characters_by_name(cast)))

    def test_parse_batch_reads_speaker_and_plain_formats(self):
        speakers = {}
        found = ct.parse_batch("3|蛛儿>二狗|Em tin chàng.\n4|Được thôi\n9|ngoài lô\n3|lặp lại", [2, 3], speakers)
        self.assertEqual(found, {2: "Em tin chàng.", 3: "Được thôi"})
        self.assertEqual(speakers, {2: "蛛儿>二狗"})

    def test_line_checks_flag_general_problems(self):
        bible = {}
        self.assertTrue(any("Chinese" in p for p in ct.line_problems(line(0, "我不是他"), "Ta không phải 他", bible)))
        self.assertTrue(any("negation" in p for p in ct.line_problems(line(0, "我不是坏人。"), "Ta là người xấu.", bible)))
        self.assertTrue(any("Pinyin" in p for p in ct.line_problems(line(0, "张小满来了"), "Zhang Xiaoman tới rồi", bible)))
        self.assertTrue(any("too long" in p for p in ct.line_problems(
            line(0, "走", end=500), "Chúng ta phải đi ngay bây giờ trước khi trời tối và mọi người đều biết", bible)))
        self.assertEqual(ct.line_problems(line(0, "我不是坏人。"), "Ta không phải người xấu.", bible), [])
        broken = ct.line_problems(line(0, "没有我一直严阵以待"), "Không, bổn quan luôn bày trận chờ s\ufffd", bible)
        self.assertTrue(any("broken character" in p for p in broken))
        # A sentence copied into the next line although the two Chinese lines share no word.
        self.assertTrue(ct.repeated_words(line(0, "这几天是我一千多年里"), "trong hơn một ngàn năm của ta",
                                          line(1, "过得最开心的日子"), "vui nhất trong hơn ngàn năm của ta"))
        self.assertEqual(ct.repeated_words(line(0, "我不怕她"), "ta không sợ nàng ấy",
                                           line(1, "我不怕她们"), "ta không sợ nàng ấy đâu"), "")

    def test_bible_fixes_only_near_homophones_and_names_come_from_the_app(self):
        lines = [line(0, "珠儿你别走"), line(2000, "我是你的珠宝")]
        fixed = ct.apply_fixes(lines, [{"wrong": "珠儿", "right": "蛛儿"}, {"wrong": "珠宝", "right": "马车"}])
        self.assertEqual(fixed[0]["zh_corrected"], "蛛儿你别走")
        self.assertNotIn("zh_corrected", fixed[1])
        profile = load_profile("tien-hiep")
        bible = {"summary": "", "relationships": [], "homophone_fixes": [],
                 "characters": [{"zh": "蛛儿", "vi": "Châu Nhi", "gender": "female"},
                                {"zh": "大姐", "vi": "Đại tỷ", "gender": "female"}],
                 "glossary": [{"zh": "京城", "vi": "Kinh Thành"}, {"zh": "蛛丝", "vi": "tơ nhện"}]}
        text = [line(0, "蛛儿大姐京城蛛丝")]
        final = ct.finalize(bible, text, profile, {})
        names = {c["zh"]: c["vi"] for c in final["characters"]}
        terms = {g["zh"]: g["vi"] for g in final["glossary"]}
        self.assertEqual(names["蛛儿"], "Chu Nhi")  # the app's Hán-Việt, not the cloud's misreading
        self.assertNotIn("大姐", names)  # a generic kinship word is not a character
        # Where the app has no name of its own, the cloud's spelling stays.
        kept = ct.restore_cloud_names({"characters": [{"zh": "阿Q", "vi": "", "vi_cloud": "A Q"}], "glossary": []})
        self.assertEqual(kept["characters"][0]["vi"], "A Q")
        self.assertEqual(terms["京城"], "kinh thành")  # the genre profile's word
        self.assertEqual(terms["蛛丝"], "tơ nhện")
        self.assertEqual(ct._glossary_item({"zh": "蛛丝", "vi": "Tơ Nhện", "proper": False})["vi"], "tơ nhện")
        self.assertEqual(ct._glossary_item({"zh": "陈某", "vi": "mỗ họ Trần", "proper": False})["vi"], "mỗ họ Trần")
        # A description, not a name: the cloud's wording stays (no "Trấn Ma Tư Đích đại nhân").
        described = ct.app_names({"characters": [{"zh": "镇魔司的大人", "vi": "đại nhân Trấn Ma Ty"},
                                                 {"zh": "陈将军", "vi": "Trần Tướng Quân"}], "glossary": []}, profile)
        self.assertEqual(described["characters"][0]["vi"], "đại nhân Trấn Ma Ty")
        self.assertEqual(described["characters"][1]["vi"], "")  # the app writes Trần tướng quân itself

    def test_confirmed_subtitle_spelling_outweighs_an_automatic_rename(self):
        edit = {"宁远侯": "宁元侯"}
        first = {**line(0, "宁远侯来了"), "subtitle_primary": "ocr", "subtitle_asr": ["宁元侯来了"]}
        second = {**line(2000, "请宁远侯进来"), "subtitle_primary": "ocr"}
        self.assertEqual(ct.keep_ocr_spellings([first, second], edit), {})
        self.assertEqual(ct.keep_ocr_spellings([first, {**first, "start_ms": 2000}], edit), edit)
        self.assertEqual(ct.keep_ocr_spellings([first, line(2000, second["zh"])], edit), edit)
        self.assertEqual(ct.keep_ocr_spellings([first, second, {**second, "zh": "请宁元侯进来"}], edit), edit)
        self.assertEqual(ct.keep_ocr_spellings([first, second], edit, locked_names={"宁元侯"}), edit)
        self.assertEqual(ct.keep_ocr_spellings([first, second], edit, locked_edits={("宁远侯", "宁元侯")}), edit)

    def test_stage_protects_subtitle_spelling_from_both_bible_and_name_review(self):
        first = {**line(0, "宁远侯来了"), "subtitle_primary": "ocr"}
        second = {**line(2000, "请宁远侯进来"), "subtitle_primary": "ocr"}
        edit = {"wrong": "宁远侯", "right": "宁元侯"}
        bible = {"homophone_fixes": [edit]}
        profile = load_profile("co-trang")
        fake = FakeCloud({}, {1: "Ninh Viễn Hầu tới rồi.", 2: "Mời Ninh Viễn Hầu vào."}.get)
        fake.model, fake.max_concurrent = "fake", 1
        with TemporaryDirectory() as folder, patch.dict(os.environ, {"DUB_CLOUD_VISION": "0", "DUB_PROJECT_DIR": ""}):
            inp, out = Path(folder) / "asr.json", Path(folder) / "translation.json"
            write_json(inp, [first, second])
            with patch.object(ct, "prepare_bible", return_value=(bible, profile)), patch.object(
                    ct, "review_names", return_value=({edit["wrong"]: edit["right"]}, [])):
                ct.run(inp, out, client=fake)
            saved = read_json(out)
            self.assertEqual([ct.mandarin(row) for row in saved], [first["zh"], second["zh"]])
            self.assertEqual(read_json(out.with_name(out.name + ".final-bible.json"))["bible"]["homophone_fixes"], [])

    def test_prompt_lists_only_terms_the_batch_says(self):
        profile = load_profile("tien-hiep")
        bible = {"characters": [{"zh": "蛛儿", "vi": "Chu Nhi"}, {"zh": "夏明远", "vi": "Hạ Minh Viễn"}],
                 "glossary": [{"zh": "青州", "vi": "Thanh Châu"}, {"zh": "葫芦", "vi": "hồ lô"}],
                 "relationships": [{"pair": "蛛儿 → 二狗", "self_vi": "em", "other_vi": "chàng"}], "summary": "S"}
        lines = [line(0, "蛛儿你去青州"), line(2000, "好")]
        user = ct.batch_user(lines, 0, 2, {}, bible, profile)
        self.assertIn("蛛儿 → Chu Nhi", user)
        self.assertIn("青州 → Thanh Châu", user)
        self.assertNotIn("夏明远", user)
        self.assertNotIn("葫芦", user)
        system = ct.dialogue_system(bible, profile)
        self.assertIn("蛛儿 → 二狗: self 'em', other 'chàng'", system)
        self.assertNotIn("夏明远", system)

    def test_run_repairs_missing_lines_and_resumes_from_checkpoint(self):
        lines = [line(i * 2000, "我不是坏人" if i % 5 == 0 else f"第{i}句话") for i in range(60)]
        lines[7] = line(14_000, "100")
        bible = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "address": [], "fixes": []}
        fake = FakeCloud(bible, lambda n: "Ta không phải người xấu." if (n - 1) % 5 == 0 else f"Câu {n}.",
                         drop_once={3, 45})
        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), \
                patch.dict(os.environ, {"DUB_SERIES_DIR": folder, "DUB_TRANSLATION_PROFILE": "auto"}):
            source = Path(folder) / "asr.json"
            output = Path(folder) / "translation.json"
            write_json(source, lines)
            ct.run(source, output, client=fake)
            rows = read_json(output)
            self.assertEqual(len(rows), 60)
            self.assertEqual(rows[2]["vi"], "Câu 3.")  # dropped once, then repaired
            self.assertEqual(rows[44]["vi"], "Câu 45.")
            self.assertEqual(rows[7]["vi"], "100")  # a number-only card needs no model
            self.assertEqual(rows[0]["speaker_guess"], "甲>乙")
            self.assertEqual(read_json(Path(folder) / "translation.json.final-bible.json")["bible"]["profile"]["id"],
                             "co-trang")
            self.assertTrue(all(r["start_ms"] == l["start_ms"] and r["zh"] == l["zh"] for r, l in zip(rows, lines)))
            sent = len(fake.prompts)
            output.unlink()
            ct.run(source, output, client=fake)  # bible and every batch come from the checkpoint
            self.assertEqual(len(fake.prompts), sent)
            self.assertEqual(read_json(output), rows)


def run_batch(fake, lines, bible=None, profile="base", start=0, end=None, labels=None):
    """translate_batch on lines[start:end] with the given fake; returns (vi, speakers, stats)."""
    bible = bible or {"summary": "", "characters": [], "glossary": [], "relationships": []}
    chosen = load_profile(profile)
    stats = {}
    vi, speakers = ct.translate_batch(fake, lines, start, len(lines) if end is None else end, {}, bible, chosen,
                                      ct.dialogue_system(bible, chosen), labels, stats)
    return vi, speakers, stats


class RootCauseRegressionTests(unittest.TestCase):
    def test_confirmed_dialogue_survives_reversed_cloud_labels_and_review(self):
        lines = [line(1000, "我想回家。"), line(3000, "我送你回去。")]
        tagged = ct.attach_confirmed_dialogue(lines, [
            {"start_ms": 1100, "zh": "我想回家", "speaker": "乙", "listener": "甲",
             "self_vi": "đệ", "other_vi": "huynh", "vi": "Đệ muốn về nhà."},
            {"start_ms": 3000, "zh": "我送你回去", "speaker": "乙", "listener": "甲",
             "self_vi": "đệ", "other_vi": "huynh"},
        ])
        fake = FakeCloud({}, lambda _: "Đệ đưa huynh về.", review=lambda _: "1|甲>乙|Ta muốn về nhà.")
        vi, speakers, _ = run_batch(fake, tagged, {})
        self.assertEqual(vi[0], "Đệ muốn về nhà.")
        self.assertEqual(speakers, {0: "乙>甲", 1: "乙>甲"})
        self.assertIn("[confirmed 乙>甲; self 'đệ', address 'huynh']", fake.prompts[0][1])

    def test_confirmed_dialogue_rejects_an_unmatched_or_ambiguous_row(self):
        entry = {"start_ms": 1250, "zh": "走吧", "vi": "Đi thôi."}
        with self.assertRaises(ct.CloudError):
            ct.attach_confirmed_dialogue([line(1000, "回来吧")], [entry])
        with self.assertRaises(ct.CloudError):
            ct.attach_confirmed_dialogue([line(1000, "走吧"), line(1500, "走吧")], [entry])

    """T066: the root causes found on the six 30-minute clips (labels, xưng hô, split sentences, speakers)."""

    def test_speaker_label_never_lands_in_the_vietnamese(self):
        speakers = {}
        found = ct.parse_batch("345|?>(?)Tiên sinh, mời.\n12|Đi thôi.|甲>乙\n13|甲>乙 Ta tới rồi", [344, 11, 12], speakers)
        self.assertEqual(found, {344: "Tiên sinh, mời.", 11: "Đi thôi.", 12: "Ta tới rồi"})
        self.assertEqual(speakers, {344: "?>(?)", 11: "甲>乙", 12: "甲>乙"})
        self.assertTrue(any("speaker label" in p for p in ct.line_problems(line(0, "先生请"), "(?) Tiên sinh, mời.", {})))
        self.assertEqual(ct.line_problems(line(0, "先生请"), "Tiên sinh, mời.", {}), [])

    def test_an_unlabelled_batch_is_asked_once_more(self):
        lines = [line(i * 2000, f"第{i}句话。") for i in range(10)]
        fake = FakeCloud({}, lambda n: f"Câu {n}.", labels=False)
        vi, _, stats = run_batch(fake, lines)
        self.assertEqual(stats["label_retries"], 1)
        self.assertEqual(vi[3], "Câu 4.")
        retries = [u for _, u in fake.prompts if "must be `number|speaker>listener|Vietnamese`" in u]
        self.assertEqual(len(retries), 1)
        labelled = FakeCloud({}, lambda n: f"Câu {n}.")
        self.assertNotIn("label_retries", run_batch(labelled, lines)[2])

    def test_numeral_idioms_are_not_quantities(self):
        for zh, vi in (("这把剑独一无二。", "Thanh kiếm này là độc nhất."), ("他说一不二。", "Hắn nói là làm."),
                       ("你别三心二意。", "Ngươi đừng do dự nữa."), ("我略知一二。", "Ta biết sơ sơ.")):
            self.assertFalse(any("quantity" in p for p in ct.line_problems(line(0, zh), vi, {})), zh)
        self.assertTrue(any("quantity" in p for p in ct.line_problems(line(0, "我有三个徒弟。"), "Ta có đồ đệ.", {})))

    def test_prompts_reserve_ngươi_for_inferiors_and_enemies(self):
        system = ct.dialogue_system({}, load_profile("co-trang"))
        self.assertIn("ngươi", system)
        self.assertIn("never toward a parent", system)
        self.assertNotIn("for enemies, rivals, elders", system)
        self.assertIn("never turn a garbled word into a person's or place's name", system)
        self.assertIn("老子, 老娘, 老汉", system)
        self.assertTrue(load_profile("co-trang").version.startswith("co-trang@2"))
        self.assertIn("only when this speaker addresses this listener",
                      ct.dialogue_system({"relationships": [{"pair": "甲 → 乙", "self_vi": "ta", "other_vi": "ngươi"}]},
                                         load_profile("base")))

    def test_mismatched_register_pairs_are_dropped(self):
        update = ct._bible_update({"address": [
            {"speaker": "甲", "listener": "师父", "self_vi": "ta", "other_vi": "sư phụ"},
            {"speaker": "乙", "listener": "师父", "self_vi": "con", "other_vi": "sư phụ"},
            {"speaker": "师父", "listener": "乙", "self_vi": "ta", "other_vi": "ngươi"}]})
        self.assertEqual([r["pair"] for r in update["relationships"]], ["乙 → 师父", "师父 → 乙"])

    def test_a_pair_calling_the_listener_elder_or_officer_gets_a_humble_self_word(self):
        update = ct._bible_update({"address": [
            {"speaker": "二狗", "listener": "陈哥", "self_vi": "ta", "other_vi": "trần ca"},
            {"speaker": "二狗", "listener": "陈将军", "self_vi": "ta", "other_vi": "trần tướng quân"},
            {"speaker": "陈哥", "listener": "二狗", "self_vi": "ta", "other_vi": "ngươi"}]})
        selves = {r["pair"]: r["self_vi"] for r in update["relationships"]}
        self.assertEqual(selves, {"二狗 → 陈哥": "đệ", "二狗 → 陈将军": "thuộc hạ", "陈哥 → 二狗": "ta"})
        sister = ct._bible_update({"address": [{"speaker": "小妹", "listener": "大姐", "self_vi": "ta", "other_vi": "tỷ tỷ"}]})
        self.assertEqual(sister["relationships"][0]["self_vi"], "muội")  # not the male 'đệ'

    def test_respectful_hail_with_ngươi_is_flagged(self):
        self.assertTrue(any("ngươi" in p for p in ct.line_problems(line(0, "师父，你要去哪"), "Sư phụ, ngươi đi đâu?", {})))
        self.assertFalse(any("ngươi" in p for p in ct.line_problems(line(0, "师父，你要去哪"), "Sư phụ, người đi đâu?", {})))
        self.assertEqual(ct.respectful_hail("兄弟，你别走"), "")  # a peer, not an elder
        self.assertEqual(ct.respectful_hail("新娘子你好"), "")

    def test_profile_and_glossary_terms_yield_to_the_address_pairs(self):
        bible = {"characters": [], "glossary": [{"zh": "婶娘", "vi": "thím"}],
                 "relationships": [{"pair": "小明 → 婶娘", "self_vi": "con", "other_vi": "dì"}]}
        terms = ct.batch_terms([line(0, "婶娘你回来了")], 0, 1, bible, load_profile("base"))
        self.assertIn("婶娘 → dì (as the xưng hô conventions call them)", terms)
        self.assertFalse(any("thím" in t for t in terms))
        both = {**bible, "relationships": bible["relationships"] + [
            {"pair": "小红 → 婶娘", "self_vi": "cháu", "other_vi": "thím"}]}
        self.assertEqual(ct.address_words(both), {"婶娘": ""})
        self.assertFalse(any(t.startswith("婶娘") for t in ct.batch_terms([line(0, "婶娘你回来了")], 0, 1, both,
                                                                          load_profile("base"))))

    def test_aliases_survive_merge_prune_and_reach_the_prompt(self):
        from refine import _prune_unattested_bible, merge_bible

        merged = merge_bible({"characters": [{"zh": "林动", "vi": "Lâm Động", "aliases": ["动哥"]}]},
                             {"characters": [{"zh": "林动", "vi": "Lâm Động", "aliases": ["小动", "动哥"]}]})
        self.assertEqual(merged["characters"][0]["aliases"], ["动哥", "小动"])
        lines = [line(0, "动哥你来了")]
        pruned = _prune_unattested_bible(merged, lines)
        self.assertEqual([(c["zh"], c["aliases"]) for c in pruned["characters"]], [("林动", ["动哥"])])
        terms = ct.batch_terms(lines, 0, 1, pruned, load_profile("base"))
        self.assertTrue(any("林动 (also called 动哥) → Lâm Động" in t for t in terms), terms)

    def test_an_alias_claimed_twice_or_generic_is_dropped(self):
        cleaned = ct.clean_aliases({"characters": [
            {"zh": "林动", "aliases": ["小少爷", "动哥", "师兄", "林", "青檀"]},
            {"zh": "林琅天", "aliases": ["小少爷"]},
            {"zh": "青檀", "aliases": []}]})
        self.assertEqual(cleaned["characters"][0]["aliases"], ["动哥"])
        self.assertNotIn("aliases", cleaned["characters"][1])

    def test_speaker_doubts_go_back_once(self):
        characters = {"林动": {"zh": "林动", "gender": "male"}, "青檀": {"zh": "青檀", "gender": "female"}}
        self.assertTrue(any("voice is female" in n for n in ct.speaker_notes(line(0, "走吧", "female"), "林动>青檀", characters)))
        self.assertTrue(any("is the listener" in n for n in ct.speaker_notes(line(0, "林动，你来了"), "林动>青檀", characters)))
        self.assertEqual(ct.speaker_notes(line(0, "我林动说到做到"), "林动>青檀", characters), [])
        self.assertEqual(ct.speaker_notes(line(0, "走吧"), "林动>青檀", characters), [])
        bible = {"summary": "", "characters": [{"zh": "甲", "vi": "Giáp", "gender": "male"}], "glossary": [],
                 "relationships": []}
        lines = [line(0, "走吧。", "female"), line(2000, "好的。")]
        fake = FakeCloud({}, lambda n: f"Câu {n}.")
        vi, speakers, _ = run_batch(fake, lines, bible)
        asked = [u for _, u in fake.prompts if "the voice is female" in u]
        self.assertEqual(len(asked), 1)  # shown to the review once; its answer stands
        self.assertEqual(vi[0], "Câu 1.")
        with patch.dict(os.environ, {"DUB_CLOUD_REVIEW": "0"}):
            fake = FakeCloud({}, lambda n: f"Câu {n}.")
            run_batch(fake, lines, bible)
            asked = [u for _, u in fake.prompts if "the voice is female" in u]
            self.assertEqual(len(asked), 1)  # without a review, one repair round carries it
            self.assertIn("Translate these lines again", asked[0])

    def test_a_sentence_cut_over_cards_is_marked_and_checked_as_one(self):
        lines = [line(0, "其实我不是因为", end=1500), line(1600, "怕你才走的。", end=3000), line(5000, "好。")]
        self.assertTrue(ct.continues(lines, 0))
        self.assertFalse(ct.continues(lines, 1))
        self.assertEqual(ct.groups(lines, 0, 3), [(0, 2), (2, 3)])
        self.assertIn("↪", ct.batch_user(lines, 0, 3, {}, {}, load_profile("base")).split("Translate these lines")[1]
                      .splitlines()[1])
        self.assertEqual(ct.line_problems(lines[0], "Thật ra ta", {}, grouped=True), [])
        best = {0: ("Thật ra ta đi", []), 1: ("vì sợ ngươi.", [])}
        self.assertTrue(any("lines 1-2" in p and "negation" in p for p in ct.group_problems(lines, 0, 2, best, {})))
        good = {0: ("Thật ra ta đi không phải", []), 1: ("vì sợ ngươi.", [])}
        self.assertEqual(ct.group_problems(lines, 0, 2, good, {}), [])

    def test_batches_do_not_cut_inside_a_sentence(self):
        lines = [line(i * 1600, "你好。") for i in range(130)]
        cut = ct.BATCH_MAX - 1
        lines[cut] = line(cut * 1600, "我其实不是因为")
        lines[cut + 1] = line((cut + 1) * 1600, "要走就走吧。")
        batches = ct.plan_batches(lines)
        self.assertEqual(batches[0], (0, ct.BATCH_MAX + 1))
        self.assertTrue(all(end - start <= ct.BATCH_MAX + 8 for start, end in batches))

    def test_a_term_is_found_without_its_kind_and_an_epithet_is_not_a_name(self):
        profile = load_profile("base")
        bible = {"characters": [{"zh": "赵老财", "vi": "Triệu Lão Tài"}],
                 "glossary": [{"zh": "闻弦境", "vi": "cảnh giới Văn Huyền"}], "relationships": []}
        self.assertTrue(any("Văn Huyền" in t for t in ct.batch_terms([line(0, "你已是闻弦了")], 0, 1, bible, profile)))
        # 老财 ("rich man") is a common word, not the given name of 赵老财.
        self.assertFalse(any("Triệu" in t for t in ct.batch_terms([line(0, "我又不是地主老财")], 0, 1, bible, profile)))
        self.assertTrue(any("Triệu" in t for t in ct.batch_terms([line(0, "赵老财来了")], 0, 1, bible, profile)))

    def test_a_pronoun_never_replaces_the_word_for_a_creature(self):
        bible = {"characters": [], "glossary": [{"zh": "大鹅", "vi": "con ngỗng"}],
                 "relationships": [{"pair": "二狗 → 大鹅", "self_vi": "ta", "other_vi": "ngươi"}]}
        terms = ct.batch_terms([line(0, "大鹅快走")], 0, 1, bible, load_profile("base"))
        self.assertIn("大鹅 → con ngỗng", terms)

    def test_words_said_to_anyone_are_not_aliases(self):
        cleaned = ct.clean_aliases({"characters": [{"zh": "马远", "aliases": ["小子", "马某", "丫头", "马掌柜"]}]})
        self.assertEqual(cleaned["characters"][0]["aliases"], ["马掌柜"])

    def test_copied_prompt_marks_never_land_in_the_vietnamese(self):
        speakers = {}
        found = ct.parse_batch("1|甲>乙|Cái thứ chướng mắt này ↪\n2|[M][李大哥>众人] Toàn doanh già trẻ\n"
                               "3|[M][0.7s] 第三日入夜 => (甲>乙) Đêm ngày thứ ba\n4|[M][?]|Đi thôi.\n"
                               "5|(Cười) Được.", range(5), speakers)
        self.assertEqual(found, {0: "Cái thứ chướng mắt này", 1: "Toàn doanh già trẻ", 2: "Đêm ngày thứ ba",
                                 3: "Đi thôi.", 4: "(Cười) Được."})
        self.assertEqual(speakers[1], "李大哥>众人")
        self.assertEqual(speakers[2], "甲>乙")

    def test_a_label_retry_that_echoes_chinese_is_refused(self):
        lines = [line(i * 2000, f"第{i}句话。") for i in range(10)]
        fake = FakeCloud({}, lambda n: f"Câu {n}.", labels=False)
        plain = fake.chat

        def chat(system, user, **kwargs):
            if "Every answer line must be" in user:
                return "\n".join(f"{n}|甲>乙|第{n}句话" for n in range(1, 11)), False
            return plain(system, user, **kwargs)

        fake.chat = chat
        with patch.dict(os.environ, {"DUB_CLOUD_REVIEW": "0"}):
            vi, _, stats = run_batch(fake, lines)
        self.assertEqual((stats["label_retries"], vi[0]), (1, "Câu 1."))

    def test_an_answer_lost_to_thinking_is_asked_again_with_less(self):
        lines = [line(0, "你好。"), line(2000, "走吧。")]
        asked = []

        class Truncating:
            def chat(self, system, user, **kwargs):
                asked.append(kwargs.get("reasoning"))
                if kwargs.get("reasoning") is None:
                    return "", True  # all tokens went into thinking
                return "1|甲>乙|Chào.\n2|甲>乙|Đi thôi.", False

        with patch.dict(os.environ, {"DUB_CLOUD_REVIEW": "0"}):
            vi, _, _ = run_batch(Truncating(), lines)
        self.assertEqual((vi[0], vi[1], asked), ("Chào.", "Đi thôi.", [None, "low"]))
        asked.clear()
        Truncating.reasoning = "none"  # the user turned thinking off: the retry must not turn it on
        with patch.dict(os.environ, {"DUB_CLOUD_REVIEW": "0"}):
            run_batch(Truncating(), lines)
        self.assertEqual(asked, [None, "none"])

    def test_batch_size_can_be_raised_for_comparison(self):
        lines = [line(i * 1600, "你好。") for i in range(300)]
        self.assertTrue(all(end - start <= ct.BATCH_MAX for start, end in ct.plan_batches(lines)))
        with patch.dict(os.environ, {"DUB_CLOUD_BATCH_LINES": "120"}):
            batches = ct.plan_batches(lines)
        self.assertEqual(batches[0], (0, 156))  # no scene gap: cut at 1.3 × the target
        self.assertEqual([b for start, end in batches for b in range(start, end)], list(range(300)))
        with patch.dict(os.environ, {"DUB_CLOUD_BATCH_LINES": "many"}):
            self.assertEqual(ct.batch_size(), ct.BATCH_LINES)

    def test_review_corrections_are_kept_only_when_no_worse(self):
        bible = {"summary": "", "characters": [{"zh": "林动", "vi": "Lâm Động"}], "glossary": [], "relationships": []}
        lines = [line(0, "林动来了。"), line(2000, "好吧。"), line(4000, "走吧。")]
        answers = {1: "Lâm Động tới rồi.", 2: "Được thôi.", 3: "Đi."}
        review = lambda user: "1|甲>乙|Hắn tới rồi.\n2|甲>乙|Ừ, được.\n3|甲>乙|Đi 走."
        vi, _, stats = run_batch(FakeCloud({}, answers.get, review=review), lines, bible)
        self.assertEqual(vi, {0: "Lâm Động tới rồi.", 1: "Ừ, được.", 2: "Đi."})  # a lost name or Chinese is refused
        self.assertEqual((stats["reviews"], stats["review_changes"]), (1, 1))

    def test_review_can_correct_only_a_label_when_the_source_calls_that_speaker(self):
        bible = {"characters": [{"zh": "甲", "vi": "Giáp", "aliases": ["甲兄"]},
                                {"zh": "乙", "vi": "Ất"}]}
        lines = [line(0, "甲兄，留步。")]
        fake = FakeCloud({}, lambda _: "Giáp huynh, xin dừng bước.",
                         review=lambda _: "1|乙>甲|Giáp huynh, xin dừng bước.")
        vi, labels, stats = run_batch(fake, lines, bible)
        self.assertEqual(vi[0], "Giáp huynh, xin dừng bước.")
        self.assertEqual(labels[0], "乙>甲")
        self.assertEqual(stats.get("source_relabels"), 1)

    def test_own_vocative_cannot_be_a_speaker_label_after_review(self):
        bible = {"characters": [{"zh": "甲", "vi": "Giáp", "aliases": ["甲兄", "任刚"]},
                                {"zh": "乙", "vi": "Ất"}]}
        lines = [line(0, "甲兄，留步。"), line(2000, "我甲兄说到做到。"), line(4000, "我是管事的心腹，任刚。")]
        hints = {0: "甲>乙", 1: "甲>乙", 2: "甲>乙"}
        self.assertEqual(ct.sanitize_seen(lines, hints, bible), {1: "甲>乙", 2: "甲>乙"})
        answers = {1: "Giáp huynh, xin dừng bước.", 2: "Ta nói được làm được.", 3: "Ta là tâm phúc của quản sự, Nhậm Cương."}
        fake = FakeCloud({}, answers.get)
        _, labels, _ = run_batch(fake, lines, bible)
        self.assertEqual(labels, {0: "?>甲", 1: "甲>乙", 2: "甲>乙"})

    def test_explicit_elder_self_pronoun_does_not_become_a_character_name(self):
        profile = load_profile("co-trang")
        vi = "Triệu viên ngoại vẫn nhớ."
        cast = [{"zh": "赵员外", "vi": "Triệu viên ngoại", "aliases": ["赵先生"]}]
        self.assertEqual(ct.finish_line(line(0, "老夫还记得。"), vi, profile, cast),
                         "Lão phu vẫn nhớ.")
        self.assertEqual(ct.finish_line(line(0, "赵员外还记得。"), vi, profile, cast), vi)
        self.assertEqual(ct.finish_line(line(0, "老夫人说赵员外还记得。"), vi, profile, cast), vi)
        talk_to_zhao = "Triệu viên ngoại, lão phu có lời muốn nói."
        self.assertEqual(ct.finish_line(line(0, "老夫跟赵先生说几句。"), talk_to_zhao, profile, cast), talk_to_zhao)
        self.assertEqual(
            ct.clean_aliases({"characters": [{"zh": "赵员外", "aliases": ["老夫", "赵先生", "本座"]}]})
            ["characters"][0]["aliases"],
            ["赵先生"],
        )

    def test_review_rechecks_a_complete_turn_that_reverses_a_high_confidence_frame(self):
        first = {**line(0, "我只想回去。"), "seen": "乙>甲", "seen_high": True}
        fake = FakeCloud({}, lambda _: "Ta chỉ muốn trở về.", review=lambda _: "1|乙>甲|Ta chỉ muốn trở về.")
        _, labels, stats = run_batch(fake, [first])
        self.assertTrue(any("the frame strongly suggests 乙>甲" in user for _, user in fake.prompts))
        self.assertEqual(labels, {0: "乙>甲"})
        self.assertEqual(stats.get("vision_relabels"), 1)
        unchanged = FakeCloud({}, lambda _: "Ta chỉ muốn trở về.")
        _, labels, stats = run_batch(unchanged, [first])
        self.assertEqual(labels, {0: "?>?"})
        self.assertEqual(stats.get("vision_unresolved"), 1)
        self.assertFalse(ct.reversed_high_seen([{**first, "seen_high": False}], 0, "甲>乙"))
        split = [{**line(0, "因为", end=1250)}, {**first, "start_ms": 1300, "end_ms": 2000}]
        self.assertFalse(ct.reversed_high_seen(split, 1, "甲>乙"))
        cards = [{**first, "zh": "我只想回去", "end_ms": 1500}, line(2050, "我不拦你。")]
        self.assertTrue(ct.reversed_high_seen(cards, 0, "甲>乙"))
        cards[1]["start_ms"] = 1501
        self.assertFalse(ct.reversed_high_seen(cards, 0, "甲>乙"))

    def test_failed_review_is_reported_and_keeps_the_draft(self):
        bible = {"summary": "", "characters": [], "glossary": [], "relationships": []}
        lines = [line(0, "好吧。"), line(2000, "好吧。"), line(4000, "走吧。")]
        answers = {1: "Được thôi.", 2: "Được thôi.", 3: "Đi."}

        def broken(user):
            raise ct.CloudError("timeout")

        vi, _, stats = run_batch(FakeCloud({}, answers.get, review=broken), lines, bible)
        self.assertEqual(vi[1], "Được thôi.")
        # A failed review is counted, never passed off as a review (it was silent before 2026-12-12).
        self.assertEqual(stats.get("review_errors"), 1)
        self.assertNotIn("reviews", stats)
        with patch.dict(os.environ, {"DUB_CLOUD_REVIEW": "0"}):
            fake = FakeCloud({}, answers.get)
            self.assertNotIn("reviews", run_batch(fake, lines, bible)[2])
            self.assertFalse(any("Lines to review" in u for _, u in fake.prompts))

    def test_bible_cache_follows_the_instruction(self):
        bible = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "address": [], "fixes": []}
        lines = [line(0, "你好")]
        with TemporaryDirectory() as folder, patch.dict(os.environ, {"DUB_TRANSLATION_PROFILE": "auto"}):
            output = Path(folder) / "translation.json"
            fake = FakeCloud(bible, str)
            ct.prepare_bible(fake, lines, output, "")
            ct.prepare_bible(fake, lines, output, "")
            self.assertEqual(len(fake.prompts), 1)
            with patch.object(ct, "BIBLE_INSTRUCTION", ct.BIBLE_INSTRUCTION + "\nOne more rule."):
                ct.prepare_bible(fake, lines, output, "")
            self.assertEqual(len(fake.prompts), 2)


class StrictReviewTests(unittest.TestCase):
    def review(self, responses):
        calls = []
        replies = iter(responses)

        class Scripted(FakeCloud):
            def chat(self, system, user, **kwargs):
                tag = kwargs.get("tag") or {}
                if tag.get("kind") in ("review", "review-again"):
                    calls.append((system, user, tag["kind"], kwargs.get("reasoning")))
                    return next(replies)
                return super().chat(system, user, **kwargs)

        with patch.dict(os.environ, {"DUB_CLOUD_STRICT_REVIEW": "1"}):
            vi, _, stats = run_batch(Scripted({}, lambda _: "Đã về nhà."), [line(0, "回家了。")])
        return vi, stats, calls

    def test_review_has_one_output_contract_and_ok_is_success(self):
        _, stats, calls = self.review([(" OK\n", False)])
        system, user, kind, effort = calls[0]
        self.assertNotIn("exactly one line per numbered input", system)
        self.assertTrue(user.endswith(ct.STRICT_REVIEW_OUTPUT))
        self.assertEqual((kind, effort), ("review", None))
        self.assertEqual(stats["reviews"], 1)

    def test_invalid_or_empty_review_retries_once_then_counts_failure(self):
        for bad in (("", False), ("1|甲>乙|Về rồi.", True), ("OK\n1|甲>乙|Về rồi.", False),
                    ("2|甲>乙|Về rồi.", False), ("1|甲>乙|Về rồi.\n1|甲>乙|Đã về.", False)):
            with self.subTest(bad=bad):
                vi, stats, calls = self.review([bad, (" ", False)])
                self.assertEqual(vi[0], "Đã về nhà.")
                self.assertEqual([call[2] for call in calls], ["review", "review-again"])
                self.assertEqual(calls[1][3], "low")
                self.assertEqual(stats["review_errors"], 1)
                self.assertNotIn("reviews", stats)

    def test_empty_reply_can_recover_with_valid_changed_line(self):
        vi, stats, _ = self.review([("", False), ("1|甲>乙|Đã trở về nhà.", False)])
        self.assertEqual(vi[0], "Đã trở về nhà.")
        self.assertEqual((stats["reviews"], stats["review_changes"]), (1, 1))

    def test_truncated_review_is_split_even_when_it_has_one_valid_edit(self):
        calls = []

        class CutReview(FakeCloud):
            def chat(self, system, user, **kwargs):
                tag = kwargs.get("tag") or {}
                if tag.get("kind") == "review":
                    calls.append(tag["lines"])
                    return ("1|甲>乙|Về rồi.", True) if tag["lines"] == 24 else ("OK", False)
                return super().chat(system, user, **kwargs)

        lines = [line(i * 3000, "回家了。") for i in range(24)]
        with patch.dict(os.environ, {"DUB_CLOUD_STRICT_REVIEW": "1", "DUB_CLOUD_SPLIT_CUT": "1"}):
            _, _, stats = run_batch(CutReview({}, lambda _: "Đã về nhà."), lines)
        self.assertEqual(calls, [24, 12, 12])
        self.assertEqual((stats["reviews"], stats["split_requests"]), (1, 1))
        self.assertNotIn("review_changes", stats)


class MeaningRepairTests(unittest.TestCase):
    def test_split_rank_and_lost_modal_are_sent_back_for_repair(self):
        sources = [line(0, "它抓住的元婴妖兽不止一个。"), line(4000, "也可能被困一辈子。")]
        draft = {1: "Nó bắt Nguyên Anh lẫn yêu thú, không chỉ một.", 2: "Sẽ mắc kẹt cả đời."}
        fixed = {1: "Nó bắt hơn một yêu thú Nguyên Anh.", 2: "Có khi sẽ mắc kẹt cả đời."}

        class Repairing(FakeCloud):
            def chat(self, system, user, **kwargs):
                if (kwargs.get("tag") or {}).get("kind") == "fix":
                    self.translate = fixed.get
                return super().chat(system, user, **kwargs)

        fake = Repairing({}, draft.get)
        vi, _, _ = run_batch(fake, sources, profile="tien-hiep")
        self.assertEqual(vi, {0: fixed[1], 1: fixed[2]})
        repair = next(user for _, user in fake.prompts if "Translate these lines again" in user)
        self.assertIn("cultivation level modifies", repair)
        self.assertIn("outcome is possible", repair)


class IsolatedPronounRankTests(unittest.TestCase):
    def test_lone_ta_is_neutralized_only_when_the_speaker_is_below_the_listener(self):
        relationships = {"relationships": [
            {"pair": "甲→乙", "self_vi": "thuộc hạ", "other_vi": "chủ nhân"},
            {"pair": "乙→甲", "self_vi": "ta", "other_vi": "ngươi"},
        ]}
        for pairs, expected in ((relationships, "Tôi…"), ({}, "Ta…")):
            with self.subTest(pairs=pairs):
                vi, _, _ = run_batch(FakeCloud({}, lambda _: "Ta…"), [line(0, "我……")], pairs, "co-trang")
                self.assertEqual(vi[0], expected)
        vi, _, _ = run_batch(FakeCloud({}, lambda _: "Trẫm…"), [line(0, "朕……")], relationships, "co-trang")
        self.assertEqual(vi[0], "Trẫm…")

    def test_continuation_keeps_one_neutral_subordinate_pronoun(self):
        bible = {"relationships": [
            {"pair": "甲→乙", "self_vi": "thuộc hạ", "other_vi": "chủ nhân"},
            {"pair": "乙→甲", "self_vi": "ta", "other_vi": "ngươi"},
        ]}
        lines = [line(0, "我"), line(1000, "曾经来过。")]
        lines[0]["end_ms"] = lines[1]["start_ms"]
        replies = {1: "Ta…", 2: "Ta từng đến đây."}
        vi, _, _ = run_batch(FakeCloud({}, replies.get), lines, bible, "co-trang")
        self.assertEqual(vi, {0: "Tôi…", 1: "Từng đến đây."})
        replies[2] = "Thuộc hạ từng đến đây."
        vi, _, _ = run_batch(FakeCloud({}, replies.get), lines, bible, "co-trang")
        self.assertEqual(vi[1], "Từng đến đây.")
        replies[2] = "Ta từng đến đây."
        lines[1]["zh"] = "我曾经来过。"
        vi, _, _ = run_batch(FakeCloud({}, replies.get), lines, bible, "co-trang")
        self.assertEqual(vi[1], "Ta từng đến đây.")

    def test_explicit_first_person_group_stays_first_person(self):
        profile = load_profile("co-trang")
        for zh, vi, expected in (
            ("他们打伤了我们的人。", "Họ đánh bị thương người ta.", "Họ đánh bị thương người của chúng ta."),
            ("我们这些人都要走。", "Những người này đều phải đi.", "Chúng ta đều phải đi."),
            ("那些人都要走。", "Những người này đều phải đi.", "Những người này đều phải đi."),
            ("他们打伤了别人。", "Họ đánh bị thương người ta.", "Họ đánh bị thương người ta."),
        ):
            with self.subTest(zh=zh):
                self.assertEqual(ct.finish_line(line(0, zh), vi, profile), expected)


class IdentityExchangeTests(unittest.TestCase):
    def test_turn_with_origin_question_is_not_the_named_person_answering_it(self):
        names = {"阿明": {"zh": "阿明"}}
        lines = [line(i * 1300, source) for i, source in enumerate((
            "我叫阿明。", "我们是商队。", "你是哪里人？", "为什么在这儿？", "我从北方来。"))]
        original = {0: "阿明>?", 1: "阿明>?", 2: "阿明>?", 3: "阿明>?", 4: "?>阿明"}
        self.assertEqual(ct.identity_exchange_labels(lines, 0, 5, original, names),
                         {1: "?>阿明", 2: "?>阿明", 3: "?>阿明", 4: "阿明>?"})
        lines[1]["confirmed_dialogue"] = {"speaker": "阿明", "listener": "商人"}
        self.assertNotIn(1, ct.identity_exchange_labels(lines, 0, 5, original, names))
        lines[-1]["zh"] = "他从北方来。"
        self.assertEqual(ct.identity_exchange_labels(lines, 0, 5, original, names), {})

    def test_direct_address_before_the_self_introduction_is_the_other_turn(self):
        names = {"阿明": {"zh": "阿明"}}
        lines = [line(i * 1300, source) for i, source in enumerate((
            "你的斗篷好漂亮。", "我…", "走了很久，我记不清了。", "我叫阿明。",
            "我们是商队。", "你是哪里人？", "我从北方来。"))]
        labels = {0: "阿明>?", 1: "?>阿明", 2: "陌生人>阿明", 3: "阿明>?", 4: "商人>阿明", 5: "商人>阿明", 6: "阿明>商人"}
        self.assertEqual(ct.identity_exchange_labels(lines, 0, 7, labels, names),
                         {0: "?>阿明", 1: "阿明>?", 2: "阿明>?"})
        lines[0]["end_ms"] = lines[1]["start_ms"] - ct.SCENE_GAP_MS - 1
        self.assertEqual(ct.identity_exchange_labels(lines, 0, 7, labels, names), {})


class LongFilmBibleTests(unittest.TestCase):
    """A film that needs several bible requests (a 6.5 hour episode needed six): the answer must not grow with the film."""

    def test_later_parts_ask_only_for_additions_and_keep_earlier_names(self):
        answers = [
            {"summary": "A", "genre": "tien-hiep", "characters": [{"zh": "张三", "vi": "Trương Tam", "gender": "male"}],
             "glossary": [], "address": [], "fixes": []},
            {"summary": "B", "genre": "tien-hiep", "characters": [{"zh": "李四", "vi": "Lý Tứ", "gender": "male"}],
             "glossary": [{"zh": "青云宗", "proper": True, "vi": "Thanh Vân Tông", "meaning": "sect"}],
             "address": [], "fixes": []},
            {"summary": "C", "genre": "tien-hiep", "characters": [], "glossary": [], "address": [], "fixes": []},
        ]
        prompts = []

        class Parts:
            config = {"format": "openai"}
            usage = {"requests": 0}

            def chat(self, system, user, **kwargs):
                prompts.append(user)
                return json.dumps(answers[len(prompts) - 1], ensure_ascii=False), False

        lines = [line(i * 2000, "你好" * 10) for i in range(30)]
        with patch.object(ct, "BIBLE_PART_CHARS", 480):
            bible = ct.build_bible(Parts(), lines)
        self.assertEqual(len(prompts), 3)
        self.assertNotIn(ct.BIBLE_PRIOR, prompts[0])
        self.assertTrue(all(ct.BIBLE_PRIOR in prompt for prompt in prompts[1:]))
        self.assertNotIn("return the full updated bible", prompts[1])
        self.assertEqual({c["zh"] for c in bible["characters"]}, {"张三", "李四"})
        self.assertEqual([g["zh"] for g in bible["glossary"]], ["青云宗"])
        self.assertEqual(bible["summary"], "C")


class LongFilmHistoryTests(unittest.TestCase):
    """The earlier-lines block of every request grew with the film: a 6.5 hour episode would reach about 600k tokens."""

    def test_short_films_keep_the_whole_history(self):
        self.assertTrue(all(ct.history_from(start) == 0 for start in (0, 1, 1499, 2999)))

    def test_long_films_keep_one_to_two_steps_and_a_stable_start_for_a_whole_step(self):
        step = ct.history_step()
        starts = {start: ct.history_from(start) for start in range(2 * step, 10_000, 40)}
        for start, first in starts.items():
            self.assertGreaterEqual(start - first, step)
            self.assertLess(start - first, 2 * step)
            self.assertEqual(first % step, 0)
        self.assertEqual(len({first for start, first in starts.items() if start // step == 4}), 1)  # one cacheable prefix
        self.assertEqual(ct.history_from(3000), 1500)
        self.assertEqual(ct.history_from(4499), 1500)
        self.assertEqual(ct.history_from(4500), 3000)

    def test_the_step_can_be_switched_off(self):
        with patch.dict(os.environ, {"DUB_CLOUD_HISTORY_STEP": "0"}):
            self.assertEqual(ct.history_from(9000), 0)

    def test_requests_of_a_long_film_stop_carrying_the_start_of_the_film(self):
        lines = [line(i * 2000, f"台词{i}") for i in range(3300)]
        done = {i: f"vi{i}" for i in range(3200)}
        prompt = ct.batch_user(lines, 3200, 3250, done, {}, load_profile("co-trang"))
        earlier = prompt.split("Translate these lines:")[0]
        self.assertNotIn("台词0\n", earlier)
        self.assertIn("台词1500", earlier)  # 3200 // 1500 - 1 = 1: the block starts at line index 1500
        self.assertIn("台词3199", earlier)


class SplitOnCutTests(unittest.TestCase):
    """A request that thinks through its whole budget and returns no line is split in two, not asked again."""

    BIBLE = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "address": [], "fixes": []}

    def run_film(self, split, cut_review=False):
        lines = [line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(60)]
        seen = []

        class Cutting(FakeCloud):
            def chat(self, system, user, **kwargs):
                review = "Lines to review" in user
                count = len([n for n in __import__("re").findall(r"^(\d+)\|", user.split("Translate these lines")[-1] if not review else user.split("Lines to review")[-1], __import__("re").M)])
                seen.append(("review" if review else "translate", count, kwargs.get("reasoning")))
                if count >= 50 and (cut_review or not review) and kwargs.get("reasoning") is None and \
                        not any(k == ("cut", review) for k in getattr(self, "done_cuts", [])):
                    self.done_cuts = getattr(self, "done_cuts", []) + [("cut", review)]
                    return "", True
                return super().chat(system, user, **kwargs)

        fake = Cutting(self.BIBLE, lambda n: f"Câu {n}.")
        env = {"DUB_TRANSLATION_PROFILE": "auto", "DUB_CLOUD_SPLIT_CUT": "1" if split else "0"}
        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), patch.dict(os.environ, {**env, "DUB_SERIES_DIR": folder}):
            source, output = Path(folder) / "asr.json", Path(folder) / "translation.json"
            write_json(source, lines)
            ct.run(source, output, client=fake)
            rows = read_json(output)
            stats = read_json(output.with_name(output.name + ".cloud-stats.json"))
        return rows, seen, fake, stats

    def test_a_cut_off_block_is_translated_in_two_halves(self):
        rows, seen, fake, stats = self.run_film(split=True)
        self.assertEqual([r["vi"] for r in rows], [f"Câu {i + 1}." for i in range(60)])
        self.assertEqual(stats.get("split_requests"), 1)
        sizes = [c for kind, c, _ in seen if kind == "translate"]
        self.assertIn(30, sizes)  # both halves asked for 30 lines
        second = [u for _, u in fake.prompts if "Translate these lines:\n31|" in u]
        self.assertTrue(second)
        self.assertIn(") Câu 30.", second[0].split("Translate these lines")[0])  # the second half reads the first

    def test_it_is_on_by_default_and_switches_off_with_zero(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DUB_CLOUD_SPLIT_CUT", None)
            self.assertTrue(ct.split_on_cut())
        for off in ("0", "false", "no", "off"):
            with patch.dict(os.environ, {"DUB_CLOUD_SPLIT_CUT": off}):
                self.assertFalse(ct.split_on_cut())

    def test_the_checkpoint_key_does_not_name_it_so_finished_jobs_stay_valid(self):
        import inspect
        self.assertNotIn("split-cut", inspect.getsource(ct.run))

    def test_without_the_option_a_cut_off_block_is_asked_again_unchanged(self):
        rows, seen, fake, stats = self.run_film(split=False)
        self.assertEqual(len(rows), 60)
        self.assertNotIn("split_requests", stats)
        self.assertEqual(stats.get("cut_requests"), 1)
        self.assertIn(("translate", 60, "low"), seen)  # the old retry: the whole block again at low

    def test_a_cut_off_review_is_split_too(self):
        rows, seen, fake, stats = self.run_film(split=True, cut_review=True)
        self.assertEqual(len(rows), 60)
        self.assertGreaterEqual(stats.get("split_requests", 0), 1)

    def test_a_cut_off_fix_request_is_split_too(self):
        lines = [line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(40)]
        seen = []

        class CuttingFix(FakeCloud):
            def chat(self, system, user, **kwargs):
                tag = kwargs.get("tag") or {}
                kind = tag.get("kind")
                seen.append((kind, tag.get("lines")))
                if kind == "main":
                    # Return only the first 5 lines so 35 lines enter 'fix'
                    full = super().chat(system, user, **kwargs)
                    return "\n".join(full[0].splitlines()[:5]), False
                if kind == "fix" and (tag.get("lines") or 0) >= 30:
                    return "", True
                return super().chat(system, user, **kwargs)

        fake = CuttingFix(self.BIBLE, lambda n: f"Câu {n}.")
        env = {"DUB_TRANSLATION_PROFILE": "auto", "DUB_CLOUD_SPLIT_CUT": "1"}
        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), patch.dict(os.environ, {**env, "DUB_SERIES_DIR": folder}):
            source, output = Path(folder) / "asr.json", Path(folder) / "translation.json"
            write_json(source, lines)
            ct.run(source, output, client=fake)
            rows = read_json(output)
            stats = read_json(output.with_name(output.name + ".cloud-stats.json"))
        self.assertEqual([r["vi"] for r in rows], [f"Câu {i + 1}." for i in range(40)])
        self.assertGreaterEqual(stats.get("split_requests", 0), 1)
        self.assertIn(("fix", 19), seen)


class MainReasoningTests(unittest.TestCase):
    def test_only_the_first_translation_of_a_block_uses_the_main_effort(self):
        seen = []

        class Spy(FakeCloud):
            def chat(self, system, user, **kwargs):
                seen.append(("review" if "Lines to review" in user else "translate", kwargs.get("reasoning")))
                return super().chat(system, user, **kwargs)

        lines = [line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(30)]
        bible = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "address": [], "fixes": []}
        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), \
                patch.dict(os.environ, {"DUB_SERIES_DIR": folder, "DUB_TRANSLATION_PROFILE": "auto",
                                        "DUB_CLOUD_MAIN_REASONING": "none"}):
            source, output = Path(folder) / "asr.json", Path(folder) / "translation.json"
            write_json(source, lines)
            ct.run(source, output, client=Spy(bible, lambda n: f"Câu {n}."))
        self.assertIn(("translate", "none"), seen)
        self.assertIn(("review", None), seen)
        self.assertNotIn(("review", "none"), seen)

    def test_main_effort_is_off_unless_asked(self):
        self.assertIsNone(ct.main_reasoning())


class MainBudgetTests(unittest.TestCase):
    def run_film(self, extra):
        seen = []

        class Spy(FakeCloud):
            def chat(self, system, user, **kwargs):
                if "Lines to review" in user:
                    kind = "review"
                elif "fixing the problems noted" in user:
                    kind = "fix"
                elif "Translate these lines" in user:
                    kind = "translate"
                else:
                    kind = None
                if kind:
                    seen.append((kind, "≤" in user, ct.BUDGET_RULE in system))
                return super().chat(system, user, **kwargs)

        lines = [line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(30)]
        bible = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "address": [], "fixes": []}
        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), \
                patch.dict(os.environ, {"DUB_SERIES_DIR": folder, "DUB_TRANSLATION_PROFILE": "auto", **extra}):
            source, output = Path(folder) / "asr.json", Path(folder) / "translation.json"
            write_json(source, lines)
            ct.run(source, output, client=Spy(bible, lambda n: f"Câu {n}."))
        return seen

    def test_budget_is_in_every_request_by_default(self):
        seen = self.run_film({})
        self.assertTrue(seen)
        self.assertTrue(all(tag and rule for _, tag, rule in seen))

    def test_first_translation_goes_without_the_budget_but_review_keeps_it(self):
        seen = self.run_film({"DUB_CLOUD_MAIN_BUDGET": "0"})
        self.assertIn(("translate", False, False), seen)
        self.assertNotIn(("translate", True, True), seen)
        self.assertIn(("review", True, True), seen)
        self.assertTrue(all(tag and rule for kind, tag, rule in seen if kind != "translate"))

    def test_main_budget_is_on_unless_asked(self):
        self.assertTrue(ct.main_budget())
        with patch.dict(os.environ, {"DUB_CLOUD_MAIN_BUDGET": "0"}):
            self.assertFalse(ct.main_budget())


class BlockGroupsTests(unittest.TestCase):
    """Experimental: blocks in equal groups, groups translated side by side, each group keeping its own history."""

    @staticmethod
    def blocks(sizes):
        out, at = [], 0
        for size in sizes:
            out.append((at, at + size))
            at += size
        return out

    def test_equal_blocks_split_by_count(self):
        for count, groups, expected in ((7, 3, [3, 2, 2]), (9, 3, [3, 3, 3]), (8, 3, [3, 3, 2]), (6, 2, [3, 3])):
            batches = self.blocks([80] * count)
            plan = ct.plan_block_groups(batches, groups)
            self.assertEqual(sorted((len(g) for g in plan), reverse=True), expected)
            self.assertEqual([b for g in plan for b in g], batches)  # contiguous, in order, nothing lost

    def test_uneven_blocks_balance_the_lines(self):
        batches = self.blocks([96, 48, 48, 96, 48, 48, 96])
        plan = ct.plan_block_groups(batches, 3)
        lines = [sum(b[1] - b[0] for b in g) for g in plan]
        self.assertLessEqual(max(lines), 240)
        self.assertTrue(all(len(g) >= 2 for g in plan))

    def test_too_few_blocks_make_fewer_groups_or_none(self):
        self.assertEqual(len(ct.plan_block_groups(self.blocks([80] * 4), 3)), 2)  # 4 blocks cannot fill 3 groups of 2
        self.assertIsNone(ct.plan_block_groups(self.blocks([80] * 3), 3))
        self.assertIsNone(ct.plan_block_groups([], 3))

    def test_group_count_is_a_third_of_the_blocks_between_two_and_six_unless_set(self):
        with patch.dict(os.environ, {}):
            os.environ.pop("DUB_CLOUD_PART_GROUPS", None)
            self.assertEqual([ct.part_groups(n) for n in (0, 4, 7, 9, 12, 15, 21, 40)], [0, 2, 2, 3, 4, 5, 6, 6])
        with patch.dict(os.environ, {"DUB_CLOUD_PART_GROUPS": "0"}):
            self.assertEqual(ct.part_groups(9), 0)
        with patch.dict(os.environ, {"DUB_CLOUD_PART_GROUPS": "4"}):
            self.assertEqual(ct.part_groups(9), 4)

    def test_off_when_set_to_zero_and_segments_of_a_long_film_only_when_asked(self):
        with patch.dict(os.environ, {"DUB_CLOUD_PART_GROUPS": "0"}):
            self.assertEqual(ct.plan_parallel_parts([line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(600)],
                                                    ct.plan_batches([line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(600)])),
                             (None, False))
        lines = [line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(20 * 70)]  # 70 minutes
        batches = ct.plan_batches(lines)
        with patch.dict(os.environ, {"DUB_CLOUD_PART_GROUPS": "3"}):
            parts, drafted = ct.plan_parallel_parts(lines, batches)
        self.assertTrue(drafted)  # block groups for a long film too since 2026-12-13 (T085)
        self.assertEqual(len(parts), 3)
        with patch.dict(os.environ, {"DUB_CLOUD_PART_GROUPS": "3", "DUB_CLOUD_LONG_SEGMENTS": "1"}):
            parts, drafted = ct.plan_parallel_parts(lines, batches)
        self.assertFalse(drafted)  # the 30-minute segments, read in Chinese only, when asked for
        self.assertEqual(parts, ct.plan_segments(lines, batches))
        with patch.dict(os.environ, {}):
            os.environ.pop("DUB_CLOUD_PART_GROUPS", None)
            short = [line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(600)]
            parts, drafted = ct.plan_parallel_parts(short, ct.plan_batches(short))
            self.assertTrue(drafted and len(parts) == ct.part_groups(len(ct.plan_batches(short))))  # on by default
            tiny = short[:100]  # two blocks cannot make two groups of two
            self.assertEqual(ct.plan_parallel_parts(tiny, ct.plan_batches(tiny)), (None, False))

    def test_a_thirty_minute_film_runs_in_three_groups_and_each_later_group_reads_a_draft(self):
        lines = [line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(600)]  # 30 minutes
        bible = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "address": [], "fixes": []}
        fake = FakeCloud(bible, lambda n: f"Câu {n}.")
        batches = ct.plan_batches(lines)
        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), \
                patch.dict(os.environ, {"DUB_SERIES_DIR": folder, "DUB_TRANSLATION_PROFILE": "auto",
                                        "DUB_CLOUD_PART_GROUPS": "3"}):
            source, output = Path(folder) / "asr.json", Path(folder) / "translation.json"
            write_json(source, lines)
            ct.run(source, output, client=fake)
            rows = read_json(output)
            self.assertEqual([r["vi"] for r in rows], [f"Câu {i + 1}." for i in range(len(lines))])
            plan = ct.plan_block_groups(batches, 3)
            self.assertEqual(len(plan), 3)
            tails = read_json(output.with_name(output.name + ".part-tails.json"))
            self.assertTrue(tails)  # groups 2 and 3 each drafted the lines before them
            self.assertTrue(all(int(i) < plan[1][0][0] or plan[1][0][0] <= int(i) < plan[2][0][0] for i in tails))
            sent = len(fake.prompts)
            output.unlink()
            ct.run(source, output, client=fake)
            self.assertEqual(len(fake.prompts), sent)  # every block comes from the checkpoint


class ConcurrencyDefaultsTests(unittest.TestCase):
    def test_defaults_and_limit(self):
        self.assertEqual(cloud.DEFAULT_MAX_CONCURRENT, 8)
        self.assertEqual(cloud.MAX_CONCURRENT_LIMIT, 500)

    def test_settings_use_a_value_up_to_the_limit_and_clamp_larger_ones(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, {"DUB_SETTINGS_DB": str(Path(folder) / "x.sqlite3")}):
            self.assertEqual(cloud.load_config()["max_concurrent"], 8)  # nothing saved: the default
            for asked, expected in (("300", 300), ("900", 500), ("0", 1)):
                with patch.dict(os.environ, {"DUB_CLOUD_MAX_CONCURRENT": asked}):
                    self.assertEqual(cloud.load_config()["max_concurrent"], expected)

    def test_plain_streams_stay_few_when_the_key_allows_many(self):
        lines = [line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(600)]
        bible = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "address": [], "fixes": []}
        fake = FakeCloud(bible, lambda n: f"Câu {n}.")
        fake.max_concurrent = 500
        seen = []
        real = ct.plan_streams
        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), \
                patch("cloud_translate.plan_streams", lambda b, n: seen.append(n) or real(b, n)), \
                patch.dict(os.environ, {"DUB_SERIES_DIR": folder, "DUB_TRANSLATION_PROFILE": "auto", "DUB_CLOUD_HISTORY": "0"}):
            source, output = Path(folder) / "asr.json", Path(folder) / "translation.json"
            write_json(source, lines)
            ct.run(source, output, client=fake)
        self.assertEqual(seen, [ct.PLAIN_STREAMS])


class GroupPlanLimitsTests(unittest.TestCase):
    @staticmethod
    def film():
        return [line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(1200)]  # 60 minutes, 15 blocks

    def test_groups_never_outnumber_the_concurrent_requests(self):
        lines = self.film()
        batches = ct.plan_batches(lines)
        with patch.dict(os.environ, {}):
            os.environ.pop("DUB_CLOUD_PART_GROUPS", None)
            os.environ["DUB_CLOUD_SEGMENT_SECONDS"] = "0"
            wanted = ct.part_groups(len(batches))
            self.assertGreaterEqual(wanted, 4)
            self.assertEqual(len(ct.plan_parallel_parts(lines, batches, None)[0]), wanted)
            self.assertEqual(len(ct.plan_parallel_parts(lines, batches, 3)[0]), 3)
            self.assertEqual(len(ct.plan_parallel_parts(lines, batches, 2)[0]), 2)
            self.assertEqual(ct.plan_parallel_parts(lines, batches, 1), (None, False))

    def test_a_checkpoint_of_another_group_plan_is_not_reused(self):
        lines = [line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(600)]
        bible = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "address": [], "fixes": []}
        fake = FakeCloud(bible, lambda n: f"Câu {n}.")
        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), \
                patch.dict(os.environ, {"DUB_SERIES_DIR": folder, "DUB_TRANSLATION_PROFILE": "auto"}):
            source, output = Path(folder) / "asr.json", Path(folder) / "translation.json"
            write_json(source, lines)
            with patch.dict(os.environ, {"DUB_CLOUD_PART_GROUPS": "2"}):
                ct.run(source, output, client=fake)
            sent = len(fake.prompts)
            with patch.dict(os.environ, {"DUB_CLOUD_PART_GROUPS": "3"}):
                ct.run(source, output, client=fake)
            self.assertGreater(len(fake.prompts), sent)  # another plan, another key: translated again


class EvenPartsTests(unittest.TestCase):
    """Experimental: a 20 to 40 minute film in parts of about ten minutes, each reading a draft of the part before."""

    @staticmethod
    def film(minutes):
        return [line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(minutes * 20)]

    def test_even_parts_cover_the_film_and_are_about_the_asked_length(self):
        for minutes, expected in ((9, None), (21, 2), (27, 3), (30, 3), (40, 4)):
            lines = self.film(minutes)
            batches = ct.plan_batches(lines)
            parts = ct.plan_even_parts(lines, batches, 10)
            if expected is None:
                self.assertIsNone(parts)
                continue
            self.assertEqual(len(parts), expected, minutes)
            self.assertEqual([b for part in parts for b in part], batches)
            for part in parts:
                seconds = (lines[part[-1][1] - 1]["end_ms"] - lines[part[0][0]]["start_ms"]) / 1000
                self.assertGreater(seconds, 5 * 60, minutes)
                self.assertLess(seconds, 15 * 60, minutes)

    def test_even_parts_are_off_by_default(self):
        self.assertEqual(ct.part_minutes(), 0)

    def test_even_parts_with_history_off_still_translate_in_plain_streams(self):
        lines = self.film(27)
        bible = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "address": [], "fixes": []}
        fake = FakeCloud(bible, lambda n: f"Câu {n}.")
        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), \
                patch.dict(os.environ, {"DUB_SERIES_DIR": folder, "DUB_TRANSLATION_PROFILE": "auto",
                                        "DUB_CLOUD_PART_MINUTES": "10", "DUB_CLOUD_HISTORY": "0"}):
            source, output = Path(folder) / "asr.json", Path(folder) / "translation.json"
            write_json(source, lines)
            ct.run(source, output, client=fake)
            self.assertEqual(len(read_json(output)), len(lines))

    def test_run_gives_a_part_the_draft_vietnamese_of_the_lines_before_it(self):
        lines = self.film(27)
        bible = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "address": [], "fixes": []}
        fake = FakeCloud(bible, lambda n: f"Câu {n}.")
        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), \
                patch.dict(os.environ, {"DUB_SERIES_DIR": folder, "DUB_TRANSLATION_PROFILE": "auto",
                                        "DUB_CLOUD_PART_MINUTES": "10"}):
            source = Path(folder) / "asr.json"
            output = Path(folder) / "translation.json"
            write_json(source, lines)
            ct.run(source, output, client=fake)
            rows = read_json(output)
            self.assertEqual([r["vi"] for r in rows], [f"Câu {i + 1}." for i in range(len(lines))])
            normalised = ct.normalize_dialogue(lines)
            parts = ct.plan_even_parts(normalised, ct.plan_batches(normalised), 10)
            second = parts[1][0][0]
            requests = [u for _, u in fake.prompts if "Translate these lines" in u
                        and f"\n{second + 1}|" in u.split("Translate these lines", 1)[1]]
            self.assertTrue(requests)
            for user in requests:  # the 40 lines before the part, in Vietnamese
                earlier = user.split("Translate these lines")[0]
                self.assertIn(f") Câu {second}.", earlier)
                self.assertIn(f") Câu {second - ct.PART_TAIL_LINES + 1}.", earlier)
                self.assertNotIn(f") Câu {second - ct.PART_TAIL_LINES}.", earlier)
            tails = read_json(output.with_name(output.name + ".part-tails.json"))
            self.assertEqual(len(tails), ct.PART_TAIL_LINES * (len(parts) - 1))
            sent = len(fake.prompts)
            output.unlink()
            ct.run(source, output, client=fake)
            self.assertEqual(len(fake.prompts), sent)  # resumed from the checkpoint: no new request


class LongFilmPartsTests(unittest.TestCase):
    """Films over an hour are translated in parts of 30 to 60 minutes that run side by side."""

    @staticmethod
    def film(minutes):
        return [line(i * 3000, f"台词{i}", end=i * 3000 + 1500) for i in range(minutes * 20)]

    def test_short_films_are_not_split(self):
        for minutes in (10, 45, 60):
            lines = self.film(minutes)
            self.assertIsNone(ct.plan_segments(lines, ct.plan_batches(lines)))

    def test_parts_cover_the_film_in_order_and_none_is_shorter_than_half_an_hour(self):
        for minutes in (61, 75, 100, 119, 130, 395):
            lines = self.film(minutes)
            batches = ct.plan_batches(lines)
            parts = ct.plan_segments(lines, batches)
            self.assertEqual([b for part in parts for b in part], batches)
            for part in parts:
                seconds = (lines[part[-1][1] - 1]["end_ms"] - lines[part[0][0]]["start_ms"]) / 1000
                self.assertGreaterEqual(seconds, 1800, minutes)
                self.assertLess(seconds, 3600 + 300, minutes)  # 30 to 60 minutes, plus one batch

    def test_a_short_last_part_joins_the_one_before(self):
        lines = self.film(95)  # 33.6 min, then 28 left over: they join the second part
        parts = ct.plan_segments(lines, ct.plan_batches(lines))
        self.assertEqual(len(parts), 2)

    def test_parts_can_be_switched_off(self):
        lines = self.film(120)
        with patch.dict(os.environ, {"DUB_CLOUD_SEGMENT_SECONDS": "0"}):
            self.assertIsNone(ct.plan_segments(lines, ct.plan_batches(lines)))

    def test_run_translates_every_part_and_resumes_from_the_checkpoint(self):
        lines = self.film(100)
        bible = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "address": [], "fixes": []}
        fake = FakeCloud(bible, lambda n: f"Câu {n}.")
        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), \
                patch.dict(os.environ, {"DUB_SERIES_DIR": folder, "DUB_TRANSLATION_PROFILE": "auto"}):
            source = Path(folder) / "asr.json"
            output = Path(folder) / "translation.json"
            write_json(source, lines)
            ct.run(source, output, client=fake)
            rows = read_json(output)
            self.assertEqual([r["vi"] for r in rows], [f"Câu {i + 1}." for i in range(len(lines))])
            parts = ct.plan_segments(ct.normalize_dialogue(lines), ct.plan_batches(ct.normalize_dialogue(lines)))
            second = parts[1][0][0]
            # no request of the second part carries a Vietnamese line of the first part
            later = [u for _, u in fake.prompts if f"{second + 2}|" in u and "Translate these lines" in u]
            self.assertTrue(later)
            self.assertTrue(all("=> Câu 1." not in u for u in later))
            sent = len(fake.prompts)
            output.unlink()
            ct.run(source, output, client=fake)
            self.assertEqual(len(fake.prompts), sent)

    def test_a_part_reads_its_own_history_and_a_source_only_tail(self):
        lines = self.film(120)
        first = 1200
        done = {i: f"vi{i}" for i in range(first, 1250)}
        user = ct.batch_user(lines, 1250, 1300, done, {}, load_profile("co-trang"), first=first - ct.SEGMENT_TAIL)
        earlier = user.split("Translate these lines:")[0]
        self.assertNotIn(f"台词{first - ct.SEGMENT_TAIL - 1}\n", earlier)
        self.assertIn(f"台词{first - ct.SEGMENT_TAIL}", earlier)
        self.assertNotIn("vi1199", earlier)  # the tail of the part before is source only
        self.assertIn("vi1200", earlier)


class TranslateLoopRegressionTests(unittest.TestCase):
    """Root causes found by reading the first full round of the six gold clips (specs/001-dubbing-preview/translate-loop.md)."""

    def test_a_line_that_opens_on_a_figure_keeps_its_lowercase_word(self):
        profile = load_profile("co-trang")
        self.assertEqual(ct.finish_line(line(0, "98个人"), "98 người đều xếp trước ngươi", profile),
                         "98 người đều xếp trước ngươi")
        self.assertEqual(ct.finish_line(line(0, "好"), "“thôi đi”", profile), "“Thôi đi”")
        self.assertEqual(ct.finish_line(line(0, "好"), "thôi đi", profile), "Thôi đi")

    def test_a_voice_tag_never_stays_in_the_speaker_label(self):
        said = {}
        self.assertEqual(ct.parse_batch("5|[F]婶娘>二狗子|Cút đi", [4], said), {4: "Cút đi"})
        self.assertEqual(said, {4: "婶娘>二狗子"})
        said = {}
        ct.parse_batch("5|?[M]>张二苟|Dừng tay", [4], said)
        self.assertEqual(said, {4: "?>张二苟"})

    def test_one_tael_is_not_one_or_two(self):
        from postcheck_rules import ONE_TAEL, zh_numbers
        for zh in ("少一两都可能饿死人", "这么多地只要一两", "一两银子全打包给你"):
            self.assertTrue(ONE_TAEL.search(zh) or "银" in zh, zh)
        for zh in ("一两个人", "一两天后", "一两百人"):
            self.assertFalse(ONE_TAEL.search(zh), zh)
        self.assertEqual(zh_numbers("少一两都可能饿死人"), set())
        note = ct.quantity_note("少一两都可能饿死人", "Thiếu một hai lạng cũng có thể chết đói.")
        self.assertIn("one tael", note)
        self.assertEqual(ct.quantity_note("少一两都可能饿死人", "Thiếu một lạng cũng có thể chết đói."), "")
        # 一两 before a measure word stays an approximate count
        self.assertEqual(ct.quantity_note("过一两天就好", "Một hai ngày nữa là khỏi."), "")
        self.assertIn("một lượng", ct.DIALOGUE_SYSTEM)

    def test_the_summary_and_glossary_follow_the_apps_spelling_of_a_name(self):
        bible = {"summary": "A spider demoness named Châu Nhi (Little Five) loves him. Châu Nhi lives in a cave.",
                 "characters": [{"zh": "蛛儿", "vi": "Chu Nhi", "vi_cloud": "Châu Nhi", "vi_source": "hanviet"}],
                 "glossary": [{"zh": "蛛丝遁法", "vi": "Châu Ty Độn Pháp"},
                              {"zh": "蛛丝", "vi": "tơ nhện"},
                              {"zh": "珠宝", "vi": "Châu Bảo"}]}
        fixed = ct.reconcile_names(bible)
        self.assertNotIn("Châu Nhi", fixed["summary"])
        self.assertEqual(fixed["summary"].count("Chu Nhi"), 2)
        self.assertEqual([g["vi"] for g in fixed["glossary"]], ["Chu Ty Độn Pháp", "tơ nhện", "Châu Bảo"])
        self.assertEqual(ct.reconcile_names({"summary": "S", "characters": [], "glossary": []})["summary"], "S")

    def test_a_historical_pair_never_mixes_toi_with_nguoi(self):
        pairs = [{"pair": "小满 → 金蟾", "self_vi": "tôi", "other_vi": "ngươi"},
                 {"pair": "小满 → 翁记", "self_vi": "tôi", "other_vi": "ông chủ"},
                 {"pair": "羽山 → 张二苟", "self_vi": "ta", "other_vi": "đông gia"}]
        fixed = ct.historical_register({"relationships": pairs}, load_profile("tien-hiep"))["relationships"]
        self.assertEqual([r["self_vi"] for r in fixed], ["ta", "tôi", "ta"])
        modern = ct.historical_register({"relationships": pairs}, load_profile("hien-dai"))["relationships"]
        self.assertEqual([r["self_vi"] for r in modern], ["tôi", "tôi", "ta"])
        kept = ct._bible_update({"address": [{"speaker": "羽山", "listener": "张二苟", "self_vi": "ta",
                                               "other_vi": "đông gia"}]})
        self.assertEqual(kept["relationships"][0]["self_vi"], "tôi")  # ta + a servant's word for the boss becomes tôi

    def test_a_pair_keeps_its_self_word_through_the_film(self):
        pairs = ct.address_pairs({"relationships": [{"pair": "羽山 → 张二苟", "self_vi": "tôi", "other_vi": "đông gia"}]})
        self.assertTrue(ct.address_notes("Ta còn phải làm việc.", "羽山>张二苟", pairs))
        self.assertEqual(ct.address_notes("Tôi còn phải làm việc.", "羽山>张二苟", pairs), [])
        self.assertEqual(ct.address_notes("Chúng ta còn phải làm việc.", "羽山>张二苟", pairs), [])
        self.assertEqual(ct.address_notes("Làm việc thôi.", "羽山>张二苟", pairs), [])
        self.assertEqual(ct.address_notes("Ta còn phải làm việc.", "羽山>别人", pairs), [])
        # Thinking aloud: a speaker whose every pair says 'tôi' keeps it; one with mixed pairs is left alone.
        self.assertTrue(ct.address_notes("Ta còn phải làm việc.", "羽山>?", pairs))
        self.assertEqual(ct.address_notes("Tôi còn phải làm việc.", "羽山>?", pairs), [])
        mixed = {**pairs, ("羽山", "羽西"): {"self_vi": "ta", "other_vi": "nàng"}}
        self.assertEqual(ct.address_notes("Ta còn phải làm việc.", "羽山>?", mixed), [])
        self.assertEqual(ct.self_words("Hắn ta đi rồi, người ta nói thế"), set())


class LessonsTests(unittest.TestCase):
    def test_review_corrections_go_after_the_earlier_lines(self):
        lines = [{"start_ms": i * 1000, "end_ms": i * 1000 + 800, "zh": f"句{i}", "gender": "male"} for i in range(4)]
        done = {0: "Một.", 1: "Hai."}
        lessons = [("老五", "Lão Ngũ", "Chu Nhi")]
        user = ct.batch_user(lines, 2, 4, done, {}, load_profile("base"), lessons=lessons)
        self.assertLess(user.index("Earlier lines"), user.index("Corrections the review made"))
        self.assertIn("老五: Lão Ngũ → Chu Nhi", user)
        self.assertNotIn("Corrections the review made", ct.batch_user(lines, 2, 4, done, {}, load_profile("base")))


class VoiceHintTests(unittest.TestCase):
    """T091: DUB_CLOUD_VOICE_HINTS marks, in the review only, lines whose voice changes under one speaker label."""

    LINES = [line(0, "林动来了。"), line(2000, "好吧。"), line(4000, "走吧。")]
    BIBLE = {"summary": "", "characters": [], "glossary": [], "relationships": []}
    ANSWERS = {1: "Một.", 2: "Hai.", 3: "Ba."}

    def hints(self, folder, starts):
        path = Path(folder) / "hints.json"
        path.write_text(json.dumps({"voice_change": starts}), encoding="utf-8")
        return str(path)

    def test_off_by_default(self):
        with patch.dict(os.environ, {}):
            os.environ.pop("DUB_CLOUD_VOICE_HINTS", None)
            fake = FakeCloud({}, self.ANSWERS.get, review=lambda user: "2|丙>甲|Hai.")
            _, labels, stats = run_batch(fake, self.LINES, self.BIBLE)
            self.assertFalse(any("voice check" in u for _, u in fake.prompts))
            self.assertEqual(labels[1], "甲>乙")  # a label alone is not taken without a voice check
            self.assertNotIn("voice_checks", stats)

    def test_only_a_line_with_the_same_speaker_as_the_one_before_is_marked(self):
        labels = {0: "甲>乙", 1: "甲>乙", 2: "乙>甲"}
        self.assertEqual(ct.voice_suspects(self.LINES, 0, 3, labels, frozenset({0, 2000, 4000})), [1])
        self.assertEqual(ct.voice_suspects(self.LINES, 0, 3, {0: "?>乙", 1: "?>乙"}, frozenset({2000})), [])
        self.assertEqual(ct.voice_suspects(self.LINES, 0, 3, labels, frozenset()), [])

    def test_the_review_sees_the_mark_and_may_correct_the_label_alone(self):
        with TemporaryDirectory() as folder, patch.dict(
                os.environ, {"DUB_CLOUD_VOICE_HINTS": self.hints(folder, [2000])}):
            fake = FakeCloud({}, self.ANSWERS.get, review=lambda user: "2|丙>甲|Hai.\n3|丙>甲|Ba.")
            vi, labels, stats = run_batch(fake, self.LINES, self.BIBLE)
            review = next(u for _, u in fake.prompts if "Lines to review" in u)
            self.assertIn("voice check: sounds like another person than line 1", review)
            self.assertIn(ct.VOICE_REQUEST, review)
            self.assertEqual(vi[1], "Hai.")
            self.assertEqual((labels[1], labels[2]), ("丙>甲", "甲>乙"))  # only the pair that was marked
            self.assertEqual((stats["voice_checks"], stats["voice_relabels"]), (1, 1))

    def test_a_missing_file_is_an_error_not_a_silent_off(self):
        with patch.dict(os.environ, {"DUB_CLOUD_VOICE_HINTS": "no-such-file.json"}):
            with self.assertRaises(ct.CloudError):
                ct.voice_hints()


class VoiceIdTests(unittest.TestCase):
    """T092: DUB_CLOUD_VOICE_IDS writes on each row being translated which other rows are said by the same voice."""

    LINES = [line(0, "不必客气。"), line(2000, "消息有了。"), line(4000, "我只差一株。"), line(6000, "嗯。")]
    ANSWERS = {1: "Một.", 2: "Hai.", 3: "Ba.", 4: "Bốn."}
    # Lines 0 and 2 are one voice, line 1 another; line 3 is too short to have an embedding.
    VOICES = [(1.0, 0.0), (0.0, 1.0), (0.9, 0.1), (0.0, 0.0)]

    def voices(self, folder, starts=(0, 2000, 4000, 6000)):
        import numpy as np
        path = Path(folder) / "voices.npz"
        np.savez(path, start_ms=np.array(starts), embs=np.array(self.VOICES, dtype=np.float32),
                 ok=np.array([True, True, True, False]))
        return str(path)

    def test_off_by_default(self):
        with patch.dict(os.environ, {}):
            os.environ.pop("DUB_CLOUD_VOICE_IDS", None)
            fake = FakeCloud({}, self.ANSWERS.get)
            _, _, stats = run_batch(fake, self.LINES)
            self.assertFalse(any("[voice " in u or "[voice " in s for s, u in fake.prompts))
            self.assertNotIn("voice_tagged", stats)

    def test_the_rows_of_the_block_carry_a_letter_per_voice(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, {"DUB_CLOUD_VOICE_IDS": self.voices(folder)}):
            fake = FakeCloud({}, self.ANSWERS.get)
            _, _, stats = run_batch(fake, self.LINES)
            system, draft = fake.prompts[0]
            self.assertIn(ct.VOICE_ID_RULE, system)
            self.assertIn("1|[voice A][M]", draft)
            self.assertIn("2|[voice B][M]", draft)
            self.assertIn("3|[voice A][M]", draft)
            self.assertIn("\n4|[M]", draft)  # no embedding, no letter
            review = next(u for _, u in fake.prompts if "Lines to review" in u)
            self.assertIn("3|[voice A][M]", review)
            self.assertEqual(stats["voice_tagged"], 3)

    def test_lines_of_other_blocks_carry_no_letter(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, {"DUB_CLOUD_VOICE_IDS": self.voices(folder)}):
            fake = FakeCloud({}, self.ANSWERS.get)
            run_batch(fake, self.LINES, start=2, end=3)
            draft = fake.prompts[0][1]
            self.assertIn("3|[voice A][M]", draft)
            self.assertNotIn("1|[voice", draft)
            self.assertNotIn("4|[voice", draft)

    def test_context_lines_of_the_same_block_keep_their_letter(self):
        """A block asked for in two halves: the second half sees which earlier lines share a voice with its own."""
        lines = [dict(row) for row in self.LINES]
        letters = {0: "A", 1: "B", 2: "A"}
        bible = {"summary": "", "characters": [], "glossary": [], "relationships": []}
        done, profile = {0: "Một.", 1: "Hai."}, load_profile("base")
        for text in (ct.batch_user(lines, 2, 4, done, bible, profile, voices=letters),
                     ct.review_user(lines, 2, 4, {**done, 2: "Ba.", 3: "Bốn."}, bible, profile, {}, {}, voices=letters)):
            self.assertIn("1|[voice A][M]", text)
            self.assertIn("2|[voice B][M]", text)
            self.assertIn("3|[voice A][M]", text)

    def test_voices_are_joined_by_their_average_distance(self):
        import numpy as np
        unit = lambda angle: np.array([np.cos(np.radians(angle)), np.sin(np.radians(angle))])
        lines = [line(i * 2000, "走吧。") for i in range(4)]
        # 0° and 50° join (distance 0.36); 100° is 0.36 from 50° but 1.17 from 0°, 0.77 on average: its own voice.
        embeddings = {0: unit(0), 2000: unit(50), 4000: unit(100), 6000: unit(100)}
        self.assertEqual(ct.voice_letters(lines, 0, 4, embeddings), {0: "A", 1: "A", 2: "B", 3: "B"})
        self.assertEqual(ct.voice_letters(lines, 0, 4, {}), {})

    def test_a_tag_the_model_copies_never_reaches_the_line(self):
        speakers = {}
        found = ct.parse_batch("1|甲>乙|[voice A] Đi thôi.\n2|[voice B][M] Được.", [0, 1], speakers)
        self.assertEqual(found, {0: "Đi thôi.", 1: "Được."})

    def test_a_tag_in_any_form_or_place_is_removed(self):
        speakers = {}
        found = ct.parse_batch("1|甲>乙|Đi. [voice A]\n2|甲>乙|[Voice B] Đi.\n3|［voice A］ Đi.\n4|[voice A]: Đi.\n"
                               "5|voice A>乙|Đi.\n6|(voice A) 甲>乙|Đi.", list(range(6)), speakers)
        self.assertEqual([found[i] for i in range(6)], ["Đi."] * 6)
        self.assertEqual((speakers[0], speakers[4], speakers[5]), ("甲>乙", "?>乙", "甲>乙"))

    def test_a_missing_or_broken_file_is_an_error_not_a_silent_off(self):
        with TemporaryDirectory() as folder:
            broken = Path(folder) / "broken.npz"
            broken.write_bytes(b"")
            for path in ("no-such-file.npz", str(broken)):
                with patch.dict(os.environ, {"DUB_CLOUD_VOICE_IDS": path}), self.assertRaises(ct.CloudError):
                    ct.voice_embeddings()

    def test_a_file_of_another_film_is_refused(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ, {"DUB_CLOUD_VOICE_IDS": self.voices(folder)}):
            ct.check_voice_file(self.LINES)  # every line is in it, also the one too short for a voice
            # Another film: some start times happen to match.
            other = [line(start, "走吧。") for start in (0, 2000, 4100, 6100)]
            with self.assertRaises(ct.CloudError):
                ct.check_voice_file(other)


class NicknameTests(unittest.TestCase):
    def test_explicit_nickname_is_preserved(self):
        profile = load_profile("tien-hiep")
        bible = {"characters": [{"zh": "王长生", "vi": "Vương Trường Sinh", "aliases": ["老王"]}]}
        self.assertEqual(ct.unify_nicknames("大家都叫我老王", "Ai cũng gọi ta là Lão Vương.", bible, profile),
                         "Ai cũng gọi ta là Lão Vương.")

    def test_a_nickname_is_written_with_the_characters_name(self):
        profile = load_profile("tien-hiep")
        bible = {"characters": [{"zh": "蛛儿", "vi": "Chu Nhi", "aliases": ["小五", "老五"]}]}
        self.assertEqual(ct.unify_nicknames("老五你疯了", "Lão Ngũ, muội điên rồi!", bible, profile), "Chu Nhi, muội điên rồi!")
        self.assertEqual(ct.unify_nicknames("小五真有本事", "tiểu ngũ thật có bản lĩnh", bible, profile), "Chu Nhi thật có bản lĩnh")
        # The name itself in the line, or a nickname nobody listed, is left alone.
        self.assertEqual(ct.unify_nicknames("蛛儿老五", "Lão Ngũ", bible, profile), "Lão Ngũ")
        self.assertEqual(ct.unify_nicknames("老六你疯了", "Lão Lục, muội điên rồi!", bible, profile), "Lão Lục, muội điên rồi!")


class QuestionAndAddressTests(unittest.TestCase):
    def test_hypothetical_followed_by_rejection_signals_implicit_question(self):
        rows = [
            line(0, "要是路全让大水冲毁了。", end=1900),
            line(2000, "骑马也能过去。", end=3200),
            line(3700, "冲毁成这样。", end=4500),
            line(4600, "犯不着白费力气。", end=6200),
        ]
        turns = {0: "甲>乙", 1: "甲>乙", 2: "乙>甲", 3: "乙>甲"}
        self.assertTrue(ct.contextual_question_missing(rows, 1, "Cưỡi ngựa vẫn qua được.", turns))
        self.assertFalse(ct.contextual_question_missing(rows, 1, "Cưỡi ngựa vẫn qua được sao?", turns))
        self.assertFalse(ct.contextual_question_missing(rows, 1, "Cưỡi ngựa vẫn qua được.",
                                                       dict.fromkeys(turns, "甲>乙")))
        neutral = [*rows[:3], {**rows[3], "zh": "那就骑马吧。"}]
        self.assertFalse(ct.contextual_question_missing(neutral, 1, "Cưỡi ngựa vẫn qua được.", turns))

    def test_explicit_question_lost_in_translation(self):
        row = line(0, "伤得这样重也能治吗？")
        self.assertTrue(any("asks a question" in p for p in ct.line_problems(row, "Nặng vậy cũng chữa được.", {})))
        self.assertFalse(any("asks a question" in p for p in ct.line_problems(row, "Nặng vậy cũng chữa được sao?", {})))
        self.assertFalse(any("asks a question" in p for p in ct.line_problems(
            line(0, "伤得这样重也能治。"), "Nặng vậy cũng chữa được.", {})))
        self.assertFalse(any("asks a question" in p for p in ct.line_problems(
            line(0, "是啊？"), "Đúng vậy!", {})))
        self.assertFalse(any("asks a question" in p for p in ct.line_problems(
            line(0, "让她休息一天好吗？"), "Xin cho cô ấy nghỉ một ngày.", {})))

    def test_sibling_pair_uses_speaker_identity(self):
        bible = {
            "characters": [{"zh": "阿明", "gender": "male"}, {"zh": "阿莲", "gender": "female"}],
            "relationships": [
                {"pair": f"{speaker} → 大姐", "self_vi": "muội", "other_vi": "tỷ"}
                for speaker in ("阿明", "阿莲", "小秋")
            ],
        }
        pairs = ct.address_pairs(bible)
        self.assertEqual(pairs["阿明", "大姐"]["self_vi"], "đệ")
        self.assertEqual(pairs["阿莲", "大姐"]["self_vi"], "muội")
        self.assertEqual(pairs["小秋", "大姐"]["self_vi"], "muội")
        self.assertEqual(bible["relationships"][0]["self_vi"], "muội")
        system = ct.dialogue_system(bible, load_profile("tien-hiep"))
        self.assertIn("阿明 → 大姐: self 'đệ'", system)
        self.assertIn("阿莲 → 大姐: self 'muội'", system)
        parsed = ct._bible_update({"characters": bible["characters"], "address": [
            {"speaker": "阿明", "listener": "大姐", "self_vi": "ta", "other_vi": "tỷ"}
        ]})
        self.assertEqual(parsed["relationships"][0]["self_vi"], "đệ")


class ReadingBudgetTests(unittest.TestCase):
    LINES = [
        {"start_ms": 1000, "end_ms": 2000, "zh": "你好", "gender": "male"},
        {"start_ms": 2200, "end_ms": 3000, "zh": "再见", "gender": "female"},
        {"start_ms": 9000, "end_ms": 10000, "zh": "走吧", "gender": "male"},
    ]

    def test_slot_follows_the_exporters_fit_rule(self):
        # Tail of 0.65 s, cut at the next card, never before the previous voice ended.
        self.assertEqual([round(s, 2) for s in ct.reading_slots(self.LINES)], [1.2, 1.45, 1.65])

    def test_last_slot_does_not_budget_beyond_the_video(self):
        slots = ct.reading_slots(self.LINES, self.LINES[-1]["end_ms"])
        self.assertEqual([round(s, 2) for s in slots], [1.2, 1.45, 1.0])
        self.assertLess(ct.syllable_budget(slots[-1]), ct.syllable_budget(ct.reading_slots(self.LINES)[-1]))

    def test_clipped_ocr_fragment_does_not_support_an_invented_count(self):
        line = {**self.LINES[0], "zh": "应四", "subtitle_primary": "ocr"}
        check = lambda row, vi: any("invent a count" in issue for issue in ct.line_problems(row, vi, {}))
        self.assertTrue(check(line, "Bốn người."))
        self.assertTrue(check(line, "Còn bốn."))
        self.assertTrue(check({**line, "subtitle_retry": "死。"}, "Còn bốn."))
        self.assertFalse(check({**line, "subtitle_retry": "4"}, "Còn bốn."))
        self.assertTrue(check({**line, "subtitle_asr": ["十四个人"]}, "Bốn người."))
        self.assertEqual(ct.guard_unclear_dialogue({**line, "subtitle_retry": "死。"}, "Còn bốn."), "…")
        self.assertEqual(ct.guard_unclear_dialogue({**line, "subtitle_retry": "死。"}, "Đi thôi."), "…")
        self.assertEqual(ct.guard_unclear_dialogue({**line, "subtitle_retry": "4"}, "Còn bốn."), "Còn bốn.")
        self.assertEqual(ct.finish_line(line, "Còn bốn.", load_profile("co-trang")), "…")
        self.assertEqual(ct.finish_line({**line, "zh": "我"}, "Thuộc hạ...", load_profile("co-trang")), "Tôi…")
        self.assertEqual(ct.finish_line({**line, "zh": "属下"}, "Thuộc hạ...", load_profile("co-trang")), "Thuộc hạ...")
        self.assertFalse(check(line, "Hừ."))
        self.assertFalse(check({**line, "subtitle_asr": ["应有四人"]}, "Bốn người."))
        self.assertFalse(check({**line, "zh": "四个人"}, "Bốn người."))
        self.assertFalse(check({**line, "zh": "三人"}, "Ba người."))

    def test_budget_grows_with_the_slot_and_never_drops_below_two(self):
        self.assertEqual(ct.syllable_budget(0.1), 2)
        self.assertLess(ct.syllable_budget(1.2), ct.syllable_budget(2.4))
        self.assertEqual(ct.syllable_budget(1.65), 8)

    def test_budget_is_on_by_default_and_can_be_switched_off(self):
        line = {**self.LINES[0], "budget": 5}
        self.assertNotIn("≤", ct.source_row(0, self.LINES[0]))  # a line without a budget has no tag
        self.assertIn("[1.0s][≤5] 你好", ct.source_row(0, line))
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("DUB_CLOUD_BUDGET", None)
            self.assertTrue(ct.budget_enabled())
            self.assertIn("[≤N]", ct.dialogue_system({}, load_profile("base")))
        with patch.dict(os.environ, {"DUB_CLOUD_BUDGET": "0"}):
            self.assertFalse(ct.budget_enabled())
            self.assertNotIn("[≤N]", ct.dialogue_system({}, load_profile("base")))

    def test_answer_that_echoes_the_budget_tag_is_cleaned(self):
        self.assertEqual(ct.parse_batch("1|甲>乙|[M][1.0s][≤5] Xin chào", [0]), {0: "Xin chào"})

    def test_over_budget_line_goes_back_with_its_budget(self):
        line = {**self.LINES[0], "budget": 4}
        problems = ct.line_problems(line, "Xin chào các vị huynh đệ tỷ muội ở đây", {})
        self.assertTrue(any("room for 4" in p for p in problems))
        self.assertFalse(any("room for" in p for p in ct.line_problems(line, "Xin chào các vị", {})))


class ForeignNameTests(unittest.TestCase):
    BIBLE = {"characters": [
        {"zh": "汤姆", "vi": "Tom", "gender": "male", "foreign": True},
        {"zh": "张伟", "vi": "Trương Vĩ", "gender": "male"},
        {"zh": "海伦", "vi": "Hải Luân", "gender": "female", "foreign": True},  # not Latin: rejected
    ]}
    LINES = [{"start_ms": 0, "end_ms": 1000, "zh": "汤姆和张伟和海伦", "gender": "male"}]

    def test_modern_profile_keeps_the_latin_name_and_the_app_does_not_rebuild_it(self):
        final = ct.finalize(self.BIBLE, self.LINES, load_profile("hien-dai"), [])
        names = {c["zh"]: c["vi"] for c in final["characters"]}
        self.assertEqual(names["汤姆"], "Tom")
        self.assertEqual(names["张伟"], "Trương Vĩ")
        helen = next(c for c in final["characters"] if c["zh"] == "海伦")  # flagged but not Latin: flag dropped
        self.assertNotIn("foreign", helen)
        self.assertNotEqual(helen.get("vi_source"), "foreign")
        self.assertEqual(next(c for c in final["characters"] if c["zh"] == "汤姆")["vi_source"], "foreign")

    def test_other_profiles_still_write_the_hanviet_name(self):
        for profile_id in ("co-trang", "tien-hiep", "xuyen-khong", "base"):
            final = ct.finalize(self.BIBLE, self.LINES, load_profile(profile_id), [])
            tom = next(c for c in final["characters"] if c["zh"] == "汤姆")
            self.assertNotEqual(tom["vi"], "Tom", profile_id)
            self.assertNotIn("foreign", tom)

    def test_other_profiles_rebuild_a_dotted_latin_name_and_modern_accepts_accents(self):
        bible = {"characters": [{"zh": "汤姆·史密斯", "vi": "Tom Smith", "gender": "male", "foreign": True},
                                {"zh": "何塞", "vi": "José", "gender": "male", "foreign": True}]}
        lines = [{"start_ms": 0, "end_ms": 1000, "zh": "汤姆·史密斯和何塞", "gender": "male"}]
        for profile_id in ("co-trang", "tien-hiep", "xuyen-khong", "base"):
            final = ct.finalize(bible, lines, load_profile(profile_id), [])
            for item in final["characters"]:
                self.assertNotRegex(item["vi"], r"^[A-Za-zÀ-ɏ .]+$", (profile_id, item))
                self.assertNotIn("foreign", item)
        modern = {c["zh"]: c for c in ct.finalize(bible, lines, load_profile("hien-dai"), [])["characters"]}
        self.assertEqual(modern["何塞"]["vi"], "José")
        self.assertEqual(modern["汤姆·史密斯"]["vi"], "Tom Smith")

    def test_merge_keeps_the_flag_and_the_modern_prompt_allows_latin_names(self):
        from refine import merge_bible
        merged = merge_bible({}, {"characters": self.BIBLE["characters"]})
        self.assertTrue(next(c for c in merged["characters"] if c["zh"] == "汤姆")["foreign"])
        self.assertIn("Latin", " ".join(load_profile("hien-dai").prompt_rules))
        self.assertNotIn("Latin", " ".join(load_profile("co-trang").prompt_rules))


class BlockGroupTests(unittest.TestCase):
    """T085: block groups of a long film (explicit DUB_CLOUD_PART_GROUPS), capped by lines per group."""

    @staticmethod
    def film(blocks, size=75):
        lines = [{"start_ms": i * 3000, "end_ms": i * 3000 + 2000} for i in range(blocks * size)]
        return lines, [(b * size, (b + 1) * size) for b in range(blocks)]

    def run_plan(self, blocks, env, concurrent=8, size=75):
        lines, batches = self.film(blocks, size)
        with mock.patch.dict(os.environ, env, clear=False):
            return ct.plan_parallel_parts(lines, batches, concurrent), batches

    def test_groups_are_equal_and_cover_all_blocks(self):
        (parts, drafted), batches = self.run_plan(48, {"DUB_CLOUD_PART_GROUPS": "6"})
        self.assertTrue(drafted)
        self.assertEqual(len(parts), 6)
        self.assertEqual([b for part in parts for b in part], batches)
        self.assertEqual({len(part) for part in parts}, {8})

    def test_long_film_gets_block_groups_unless_segments_are_asked_for(self):
        env = {k: v for k, v in os.environ.items() if k not in ("DUB_CLOUD_PART_GROUPS", "DUB_CLOUD_LONG_SEGMENTS")}
        lines, batches = self.film(48)  # 3600 lines, 180 minutes
        with mock.patch.dict(os.environ, env, clear=True):
            parts, drafted = ct.plan_parallel_parts(lines, batches, 8)
        self.assertTrue(drafted)
        self.assertEqual(len(parts), 6)  # round(48 / 3) = 16 -> 6, and 6 groups of 600 lines are under the cap
        with mock.patch.dict(os.environ, {**env, "DUB_CLOUD_LONG_SEGMENTS": "1"}, clear=True):
            parts, drafted = ct.plan_parallel_parts(lines, batches, 8)
        self.assertFalse(drafted)
        self.assertGreater(len(parts), 1)

    def test_review_rules_are_on_by_default(self):
        with mock.patch.dict(os.environ, {"DUB_CLOUD_REVIEW_RULES": ""}):
            self.assertTrue(ct.review_rules_enabled())
        with mock.patch.dict(os.environ, {"DUB_CLOUD_REVIEW_RULES": "0"}):
            self.assertFalse(ct.review_rules_enabled())

    def test_group_cap_raises_the_count(self):
        # 3600 lines at 800 per group need 5 groups even when 2 are asked for.
        (parts, _), _ = self.run_plan(48, {"DUB_CLOUD_PART_GROUPS": "2", "DUB_CLOUD_GROUP_MAX_LINES": "800"})
        self.assertEqual(len(parts), 5)
        self.assertTrue(all(sum(b[1] - b[0] for b in part) <= 800 for part in parts))

    def test_no_cap_and_zero_groups(self):
        (parts, _), _ = self.run_plan(48, {"DUB_CLOUD_PART_GROUPS": "2", "DUB_CLOUD_GROUP_MAX_LINES": "0"})
        self.assertEqual(len(parts), 2)
        (parts, drafted), _ = self.run_plan(48, {"DUB_CLOUD_PART_GROUPS": "0"})
        self.assertIsNone(parts)
        self.assertFalse(drafted)

    def test_groups_follow_concurrency_but_keep_the_line_cap(self):
        # 24 blocks of 75 lines = 1800 lines: 3 requests allowed gives 3 groups of 600 (under the 800 cap).
        (parts, _), _ = self.run_plan(24, {"DUB_CLOUD_PART_GROUPS": "6"}, concurrent=3)
        self.assertEqual(len(parts), 3)
        # 3600 lines with 3 requests: the cap needs 5 groups of 720 lines, not 3 of 1200 (E6 found 1 250-line groups).
        (parts, _), _ = self.run_plan(48, {"DUB_CLOUD_PART_GROUPS": "6", "DUB_CLOUD_GROUP_MAX_LINES": "800"}, concurrent=3)
        self.assertEqual(len(parts), 5)
        self.assertTrue(all(sum(b[1] - b[0] for b in part) <= 800 for part in parts))

    def test_every_group_keeps_two_blocks(self):
        self.assertIsNone(ct.plan_block_groups([(0, 80)], 2))
        self.assertIsNone(ct.plan_block_groups([(0, 80), (80, 160), (160, 240)], 2))
        groups = ct.plan_block_groups([(i * 80, i * 80 + 80) for i in range(4)], 2)
        self.assertEqual([len(g) for g in groups], [2, 2])



class NameEvidenceRegressionTests(unittest.TestCase):
    """T109: a learned misread fix must not rename one cast member into another, and a nickname the ASR keeps
    mishearing is joined to its character from the film's own text (no film-specific names in the code path)."""

    CHARS = [
        {"zh": "司马懿", "vi": "Tư Mã Ý", "aliases": ["懿阁"]},
        {"zh": "司马义", "vi": "Tư Mã Nghĩa"},
        {"zh": "钟永伯", "vi": "Chung Vĩnh Bá"},
    ]

    def test_fix_between_two_cast_members_is_dropped_when_wrong_is_the_common_form(self):
        text = "司马懿来了\n司马懿说话\n司马懿走了\n司马义一次"
        fixes = [{"wrong": "司马懿", "right": "司马义"}]
        self.assertEqual(ct.drop_contradicted_fixes(fixes, self.CHARS, text), [])

    def test_fix_is_kept_when_wrong_is_rare_or_not_a_cast_member(self):
        text = "钟永伯来了\n钟永伯说话\n钟永博一次"
        chars = self.CHARS + [{"zh": "钟永博", "vi": "x"}]
        fixes = [{"wrong": "钟永博", "right": "钟永伯"}, {"wrong": "沈娘", "right": "婶娘"}]
        self.assertEqual(ct.drop_contradicted_fixes(fixes, chars, text), fixes)

    def test_nickname_misspellings_join_the_character(self):
        text = "一哥来了\n义哥走了\n一格在\n一个人\n一哥好"
        fixes, aliases = ct.derive_nickname_fixes(self.CHARS, text)
        self.assertEqual({f["wrong"] for f in fixes}, {"一哥", "义哥", "一格"})
        self.assertTrue(all(f["right"] == "懿哥" for f in fixes))
        self.assertEqual(aliases, {"司马懿": "懿哥"})

    def test_rare_or_known_strings_are_not_nicknames(self):
        fixes, _ = ct.derive_nickname_fixes(self.CHARS, "一哥来了\n一个人\n大哥好\n钟哥好")
        self.assertEqual(fixes, [])
        known = [{"zh": "司马懿", "aliases": ["懿阁", "一哥"]}]
        fixes, _ = ct.derive_nickname_fixes(known, "一哥来了\n一哥走了")
        self.assertEqual(fixes, [])

    def test_repair_name_evidence_end_to_end_keeps_the_correct_name_and_fixes_the_nickname(self):
        bible = {"characters": self.CHARS, "homophone_fixes": [{"wrong": "司马懿", "right": "司马义"}]}
        text = "司马懿来了\n司马懿说话\n一哥来了\n义哥走了"
        new_bible, trusted = ct.repair_name_evidence(bible, text)
        self.assertEqual(new_bible["homophone_fixes"], [])
        self.assertIn("懿哥", new_bible["characters"][0]["aliases"])
        lines = [{"start_ms": 0, "end_ms": 1, "zh": "司马懿来了"}, {"start_ms": 2, "end_ms": 3, "zh": "一哥走了"}]
        fixed = ct.apply_fixes(lines, new_bible["homophone_fixes"], trusted)
        self.assertEqual([ct.mandarin(x) for x in fixed], ["司马懿来了", "懿哥走了"])

if __name__ == "__main__":
    unittest.main()


class VisionSpeakerTests(unittest.TestCase):
    """T093: speaker labels from video frames (DUB_CLOUD_VISION), shown to the translation as [seen 甲>乙]."""

    def test_parse_keeps_block_lines_and_confidence(self):
        import vision_speakers as vs
        found = vs.parse("3|胡堂主>张二狗|h\n4|张二狗＞胡堂主|M extra\n9|甲>乙|h\n5|?>?|l\n3|甲>乙|h", 2, 6)
        self.assertEqual(found, {2: ("胡堂主>张二狗", "h"), 3: ("张二狗>胡堂主", "m"), 4: ("?>?", "l")})
        self.assertEqual(vs.seen_tags(found), {2: "胡堂主>张二狗", 3: "张二狗>胡堂主"})  # l and ? are not shown

    def test_confirmed_portrait_is_sent_with_its_exact_name_in_text(self):
        import vision_speakers as vs

        with TemporaryDirectory() as folder:
            root = Path(folder)
            face = root / "confirmed.jpg"
            face.write_bytes(b"confirmed jpeg")
            row = line(0, "你来了。")
            (root / vs.frame_name(row)).write_bytes(b"dialogue jpeg")
            parts = vs.block_content([row], 0, 1, root, {}, "openai", ct.mandarin,
                                     confirmed_portraits=[("周行", face)])
            self.assertIn("User-confirmed portrait of 周行.", parts[1]["text"])
            self.assertEqual([part for part in parts if part["type"] == "image_url"],
                             [vs._image(face, "openai"), vs._image(root / vs.frame_name(row), "openai")])

    def test_self_introduction_reference_is_carried_across_a_gap_within_its_lookback(self):
        import vision_speakers as vs

        lines = [line(i * 1800, "继续说吧。") for i in range(12)]
        lines[1]["zh"] = "我迷路了。"
        lines[2]["zh"] = "我叫林安。"
        lines[5]["zh"] = "他叫赵明。"
        bible = {"summary": "Unverified affiliations", "characters": [{"zh": "林安", "role": "nomad"}, {"zh": "赵明"}]}
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for row in lines:
                (root / vs.frame_name(row)).write_bytes(b"dialogue jpeg")
            def prompt():
                refs = vs.visual_references(lines, 10, 12, bible, ct.mandarin)
                return [part["text"] for part in vs.block_content(lines, 10, 12, root, bible, "openai", ct.mandarin, references=refs)
                        if part["type"] == "text"]

            self.assertEqual(vs.visual_references(lines, 10, 12, bible, ct.mandarin), {1: ("林安", None)})
            self.assertTrue(any("reference lines 2" in part for part in prompt()))
            self.assertNotIn("Unverified affiliations", prompt()[0])
            self.assertNotIn("nomad", prompt()[0])
            lines[10]["start_ms"] = lines[2]["start_ms"] + vs.IDENTITY_LOOKBACK_MS + 1
            lines[10]["end_ms"] = lines[10]["start_ms"] + 1000
            lines[11]["start_ms"] = lines[10]["end_ms"] + 200
            lines[11]["end_ms"] = lines[11]["start_ms"] + 1000
            for row in lines[10:]:
                (root / vs.frame_name(row)).write_bytes(b"dialogue jpeg")
            self.assertFalse(any("reference lines 2" in part for part in prompt()))
            self.assertIn("Unverified affiliations", prompt()[0])

    def test_visual_roles_require_high_confidence_on_both_sides_of_a_scene_gap(self):
        import vision_speakers as vs

        rows = [line(0, "我迷路了。"), line(2000, "我叫林安。"), line(4000, "你是哪里人？"), line(20000, "进来吧。")]
        labels = vs.parse("1|黑衣男子>猎人|h\n3|猎人>黑衣男子|h\n4|黑衣男子>首领|m", 2, 4, extra={0})
        refs = {0: ("林安", None)}
        self.assertEqual(vs._resolve_visual_roles(rows, labels, refs, {"林安", "首领"}, 2, 4),
                         {2: ("猎人>林安", "h"), 3: ("黑衣男子>?", "m")})
        labels[3] = ("黑衣男子>首领", "h")
        self.assertEqual(vs._resolve_visual_roles(rows, labels, refs, {"林安", "首领"}, 2, 4)[3],
                         ("林安>?", "h"))

    def test_shared_costume_preserves_anonymous_speaker_but_never_a_self_match(self):
        import vision_speakers as vs

        rows = [line(i * 1600, "走吧。") for i in range(4)]
        raw = "1|黑衣男子>猎人|h\n2|猎人>猎人|h\n3|黑衣男子>黑衣男子|h\n4|林安>林安|h"
        parsed = vs.parse(raw, 0, 4, visual_roles=True)
        self.assertEqual(vs._resolve_visual_roles(rows, parsed, {0: ("林安", None)}, {"林安"}, 0, 4),
                         {0: ("林安>猎人", "h"), 1: ("猎人>?", "m")})
        self.assertEqual(vs.parse(raw, 0, 4), {0: ("黑衣男子>猎人", "h")})

    def test_spoken_identity_overrides_conflicting_vision_name_without_making_it_high_confidence(self):
        names = {"林安": {"zh": "林安"}, "赵明": {"zh": "赵明"}}
        row = line(0, "我叫林安。")
        self.assertEqual(ct.vision_speakers.introduced_name(ct.mandarin(row), names), "林安")
        self.assertEqual(ct.sanitize_seen([row], {0: "赵明>林安"}, {"characters": list(names.values())}), {})

    def test_cutaway_can_use_preceding_first_person_reply_as_visual_reference(self):
        import vision_speakers as vs

        rows = [line(0, "路上，我迷路了。"), line(1500, "我叫林安。")]
        self.assertEqual(vs._intro_reply(rows, 1, ct.mandarin), 0)
        rows[0]["zh"] = "她说：“我迷路了。”"
        self.assertIsNone(vs._intro_reply(rows, 1, ct.mandarin))
        rows[0]["zh"] = "我是赵明。"
        self.assertIsNone(vs._intro_reply(rows, 1, ct.mandarin))

    def test_a_report_cannot_assign_the_quoted_person_as_current_speaker(self):
        bible = {"characters": [{"zh": "师父", "vi": "Sư phụ"}]}
        rows = [line(0, "师父说今晚要下雨。"), line(3000, "师父说，“今晚要下雨。”")]
        self.assertEqual(ct.sanitize_seen(rows, {0: "师父>弟子", 1: "师父>弟子"}, bible), {1: "师父>弟子"})

    def test_an_arrival_announcement_is_not_labeled_as_its_subject(self):
        bible = {"characters": [{"zh": "欧阳明"}, {"zh": "张秀"}]}
        labels = {0: "欧阳明>张秀"}
        row = line(0, "欧阳大人来了。")
        self.assertEqual(ct.sanitize_seen([row], labels, bible), {})
        self.assertTrue(ct.speaker_notes(row, labels[0], ct.characters_by_name(bible)))
        bible["characters"].append({"zh": "欧阳月"})
        self.assertEqual(ct.sanitize_seen([row], labels, bible), labels)
        self.assertEqual(ct.sanitize_seen([line(0, "我来了。")], labels, bible), labels)

    def test_arrival_followed_by_first_person_account_supplies_a_later_reference(self):
        vs = ct.vision_speakers
        bible = {"characters": [{"zh": "欧阳明"}]}
        lines = [line(i * 1200, source) for i, source in enumerate((
            "城里出事了。", "后来我们先撤退。", "欧阳大人来了。", "我在城里收到消息。", "便赶过来了。"))]
        refs = vs.visual_references(lines, 0, 2, bible, ct.mandarin)
        self.assertEqual(refs, {3: ("欧阳明", 3)})
        roles = vs.parse("1|戴帽男子>白衣男子|h\n2|戴帽男子>青年|h\n4|白衣男子>青年|h", 0, 2, extra=refs)
        self.assertEqual(vs._resolve_visual_roles(lines, roles, refs, {"欧阳明"}, 0, 2),
                         {0: ("戴帽男子>白衣男子", "h"), 1: ("戴帽男子>青年", "h")})
        lines[1]["end_ms"] = lines[2]["start_ms"] - ct.SCENE_GAP_MS - 1
        self.assertEqual(vs.visual_references(lines, 0, 2, bible, ct.mandarin), {})

    def test_anonymous_male_visual_role_cannot_override_a_confident_female_voice(self):
        row = {**line(0, "什么事？"), "gender": "female", "gender_confidence": 0.97}
        labels = {0: "兽皮男子>黑衣男子"}
        self.assertEqual(ct.sanitize_seen([row], labels, {}), {})
        self.assertTrue(ct.speaker_notes(row, labels[0], {}))
        self.assertEqual(ct.sanitize_seen([{**row, "gender_confidence": 0.7}], labels, {}), labels)
        broad_role = {0: "少女>厨师"}
        self.assertEqual(ct.sanitize_seen([{**row, "gender": "male"}], broad_role, {}), broad_role)

    def test_final_labels_keep_explicit_self_introduction_even_when_chat_is_wrong(self):
        bible = {"characters": [{"zh": "林安", "vi": "Lâm An"}, {"zh": "甲", "vi": "Giáp"}]}
        _, labels, _ = run_batch(FakeCloud({}, lambda _: "Tôi tên là Lâm An."), [line(0, "我叫林安。")], bible)
        self.assertEqual(labels, {0: "林安>乙"})

    def test_seen_tag_in_row_and_stripped_from_answer(self):
        row = ct.source_row(0, {**line(0, "我已经凑齐4种"), "seen": "胡堂主>张二狗"})
        self.assertTrue(row.startswith("1|[seen 胡堂主>张二狗][M]"))
        speakers = {}
        found = ct.parse_batch("1|[seen 胡堂主>张二狗] 胡堂主>张二狗|Ta đã gom đủ bốn loại.", [0], speakers)
        self.assertEqual(found, {0: "Ta đã gom đủ bốn loại."})
        self.assertEqual(speakers, {0: "胡堂主>张二狗"})

    def test_rule_only_when_enabled(self):
        profile = load_profile("tien-hiep")
        bible = {"summary": "S", "relationships": [], "characters": [], "glossary": []}
        with patch.dict(os.environ, {"DUB_CLOUD_VISION": "0"}):
            self.assertNotIn("[seen", ct.dialogue_system(bible, profile))
        with patch.dict(os.environ, {"DUB_CLOUD_VISION": "1"}):
            system = ct.dialogue_system(bible, profile)
            self.assertIn("[seen A>B]", system)
            self.assertTrue(system.rstrip().endswith("and nothing else."))

    def test_video_from_job_json_without_verbatim_prefix(self):
        import vision_speakers as vs
        with TemporaryDirectory() as folder, patch.dict(os.environ, {"DUB_CLOUD_VISION_VIDEO": ""}):
            write_json(Path(folder) / "job.json", {"source": "\\\\?\\C:\\phim\\a.mp4"})
            self.assertEqual(str(vs.video_path(Path(folder) / "translation.json")), "C:\\phim\\a.mp4")
            (Path(folder) / "job.json").unlink()
            with self.assertRaises(cloud.CloudError):
                vs.video_path(Path(folder) / "translation.json")

    def test_run_sends_frames_and_tags_rows(self):
        import vision_speakers as vs
        lines = [line(i * 2000, f"第{i}句话") for i in range(10)]
        bible = {"summary": "S", "genre": "co-trang", "characters": [{"zh": "甲", "vi": "Giáp", "gender": "male"}],
                 "glossary": [], "address": [], "fixes": []}

        class VisionFake(FakeCloud):
            def chat(self, system, user, **kwargs):
                if isinstance(user, list):  # the vision request: text and image parts
                    with self.lock:
                        self.prompts.append((system, user))
                    images = [part for part in user if part["type"] == "image_url"]
                    self.images = len(images)
                    return "\n".join(f"{n}|甲>乙|{'h' if n % 2 else 'l'}" for n in range(1, 11)), False
                return super().chat(system, user, **kwargs)

        fake = VisionFake(bible, lambda n: f"Câu {n}.")
        cut = []

        def fake_cut(video, rows, folder, workers=4):
            folder.mkdir(parents=True, exist_ok=True)
            for row in rows:
                (folder / vs.frame_name(row)).write_bytes(b"\xff\xd8jpeg")
            cut.append(video)
            return len(rows)

        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), \
                patch("vision_speakers.cut_frames", fake_cut), \
                patch.dict(os.environ, {"DUB_SERIES_DIR": folder, "DUB_TRANSLATION_PROFILE": "auto",
                                        "DUB_CLOUD_VISION": "1", "DUB_CLOUD_VISION_VIDEO": "film.mp4",
                                        "DUB_CLOUD_VISION_FRAMES": ""}):
            source = Path(folder) / "asr.json"
            output = Path(folder) / "translation.json"
            write_json(source, lines)
            ct.run(source, output, client=fake)
            self.assertEqual(fake.images, 10)
            rows = read_json(output)
            self.assertEqual(rows[0]["speaker_seen"], "甲>乙")  # line 1: h
            self.assertNotIn("speaker_seen", rows[1])  # line 2: l, not shown
            self.assertFalse(any("seen" in r for r in rows))
            translate_prompts = [user for _, user in fake.prompts if isinstance(user, str) and "Translate these" in user]
            self.assertIn("1|[seen 甲>乙][M]", translate_prompts[0])
            stats = read_json(Path(folder) / "translation.json.cloud-stats.json")
            self.assertEqual(stats["vision_tagged"], 5)
            # The labels are cached: a second run sends no vision request.
            before = sum(isinstance(u, list) for _, u in fake.prompts)
            output.unlink()
            ct.run(source, output, client=fake)
            self.assertEqual(sum(isinstance(u, list) for _, u in fake.prompts), before)


class VisionOverlapTests(unittest.TestCase):
    def test_groups_wait_for_context_then_match_barrier_prompts_and_resume(self):
        spans = [(i, i + 20) for i in range(0, 120, 20)]
        parts = [spans[:2], spans[2:4], spans[4:]]
        lines = [line(i * 2000, "是" if i == 42 else "我们走吧。") for i in range(120)]
        bible = {"relationships": [{"pair": "甲→乙", "self_vi": "ta", "other_vi": "ngươi"},
                                   {"pair": "乙→甲", "self_vi": "thuộc hạ", "other_vi": "đại nhân"}]}
        labels = {i: ("甲>乙" if i == 42 else "乙>甲", "h") for i in range(120)}
        first_group = threading.Event()

        class Fake(FakeCloud):
            def chat(self, system, user, **kwargs):
                answer = super().chat(system, user, **kwargs)
                if kwargs["tag"]["kind"] == "main" and kwargs["tag"]["block"] == "1-20":
                    first_group.set()
                return answer

        def label_lines(*args, on_block=None, **kwargs):
            if on_block:
                for n in (2, 0, 1, 5, 4, 3):
                    lo, hi = spans[n]
                    on_block(spans[n], {i: labels[i] for i in range(lo, hi)})
                    if n == 0:
                        self.assertFalse(first_group.is_set())
                    if n == 1 and not resuming:
                        self.assertTrue(first_group.wait(timeout=3))
                        if fail_vision:
                            raise cloud.CloudError("Vision request interrupted")
            return labels, {}

        with TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "DUB_CLOUD_VISION": "1", "DUB_CLOUD_VISION_OVERLAP": "0", "DUB_CLOUD_PART_TAIL": "40",
            "DUB_CLOUD_REVIEW": "1", "DUB_SERIES_DIR": tmp,
        }), patch.object(ct, "progress"), patch.object(ct, "plan_batches", return_value=spans), \
                patch.object(ct, "plan_parallel_parts", return_value=(parts, True)), \
                patch.object(ct.vision_speakers, "label_lines", side_effect=label_lines), \
                patch.object(ct, "prepare_bible", return_value=(bible, load_profile("tien-hiep"))), \
                patch.object(ct, "finalize", return_value=bible):
            source = Path(tmp) / "asr.json"
            write_json(source, lines)
            baseline = Path(tmp) / "baseline.json"
            experimental = Path(tmp) / "experimental.json"
            a = Fake(bible, lambda n: f"Câu {n}.")
            ct.run(source, baseline, a)
            self.assertNotIn("speaker_seen", read_json(baseline)[39])

            os.environ["DUB_CLOUD_VISION_OVERLAP"] = "1"
            first_group.clear()
            resuming = False
            fail_vision = False
            b = Fake(bible, lambda n: f"Câu {n}.")
            ct.run(source, experimental, b)
            self.assertCountEqual(a.prompts, b.prompts)
            self.assertEqual(read_json(baseline), read_json(experimental))

            first_group.clear()
            resuming = True
            resumed = Fake(bible, lambda n: f"Câu {n}.")
            ct.run(source, experimental, resumed)
            self.assertEqual(resumed.prompts, [])
            self.assertEqual(read_json(baseline), read_json(experimental))

            first_group.clear()
            resuming, fail_vision = False, True
            interrupted = Path(tmp) / "interrupted.json"
            with self.assertRaisesRegex(cloud.CloudError, "Vision request interrupted"):
                ct.run(source, interrupted, Fake(bible, lambda n: f"Câu {n}."))
            self.assertFalse(interrupted.exists())
            self.assertTrue(interrupted.with_name("interrupted.json.cloud-checkpoint-group-1.json").is_file())
            first_group.clear()
            resuming, fail_vision = True, False
            resumed = Fake(bible, lambda n: f"Câu {n}.")
            ct.run(source, interrupted, resumed)
            self.assertNotIn("1-20", [tag["block"] for tag in resumed.tags])
            self.assertEqual(read_json(baseline), read_json(interrupted))


class VisionAndDialogueContextTests(unittest.TestCase):
    def test_late_victim_reveal_clears_the_dead_person_from_the_living_exchange(self):
        lines = [line(i * 1800, zh) for i, zh in enumerate((
            "两位官员长得一模一样", "刺客已经伏诛", "你们看好尸首", "我去报告。",
            "统领大人放心", "我们绝不会离开。", "赵诚被那人杀了。",
        ))]
        bible = {"characters": [{"zh": "赵诚", "aliases": ["赵统领"]}, {"zh": "孟俊"}]}
        raw = {1: ("赵统领>守卫", "h"), 2: ("赵诚>守卫", "h"), 3: ("赵诚>守卫", "h"),
               4: ("守卫>赵诚", "h"), 5: ("守卫>赵诚", "h")}
        view, _, _ = ct.vision_view(lines, raw, bible)
        self.assertEqual([row.get("seen") for row in view[1:6]],
                         ["?>守卫", "?>守卫", "?>守卫", "守卫>?", "守卫>?"])
        from postcheck_rules import run_checks
        bad = [{**row, "speaker_guess": raw.get(i, ("", ""))[0]} for i, row in enumerate(lines)]
        self.assertEqual([issue.line for issue in run_checks(bad, bible)[1] if issue.code == "dead_participant"],
                         [1, 2, 3, 4, 5])
        view, _, _ = ct.vision_view(lines[:-1], raw, bible)
        self.assertEqual(view[2]["seen"], "赵诚>守卫")

    def test_group_reply_is_addressed_to_the_person_who_just_gave_the_order(self):
        lines = [line(i * 1800, zh) for i, zh in enumerate((
            "你们守好门口", "我去通报。", "统领大人放心", "我们绝不会离开。",
        ))]
        labels = {0: "值班人>守卫", 1: "值班人>守卫", 2: "副官>统领"}
        self.assertEqual(ct.command_reassurance_labels(lines, 3, 4, labels), {3: "守卫>值班人"})
        raw = {i: (tag, "h") for i, tag in labels.items()}
        view, _, _ = ct.vision_view(lines, raw, {})
        self.assertEqual(view[2]["seen"], "守卫>值班人")
        self.assertEqual(view[3]["seen"], "守卫>值班人")
        self.assertFalse(view[3]["seen_high"])
        self.assertFalse(ct.command_reassurance_labels(lines, 0, 4, {**labels, 1: "副官>守卫"}))

    def test_later_reveal_is_context_and_disputed_intro_is_not_a_portrait(self):
        vs = ct.vision_speakers
        lines = [line(i * 2000, zh) for i, zh in enumerate((
            "他们两个长得一模一样", "你看清楚了", "我是李平", "把尸体带走", "李平已经被他杀了",
        ))]
        bible = {"characters": [{"zh": "李平"}, {"zh": "周宁"}]}
        self.assertEqual(vs.identity_dispute_context(lines, 2, 4, ct.mandarin), [0, 4])
        self.assertEqual(vs.visual_references(lines, 2, 4, bible, ct.mandarin), {})
        tags = ct.sanitize_seen(lines, {2: "周宁>?"}, bible)
        self.assertEqual(tags, {2: "周宁>?"})
        ordinary = [line(0, "我想说件事"), line(2000, "我是李平")]
        self.assertEqual(vs.identity_dispute_context(ordinary, 1, 2, ct.mandarin), [])
        self.assertEqual(vs.visual_references(ordinary, 1, 2, bible, ct.mandarin), {0: ("李平", None)})

    def test_short_departure_uses_respectful_self_only_after_speakers_own_apology(self):
        from cloud_dialogue_checks import deferential_departure, keep_deferential_departure

        lines = [line(0, "抱歉，前辈"), line(2000, "退下吧"), line(4000, "我马上离开")]
        self.assertTrue(deferential_departure(lines, 2, "甲>乙", {0: "甲>乙", 1: "乙>甲"}))
        self.assertFalse(deferential_departure(lines, 2, "乙>甲", {0: "甲>乙", 1: "乙>甲"}))
        self.assertEqual(keep_deferential_departure("Ta đi ngay."), "Vãn bối đi ngay.")
        self.assertEqual(keep_deferential_departure("Cút ngay!"), "Vãn bối đi ngay ạ.")
        self.assertEqual(keep_deferential_departure("Vãn bối xin cáo lui."), "Vãn bối xin cáo lui.")

    def test_implicit_condition_has_a_following_action(self):
        from cloud_dialogue_checks import condition_missing, conditional_plan_labels

        lead = line(0, "真遇到敌兵")
        action = line(1600, "我立刻通知你")
        self.assertTrue(condition_missing(lead, action, "Quả nhiên gặp quân địch", "Ta báo tin ngay."))
        self.assertTrue(condition_missing(lead, action, "Quân địch đến thật.", "Ta báo tin ngay."))
        self.assertFalse(condition_missing(lead, action, "Nếu gặp quân địch", "Ta báo tin ngay."))
        self.assertFalse(condition_missing(line(0, "真遇到敌兵！"), action,
                                           "Quả nhiên gặp quân địch!", "Ta báo tin ngay."))
        explicit = line(0, "他若打开密封门")
        self.assertTrue(condition_missing(explicit, action, "Hắn mở", "Ta báo tin ngay."))
        self.assertFalse(condition_missing(explicit, action, "Hắn mà mở cửa kín", "Ta báo tin ngay."))
        planned = [line(0, "先看一下。"), line(1400, "真遇到敌兵"), line(3000, "我立刻通知你")]
        swapped = {0: "甲>乙", 1: "乙>甲", 2: "乙>甲"}
        self.assertEqual(conditional_plan_labels(planned, 0, 3, swapped), {1: "甲>乙", 2: "甲>乙"})
        self.assertFalse(conditional_plan_labels(planned, 0, 3, {**swapped, 2: "甲>乙"}))


class VisionChunkTests(unittest.TestCase):
    def test_completed_vision_block_can_be_published_before_earlier_block(self):
        import vision_speakers as vs
        lines = [line(i * 2000, "我们走吧。") for i in range(2)]
        published = threading.Event()
        delivered = []

        class Fake:
            config = {"format": "openai"}
            model = "fake"
            max_concurrent = 2

            def chat(self, system, user, **kwargs):
                if kwargs["tag"]["block"] == "1-1":
                    if not published.wait(timeout=3):
                        raise AssertionError("the second block should be published while the first is pending")
                    return "1|甲>乙|h", False
                return "", False

        def on_block(span, labels):
            delivered.append((span, labels))
            if span == (1, 2):
                published.set()

        with TemporaryDirectory() as folder, patch.dict(os.environ, {
            "DUB_CLOUD_VISION_VIDEO": "f.mp4", "DUB_CLOUD_VISION_FRAMES": "",
        }), patch("vision_speakers.cut_frames", return_value=0):
            frames = Path(folder) / "vision-frames"
            frames.mkdir()
            for row in lines:
                (frames / vs.frame_name(row)).write_bytes(b"jpg")
            labels, stats = vs.label_lines(Fake(), lines, [(0, 1), (1, 2)], {},
                                           Path(folder) / "translation.json", ct.mandarin, on_block=on_block)
        self.assertEqual(delivered, [((1, 2), {}), ((0, 1), {0: ("甲>乙", "h")})])
        self.assertEqual(labels, {0: ("甲>乙", "h")})
        self.assertEqual(stats["vision_missing"], 1)

    def test_block_goes_in_chunks_and_a_cut_chunk_is_split(self):
        import vision_speakers as vs
        lines = [line(i * 2000, f"第{i}句") for i in range(30)]
        asked = []

        class Fake:
            config = {"format": "openai"}
            model = "fake"
            max_concurrent = 4
            lock = threading.Lock()

            def chat(self, system, user, **kwargs):
                numbers = [int(p["text"].split("|")[0]) for p in user
                           if p["type"] == "text" and p["text"][:1].isdigit()]
                block = kwargs["tag"]["block"]
                first, last = (int(x) for x in block.split("-"))
                with self.lock:
                    asked.append((first, last))
                if last - first + 1 == 24:  # the first chunk is cut off while thinking: nothing comes back
                    return "", True
                return "\n".join(f"{n}|甲>乙|h" for n in numbers if first <= n <= last), False

        with TemporaryDirectory() as folder, patch.dict(os.environ, {"DUB_CLOUD_VISION_VIDEO": "f.mp4",
                                                                      "DUB_CLOUD_VISION_FRAMES": ""}), \
                patch("vision_speakers.cut_frames", lambda video, rows, folder_, workers=4: 0):
            frames = Path(folder) / "vision-frames"
            frames.mkdir()
            for row in lines:
                (frames / vs.frame_name(row)).write_bytes(b"jpg")
            labels, stats = vs.label_lines(Fake(), lines, [(0, 30)], {"characters": []},
                                           Path(folder) / "translation.json", ct.mandarin)
        self.assertEqual(sorted(labels), list(range(30)))
        self.assertIn((1, 24), asked)
        self.assertIn((25, 30), asked)
        self.assertIn((1, 12), asked)
        self.assertIn((13, 24), asked)
        self.assertEqual(stats["vision_cut"], 1)
        self.assertEqual(stats["vision_missing"], 0)
        self.assertEqual(stats["vision_reasoning"], "none")


class VisionReasoningTests(unittest.TestCase):
    def test_default_is_enabled_and_none_while_low_isolates_cache(self):
        import vision_speakers as vs
        lines = [line(i * 2000, f"第{i}句") for i in range(4)]
        efforts = []

        class Fake:
            config = {"format": "openai"}
            model = "fake"
            max_concurrent = 4

            def chat(self, system, user, **kwargs):
                efforts.append(kwargs.get("reasoning"))
                return "\n".join(f"{i + 1}|甲>乙|h" for i in range(len(lines))), False

        with TemporaryDirectory() as folder, patch("vision_speakers.cut_frames", lambda *a, **kw: 0):
            frames = Path(folder) / "vision-frames"
            frames.mkdir()
            for row in lines:
                (frames / vs.frame_name(row)).write_bytes(b"jpg")
            out = Path(folder) / "translation.json"
            with patch.dict(os.environ, {"DUB_CLOUD_VISION_VIDEO": "f.mp4", "DUB_CLOUD_VISION_FRAMES": ""}):
                os.environ.pop("DUB_CLOUD_VISION", None)
                os.environ.pop("DUB_CLOUD_VISION_REASONING", None)
                self.assertTrue(vs.enabled())
                self.assertEqual(vs.reasoning_effort(), "none")
                _, stats_none = vs.label_lines(Fake(), lines, [(0, 4)], {"characters": []}, out, ct.mandarin)
                self.assertEqual(stats_none["vision_reasoning"], "none")
                none_key = read_json(Path(folder) / "translation.json.cloud-vision.json")["key"]
            with patch.dict(os.environ, {"DUB_CLOUD_VISION_VIDEO": "f.mp4", "DUB_CLOUD_VISION_FRAMES": "",
                                         "DUB_CLOUD_VISION_REASONING": "low"}):
                self.assertEqual(vs.reasoning_effort(), "low")
                _, stats_low = vs.label_lines(Fake(), lines, [(0, 4)], {"characters": []}, out, ct.mandarin)
                self.assertEqual(stats_low["vision_reasoning"], "low")
                low_key = read_json(Path(folder) / "translation.json.cloud-vision.json")["key"]
        self.assertEqual(efforts, ["none", "low"])
        self.assertNotEqual(none_key, low_key)

    def test_active_requires_video_unless_explicitly_enabled_and_respects_zero(self):
        import vision_speakers as vs
        with TemporaryDirectory() as folder:
            out = Path(folder) / "translation.json"
            with patch.dict(os.environ, {"DUB_CLOUD_VISION_VIDEO": ""}):
                os.environ.pop("DUB_CLOUD_VISION", None)
                self.assertFalse(vs.active(out))
                write_json(Path(folder) / "job.json", {"source": "film.mp4"})
                self.assertTrue(vs.active(out))
            with patch.dict(os.environ, {"DUB_CLOUD_VISION": "0", "DUB_CLOUD_VISION_VIDEO": "film.mp4"}):
                self.assertFalse(vs.active(out))
            (Path(folder) / "job.json").unlink()
            with patch.dict(os.environ, {"DUB_CLOUD_VISION": "1", "DUB_CLOUD_VISION_VIDEO": ""}):
                self.assertTrue(vs.active(out))
                with self.assertRaises(cloud.CloudError):
                    vs.video_path(out)

    def test_invalid_reasoning_raises_before_cutting_frames(self):
        import vision_speakers as vs
        called = []
        with TemporaryDirectory() as folder, patch("vision_speakers.cut_frames", lambda *a, **kw: called.append(1)), \
                patch.dict(os.environ, {"DUB_CLOUD_VISION_REASONING": "bogus"}):
            with self.assertRaises(cloud.CloudError):
                vs.label_lines(object(), [], [], {}, Path(folder) / "translation.json", ct.mandarin)
        self.assertEqual(called, [])


class TraceContentTests(unittest.TestCase):
    def test_images_become_size_and_hash(self):
        user = [{"type": "text", "text": "1|你好"}, {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,QUJD"}},
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "QUJD"}}]
        shown = cloud._trace_content(user)
        self.assertEqual(shown[0], user[0])
        self.assertTrue(shown[1]["image_url"].startswith("<image 3 bytes sha1:"))
        self.assertEqual(shown[1]["image_url"], shown[2]["source"])
        self.assertEqual(cloud._trace_content("plain"), "plain")


class NoFilenameContextTests(unittest.TestCase):
    def test_dub_source_title_is_not_sent_to_cloud(self):
        lines = [line(0, "你好"), line(2000, "再见")]
        bible = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "address": [], "fixes": []}
        fake = FakeCloud(bible, lambda n: f"Câu {n}.")
        with TemporaryDirectory() as folder, patch("cloud_translate.progress"), \
                patch.dict(os.environ, {"DUB_SERIES_DIR": folder, "DUB_TRANSLATION_PROFILE": "auto",
                                        "DUB_CLOUD_VISION": "0", "DUB_SOURCE_TITLE": "SecretFilmTitleXYZ"}):
            source = Path(folder) / "asr.json"
            output = Path(folder) / "translation.json"
            write_json(source, lines)
            ct.run(source, output, client=fake)
        for system, user in fake.prompts:
            self.assertNotIn("SecretFilmTitleXYZ", str(system))
            self.assertNotIn("SecretFilmTitleXYZ", str(user))


class TranslationQualityRegressionTests(unittest.TestCase):
    def test_unify_nicknames_skips_title_based_canonical_names(self):
        profile = load_profile("tien-hiep")
        bible = {
            "characters": [
                {"zh": "王将军", "vi": "Vương tướng quân", "aliases": ["老王"]},
                {"zh": "蛛儿", "vi": "Chu Nhi", "aliases": ["老五", "小五"]},
            ]
        }
        self.assertEqual(ct.unify_nicknames("老王在此", "Lão Vương ở đây", bible, profile), "Lão Vương ở đây")
        self.assertEqual(ct.unify_nicknames("老五你疯了", "Lão Ngũ, muội điên rồi!", bible, profile), "Chu Nhi, muội điên rồi!")

    def test_finish_line_fixes_at_typo_and_historical_calques(self):
        hist = load_profile("co-trang")
        modern = load_profile("hien-dai")
        self.assertEqual(ct.finish_line(line(0, "自会归还"), "Ất sẽ trả lại", hist), "Ắt sẽ trả lại")
        self.assertEqual(ct.finish_line(line(0, "必有蹊跷"), "ất phải có uẩn khúc", hist), "Ắt phải có uẩn khúc")
        self.assertEqual(ct.finish_line(line(0, "乙丑年"), "Năm Ất Sửu", hist), "Năm Ất Sửu")
        self.assertEqual(ct.finish_line(line(0, "乙等"), "Hạng Ất", hist), "Hạng Ất")
        self.assertEqual(ct.finish_line(line(0, "矿脉"), "mỏ mạch này", hist), "Mạch khoáng này")
        self.assertEqual(ct.finish_line(line(0, "高姓大名"), "Dám hỏi cao danh đại tính?", hist), "Dám hỏi cao tính đại danh?")
        self.assertEqual(ct.finish_line(line(0, "矿脉"), "mỏ mạch", modern), "Mỏ mạch")

    def test_line_problems_flags_plural_collapsed_to_singular(self):
        bible = {"summary": "S", "genre": "co-trang", "characters": [], "glossary": [], "relationships": []}
        self.assertTrue(any("plural" in p for p in ct.line_problems(line(0, "没有，我们一直盯着"), "Không, ta vẫn luôn canh chừng.", bible)))
        self.assertTrue(any("plural" in p for p in ct.line_problems(line(0, "咱们先停手"), "Bổn tướng dừng tay trước.", bible)))
        self.assertFalse(any("plural" in p for p in ct.line_problems(line(0, "没有，我们一直盯着"), "Không, chúng ta vẫn luôn canh chừng.", bible)))
        self.assertFalse(any("plural" in p for p in ct.line_problems(line(0, "我们不是坏军心"), "Bọn thuộc hạ không làm loạn quân tâm.", bible)))
        self.assertFalse(any("plural" in p for p in ct.line_problems(line(0, "咱们走吧"), "Đi thôi.", bible)))
        self.assertFalse(any("plural" in p for p in ct.line_problems(line(0, "我和我们的人"), "Ta và người của chúng ta.", bible)))

    def test_address_notes_flags_monologue_formal_title_self_reference(self):
        notes = ct.address_notes("Lúc bổn tướng nói câu này", "王将军>?", {}, source="我当初说这话时")
        self.assertTrue(any("monologue" in n for n in notes))
        self.assertEqual(ct.address_notes("Bổn tướng nói câu này", "王将军>?", {}, source="本将当初说这话时"), [])
        self.assertEqual(ct.address_notes("Lúc ta nói câu này", "王将军>?", {}, source="我当初说这话时"), [])

    def test_prompts_include_plural_monologue_and_vision_override_rules(self):
        import vision_speakers as vs
        system = ct.dialogue_system({}, load_profile("co-trang"), vision=True)
        self.assertIn("我们, 咱们, 我等, 吾等", system)
        self.assertIn("bổn tướng", system)
        self.assertIn("MUST override [seen]", vs.RULE)

    def test_sanitize_seen_flips_bare_compliance_and_drops_reaction_tags(self):
        bible = {
            "relationships": [
                {"pair": "家主 → 护卫", "self_vi": "ta", "other_vi": "ngươi"},
                {"pair": "护卫 → 家主", "self_vi": "thuộc hạ", "other_vi": "gia chủ"},
            ]
        }
        rows = [
            {"start_ms": 0, "end_ms": 1500, "zh": "属下参见家主"},      # 0: humble marker stops walk-back
            {"start_ms": 2000, "end_ms": 3000, "zh": "他若出手"},        # 1: reaction shot -> drop
            {"start_ms": 3000, "end_ms": 4000, "zh": "我自会出手"},      # 2: reaction shot -> drop
            {"start_ms": 4500, "end_ms": 5200, "zh": "是。"},            # 3: bare compliance -> flip to 护卫>家主
            {"start_ms": 10000, "end_ms": 11000, "zh": "遵命"},          # 4: >3s gap from #3, alone
        ]
        tags = {0: "护卫>家主", 1: "护卫>家主", 2: "护卫>家主", 3: "家主>护卫", 4: "家主>护卫"}
        clean = ct.sanitize_seen(rows, tags, bible)
        self.assertEqual(clean[0], "护卫>家主")
        self.assertNotIn(1, clean)
        self.assertNotIn(2, clean)
        self.assertEqual(clean[3], "护卫>家主")
        self.assertEqual(clean[4], "护卫>家主")

    def test_compliance_inversion_notes_flags_compliance_and_preceding_lines(self):
        bible = {
            "relationships": [
                {"pair": "家主 → 护卫", "self_vi": "ta", "other_vi": "ngươi"},
                {"pair": "护卫 → 家主", "self_vi": "thuộc hạ", "other_vi": "gia chủ"},
            ]
        }
        pairs = ct.address_pairs(bible)
        rows = [
            {"start_ms": 1000, "end_ms": 2000, "zh": "他若出手"},
            {"start_ms": 2000, "end_ms": 3000, "zh": "我自会出手"},
            {"start_ms": 3200, "end_ms": 3900, "zh": "是。"},
        ]
        speakers = {0: "护卫>家主", 1: "护卫>家主", 2: "家主>护卫"}
        notes = ct.compliance_inversion_notes(rows, 0, 3, speakers, pairs)
        self.assertIn(0, notes)
        self.assertIn(1, notes)
        self.assertIn(2, notes)
        self.assertIn("护卫>家主", notes[2][0])


class ShamanTerminologyTests(unittest.TestCase):
    def test_prompts_enforce_two_layer_shaman_terminology(self):
        self.assertIn("Vu sư", ct.BIBLE_INSTRUCTION)
        self.assertIn("Đại Vu", ct.BIBLE_INSTRUCTION)
        self.assertIn("thầy mo", ct.BIBLE_INSTRUCTION)
        self.assertIn("Vu sư", ct.DIALOGUE_SYSTEM)
        self.assertIn("Đại Vu", ct.DIALOGUE_SYSTEM)

    def test_line_problems_flags_thay_mo_in_historical_only(self):
        hist_bible = {"setting": "historical", "profile": {"id": "xuyen-khong"}}
        modern_bible = {"setting": "modern", "profile": {"id": "hien-dai"}}
        row = {"start_ms": 0, "end_ms": 3000, "zh": "他是部落的巫。"}
        probs = ct.line_problems(row, "Hắn là thầy mo của bộ lạc.", hist_bible)
        self.assertTrue(any("thầy mo" in p for p in probs))
        self.assertEqual(ct.line_problems(row, "Hắn là Vu sư của bộ lạc.", hist_bible), [])
        self.assertEqual(ct.line_problems(row, "Hắn là thầy mo của bộ lạc.", modern_bible), [])


class SpeakerCastAndRegisterRegressionTests(unittest.TestCase):
    def test_vision_cast_includes_relationship_only_characters_and_hides_superseded(self):
        import vision_speakers
        bible = {
            "characters": [
                {"zh": "甲将", "vi": "Giáp Tướng", "gender": "male", "role": "general"},
                {"zh": "乙错", "vi": "Ất Sai", "gender": "male", "role": "wrong spelling"},
                {"zh": "乙正", "vi": "Ất Chính", "gender": "male", "role": "censor"},
            ],
            "relationships": [
                {"pair": "甲将 → 圣皇", "self_vi": "thần", "other_vi": "bệ hạ"},
                {"pair": "圣皇 → 甲将", "self_vi": "trẫm", "other_vi": "khanh"},
            ],
            "homophone_fixes": [{"wrong": "乙错", "right": "乙正"}],
        }
        rendered = vision_speakers.cast(bible)
        self.assertIn("圣皇", rendered)
        self.assertIn("乙正", rendered)
        self.assertNotIn("乙错", rendered)

    def test_prune_unattested_bible_merges_superseded_homophone_character(self):
        import refine
        bible = {
            "characters": [
                {"zh": "司马错", "vi": "Sai", "gender": "male", "role": "censor", "aliases": ["老司马"]},
                {"zh": "司马正", "vi": "Chính", "gender": "", "role": "", "aliases": []},
            ],
            "glossary": [],
            "homophone_fixes": [{"wrong": "司马错", "right": "司马正"}],
        }
        lines = [{"zh": "司马正来了。老司马也在。"}]
        pruned = refine._prune_unattested_bible(bible, lines)
        chars = pruned["characters"]
        self.assertEqual([c["zh"] for c in chars], ["司马正"])
        self.assertEqual(chars[0]["vi"], "Chính")
        self.assertEqual(chars[0]["gender"], "male")
        self.assertEqual(chars[0]["role"], "censor")
        self.assertIn("老司马", chars[0]["aliases"])

    def test_fix_asymmetric_pairs_replaces_hien_de_toward_junior(self):
        rels = [
            {"pair": "老者 → 青年", "self_vi": "lão phu", "other_vi": "hiền đệ"},
            {"pair": "青年 → 老者", "self_vi": "vãn bối", "other_vi": "tiền bối"},
        ]
        fixed = ct.fix_asymmetric_pairs(rels)
        self.assertEqual(fixed[0]["other_vi"], "ngươi")
        self.assertEqual(fixed[1]["self_vi"], "vãn bối")

    def test_sanitize_seen_handles_thanks_emperor_minister_and_elder_refs(self):
        bible = {
            "characters": [
                {"zh": "老者", "vi": "Lão Giả"},
                {"zh": "青年", "vi": "Thanh Niên"},
                {"zh": "甲将", "vi": "Giáp Tướng"},
                {"zh": "圣皇", "vi": "Thánh Hoàng"},
            ],
            "relationships": [
                {"pair": "青年 → 老者", "self_vi": "vãn bối", "other_vi": "tiền bối"},
                {"pair": "老者 → 青年", "self_vi": "lão phu", "other_vi": "ngươi"},
                {"pair": "圣皇 → 甲将", "self_vi": "trẫm", "other_vi": "khanh"},
                {"pair": "甲将 → 圣皇", "self_vi": "thần", "other_vi": "bệ hạ"},
            ],
        }
        lines = [
            {"start_ms": 0, "end_ms": 1000, "zh": "多谢甲将提供情报"},
            {"start_ms": 1000, "end_ms": 2000, "zh": "多谢甲将提供情报"},
            {"start_ms": 2000, "end_ms": 3000, "zh": "朕陪你一起去。"},
            {"start_ms": 3000, "end_ms": 4000, "zh": "臣亲自查验过。"},
            {"start_ms": 4000, "end_ms": 5000, "zh": "往后留在老前辈附近安全。"},
        ]
        tags = {
            0: "甲将>老者",     # speaker named as thanks target -> flip to 老者>甲将
            1: "青年>老者",     # different listener than 多谢甲将 -> drop
            2: "青年>甲将",     # 朕 with non-monarch speaker -> drop
            3: "青年>老者",     # 臣 with pair self_vi != thần -> drop
            4: "老者>?",        # 老前辈 ref tagged as elder>? -> drop
        }
        clean = ct.sanitize_seen(lines, tags, bible)
        self.assertEqual(clean.get(0), "老者>甲将")
        self.assertNotIn(1, clean)
        self.assertNotIn(2, clean)
        self.assertNotIn(3, clean)
        self.assertNotIn(4, clean)

    def test_address_notes_flags_minister_van_boi_and_junior_ta(self):
        pairs = {
            ("青年", "老者"): {"self_vi": "vãn bối", "other_vi": "tiền bối"},
            ("甲将", "圣皇"): {"self_vi": "thần", "other_vi": "bệ hạ"},
        }
        n1 = ct.address_notes("Vãn bối đích thân kiểm tra.", "青年>老者", pairs, "臣亲自查验过")
        self.assertTrue(any("臣" in n for n in n1))
        n2 = ct.address_notes("Tiền bối đã cứu ta.", "青年>老者", pairs, "前辈救过我")
        self.assertTrue(any("vãn bối" in n for n in n2))
        n_mixed = ct.address_notes("Vãn bối biết rồi, tiền bối cứu ta đi.", "青年>老者", pairs, "晚辈知道了，前辈救我")
        self.assertTrue(any("vãn bối" in n for n in n_mixed))
        n_elder = ct.address_notes("Trương Nhị về kinh sẽ bẩm báo.", "老者>青年", pairs, "老夫回京后会禀报。")
        self.assertTrue(any("lão phu" in n for n in n_elder))
        self.assertEqual(ct.address_notes("Lão phu về kinh sẽ bẩm báo.", "老者>青年", pairs, "老夫回京后会禀报。"), [])
        self.assertEqual(ct.address_notes("Tiền bối đã cứu vãn bối.", "青年>老者", pairs, "前辈救过我"), [])

    def test_vision_cast_ignores_self_fix_and_sanitize_seen_edge_cases(self):
        import vision_speakers
        bible = {
            "characters": [{"zh": "甲将", "vi": "Giáp Tướng", "gender": "male", "role": "general"}],
            "relationships": [
                {"pair": "君上 → 甲将", "self_vi": "quả nhân", "other_vi": "khanh"},
                {"pair": "青年 → 老者", "self_vi": "vãn bối", "other_vi": "tiền bối"},
            ],
            "homophone_fixes": [{"wrong": "甲将", "right": "甲将"}],
        }
        self.assertIn("甲将", vision_speakers.cast(bible))
        lines = [
            {"start_ms": 0, "end_ms": 1000, "zh": "寡人准了。"},
            {"start_ms": 1000, "end_ms": 2000, "zh": "臣妾遵旨。"},
        ]
        tags = {0: "君上>甲将", 1: "青年>老者"}
        clean = ct.sanitize_seen(lines, tags, bible)
        self.assertEqual(clean.get(0), "君上>甲将")
        self.assertEqual(clean.get(1), "青年>老者")
