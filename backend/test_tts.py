"""Tests for VieNeu TTS super-batching, overlapped I/O, and checkpoint resume."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

BACKEND_DIR = str(Path(__file__).resolve().parent)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import tts  # noqa: E402


class FakeTorch:
    def manual_seed(self, _seed):
        pass


class FakeModel:
    def __init__(self):
        self.calls = []

    def get_preset_voice(self, _name):
        return {"preset": "hai-dang"}

    def infer_batch(self, batch_texts, voice=None, batch_size=None):
        self.calls.append((len(batch_texts), batch_size))
        return [np.full(4800, 0.25, dtype=np.float32) for _ in batch_texts]


class TtsRunTests(unittest.TestCase):
    def _lines(self, count):
        return [
            {"start_ms": i * 2000, "end_ms": i * 2000 + 1500, "zh": "你好", "vi": f"Câu số {i + 1}."}
            for i in range(count)
        ]

    def test_super_batching_and_per_super_batch_journal_save(self):
        fake_model = FakeModel()
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "translation.json"
            out = tmp_path / "voice"
            src.write_text(json.dumps(self._lines(10), ensure_ascii=False), encoding="utf-8")

            save_calls = []
            orig_save = tts.Journal.save

            def spy_save(self_journal):
                save_calls.append(len(self_journal.entries))
                return orig_save(self_journal)

            with (
                patch.dict(os.environ, {"DUB_TTS_BATCH": "2"}),
                patch.object(tts, "require_cuda", return_value=FakeTorch()),
                patch.object(tts, "load_model", return_value=fake_model),
                patch.object(tts, "progress"),
                patch.object(tts.Journal, "save", spy_save),
            ):
                tts.run(src, out)

            # super_batch = 2 * 4 = 8 -> two super-batches: 8 lines, then 2 lines
            self.assertEqual(fake_model.calls, [(8, 2), (2, 2)])
            self.assertEqual(save_calls, [8, 10])
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest), 10)
            self.assertEqual([m["audio"] for m in manifest], [f"{i:06}.wav" for i in range(1, 11)])
            for m in manifest:
                self.assertTrue((out / m["audio"]).is_file())

    def test_resume_skips_completed_prefix(self):
        fake_model = FakeModel()
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "translation.json"
            out = tmp_path / "voice"
            src.write_text(json.dumps(self._lines(6), ensure_ascii=False), encoding="utf-8")

            with (
                patch.dict(os.environ, {"DUB_TTS_BATCH": "1"}),
                patch.object(tts, "require_cuda", return_value=FakeTorch()),
                patch.object(tts, "load_model", return_value=fake_model),
                patch.object(tts, "progress"),
            ):
                tts.run(src, out)

            # Remove the last 2 WAVs so resume must regenerate only lines 5 and 6
            (out / "000005.wav").unlink()
            (out / "000006.wav").unlink()
            resumed_model = FakeModel()
            with (
                patch.dict(os.environ, {"DUB_TTS_BATCH": "1"}),
                patch.object(tts, "require_cuda", return_value=FakeTorch()),
                patch.object(tts, "load_model", return_value=resumed_model),
                patch.object(tts, "progress"),
            ):
                tts.run(src, out)

            self.assertEqual(resumed_model.calls, [(2, 1)])
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest), 6)
            self.assertTrue((out / "000005.wav").is_file())
            self.assertTrue((out / "000006.wav").is_file())


if __name__ == "__main__":
    unittest.main()
