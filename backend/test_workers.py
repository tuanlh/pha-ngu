"""Independent model-worker contract tests. Run with python -m unittest discover -s backend."""

from pathlib import Path
import os
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from asr import WINDOW, decode_windows, deduplicate, dialogue_lines
from common import Journal, REPLACE_RETRY_DELAYS, atomic_replace, bounded_env_int, read_json, write_json
from separate import resample
from translate import dialogue_prompt, mandarin, normalize_dialogue
from tts import valid_audio


class WorkerTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows file sharing behavior")
    def test_atomic_json_retry_recovers_after_a_real_windows_handle_closes(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.json"
            write_json(path, {"count": 1})
            with path.open(encoding="utf-8") as held:
                def release(_delay):
                    self.assertEqual(read_json(path), {"count": 1})
                    held.close()

                with patch("common.time.sleep", side_effect=release) as waited:
                    write_json(path, {"count": 2})
                waited.assert_called_once_with(REPLACE_RETRY_DELAYS[0])
            self.assertEqual(read_json(path), {"count": 2})

    def test_atomic_json_retries_windows_contention_without_removing_old_value(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.json"
            write_json(path, {"count": 1})
            replace = Path.replace
            failures = iter([5, 32, 33])

            def try_replace(temporary, target):
                winerror = next(failures, None)
                if winerror is None:
                    return replace(temporary, target)
                self.assertEqual(read_json(target), {"count": 1})
                self.assertEqual(read_json(temporary), {"count": 2})
                error = PermissionError("File busy")
                error.winerror = winerror
                raise error

            with patch.object(Path, "replace", autospec=True, side_effect=try_replace) as attempts, \
                 patch("common.time.sleep") as sleep:
                write_json(path, {"count": 2})
            self.assertEqual(attempts.call_count, 4)
            self.assertEqual(sleep.call_count, 3)
            self.assertEqual(read_json(path), {"count": 2})
            self.assertFalse(path.with_suffix(".json.tmp").exists())

    def test_atomic_replace_preserves_persistent_windows_error_after_bounded_retries(self):
        error = PermissionError("Permanently denied")
        error.winerror = 5
        with patch.object(Path, "replace", side_effect=error) as attempts, patch("common.time.sleep") as sleep:
            with self.assertRaises(PermissionError) as raised:
                atomic_replace(Path("voice.wav.tmp"), Path("voice.wav"))
        self.assertIs(raised.exception, error)
        self.assertEqual(attempts.call_count, len(REPLACE_RETRY_DELAYS) + 1)
        self.assertEqual(sleep.call_count, len(REPLACE_RETRY_DELAYS))

    def test_atomic_replace_propagates_nontransient_error_immediately(self):
        error = FileNotFoundError("Temporary file is missing")
        error.winerror = 2
        with patch.object(Path, "replace", side_effect=error) as attempts, patch("common.time.sleep") as sleep:
            with self.assertRaises(FileNotFoundError) as raised:
                atomic_replace(Path("voice.wav.tmp"), Path("voice.wav"))
        self.assertIs(raised.exception, error)
        attempts.assert_called_once()
        sleep.assert_not_called()

    def test_gpu_tuning_environment_values_are_bounded(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(bounded_env_int("DUB_TEST_SIZE", 2, 8), 2)
        with patch.dict(os.environ, {"DUB_TEST_SIZE": "8"}):
            self.assertEqual(bounded_env_int("DUB_TEST_SIZE", 2, 8), 8)
        for value in ("0", "9", "invalid"):
            with self.subTest(value=value), patch.dict(os.environ, {"DUB_TEST_SIZE": value}):
                with self.assertRaisesRegex(ValueError, "DUB_TEST_SIZE"):
                    bounded_env_int("DUB_TEST_SIZE", 2, 8)

    def test_whisper_uses_word_breaks_and_source_duration(self):
        words = [SimpleNamespace(start=index * 0.5, end=(index + 1) * 0.5,
                                 word="这" if index != 8 else "吗？") for index in range(21)]
        lines = list(dialogue_lines(SimpleNamespace(words=words), 9500))
        self.assertEqual([line["start_ms"] for line in lines], [0, 4500])
        self.assertEqual([line["end_ms"] for line in lines], [4500, 9500])
        self.assertTrue(lines[0]["zh"].endswith("？"))

    def test_whisper_does_not_place_one_word_across_a_long_gap(self):
        words = [SimpleNamespace(start=5.0, end=13.0, word="这到底"),
                 SimpleNamespace(start=13.0, end=14.0, word="装了多少水进去")]
        lines = list(dialogue_lines(SimpleNamespace(words=words), 20000))
        self.assertEqual(lines, [{"start_ms": 11650, "end_ms": 14000, "zh": "这到底装了多少水进去"}])

    def test_whisper_retries_credit_hallucination_on_detected_speech(self):
        import numpy as np

        class Model:
            def transcribe(self, audio, *, clip_timestamps, **settings):
                text = "请不吝点赞订阅转发" if clip_timestamps == "0" else "谁把破葫芦扔河里了"
                return [SimpleNamespace(words=[], start=3.5, end=5.0, text=text)], None

        with patch("faster_whisper.vad.get_speech_timestamps", return_value=[{"start": 56000, "end": 80000}]):
            lines = list(decode_windows(Model(), np.zeros(160000, dtype=np.float32), 10000))
        self.assertEqual(lines, [{"start_ms": 3500, "end_ms": 5000, "zh": "谁把破葫芦扔河里了"}])

    def test_whisper_only_deduplicates_overlapping_repetitions(self):
        lines = [{"start_ms": 100, "end_ms": 200, "zh": "是是"},
                 {"start_ms": 150, "end_ms": 220, "zh": "是，是"},
                 {"start_ms": 250, "end_ms": 340, "zh": "是是"}]
        self.assertEqual(deduplicate(lines), [lines[0], lines[2]])

    def test_concurrent_whisper_windows_publish_in_source_order(self):
        second_window_finished = Event()

        def decode(_model, _audio, _duration, start):
            if start == 0:
                self.assertTrue(second_window_finished.wait(2), "Second window did not execute concurrently")
            elif start == WINDOW:
                second_window_finished.set()
            return [start]

        with patch("asr.decode_window", side_effect=decode):
            lines = list(decode_windows(None, range(WINDOW * 3), 45000, workers=2))
        self.assertEqual(lines, [0, WINDOW, 2 * WINDOW])

    def test_translation_prompt_keeps_context_outside_the_source(self):
        lines = [{"start_ms": 0, "end_ms": 2000, "zh": "前一句"},
                 {"start_ms": 2000, "end_ms": 3000, "zh": "目标句"},
                 {"start_ms": 3000, "end_ms": 4500, "zh": "后一句"}]
        prompt = dialogue_prompt(lines, 1, retry=0)
        self.assertIn("Previous dialogue (for context only): 前一句", prompt)
        self.assertIn("Next dialogue (for context only): 后一句", prompt)
        self.assertEqual(prompt.split("[Source Text]\n")[-1], "目标句")

    def test_dialogue_context_repairs_mandarin_homophones_and_preserves_raw_text(self):
        pairs = [
            ("这黄布拉西的破玩意儿", "这黄不拉几的破玩意儿"),
            ("渴得嗓子冒烟", "渴得嗓子冒烟"),
            ("沈娘连口水都不让喝", "婶娘连口水都不让喝"),
            ("我眼花了", "我眼花了"),
            ("身边角了", "真变小了"),
            ("这破葫芦成青了", "这破葫芦成精了"),
            ("再小点", "再小点"),
            ("他听得懂", "它听得懂"),
            ("得藏起来", "得藏起来"),
            ("要是被沈娘发现", "要是被婶娘发现"),
            ("死哪儿去了", "死哪儿去了"),
            ("水还跳不跳了", "水还挑不挑了"),
            ("先藏好", "先藏好"),
            ("千万不能让水娘看见", "千万不能让婶娘看见"),
        ]
        original = [{"start_ms": index * 1000, "end_ms": (index + 1) * 1000, "zh": raw}
                    for index, (raw, _) in enumerate(pairs)]
        normalized = normalize_dialogue(original)
        self.assertEqual([mandarin(line) for line in normalized], [expected for _, expected in pairs])
        self.assertEqual([line["zh"] for line in normalized], [raw for raw, _ in pairs])
        self.assertEqual([(line["start_ms"], line["end_ms"]) for line in normalized],
                         [(line["start_ms"], line["end_ms"]) for line in original])

    def test_contextual_repair_leaves_unrelated_names_pronouns_and_verbs(self):
        raw = ["沈娘在家", "沈娘连口水都不让喝", "身边角了", "书架边角坏了", "他听得懂", "水还跳不跳了"]
        lines = [{"zh": zh} for zh in raw]
        self.assertEqual(normalize_dialogue(lines), lines)

    def test_translation_applies_cues_to_model_source(self):
        for source, cue in (("这黄不拉几的破玩意儿", "vàng khè"), ("婶娘连口水都不让喝", "thím"),
                            ("真变小了", "Nhỏ lại thật rồi!"), ("这破葫芦成精了", "hồ lô thành tinh"),
                            ("它听得懂", "Nó hiểu được!"), ("水还挑不挑了", "gánh nước"),
                            ("还不快把水挑满", "gánh nước cho đầy")):
            with self.subTest(source=source):
                line = {"start_ms": 0, "end_ms": 2000, "zh": "原始", "zh_corrected": source}
                prompt = dialogue_prompt([line], 0, retry=0)
                self.assertIn(cue, prompt)
                self.assertEqual(prompt.split("[Source Text]\n")[-1], source)

    def test_resume_rejects_a_corrupt_prefix_and_a_changed_input(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "source.json"
            state = Path(folder) / "checkpoint.json"
            lines = [{"start_ms": 0, "end_ms": 1000, "zh": "你好"},
                     {"start_ms": 1000, "end_ms": 2000, "zh": "再见"}]
            write_json(source, lines)
            journal = Journal(state, source, "test")
            journal.entries = [{**lines[0], "vi": "Xin chào"}, {**lines[1], "vi": None}]
            journal.save()
            resumed = Journal(state, source, "test")
            resumed.validate_prefix(lines, lambda _, entry: bool(entry["vi"]))
            self.assertEqual(resumed.entries, [{**lines[0], "vi": "Xin chào"}])
            write_json(source, lines[1:])
            self.assertEqual(Journal(state, source, "test").entries, [])

    def test_stem_rate_conversion_preserves_its_stereo_duration(self):
        import numpy as np

        input_wave = np.zeros((48000, 2), dtype=np.float32)
        intermediate = resample(input_wave, 48000, 44100)
        self.assertEqual(intermediate.shape, (44100, 2))
        self.assertEqual(resample(intermediate, 44100, 48000).shape, input_wave.shape)

    def test_tts_checkpoint_audio_header(self):
        import numpy as np
        import soundfile

        with TemporaryDirectory() as folder:
            path = Path(folder) / "000001.wav"
            self.assertFalse(valid_audio(soundfile, path))
            soundfile.write(path, np.arange(100, dtype=np.int16), 48000)
            self.assertTrue(valid_audio(soundfile, path))
            soundfile.write(path, np.arange(100, dtype=np.int16), 44100)
            self.assertFalse(valid_audio(soundfile, path))


if __name__ == "__main__":
    unittest.main()
