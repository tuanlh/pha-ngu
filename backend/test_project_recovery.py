import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "qa"))
import cloud_translate
import job_metrics
import project_bible
import project_sync
import series_quality


class SyncTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.job = Path(temp.name)
        self.project = self.job / "project"
        self.path = self.job / "project-sync.json"
        original = project_bible.empty("p")
        project_bible.save(self.project, original)
        project_sync.queue(self.job, original, {"summary": "one"}, "1", "title", "auto_merge_safe", None, [])

    def retry(self):
        project_sync.retry(self.job, self.project, "p", "1")

    def test_write_failure_keeps_pending_and_local_retry_finishes(self):
        with patch.object(project_bible, "_commit", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                self.retry()
        self.assertEqual(json.loads(self.path.read_text())["state"], "pending")
        with patch.object(cloud_translate, "Client", side_effect=AssertionError):
            self.retry()
        self.assertEqual(json.loads(self.path.read_text())["state"], "synced")
        self.assertEqual(project_bible.load(self.project, "p")["story_memory"]["rolling_summary"], "one")

    def test_lost_acknowledgement_does_not_reapply_old_episode(self):
        with patch.object(project_sync, "write_json", side_effect=OSError):
            with self.assertRaises(OSError):
                self.retry()
        saved = project_bible.load(self.project, "p")
        saved["story_memory"]["rolling_summary"] = "user edit"
        project_bible.save(self.project, saved)
        self.retry()
        self.retry()
        self.assertEqual(project_bible.load(self.project, "p"), saved)

    def test_reject_cross_project_and_cross_episode_replay(self):
        for pid, ep in [("q", "1"), ("p", "2")]:
            with self.assertRaises(ValueError):
                project_sync.retry(self.job, self.project, pid, ep)
        self.assertEqual(json.loads(self.path.read_text())["state"], "pending")


class QualityTests(unittest.TestCase):
    def test_address_gender_uses_named_listener_not_voice(self):
        cast = [{"zh": "张明", "vi": "Trương Minh", "gender": "male"}]
        line = dict(zh="张明你去哪了", gender="female", start_ms=0, end_ms=3000)
        vi = "Trương Minh, cô đi đâu rồi?"
        notes = cloud_translate.line_problems(line, vi, {"characters": cast})
        self.assertTrue(any("listener" in note for note in notes))
        self.assertEqual(cloud_translate.finish_line(line, vi, SimpleNamespace(historical=False), cast),
                         "Trương Minh, đi đâu rồi?")
        self.assertEqual(cloud_translate.direct_address("苏月，你来了", "Tô Nguyệt, anh đến rồi.",
                         [{"zh": "苏月", "vi": "Tô Nguyệt", "gender": "female"}]), "Tô Nguyệt, đến rồi.")

    def test_ambiguous_names_titles_and_indirect_address_are_preserved(self):
        cast = [{"zh": "张明", "vi": "Trương Minh", "gender": "male"}]
        for source, text, people in [
                ("张明你的朋友", "Trương Minh, cô đi đâu?", cast),
                ("张明你去哪了", "Trương Minh, cô nương đâu rồi?", cast),
                ("张明你去哪了", "Trương Minh, cô đi đâu?", cast * 2),
                ("张明你们去哪了", "Trương Minh, cô đi đâu?", cast)]:
            self.assertEqual(cloud_translate.direct_address(source, text, people), text)

    def test_daring_distinguishes_negative_answers_and_questions(self):
        from translate import detect_dropped_negation
        self.assertTrue(detect_dropped_negation("草民不敢。", "Thảo dân dám."))
        for zh, vi in [("我不敢", "Ta nào dám."), ("属下不敢", "Thuộc hạ không dám."),
                       ("你敢不敢", "Dám"), ("我不是不敢", "Ta dám.")]:
            self.assertFalse(detect_dropped_negation(zh, vi))

    def test_regressions_are_not_cancelled_out_by_an_equal_number_of_fixes(self):
        def issue(ep):
            return {"episode": ep, "start_ms": 42, "errors": ["speaker"]}
        diff = series_quality.compare({"findings": [issue("1"), issue("2")]},
                                      {"findings": [issue("2"), issue("3")]})
        for key, ep in (("fixed", "1"), ("remaining", "2"), ("introduced", "3")):
            self.assertEqual(diff[key], [(ep, 42, "speaker")])

    def test_benchmark_catches_missing_changed_and_reversed_rows(self):
        case = dict(start_ms=1, zh="属下不敢", speaker="A>B", term="rank", require="không")
        gold = {"terms": {"rank": "thuộc hạ"}, "episodes": {"1": [case], "2": [case]}}
        row = dict(start_ms=1, zh="属下不敢", vi="Ta dám.", speaker_guess="B>A")
        result = series_quality.evaluate(gold, {"1": [row]})
        self.assertEqual(result["passed"], 0)
        self.assertTrue({"term", "meaning", "speaker", "negation"} <= set(result["findings"][0]["errors"]))
        self.assertIn("source_missing_or_changed", result["findings"][1]["errors"])
        self.assertFalse(series_quality.evaluate(gold, {"1": [dict(row, zh="x")]})["passed"])


class MetricTests(unittest.TestCase):
    def test_openai_vs_anthropic_cache_accounting(self):
        prices = {"test": dict(input=1, output=2, cached=.5, write=3)}
        row = dict(model="test", format="openai", input_tokens=10, cached_tokens=4, output_tokens=2)
        self.assertAlmostEqual(job_metrics.estimate(row, prices), 12e-6)
        self.assertAlmostEqual(job_metrics.estimate(dict(row, format="anthropic", cache_write_tokens=1), prices), 19e-6)
        self.assertIsNone(job_metrics.estimate(row, {}))
        self.assertIsNone(job_metrics.estimate(dict(row, usage_reported=False), prices))

    def test_request_time_and_stage_time_are_distinct_and_retries_not_double_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "job.json").write_text(json.dumps(dict(id="1", stage_elapsed_ms={"translate": 100})))
            log = folder / "cloud-usage.jsonl"
            event = dict(stage="translate", kind="review", ms=80, model="m", format="openai")
            log.write_text(chr(10).join(json.dumps(e) for e in [
                dict(event, ok=False, attempt=1),
                dict(event, ok=True, attempt=2, input_tokens=7, output_tokens=3, cached_tokens=0)]))
            stage = job_metrics.report(folder, {"m": dict(input=1, output=1)})["stages"]["translate"]
            self.assertEqual((stage["elapsed_ms"], stage["operations"]["review"]["request_ms"]), (100, 160))
            self.assertEqual((stage["requests"], stage["retries"], stage["failed_attempts"]), (1, 1, 1))
            self.assertAlmostEqual(stage["estimated_usd"], 10e-6)
            self.assertAlmostEqual(stage["operations"]["review"]["estimated_usd"], 10e-6)
            self.assertEqual(stage["operations"]["review"]["input_tokens"], 7)
            log.write_text(log.read_text() + chr(10) + "{")
            self.assertIsNone(job_metrics.report(folder, {})["stages"]["translate"]["estimated_usd"])
