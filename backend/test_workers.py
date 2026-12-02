"""Independent model-worker contract tests. Run with python -m unittest discover -s backend."""

from pathlib import Path
from importlib.util import find_spec
import os
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from asr import WINDOW, decode_windows, deduplicate, dialogue_lines
from common import CODEC_REVISION, TTS_REVISION, Journal, REPLACE_RETRY_DELAYS, atomic_replace, bounded_env_int, read_json, write_json
from pcm import PcmAudio, wav_format
from separate import MODEL_RATE, overlap_vocals, vocals_at_source_rate, write_stems
from translate import dialogue_prompt, mandarin, normalize_dialogue
from tts import DEFAULT_BATCH_SIZE, journal_engine, valid_audio
from voices import DEFAULT_VOICE_ID, VOICE_ASSETS, selected_voice, voice_catalog


class WorkerTests(unittest.TestCase):
    def test_voice_selection_preserves_legacy_default_and_separates_checkpoints(self):
        with patch.dict(os.environ, {}, clear=True):
            default = selected_voice()
        self.assertEqual(default["id"], DEFAULT_VOICE_ID)
        self.assertEqual(journal_engine(default, DEFAULT_BATCH_SIZE), f"{TTS_REVISION}:{CODEC_REVISION}:Hải Đăng:v1")
        self.assertTrue(journal_engine(default, DEFAULT_BATCH_SIZE * 2).endswith(":batch=16"))
        with patch.dict(os.environ, {"DUB_VOICE_ID": "mai-anh"}):
            selected = selected_voice()
        self.assertEqual(selected["name"], "Mai Anh")
        self.assertNotEqual(journal_engine(default, DEFAULT_BATCH_SIZE), journal_engine(selected, DEFAULT_BATCH_SIZE))

    def test_invalid_voice_fails_before_model_loading(self):
        from tts import run

        with patch.dict(os.environ, {"DUB_VOICE_ID": "unlisted-voice"}):
            with self.assertRaisesRegex(ValueError, "unlisted-voice"):
                run(None, None)

    def test_voice_catalogue_matches_installed_presets_and_pcm_examples(self):
        import soundfile

        sdk = Path(find_spec("vieneu").origin).parent
        presets = read_json(sdk / "assets" / "voices_v3_turbo.json")["presets"]
        catalogue = voice_catalog()
        self.assertEqual({voice["name"] for voice in catalogue}, set(presets))
        self.assertEqual(len({voice["id"] for voice in catalogue}), len(catalogue))
        self.assertEqual({path.name for path in VOICE_ASSETS.glob("*.wav")}, {voice["sample"] for voice in catalogue})
        for voice in catalogue:
            with self.subTest(voice=voice["id"]):
                self.assertRegex(voice["id"], r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
                self.assertEqual(voice["sample"], f"{voice['id']}.wav")
                info = soundfile.info(VOICE_ASSETS / voice["sample"])
                self.assertEqual((info.format, info.subtype, info.samplerate, info.channels), ("WAV", "PCM_16", 48000, 1))
                self.assertTrue(2 <= info.duration <= 12)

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

    def test_resampled_pcm_windows_match_full_timeline_at_any_chunk_boundary(self):
        import numpy as np
        from scipy.signal import resample_poly
        import soundfile

        input_wave = np.random.default_rng(1).standard_normal((48019, 2), dtype=np.float32)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "audio.wav"
            soundfile.write(path, input_wave, 48000, subtype="FLOAT")
            with soundfile.SoundFile(path) as source:
                for rate, up, down, mono in [(44100, 147, 160, False), (16000, 1, 3, True)]:
                    audio = PcmAudio(source, rate, mono=mono)
                    streamed = np.concatenate([audio[start:start + 1199] for start in range(0, len(audio), 1199)])
                    whole = resample_poly(input_wave.mean(axis=1) if mono else input_wave, up, down, axis=0)
                    np.testing.assert_array_equal(streamed, whole)

    def test_streaming_overlap_add_matches_existing_full_buffer_at_tail_and_short_input(self):
        import numpy as np

        window = 16
        for frame_count in (5, 16, 17, 29, 7003):
            with self.subTest(frames=frame_count), patch("separate.progress"):
                samples = np.random.default_rng(frame_count).standard_normal((frame_count, 2), dtype=np.float32)
                padded = np.pad(samples, ((0, max(0, window - frame_count)), (0, 0)))
                last = len(padded) - window
                starts = list(range(0, last, window // 2)) + [last]
                weight = np.hamming(window).astype(np.float32)
                guide = np.arange(window, dtype=np.float32)[None, None, :] * np.float32(0.025)
                accum = np.zeros_like(padded)
                weights = np.zeros(len(padded), dtype=np.float32)
                for start in starts:
                    prediction = (padded[start:start + window].T[None, ...] * guide)[0].T
                    accum[start:start + window] += prediction * weight[:, None]
                    weights[start:start + window] += weight
                blocks = list(overlap_vocals(samples, window, 3, lambda inputs: inputs * guide))
                self.assertEqual([start for start, _ in blocks], starts)
                np.testing.assert_array_equal(np.concatenate([block for _, block in blocks]),
                                              (accum / weights[:, None])[:frame_count])

    def test_stem_outputs_are_exact_length_and_read_rf64(self):
        import numpy as np
        from scipy.signal import resample_poly
        import soundfile

        rng = np.random.default_rng(3)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for source_rate in (MODEL_RATE, 48000):
                with self.subTest(source_rate=source_rate), patch("separate.wav_format", return_value="RF64"):
                    path = root / "source.wav"
                    backing = root / "backing.wav"
                    clean = root / "vocals.wav"
                    samples = rng.integers(-32000, 32000, (80001, 2), dtype=np.int16)
                    soundfile.write(path, samples, source_rate, subtype="PCM_16", format="RF64")
                    with soundfile.SoundFile(path) as source:
                        model = PcmAudio(source, MODEL_RATE)
                        model_vocals = model[:] * np.float32(0.75)
                        blocks = iter([(0, model_vocals[:1024]), (1024, model_vocals[1024:])])
                        with vocals_at_source_rate(soundfile, blocks, source, len(model), backing) as aligned:
                            write_stems(soundfile, aligned, source, backing, clean)
                    expected = model_vocals if source_rate == MODEL_RATE else resample_poly(model_vocals, 160, 147, axis=0)
                    expected = expected[:len(samples)]
                    self.assertEqual(soundfile.info(backing).format, "RF64")
                    self.assertEqual(soundfile.info(clean).frames, len(samples))
                    np.testing.assert_allclose(soundfile.read(clean, dtype="float32")[0],
                                               np.clip(expected, -1, 1), atol=1 / 32768, rtol=0)
                    self.assertFalse((root / "backing.wav.model-vocals.tmp").exists())
        self.assertEqual(wav_format(44100 * 180, 2, 2), "WAV")
        self.assertEqual(wav_format(44100 * 60 * 420, 2, 2), "RF64")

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
