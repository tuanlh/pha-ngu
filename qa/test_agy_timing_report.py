import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from agy_timing_report import coverage, main, parts, report


class TimingTest(unittest.TestCase):
    def test_failed_preflight_does_not_invent_translation(self):
        result = report([dict(name="request", kind="probe", start=0, end=2)], None)
        self.assertIsNone(result["outside_active_s"])
        self.assertEqual(result["calls"], [])

    def test_voice_only_report_accepts_no_agy_log(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            profile = folder / "work" / "profiles" / "fixture"
            profile.mkdir(parents=True)
            (profile / "summary.json").write_text(json.dumps({
                "status": "ok", "stages": {"voice": {"seconds": 10}}, "total_s": 11,
            }))
            (folder / "timing.jsonl").write_text(json.dumps({
                "name": "voice_model_load", "start": 1, "end": 4, "ok": True,
            }))
            main(folder)
            result = json.loads((folder / "report.json").read_text())
        self.assertEqual(result["provider"]["records"], 0)
        self.assertEqual(result["phases"], {})
        self.assertEqual(result["local_model_phases"][0]["seconds"], 3)

    def test_parallel_streams_and_nested_requests(self):
        data = coverage([("vision", 1, 7), ("vision", 2, 3), ("review", 5, 8)])
        self.assertEqual(data["wall"], 7)
        self.assertEqual(data["parallel"], 3)
        self.assertEqual(data["exclusive"], {"vision": 4, "review": 1})

    def test_retry_partition(self):
        row = dict(start=0, admitted=1, spawn_begin=2, spawn_end=3, sent=4,
                   init=5, retry_begin=8, retry_end=10, end=11)
        result = {k: b-a for k, a, b in parts(row)}
        self.assertEqual(sum(result.values()), 11)
        self.assertEqual(result["backoff"], 2)
        self.assertEqual(result["incomplete"], 3)

    def test_local_preparation_and_cli_submission_are_disjoint(self):
        row = dict(start=0, admitted=1, prepared=3, spawn_begin=4, spawn_end=5,
                   sent=6, received=10, end=11)
        result = {k: b-a for k, a, b in parts(row)}
        self.assertEqual(result, {"queue": 1, "prepare": 2, "dispatch": 1, "start_check": 1,
                                  "submit": 1, "response": 4, "local": 1})

    def test_exclude_probe_and_queue(self):
        rows = [dict(name="worker", pid=1, start=0, end=8),
                dict(name="request", pid=2, start=0, end=99),
                dict(name="prefetch", pid=1, start=0, end=3),
                dict(name="prepare_bible", pid=1, start=0, end=4),
                dict(name="request", kind="main", thread=12, pid=1, start=1, admitted=4, sent=5,
                     received=6, end=7, attempt=1, ok=True)]
        result = report(rows, 9)
        self.assertEqual(result["front"]["parallel"], 3)
        self.assertEqual(result["active"]["wall"], 6)
        self.assertEqual(result["outside_active_s"], 3)
        self.assertEqual(result["totals"]["main"]["queue"], 3)
