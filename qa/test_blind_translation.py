import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import blind_translation as blind


class BlindTranslationTests(unittest.TestCase):
    def setUp(self):
        self.cases = [{"id": "sample-1", "clip": "sample", "A": "first", "B": "second"}]
        self.key = {"sample-1": {"A": "model-1", "B": "model-2"}}
        self.scores = {"sample-1": {"A": "pass", "B": "minor", "note": "B omits a qualifier."}}

    def test_duplicate_or_missing_cases_fail_coverage(self):
        with self.assertRaises(ValueError):
            blind.validate_scores(self.cases * 2, self.scores)
        with self.assertRaises(ValueError):
            blind.validate_scores(self.cases, {})

    def test_reveal_reads_key_after_freezing_validated_scores(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            blind.write(root / "blind.json", {"cases": self.cases})
            blind.write(root / "model-key.json", self.key)
            blind.write(root / "review.json", self.scores)
            original_read = blind.read

            def checked_read(path):
                if path.name == "model-key.json":
                    self.assertEqual(original_read(root / "scores-frozen.json"), self.scores)
                return original_read(path)

            with patch.object(blind.sys, "argv", ["blind_translation", "reveal", temp, str(root / "review.json")]):
                with patch.object(blind, "read", side_effect=checked_read):
                    blind.main()
            results = json.loads((root / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(results["all"]["model-2"]["minor"], 1)

    def test_packet_does_not_embed_model_names(self):
        gold = {"sample": {"cases": [{"id": "sample-1"}]}}
        runs = {"sample": {"model-1": {"sample-1": "first"}, "model-2": {"sample-1": "second"}}}
        packet, key = blind.make_packet(gold, runs, ["model-1", "model-2"])
        self.assertNotIn("model-", json.dumps(packet))
        self.assertEqual(set(key["sample-1"].values()), {"model-1", "model-2"})


if __name__ == "__main__":
    unittest.main()
