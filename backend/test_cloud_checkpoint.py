import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cloud_checkpoint import restore_batches, save_batch


class CheckpointTests(unittest.TestCase):
    def test_resume_preserves_valid_batches_and_rejects_changed_source_or_run(self):
        lines = [dict(start_ms=i * 10, end_ms=i * 10 + 9, zh="原文") for i in range(2)]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.json"
            saved = {}
            save_batch(path, "key", "model", saved, lines, 0, 1, {0: "Một"}, {0: "甲>乙"})
            save_batch(path, "key", "model", saved, lines, 1, 2, {1: "Hai"}, {})
            batches = [(0, 1), (1, 2)]
            self.assertEqual(restore_batches(path, "key", lines, batches),
                             (saved, {0: "Một", 1: "Hai"}, {0: "甲>乙"}))
            self.assertEqual(restore_batches(path, "other", lines, batches), ({}, {}, {}))
            lines[0]["zh"] = "新句"
            self.assertEqual(restore_batches(path, "key", lines, batches)[1:], ({1: "Hai"}, {}))

    def test_malformed_speaker_metadata_cannot_cross_batch_boundaries(self):
        lines = [dict(start_ms=i * 10, end_ms=i * 10 + 9, zh="原文") for i in range(2)]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.json"
            saved = {}
            save_batch(path, "key", "model", saved, lines, 0, 1, {0: "Một"}, {})
            for bad, expected in [("abc", {}), (12, {}), (["甲>乙", "bad"], {0: "甲>乙"})]:
                saved["0-1"]["who"] = bad
                path.write_text(json.dumps({"key": "key", "batches": saved}), encoding="utf8")
                self.assertEqual(restore_batches(path, "key", lines, [(0, 1), (1, 2)])[1:],
                                 ({0: "Một"}, expected))
