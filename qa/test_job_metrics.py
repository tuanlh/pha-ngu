import json
from pathlib import Path
import tempfile
import unittest

from job_metrics import report


class JobMetricsTests(unittest.TestCase):
    def test_recovered_usage_is_counted_once_without_assigning_it_to_a_kind(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "job.json").write_text('{"id":"fixture"}', encoding="utf8")
            rows = [
                {"kind": "main", "output_tokens": 100},
                {"kind": "review"},
                {"kind": "fix", "output_tokens": 200, "usage_span_turns": {"output_tokens": 2}},
                {"kind": "fix", "ok": False, "input_tokens": 17, "usage_reported": True},
            ]
            (folder / "cloud-usage.jsonl").write_text(
                "\n".join(json.dumps({"stage": "translate", "ok": True, **row}) for row in rows),
                encoding="utf8",
            )
            stage = report(folder, {})["stages"]["translate"]
            self.assertIsNone(stage["output_tokens"])
            self.assertEqual(stage["observed_token_subtotal"], {"input_tokens": 17, "output_tokens": 300})
            self.assertEqual(stage["usage_not_attributed_to_operation"]["output_tokens"], 200)
            self.assertEqual(stage["operations"]["main"]["output_tokens"], 100)
            self.assertIsNone(stage["operations"]["fix"]["output_tokens"])


if __name__ == "__main__":
    unittest.main()
