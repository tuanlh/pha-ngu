"""Tests for VieNeu TTS super-batching, overlapped I/O, and checkpoint resume."""

import json
import os
from pathlib import Path
from struct import pack
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import numpy as np
import psutil

BACKEND_DIR = str(Path(__file__).resolve().parent)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import cpu_affinity  # noqa: E402
import tts  # noqa: E402


class VoiceCpuTests(unittest.TestCase):
    def test_cpu_set_parser_uses_record_sizes_and_group_relative_indexes(self):
        def record(group, logical, efficiency, reserved_bytes):
            return pack("<IIIHBBBBB", 19 + reserved_bytes, 0, 100, group, logical, 0, 0, 0, efficiency) + bytes(reserved_bytes)

        self.assertEqual(cpu_affinity.cpu_efficiency_classes(record(0, 6, 1, 13) + record(0, 9, 0, 21)), {6: 1, 9: 0})
        self.assertEqual(cpu_affinity.cpu_efficiency_classes(record(0, 6, 1, 13) + record(1, 6, 0, 13)), {})
        self.assertEqual(cpu_affinity.cpu_efficiency_classes(record(0, 6, 1, 13)[:-1]), {})

    def test_voice_prefers_performance_cpus(self):
        process = Mock()
        process.cpu_affinity.return_value = list(range(8))
        efficiencies = dict(enumerate([0, 0, 0, 0, 1, 1, 1, 1]))
        with (
            patch.object(cpu_affinity.sys, "platform", "win32"),
            patch.object(cpu_affinity, "read_cpu_efficiency_classes", return_value=efficiencies),
            patch.object(psutil, "Process", return_value=process),
        ):
            cpu_affinity.prefer_performance_cores("voice")
        process.cpu_affinity.assert_called_with([4, 5, 6, 7])

    def test_voice_respects_narrow_parent_affinity_and_unknown_topology(self):
        process = Mock()
        process.cpu_affinity.return_value = [1, 2, 5, 6]
        for efficiencies in ({i: 0 for i in range(8)}, {i: i // 4 for i in range(8)}, {}):
            with (
                self.subTest(efficiencies=efficiencies),
                patch.object(cpu_affinity.sys, "platform", "win32"),
                patch.object(cpu_affinity, "read_cpu_efficiency_classes", return_value=efficiencies),
                patch.object(psutil, "Process", return_value=process),
            ):
                cpu_affinity.prefer_performance_cores("voice")
        self.assertTrue(all(not call.args for call in process.cpu_affinity.call_args_list))
        self.assertEqual(process.cpu_affinity.call_count, 1)

    def test_voice_can_run_without_affinity_support(self):
        with patch.object(cpu_affinity.sys, "platform", "win32"), patch.dict(sys.modules, {"psutil": None}):
            cpu_affinity.prefer_performance_cores("voice")

    def test_voice_affinity_can_be_disabled_for_a_control_run(self):
        with (
            patch.object(cpu_affinity.sys, "platform", "win32"),
            patch.dict(os.environ, {"DUB_PREFER_PERFORMANCE_CORES": "0"}),
            patch.object(cpu_affinity, "read_cpu_efficiency_classes") as read,
        ):
            cpu_affinity.prefer_performance_cores("voice")
        read.assert_not_called()

    def test_dedicated_asr_and_voice_workers_set_affinity_before_model_run(self):
        import worker
        import asr

        for module, name, event in ((tts, "tts", "voice"), (asr, "asr", "asr")):
            calls = []
            with self.subTest(stage=name), TemporaryDirectory() as tmp:
                source = Path(tmp) / "input"
                source.touch()
                args = ["worker.py", name, "--input", str(source), "--output", str(Path(tmp) / "output")]
                with (
                    patch.object(sys, "argv", args),
                    patch.dict(os.environ),
                    patch.object(cpu_affinity, "prefer_performance_cores", side_effect=calls.append),
                    patch.object(module, "run", side_effect=lambda *_: calls.append("model")),
                ):
                    self.assertEqual(worker.main(), 0)
            self.assertEqual(calls, [event, "model"])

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
