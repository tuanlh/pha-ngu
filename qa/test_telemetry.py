import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import telemetry


class TelemetryTests(unittest.TestCase):
    def test_summary_replace_retries_a_temporary_windows_sharing_error(self):
        import json
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            run = SimpleNamespace(folder=folder, started=telemetry.time.perf_counter(), summary={})
            replace = Path.replace
            failures = [PermissionError("reader briefly holds summary.json")]

            def intermittent(path, target):
                if failures:
                    raise failures.pop()
                return replace(path, target)

            with patch.object(Path, "replace", intermittent), patch.object(telemetry.time, "sleep") as sleep:
                telemetry.Run.save(run, "ok")
            sleep.assert_called_once_with(0.01)
            self.assertEqual(json.loads((folder / "summary.json").read_text())["status"], "ok")

    def test_limit(self):
        self.assertFalse(telemetry.slow(1, 5))
        self.assertFalse(telemetry.slow(100, 125))
        self.assertTrue(telemetry.slow(100, 126))

    def test_stop_and_retry(self):
        with tempfile.TemporaryDirectory() as root, patch.object(
            telemetry, "snapshot", return_value={"cpu_pct": 5, "read_bytes": 4, "write_bytes": 8}
        ):
            for status in ("slow", "error"):
                run = telemetry.Run(Path(root), "stage")
                run.start("voice", 10)
                self.assertEqual(run.end(19, status == "slow"), status)
                run.close("failed")
                self.assertGreater(run.summary["total_s"], 0)
                self.assertEqual(run.summary["stages"]["voice"]["seconds"], 19)
            self.assertEqual(len(list(Path(root).glob("*/summary.json"))), 2)

    def test_sensor_failure(self):
        with tempfile.TemporaryDirectory() as root, patch.object(
            telemetry, "snapshot", side_effect=RuntimeError("sensor offline")
        ):
            with self.assertRaisesRegex(RuntimeError, "sensor offline"):
                telemetry.Run(Path(root), "resume")
            report = next(Path(root).glob("*/summary.json"))
            self.assertIn("sensor_error", report.read_text())

    def test_gate_protocol(self):
        import io
        import json
        import os
        import sys

        for case in ("slow", "quality", "interrupted", "cache", "ok", "paused"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                src = root / "fixture"
                src.write_bytes(b"fixture")
                workload = dict(full=True, subs=True, burn=False, profile="auto", project="qa",
                                voice="hai-dang", cloud={}, settings={})
                config = dict(**workload, cache={"asr":{"stems":False}}, mode="stage", seconds={"asr": 10}, reference="fixture",
                              source_sha256=telemetry.digest(src))
                if case == "cache":
                    config["cache"] = {"asr": {"stems": True}}
                if case == "quality":
                    config["sha256"] = {"asr": ["fixture", "wrong"]}
                path = root / "baseline.json"
                path.write_text(json.dumps(config))
                events = [dict(event="ready"), dict(event="start", source=str(src), dir=tmp,
                          base=tmp, stems=tmp, voice_folder="voice", stage="asr", **workload)]
                if case != "interrupted":
                    events.append(dict(event="end", seconds=20 if case == "slow" else 9, ok=case != "paused"))
                    if case in ("slow", "paused"):
                        events.append(dict(event="paused"))
                    events.append(dict(event="finish", ok=case in ("paused", "ok")))
                out = io.StringIO()
                with patch.dict(os.environ, DUB_QA_BASELINE=str(path), clear=True), patch.object(
                    sys, "argv", ["telemetry", tmp, "stage"]
                ), patch.object(sys, "stdin", io.StringIO("\n".join(map(json.dumps, events)))), patch.object(
                    sys, "stdout", out
                ), patch.object(telemetry, "snapshot", return_value={"read_bytes": 10, "write_bytes": 4}):
                    if case == "cache":
                        with self.assertRaisesRegex(ValueError, "cache mismatch"):
                            telemetry.main()
                    else:
                        telemetry.main()
                summary = json.loads(next(root.glob("*/summary.json")).read_text())
                self.assertEqual(summary["status"], "failed" if case == "cache" else case)
                if case in ("slow", "quality"):
                    self.assertIn(case, out.getvalue().splitlines()[2])
                self.assertIn("read_bytes", summary["hardware"])
                if case != "cache":
                    self.assertIn("seconds", summary["stages"]["asr"])

    def test_subtitle_time_is_not_content(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "subtitles.json"
            def compute(ms, start):
                path.write_text(json.dumps(dict(kind="ocr", elapsed_ms=ms, cues=[dict(start_ms=start)])))
                return telemetry.artifact_digest(path)
            self.assertEqual(compute(10, 5), compute(40, 5))
            self.assertNotEqual(compute(10, 5), compute(10, 6))

    def test_project_concurrency_does_not_remove_asr_gate(self):
        import json
        from types import SimpleNamespace
        import os
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            source = Path(tmp) / "source.mp4"
            source.write_bytes(b"synthetic source")
            path = Path(tmp) / "baseline.json"
            path.write_text(json.dumps({
                "source_sha256": telemetry.digest(source), "reference": "synthetic baseline",
                "seconds": {"asr": 39},
            }))
            run = SimpleNamespace(summary={"mode": "project-run"})
            event = {
                "full": True, "subs": True, "burn": False, "source": str(source),
                "project": "qa", "voice": "hai-dang", "profile": "historical",
                "cloud": {"model": "gemini-helium-medium", "max_concurrent": 4},
            }
            with patch.object(telemetry, "DEFAULT", path):
                config = telemetry.baseline(run, event)
            self.assertEqual(config["seconds"]["asr"], 39)
            self.assertIn("screening", run.summary["translation_comparison"])
            with patch.object(telemetry, "DEFAULT", Path(tmp) / "missing.json"):
                self.assertEqual(telemetry.baseline(run, event), {})
            self.assertEqual(run.summary["source_sha256"], telemetry.digest(source))

    def test_cpu_intervals(self):
        rows = [dict(cpu_busy=0, cpu_idle=0, cpu_pct=95),
                dict(cpu_busy=1, cpu_idle=1, cpu_pct=50),
                dict(cpu_busy=1, cpu_idle=9, cpu_pct=0)]
        self.assertEqual(telemetry.aggregate(rows)["cpu_pct"], {"avg": 10, "peak": 50})

    def test_logical_cpu_intervals_are_reported_separately(self):
        def sample(*cores):
            return {"cpu_cores": [dict(cpu_busy=busy, cpu_idle=idle) for busy, idle in cores]}

        rows = [sample((0, 0), (0, 0)), sample((1, 1), (2, 0)), sample((1, 9), (3, 1))]
        self.assertEqual(telemetry.aggregate(rows)["cpu_core_pct"], [
            {"index": 0, "avg": 10, "peak": 50},
            {"index": 1, "avg": 75, "peak": 100},
        ])

    def test_explicit_workload_mismatch(self):
        import os
        import json
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "baseline.json"
            cfg = dict(mode="stage", full=True, subs=True, burn=False, profile="auto", project="qa",
                       voice="hai-dang", cloud={}, settings={}, reference="fixture", source_sha256="hash")
            path.write_text(json.dumps(cfg))
            with patch.dict(os.environ, DUB_QA_BASELINE=str(path), clear=True), patch.object(
                telemetry, "digest", return_value="hash"
            ):
                for key in ("voice", "project", "burn", "full", "profile", "cloud"):
                    event = dict(cfg, source="fixture")
                    event[key] = "wrong"
                    with self.assertRaisesRegex(ValueError, key):
                        telemetry.baseline(SimpleNamespace(summary={"mode":"stage"}), event)

    def test_reuse_complete_summary(self):
        import os
        import json
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "summary.json"
            event = dict(full=True, subs=True, burn=False, profile="auto", project="qa",
                         voice="hai-dang", cloud={}, source="sample")
            cfg = dict(event, mode="stage", status="ok", settings={}, source_sha256="hash",
                       stages={"asr":dict(seconds=39, cache={"stems":True}, status="ok", sha256="expected")})
            with patch.dict(os.environ, DUB_QA_BASELINE=str(path), clear=True), patch.object(
                telemetry, "digest", return_value="hash"
            ):
                path.write_text(json.dumps(cfg))
                run = SimpleNamespace(summary={"mode":"stage"})
                ref = telemetry.baseline(run, event)
                self.assertEqual(ref["seconds"]["asr"], 39)
                self.assertEqual(ref["cache"]["asr"], {"stems":True})
                self.assertEqual(ref["sha256"]["asr"], ["asr.json", "expected"])
                cfg["status"] = "slow"
                path.write_text(json.dumps(cfg))
                with self.assertRaisesRegex(ValueError, "completed"):
                    telemetry.baseline(run, event)
