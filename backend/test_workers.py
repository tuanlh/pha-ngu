"""Independent model-worker contract tests. Run with python -m unittest discover -s backend."""

from pathlib import Path
from importlib.util import find_spec
from contextlib import nullcontext
import json
import os
import sys
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

BACKEND_DIR = str(Path(__file__).resolve().parent)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from asr import deduplicate, split_aligned_utterances
from common import CODEC_REVISION, TTS_REVISION, Journal, REPLACE_RETRY_DELAYS, atomic_replace, bounded_env_int, read_json, write_json
from describe import INPUT_BYTES, run as run_description, transcript_chunks
from gender import MAX_SAMPLES, MIN_SAMPLES, slice_audio
from pcm import PcmAudio, wav_format
from separate import MODEL_RATE, overlap_vocals, vocals_at_source_rate, write_stems
from translate import dialogue_prompt, mandarin, normalize_dialogue
from tts import DEFAULT_BATCH_SIZE, journal_engine, run as run_tts, valid_audio
from voices import (
    DEFAULT_FEMALE_VOICE_ID, DEFAULT_MALE_VOICE_ID, DEFAULT_VOICE_ID, VOICE_ASSETS,
    find_voice, selected_voice, selected_voices, voice_catalog,
)


class WorkerTests(unittest.TestCase):
    def test_description_uses_head_middle_and_tail_then_reuses_checkpoint(self):
        lines = [
            {"start_ms": i * 150_000, "zh": marker, "vi": marker + " từ" * 950}
            for i, marker in enumerate(("ĐẦU", "GIỮA", "CUỐI"))
        ]
        chunks = transcript_chunks(lines)
        self.assertGreater(len(chunks), 2)
        self.assertTrue(all(len(chunk.encode("utf-8")) <= INPUT_BYTES for chunk in chunks))
        with TemporaryDirectory() as folder:
            source = Path(folder) / "translation.json"
            output = Path(folder) / "description.json"
            write_json(source, lines)
            prompts = []

            def chat(_, __, ___, prompt, **kwargs):
                prompts.append(prompt)
                response = next(
                    (m for m in ("ĐẦU", "GIỮA", "CUỐI") if m in prompt), ""
                ) if len(prompts) <= 3 else " ".join(["chữ"] * 510)
                return json.dumps({"description": response})

            with patch("describe.refine_server", side_effect=lambda *a, **k: nullcontext((None, ""))), \
                    patch("describe._chat", side_effect=chat), patch("describe.progress"):
                run_description(source, output)
                self.assertEqual(len(prompts), 4)
                for marker in ("ĐẦU", "GIỮA", "CUỐI"):
                    self.assertIn(marker, prompts[-1])
                self.assertEqual(len(read_json(output)["description"].split()), 500)
                output.unlink()
                run_description(source, output)
                self.assertEqual(len(prompts), 4)

    def test_voice_selection_preserves_legacy_default_and_separates_checkpoints(self):
        with patch.dict(os.environ, {}, clear=True):
            default = selected_voice()
            defaults = selected_voices()
        self.assertEqual(default["id"], DEFAULT_VOICE_ID)
        self.assertEqual(defaults["male"]["id"], DEFAULT_MALE_VOICE_ID)
        self.assertEqual(defaults["female"]["id"], DEFAULT_FEMALE_VOICE_ID)
        self.assertEqual(
            journal_engine(defaults, DEFAULT_BATCH_SIZE),
            f"{TTS_REVISION}:{CODEC_REVISION}:male={DEFAULT_MALE_VOICE_ID}:female={DEFAULT_FEMALE_VOICE_ID}:v2",
        )
        self.assertTrue(journal_engine(defaults, DEFAULT_BATCH_SIZE * 2).endswith(":batch=16"))
        with patch.dict(os.environ, {"DUB_VOICE_ID": "mai-anh"}, clear=True):
            selected = selected_voice()
            legacy_pair = selected_voices()
        self.assertEqual(selected["name"], "Mai Anh")
        self.assertEqual(legacy_pair["male"]["id"], "mai-anh")
        self.assertEqual(legacy_pair["female"]["id"], DEFAULT_FEMALE_VOICE_ID)
        self.assertNotEqual(journal_engine(defaults, DEFAULT_BATCH_SIZE), journal_engine(legacy_pair, DEFAULT_BATCH_SIZE))

    def test_selected_voices_resolves_male_female_and_rejects_wrong_gender(self):
        with patch.dict(os.environ, {"DUB_MALE_VOICE_ID": "quang-son", "DUB_FEMALE_VOICE_ID": "mai-anh"}, clear=True):
            pair = selected_voices()
        self.assertEqual(pair["male"]["id"], "quang-son")
        self.assertEqual(pair["female"]["id"], "mai-anh")
        self.assertEqual(find_voice("quang-son")["gender"], "male")
        self.assertEqual(find_voice("mai-anh")["gender"], "female")

        with patch.dict(os.environ, {"DUB_MALE_VOICE_ID": "mai-anh"}, clear=True):
            with self.assertRaisesRegex(ValueError, "mai-anh"):
                selected_voices()
        with patch.dict(os.environ, {"DUB_FEMALE_VOICE_ID": "hai-dang"}, clear=True):
            with self.assertRaisesRegex(ValueError, "hai-dang"):
                selected_voices()

    def test_invalid_voice_fails_before_model_loading(self):
        with patch.dict(os.environ, {"DUB_VOICE_ID": "unlisted-voice"}, clear=True):
            with self.assertRaisesRegex(ValueError, "unlisted-voice"):
                run_tts(None, None)

    def test_voice_catalogue_matches_installed_presets_and_pcm_examples(self):
        import soundfile

        sdk = Path(find_spec("vieneu").origin).parent
        presets = read_json(sdk / "assets" / "voices_v3_turbo.json")["presets"]
        catalogue = voice_catalog()
        self.assertEqual(len(catalogue), 25)
        self.assertEqual({voice["name"] for voice in catalogue}, set(presets))
        self.assertEqual(len({voice["id"] for voice in catalogue}), len(catalogue))
        self.assertEqual({path.name for path in VOICE_ASSETS.glob("*.wav")}, {voice["sample"] for voice in catalogue})
        male_count = sum(1 for voice in catalogue if voice.get("gender") == "male")
        female_count = sum(1 for voice in catalogue if voice.get("gender") == "female")
        self.assertEqual((male_count, female_count), (14, 11))
        for voice in catalogue:
            with self.subTest(voice=voice["id"]):
                self.assertIn(voice.get("gender"), {"male", "female"})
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

    def test_vad_overlap_deduplicates_boundary_speech_and_leaves_silence_empty(self):
        import numpy as np
        from asr import SAMPLE_RATE, speech_chunks

        audio = np.zeros(62 * SAMPLE_RATE, dtype=np.float32)
        boundary = [
            [{"start": 59 * SAMPLE_RATE, "end": 61 * SAMPLE_RATE}],
            [{"start": 2 * SAMPLE_RATE, "end": 4 * SAMPLE_RATE}],
        ]
        with patch("faster_whisper.vad.get_speech_timestamps", side_effect=boundary):
            self.assertEqual(speech_chunks(audio, 62000), [(59 * SAMPLE_RATE, 61 * SAMPLE_RATE)])
        with patch("faster_whisper.vad.get_speech_timestamps", return_value=[]):
            self.assertEqual(speech_chunks(audio, 62000), [])

    def test_asr_drops_aligner_tokens_outside_the_speech_chunk(self):
        items = [
            SimpleNamespace(text="嗯", start_time=0.1, end_time=0.3),
            SimpleNamespace(text="多", start_time=2, end_time=2.1),
        ]
        rows = split_aligned_utterances("嗯。多", items, 175398, 176058)
        self.assertEqual(rows, [{"start_ms": 175498, "end_ms": 175698, "zh": "嗯。"}])

    def test_asr_splits_short_turns_at_audible_pause(self):
        words = "水来了那碗水不能喝"
        items = [
            SimpleNamespace(text=word, start_time=i * .2, end_time=(i+1) * .2)
            for i, word in enumerate(words)
        ]
        for item in items[3:]:
            item.start_time += .45
            item.end_time += .45
        rows = split_aligned_utterances("水来了，那碗水不能喝。", items, 0, 3000)
        self.assertEqual([r["zh"] for r in rows], ["水来了", "那碗水不能喝。"])

    def test_qwen3_aligned_utterance_splitting_preserves_punctuation_and_bounds(self):
        text = "大牛，咱们就这么扔了？晚了，福叔又要扣工钱。"
        chars = [ch for ch in text if ch not in "，。？"]
        items = [
            SimpleNamespace(text=ch, start_time=i * 0.25, end_time=(i + 1) * 0.25)
            for i, ch in enumerate(chars)
        ]
        lines = split_aligned_utterances(text, items, chunk_offset_ms=1000, duration_ms=10000)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0]["zh"].endswith("？"))
        self.assertTrue(lines[1]["zh"].endswith("。"))
        self.assertEqual(lines[0]["start_ms"], 1000)
        self.assertGreater(lines[1]["start_ms"], lines[0]["start_ms"])
        self.assertLessEqual(lines[1]["end_ms"], 10000)

    def test_asr_only_deduplicates_overlapping_repetitions(self):
        lines = [{"start_ms": 100, "end_ms": 200, "zh": "是是"},
                 {"start_ms": 150, "end_ms": 220, "zh": "是，是"},
                 {"start_ms": 250, "end_ms": 340, "zh": "是是"}]
        self.assertEqual(deduplicate(lines), [lines[0], lines[2]])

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

    def test_gender_slice_audio_pads_short_and_truncates_long_clips(self):
        import numpy as np

        audio = np.ones(16000 * 20, dtype=np.float32) * 0.5
        short_clip = slice_audio(audio, 0, 100)
        self.assertEqual(len(short_clip), MIN_SAMPLES)
        self.assertEqual(short_clip[0], 0.5)
        self.assertEqual(short_clip[-1], 0.0)

        long_clip = slice_audio(audio, 0, 19000)
        self.assertEqual(len(long_clip), MAX_SAMPLES)

    def test_translation_preserves_gender_and_uses_dual_narrator_prompt(self):
        lines = [
            {"start_ms": 0, "end_ms": 1500, "zh": "这黄布拉西的破玩意儿", "gender": "male", "gender_confidence": 0.91},
            {"start_ms": 1600, "end_ms": 3000, "zh": "你好", "gender": "female", "gender_confidence": 0.88},
        ]
        normalized = normalize_dialogue(lines)
        self.assertEqual(normalized[0]["gender"], "male")
        self.assertEqual(normalized[0]["gender_confidence"], 0.91)
        self.assertEqual(normalized[1]["gender"], "female")
        self.assertEqual(normalized[1]["gender_confidence"], 0.88)
        prompt = dialogue_prompt(normalized, 0, retry=0)
        self.assertNotIn("one Vietnamese narrator", prompt)
        self.assertIn("male voice for male speakers, female voice for female speakers", prompt)

    def test_tts_dual_voice_assigns_gender_presets_and_preserves_order(self):
        import numpy as np

        calls = []

        class FakeModel:
            def get_preset_voice(self, name):
                return f"voice:{name}"

            def infer_batch(self, texts, *, voice, batch_size):
                calls.append((voice, list(texts), batch_size))
                return [np.full(4800, 0.25, dtype=np.float32) for _ in texts]

        fake_torch = SimpleNamespace(manual_seed=lambda _seed: None)
        lines = [
            {"start_ms": 0, "end_ms": 1000, "zh": "男一", "vi": "Nam một", "gender": "male", "gender_confidence": 0.95},
            {"start_ms": 1000, "end_ms": 2000, "zh": "男二", "vi": "Nam hai", "gender": "male", "gender_confidence": 0.92},
            {"start_ms": 2000, "end_ms": 3000, "zh": "女一", "vi": "Nữ một", "gender": "female", "gender_confidence": 0.97},
            {"start_ms": 3000, "end_ms": 4000, "zh": "旧一", "vi": "Di sản"},
        ]

        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "translation.json"
            output = root / "voice"
            write_json(source, lines)
            with patch.dict(os.environ, {"DUB_MALE_VOICE_ID": "hai-dang", "DUB_FEMALE_VOICE_ID": "truc-ly"}, clear=True), \
                 patch("tts.require_cuda", return_value=fake_torch), \
                 patch("tts.load_model", return_value=FakeModel()), \
                 patch("tts.progress"):
                run_tts(source, output)

            manifest = read_json(output / "manifest.json")
            self.assertEqual([row["vi"] for row in manifest], ["Nam một", "Nam hai", "Nữ một", "Di sản"])
            self.assertEqual([row["gender"] for row in manifest], ["male", "male", "female", "male"])
            self.assertEqual([row["voice_id"] for row in manifest], ["hai-dang", "hai-dang", "truc-ly", "hai-dang"])
            self.assertEqual([row["audio"] for row in manifest], ["000001.wav", "000002.wav", "000003.wav", "000004.wav"])
            self.assertEqual([row["audio_ms"] for row in manifest], [100, 100, 100, 100])
            self.assertEqual(
                calls,
                [
                    ("voice:Hải Đăng", ["Nam một", "Nam hai"], DEFAULT_BATCH_SIZE),
                    ("voice:Trúc Ly", ["Nữ một"], DEFAULT_BATCH_SIZE),
                    ("voice:Hải Đăng", ["Di sản"], DEFAULT_BATCH_SIZE),
                ],
            )

    def test_pinyin_guardrail_allows_homophones_and_blocks_rewrites(self):
        from refine import is_valid_homophone_edit, merge_bible

        self.assertTrue(is_valid_homophone_edit("没有乡也没有供桌", "没有香也没有供桌"))
        self.assertTrue(is_valid_homophone_edit("这可是金蝉", "这可是金蟾"))
        self.assertFalse(is_valid_homophone_edit("古井", "古病"))
        self.assertFalse(is_valid_homophone_edit("一百两", "一万两"))
        self.assertFalse(is_valid_homophone_edit("金蝉要用100两", "金蟾要用900两"))
        self.assertFalse(is_valid_homophone_edit("他家", "她家"))
        self.assertFalse(is_valid_homophone_edit("没有乡也没有供桌", "没有香也没有供桌。"))
        self.assertFalse(is_valid_homophone_edit("这可是金蝉", "这是一只大老虎"))
        self.assertFalse(is_valid_homophone_edit("你好", "你好"))

        bible = merge_bible({}, {
            "summary": "Câu chuyện tượng Cóc Vàng nhà họ Chu.",
            "characters": [{"zh": "小满", "vi": "Tiểu Mãn", "gender": "female", "role": "con gái"}],
            "glossary": [{"zh": "镇泉金蟾", "vi": "Cóc Vàng Trấn Tuyền", "note": "tượng đá"}],
            "homophone_fixes": [
                {"wrong": "金蝉", "right": "金蟾", "reason": "cóc vàng"},
                {"wrong": "金蝉", "right": "大象", "reason": "invalid"},
            ],
        })
        self.assertEqual(len(bible["homophone_fixes"]), 1)
        self.assertEqual(bible["homophone_fixes"][0]["right"], "金蟾")

        preserved = normalize_dialogue([
            {"start_ms": 0, "end_ms": 2000, "zh": "镇权金蝉", "zh_corrected": "镇泉金蟾"},
        ])
        self.assertEqual(preserved[0]["zh_corrected"], "镇泉金蟾")

    def test_contextual_rule_clears_a_reverted_homophone_correction(self):
        original = {"zh": "葫芦成精了", "zh_corrected": "葫芦成青了"}
        self.assertEqual(normalize_dialogue([original]), [{"zh": "葫芦成精了"}])

    def test_truncated_film_bible_is_retried_in_smaller_chunks(self):
        from refine import build_film_bible

        lines = [{"zh": "这是一只金蟾。"} for _ in range(40)]
        good = '{"summary":"A golden toad appears","characters":[],"glossary":[]}'
        with patch("refine._chat", side_effect=[ValueError("length"), good, good]), patch("refine.progress"):
            bible, complete = build_film_bible(None, None, lines)
        self.assertTrue(complete)
        self.assertEqual(bible["summary"], "A golden toad appears")

    def test_film_glossary_cannot_change_an_observed_term_to_its_homophone(self):
        from refine import repair_block
        lines = [{"zh": "山上有清心草", "gender": "male"}]
        bible = {"glossary": [{"zh": "青心草"}]}
        with patch("refine._chat", return_value='{"1":"山上有青心草"}'):
            self.assertEqual(repair_block(None, None, lines, 0, 1, bible), {})

    def test_mother_vocative_is_scoped_to_its_own_turn(self):
        lines = [
            {"start_ms": 0, "end_ms": 1100, "zh": "小满，你这么晚要去哪里？", "gender": "female"},
            {"start_ms": 1200, "end_ms": 2500, "zh": "娘，我去找药。", "gender": "female"},
        ]
        self.assertNotIn("addressing their own mother", dialogue_prompt(lines, 0, 0))
        self.assertIn("addressing their own mother", dialogue_prompt(lines, 1, 0))

    def test_subtitles_require_temporal_overlap_and_stable_homophone_evidence(self):
        from subtitle_evidence import apply_evidence

        line = {"zh": "这不是周家的镇泉金蝉吗？", "start_ms": 900, "end_ms": 2200,
                "gender": "male", "gender_confidence": 0.96}
        cue = {"text": "这不是周家的镇泉金蟾吗", "start_ms": 1000, "end_ms": 2000,
               "samples": 4, "confidence": 0.98}
        support = {**cue, "text": "他们供的金蟾", "start_ms": 8000, "end_ms": 9500}
        self.assertEqual(apply_evidence([line], {"kind": "ocr", "cues": [cue]}), [line])
        changed = apply_evidence([line], {"kind": "ocr", "cues": [cue, support]})[0]
        self.assertEqual(changed["zh_corrected"], "这不是周家的镇泉金蟾吗？")
        self.assertEqual(changed["subtitle_evidence"]["text"], cue["text"])
        self.assertTrue(all(changed[key] == value for key, value in line.items()))

        for rejected in ({**cue, "samples": 1}, {**cue, "start_ms": 1900, "end_ms": 4000},
                         {**cue, "text": "这不是周家的镇泉金鸡吗"}):
            self.assertEqual(apply_evidence([line], {"kind": "ocr", "cues": [rejected, support]}), [line])
        exact = {**cue, "text": line["zh"]}
        self.assertEqual(apply_evidence([line], {"kind": "ocr", "cues": [cue, exact, support]}), [line])

    def test_subtitle_evidence_keeps_numbers_pronouns_and_negation(self):
        from subtitle_evidence import candidates, load_evidence

        self.assertEqual(list(candidates("他说要用十两银子", "她说要用十两银子")), [])
        self.assertEqual(list(candidates("他说要用十两银子", "他说要用四两银子")), [])
        self.assertEqual(list(candidates("这碗井水不能喝", "这碗井水现在能喝")), [])
        self.assertEqual(list(candidates("银子重一克整", "银子重一刻整")), [])
        self.assertEqual(load_evidence(None), {})
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "subtitles.json"
            self.assertEqual(load_evidence(str(p)), {})

    def test_subtitle_text_and_ocr_frame_consensus(self):
        from subtitles import add_frame, text_cues

        srt = "1\n00:00:01,500 --> 00:00:03,000\n<b>那碗水</b>\n不能喝\n"
        self.assertEqual(text_cues(srt), [{"start_ms": 1500, "end_ms": 3000,
                         "text": "那碗水不能喝", "samples": 1, "confidence": 1.0}])
        group, cues = [], []
        for at, caption in enumerate(("林家一直靠东井吃水", "林家一直靠东井吃永", "林家一直靠东井吃水", "")):
            add_frame(group, cues, at * 500, caption, 0.98)
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0]["text"], "林家一直靠东井吃水")
        self.assertEqual(cues[0]["samples"], 2)

    def test_subtitle_primary_restores_call_and_leaves_dialogue_outside_cues(self):
        from subtitle_timeline import fuse
        from translate import translate_line

        lines = [
            {"start_ms": 120974, "end_ms": 121454, "zh": "二狗子死"},
            {"start_ms": 124894, "end_ms": 126574, "zh": "哪儿挑"},
            {"start_ms": 127014, "end_ms": 127454, "zh": "挑"},
            {"start_ms": 129100, "end_ms": 129900, "zh": "来了来了"},
            {"start_ms": 140000, "end_ms": 141000, "zh": "不能再试了"},
        ]
        evidence = {"kind": "ocr", "cues": [
            {"start_ms": a, "end_ms": b, "text": text, "samples": 3, "confidence": 0.99}
            for a,b,text in [(121000,122500,"二狗子你死哪去了"),(122500,123500,"水还挑不挑了"),
                             (129000,130000,"来了来了")]
        ]}
        rows = fuse(lines, evidence, 150000, lambda pending: [r["zh"] for r in pending])
        self.assertEqual([r["zh"] for r in rows], ["二狗子你死哪去了","水还挑不挑了","来了来了","不能再试了"])
        self.assertEqual(translate_line(None, None, rows, 1)["vi"], "Có về gánh nước nữa không hả?")
        self.assertEqual(fuse(lines, {}, 150000, lambda _: []), lines)

    def test_subtitle_primary_drops_homophonic_echo_and_preserves_longer_dialogue(self):
        from subtitle_timeline import fuse

        lines = [
            {"start_ms": 210470, "end_ms": 210980, "zh": "喝点水"},
            {"start_ms": 211038, "end_ms": 212020, "zh": "充充气吧。"},
            {"start_ms": 469870, "end_ms": 472000, "zh": "不过这么一大片绿色处在雪地里太扎眼了"},
        ]
        evidence = {"kind": "ocr", "cues": [
            {"start_ms": 210500, "end_ms": 212000, "text": "喝点水冲冲饥吧", "samples": 3, "confidence": .99},
            {"start_ms": 469500, "end_ms": 470500, "text": "不过这么一大片绿色", "samples": 3, "confidence": .99},
        ]}
        rows = fuse(lines, evidence, 480000, lambda pending: ["" for _ in pending])
        self.assertEqual([r["zh"] for r in rows], ["喝点水冲冲饥吧", lines[-1]["zh"]])

    def test_liuxi_uses_vietnamese_name_and_preserves_astringent_taste(self):
        import io
        import json
        from translate import dialogue_prompt, translate_line

        rows = [{"start_ms": 219000, "end_ms": 220500, "zh": "柳溪村的水又苦又涩", "gender": "male"}]
        bible = {"glossary": [{"zh": "柳溪村", "meaning": "Liuxi Village"}]}
        prompt = dialogue_prompt(rows, 0, 0, bible)
        self.assertNotIn("Liuxi Village", prompt)
        self.assertIn("làng Liễu Khê", prompt)
        self.assertIn("vừa đắng vừa chát", prompt)
        response = {"choices": [{"message": {"content": "Nước làng Liuxi lại đắng lại nhạt."},
                                 "finish_reason": "stop"}]}
        opener = SimpleNamespace(open=lambda *args, **kwargs: io.StringIO(json.dumps(response)))
        self.assertEqual(translate_line(opener, "http://localhost", rows, 0, bible)["vi"],
                         "Nước làng Liễu Khê vừa đắng vừa chát.")

    def test_stable_subtitle_restores_aunt_and_discards_overlapping_asr_echo(self):
        from subtitle_timeline import fuse

        rows = [{"start_ms": a, "end_ms": b, "zh": text} for a,b,text in [
            (301798,302318,"你说"), (303214,303614,"吃多少"),
            (306174,306494,"师娘"), (307054,307454,"我没"),
        ]]
        def cue(a,b,text,score=.99):
            return {"start_ms": a,"end_ms": b,"text": text,"samples":3,"confidence":score}
        evidence={"kind":"ocr","cues":[cue(34000,35500,"婶娘连口水都不让喝"),
                    cue(301500,303500,"你说你偷吃了多少"),cue(306000,307500,"婶娘我没",.9287)]}
        out=fuse(rows,evidence,310000,lambda pending: [r["zh"] if r["start_ms"]==301500 else "" for r in pending])
        self.assertEqual([r["zh"] for r in out],["你说你偷吃了多少","婶娘我没"])
        evidence["cues"] = evidence["cues"][1:]
        unconfirmed = fuse(rows,evidence,310000,lambda pending: [r["zh"] for r in pending])
        self.assertIn("师娘", [r["zh"] for r in unconfirmed])

    def test_short_subtitle_can_restore_a_confirmed_fragment(self):
        from subtitle_timeline import fuse

        lines = [{"start_ms": 266590, "end_ms": 266830, "zh": "躺尸"}]
        cue = {"start_ms": 266500, "end_ms": 267000, "samples": 1, "confidence": .99,
               "text": "还在躺尸"}
        self.assertEqual(fuse(lines, {"kind": "ocr", "cues": [cue]}, 270000, lambda _: [])[0]["zh"], "还在躺尸")
        unrelated = {**cue, "text": "今天干活"}
        self.assertEqual(fuse(lines, {"kind": "ocr", "cues": [unrelated]}, 270000, lambda _: []), lines)

    def test_coc_vang_taste_and_medical_terms_and_negative_vocative(self):
        from translate import dialogue_prompt, translate_line

        row = {"zh": "娘你没有听见吗", "start_ms": 0, "end_ms": 1000, "gender": "female"}
        self.assertEqual(translate_line(None, None, [row], 0)["vi"], "Mẹ không nghe thấy à?")
        terms = {"zh": "丹厂挖朱砂", "start_ms": 0, "end_ms": 1000}
        prompt = dialogue_prompt([terms], 0, 0)
        self.assertIn("丹厂 → xưởng luyện đan", prompt)
        self.assertIn("朱砂 → chu sa", prompt)
        urgent = [{**row, "zh": "娘不能睡"}, {**row, "zh": "娘你睁眼看看我", "start_ms": 1000, "end_ms": 2000}]
        self.assertEqual(translate_line(None, None, urgent, 0)["vi"], "Mẹ đừng ngủ!")
        self.assertEqual(translate_line(None, None, [{**row, "zh": "娘你忍一忍"}], 0)["vi"], "Mẹ cố chịu một chút.")
        self.assertIn("泉心石 → Tuyền Tâm Thạch", dialogue_prompt([{**terms, "zh": "泉心石"}], 0, 0))

    def test_ocr_normalization_converts_traditional_and_repairs_digit_il(self):
        from subtitles import normalize_ocr_text

        self.assertEqual(normalize_ocr_text(" 別打了 "), "别打了")
        self.assertEqual(normalize_ocr_text("哪里能找到干凈的活水"), "哪里能找到干净的活水")
        self.assertEqual(normalize_ocr_text("何況山中一共只有9株"), "何况山中一共只有9株")
        self.assertEqual(normalize_ocr_text("养了你I0年"), "养了你10年")
        self.assertEqual(normalize_ocr_text("干了整整l2年"), "干了整整12年")

    def test_fusion_handles_numerals_high_conf_homophones_and_punctuation_transfer(self):
        from subtitle_timeline import fuse, normalize_numbers, protected_conflict, transfer_punctuation

        self.assertEqual(normalize_numbers("一共九株"), normalize_numbers("一共9株"))
        self.assertEqual(normalize_numbers("二十五文一升"), normalize_numbers("25文一升"))
        self.assertFalse(protected_conflict("一共9株", "一共九株"))
        self.assertTrue(protected_conflict("一共9株", "一共一株"))
        self.assertEqual(transfer_punctuation("冷小满", ["冷", "小满"]), "冷，小满")
        self.assertEqual(
            transfer_punctuation("小满娘的胸口好像没有那么疼了", ["小满", "娘的胸口", "好像没有那么疼了。"]),
            "小满，娘的胸口，好像没有那么疼了。",
        )

        lines = [
            {"start_ms": 18566, "end_ms": 20246, "zh": "金蝉只说一株能逼出寒毒"},
            {"start_ms": 260000, "end_ms": 261000, "zh": "会"},
            {"start_ms": 261086, "end_ms": 261726, "zh": "被埋住。"},
        ]
        evidence = {"kind": "ocr", "cues": [
            {"start_ms": 18500, "end_ms": 20300, "text": "金蟾只说一株能逼出寒毒", "samples": 4, "confidence": 0.995},
            {"start_ms": 260500, "end_ms": 262000, "text": "可你会被埋住", "samples": 4, "confidence": 0.992},
        ]}
        fused = fuse(lines, evidence, 270000, lambda _: [])
        self.assertEqual([r["zh"] for r in fused], ["金蟾只说一株能逼出寒毒", "可你会被埋住"])

    def test_asr_filters_sound_effects_and_quiet_background_singing(self):
        import numpy as np
        import soundfile
        from asr import SAMPLE_RATE, filter_non_speech_and_singing

        vocals = np.zeros(SAMPLE_RATE * 10, dtype=np.float32)
        backing = np.zeros(SAMPLE_RATE * 10, dtype=np.float32)
        # 0-2s: loud foreground speech (-11 dB vocal, -30 dB backing)
        vocals[0:SAMPLE_RATE * 2] = 0.28
        backing[0:SAMPLE_RATE * 2] = 0.03
        # 3-5s: unsubtitled real speech (-11 dB vocal, -26 dB backing)
        vocals[SAMPLE_RATE * 3:SAMPLE_RATE * 5] = 0.28
        backing[SAMPLE_RATE * 3:SAMPLE_RATE * 5] = 0.05
        # 6-8s: quiet background singing (-28 dB vocal, -22 dB backing)
        vocals[SAMPLE_RATE * 6:SAMPLE_RATE * 8] = 0.04
        backing[SAMPLE_RATE * 6:SAMPLE_RATE * 8] = 0.08
        with TemporaryDirectory() as folder:
            backing_path = Path(folder) / "backing.wav"
            soundfile.write(backing_path, backing, SAMPLE_RATE, subtype="FLOAT")
            rows = [
                {"start_ms": 0, "end_ms": 1800, "zh": "我只是想救娘", "subtitle_primary": "ocr"},
                {"start_ms": 2000, "end_ms": 2600, "zh": "咳咳咳", "subtitle_primary": "ocr"},
                {"start_ms": 2700, "end_ms": 2850, "zh": "啊！"},
                {"start_ms": 3000, "end_ms": 4800, "zh": "我又不是地主老财"},
                {"start_ms": 6000, "end_ms": 7800, "zh": "悲伤无法上演"},
            ]
            cleaned = filter_non_speech_and_singing(rows, vocals, backing_path)
        self.assertEqual([r["zh"] for r in cleaned], ["我只是想救娘", "我又不是地主老财"])

    def test_contextual_edit_allows_asr_backed_and_tone_insensitive_typos(self):
        from refine import is_valid_contextual_edit

        self.assertTrue(is_valid_contextual_edit("至少还能收4顿", "至少还能收4吨"))
        self.assertTrue(is_valid_contextual_edit("喝茶也能重新长苗", "禾茬也能重新长苗"))
        self.assertTrue(is_valid_contextual_edit("你提醒我东京水有毒", "你提醒我东井水有毒"))
        self.assertTrue(is_valid_contextual_edit("我既然看见你要被理", "我既然看见你要被埋", ("既然看见你要被埋",)))
        self.assertTrue(is_valid_contextual_edit("真正救你的人是他", "真正救你的人是她"))
        self.assertFalse(is_valid_contextual_edit("至少还能收4顿", "至少还能收9吨"))
        self.assertFalse(is_valid_contextual_edit("这碗水不能喝", "这碗水还能喝"))

    def test_clause_grouping_and_vietnamese_split(self):
        from translate import build_clause_groups, split_vietnamese_clauses

        lines = [
            {"start_ms": 0, "end_ms": 1000, "zh": "若药力不够", "gender": "female", "discourse": {"s": "mình", "o": "", "c": True}},
            {"start_ms": 1000, "end_ms": 2500, "zh": "再来一次可能就晚了。", "gender": "female", "discourse": {"s": "mình", "o": "", "c": False}},
            {"start_ms": 3000, "end_ms": 4000, "zh": "只能取一株", "gender": "male"},
        ]
        self.assertEqual(build_clause_groups(lines), [[0, 1], [2]])
        self.assertEqual(
            split_vietnamese_clauses("Nếu thuốc không đủ mạnh | quay lại lần nữa e đã muộn.", ["若药力不够", "再来一次可能就晚了。"]),
            ["Nếu thuốc không đủ mạnh", "quay lại lần nữa e đã muộn."],
        )
        self.assertEqual(
            split_vietnamese_clauses("Nếu cháu rơi xuống giếng thì sẽ mất mạng đấy.", ["你若掉进井里", "却会没命。"]),
            ["Nếu cháu rơi xuống giếng,", "thì sẽ mất mạng đấy."],
        )

    def test_pronoun_guidance_is_source_gated_and_compound_commas_are_avoided(self):
        from refine import _clean_pronoun, VALID_OTHER_PRONOUNS, VALID_SELF_PRONOUNS, is_valid_contextual_edit
        from subtitle_timeline import protected_conflict, transfer_punctuation

        self.assertEqual(_clean_pronoun("m", VALID_SELF_PRONOUNS), "")
        self.assertEqual(_clean_pronoun("kim chan", VALID_OTHER_PRONOUNS), "")
        self.assertEqual(_clean_pronoun("cháu", VALID_SELF_PRONOUNS), "cháu")
        self.assertEqual(_clean_pronoun("ngài", VALID_OTHER_PRONOUNS), "ngài")
        self.assertTrue(is_valid_contextual_edit("至少还能收4顿", "至少还能收四吨"))
        self.assertEqual(transfer_punctuation("竟然养了你这么一只白眼狼", ["竟然了你这", "只白眼狼！"]), "竟然养了你这么一只白眼狼！")
        self.assertEqual(transfer_punctuation("你早就饿死了", ["你早就饿死。"]), "你早就饿死了。")
        self.assertEqual(transfer_punctuation("现在不种更多", ["现在不种更。"]), "现在不种更多。")
        self.assertFalse(protected_conflict("25文一升", "二叔，一声。"))

        no_pro = [{"start_ms": 0, "end_ms": 1000, "zh": "这是什么？", "gender": "female", "discourse": {"s": "con", "o": "mẹ", "c": False}}]
        self.assertNotIn("Pronoun guidance", dialogue_prompt(no_pro, 0, 0))
        with_pro = [{"start_ms": 0, "end_ms": 1000, "zh": "我答应你", "gender": "female", "discourse": {"s": "cháu", "o": "ngài", "c": False}}]
        prompt = dialogue_prompt(with_pro, 0, 0)
        self.assertIn("translate first-person (我/咱/老娘) as 'cháu'", prompt)
        self.assertIn("translate second-person (你/您) as 'ngài'", prompt)

    def test_numeral_syllable_fusion_bible_dedupe_and_scene_splitting(self):
        from refine import deduplicate_bible, find_bible_variant_hints, is_near_homophone_phrase, is_valid_contextual_edit
        from subtitle_timeline import fuse, near_match, numbers_to_cn
        from translate import build_clause_groups, dialogue_prompt, split_groups_into_scenes

        self.assertEqual(numbers_to_cn("25文一升"), "二十五文一升")
        self.assertTrue(near_match("25文一升", "二叔一声"))
        fused = fuse(
            [{"start_ms": 349726, "end_ms": 350366, "zh": "二叔，一声。"}],
            {"kind": "ocr", "cues": [{"start_ms": 349333, "end_ms": 350666, "text": "25文一升", "samples": 4, "confidence": 0.9999}]},
            360000,
            lambda _: [],
        )
        self.assertEqual([r["zh"] for r in fused], ["25文一升"])

        self.assertTrue(is_near_homophone_phrase("全新石", "泉心石"))
        self.assertTrue(is_near_homophone_phrase("老江鱼", "老犟驴"))
        self.assertTrue(is_valid_contextual_edit("难怪老江鱼会看上。", "难怪老犟驴会看上。", canonical_terms=("老犟驴",)))
        lines = [
            {"start_ms": 0, "end_ms": 1000, "zh": "蛇口山老犟驴前几天死了"},
            {"start_ms": 1500, "end_ms": 2500, "zh": "老犟驴一共开垦了一亩荒地"},
            {"start_ms": 12000, "end_ms": 13000, "zh": "难怪老江鱼会看上"},
        ]
        bible = {
            "summary": "",
            "characters": [{"zh": "老犟驴", "gender": "male"}, {"zh": "老江鱼", "gender": "male"}],
            "glossary": [],
        }
        deduped = deduplicate_bible(bible, lines)
        self.assertEqual([c["zh"] for c in deduped["characters"]], ["老犟驴"])
        hints = find_bible_variant_hints("难怪老江鱼会看上", ("老犟驴",), "\n".join(r["zh"] for r in lines))
        self.assertEqual(hints, [("老江鱼", "老犟驴")])

        groups = build_clause_groups(lines)
        scenes = split_groups_into_scenes(lines, groups)
        self.assertEqual(len(scenes), 2)

        grain_line = [{"start_ms": 0, "end_ms": 1000, "zh": "一天吃一升", "gender": "male"}]
        self.assertIn("thăng", dialogue_prompt(grain_line, 0, 0))
        nick_line = [{"start_ms": 0, "end_ms": 1000, "zh": "狗子一个人到外面", "gender": "female"}]
        self.assertIn("狗子 → Cẩu Tử", dialogue_prompt(nick_line, 0, 0))

    def test_30min_qa_regressions_tael_overlap_recurring_protection_and_classical_units(self):
        from refine import _breaks_recurring_phrase, find_bible_variant_hints, is_valid_contextual_edit
        from subtitle_timeline import fuse, normalize_numbers, transfer_punctuation
        from translate import _lexical_cues, dialogue_prompt

        # 1. 两 as tael unit must not become digit 2, while 两 as numeral 2 still normalizes.
        self.assertEqual(normalize_numbers("一共是一两七钱"), "1共是1两7钱")
        self.assertEqual(normalize_numbers("切6两肥膘"), "切6两肥膘")
        self.assertEqual(normalize_numbers("两株清心草"), "2株清心草")
        # 2. Do not insert commas inside Arabic digits.
        self.assertEqual(
            transfer_punctuation("2800文上回一麻袋才800多文", ["两千", "八百文", "上回一麻袋才八百多文"]),
            "2800文，上回一麻袋才800多文",
        )
        # 3. Drop contained ASR sub-fragment (0 overlap), recover 切6两肥膘, and keep 2-card OCR split.
        fused = fuse(
            [
                {"start_ms": 1241886, "end_ms": 1243406, "zh": "静置一夜第二日清晨"},
                {"start_ms": 1286334, "end_ms": 1286574, "zh": "两千"},
                {"start_ms": 1286600, "end_ms": 1289300, "zh": "八百文上回一麻袋才八百多文"},
                {"start_ms": 1369614, "end_ms": 1370734, "zh": "千六两肥膘"},
            ],
            {"kind": "ocr", "cues": [
                {"start_ms": 1241800, "end_ms": 1242600, "text": "静置一夜", "samples": 3, "confidence": 0.99},
                {"start_ms": 1242601, "end_ms": 1243500, "text": "第二日清晨", "samples": 3, "confidence": 0.99},
                {"start_ms": 1286333, "end_ms": 1289333, "text": "2800文上回一麻袋才800多文", "samples": 8, "confidence": 0.99},
                {"start_ms": 1369600, "end_ms": 1370800, "text": "切6两肥膘", "samples": 4, "confidence": 0.995},
            ]},
            1400000,
            lambda _: [],
        )
        self.assertEqual([r["zh"] for r in fused], ["静置一夜", "第二日清晨", "2800文上回一麻袋才800多文", "切6两肥膘"])
        # 4. Protect recurring OCR compounds (金蟾, 救娘) while flagging ASR-confirmed Bible typos (玄心石, 二稿子).
        corpus = "金蟾只说一株\n镇泉金蟾\n救娘很要紧\n我只是想救娘\n泉心石\n二狗子"
        self.assertTrue(_breaks_recurring_phrase("金蟾只说一株能逼出寒毒", "金蝉只说一株能逼出寒毒", corpus, ("泉心石",)))
        self.assertTrue(_breaks_recurring_phrase("救娘很要紧", "舅娘很要紧", corpus, ("泉心石",)))
        self.assertEqual(
            find_bible_variant_hints("这是玄心石生出来的", ("泉心石",), corpus, ("这是全心石生出来的",)),
            [("玄心石", "泉心石")],
        )
        self.assertTrue(is_valid_contextual_edit("这是玄心石生出来的", "这是泉心石生出来的", ("这是全心石生出来的",), ("泉心石",)))
        self.assertEqual(
            find_bible_variant_hints("我二稿子就不是要饭的命了", ("二狗子",), corpus, ("我二狗子就不是要饭的命了",)),
            [("二稿子", "二狗子")],
        )
        self.assertTrue(is_valid_contextual_edit("我二稿子就不是要饭的命了", "我二狗子就不是要饭的命了", ("我二狗子就不是要饭的命了",), ("二狗子",)))
        # 5. Classical Chinese measure units, scholar ranks, treatise particle, and mother vocative.
        self.assertTrue(any("thạch" in n for n in _lexical_cues("一石一千文", "一石一千文")))
        self.assertTrue(any("quan" in n for n in _lexical_cues("一贯换一两银", "一贯换一两银")))
        self.assertTrue(any("gánh" in n for n in _lexical_cues("共二十四担", "三亩共二十四担")))
        self.assertTrue(any("võ tú tài" in n for n in _lexical_cues("考武秀才", "考武秀才")))
        self.assertTrue(any("Xét về thân thể con người" in n for n in _lexical_cues("夫人之一身", "夫人之一身")))
        self.assertTrue(any("Xì!" in n for n in _lexical_cues("呸臭死了", "呸臭死了")))
        mom_prompt = dialogue_prompt([{"start_ms": 0, "end_ms": 1000, "zh": "娘，你放心", "gender": "female"}], 0, 0)
        self.assertIn("second-person 你 as 'mẹ'", mom_prompt)

    def test_fuse_drops_phantom_boundary_and_bridge_asr_echoes_while_keeping_real_call(self):
        from subtitle_timeline import fuse

        lines = [
            {"start_ms": 700667, "end_ms": 702286, "zh": "家里的事自有你爹爹和兄长做主。"},
            {"start_ms": 702286, "end_ms": 702667, "zh": "什"},
            {"start_ms": 702700, "end_ms": 703900, "zh": "什么时候轮到你个女子说话了"},
            {"start_ms": 704686, "end_ms": 706000, "zh": "女子话二狗子"},
            {"start_ms": 706100, "end_ms": 707900, "zh": "二狗子从今以后"},
            {"start_ms": 787678, "end_ms": 787918, "zh": "娘。"},
            {"start_ms": 790000, "end_ms": 793800, "zh": "小满娘的胸口好像没有那么疼了"},
        ]
        cues = [
            {"start_ms": 700667, "end_ms": 702333, "text": "自有你爹爹和兄长做主", "samples": 5, "confidence": 0.999},
            {"start_ms": 702667, "end_ms": 704000, "text": "什么时候轮到你个女子说话了", "samples": 4, "confidence": 0.999},
            {"start_ms": 706000, "end_ms": 708000, "text": "二狗子从今以后", "samples": 6, "confidence": 0.999},
            {"start_ms": 790000, "end_ms": 794000, "text": "小满娘的胸口好像没有那么疼了", "samples": 8, "confidence": 0.999},
        ]
        fused = fuse(lines, {"kind": "ocr", "cues": cues}, 800000, lambda _: [])
        self.assertEqual(
            [r["zh"] for r in fused],
            ["家里的事自有你爹爹和兄长做主。", "什么时候轮到你个女子说话了", "二狗子从今以后", "娘。", "小满娘的胸口好像没有那么疼了"],
        )

    def test_luudan_qa_multi_card_splits_midword_period_pops_and_character_reminders(self):
        import numpy as np
        from asr import SAMPLE_RATE, filter_non_speech_and_singing
        from subtitle_timeline import fuse, transfer_punctuation
        from translate import _lexical_cues, dialogue_prompt

        # 1. Multi-card OCR split with 1-char ASR diff or mid-word split must drop merged ASR duplicate.
        fused = fuse(
            [
                {"start_ms": 213486, "end_ms": 215806, "zh": "白天三个官兵就埋在那谁想吃第二遍？"},
                {"start_ms": 407182, "end_ms": 408300, "zh": "离营地不出三天"},
                {"start_ms": 568700, "end_ms": 569454, "zh": "放了他回去"},
                {"start_ms": 569454, "end_ms": 571294, "zh": "带几千骑兵把我们剁碎喂狗"},
            ],
            {"kind": "ocr", "cues": [
                {"start_ms": 213333, "end_ms": 215000, "text": "白天三个官兵就埋在那", "samples": 5, "confidence": 0.987},
                {"start_ms": 215000, "end_ms": 216000, "text": "谁想试第二遍", "samples": 3, "confidence": 0.999},
                {"start_ms": 407000, "end_ms": 407666, "text": "离了营地", "samples": 2, "confidence": 0.994},
                {"start_ms": 407667, "end_ms": 408333, "text": "不出三天", "samples": 2, "confidence": 0.999},
                {"start_ms": 568667, "end_ms": 570000, "text": "放了他回去带几千", "samples": 4, "confidence": 0.999},
                {"start_ms": 570000, "end_ms": 571333, "text": "骑兵把我们剁碎喂狗", "samples": 4, "confidence": 0.995},
            ]},
            600000,
            lambda _: [],
        )
        self.assertEqual(
            [r["zh"] for r in fused],
            ["白天三个官兵就埋在那", "谁想试第二遍", "离了营地", "不出三天", "放了他回去带几千", "骑兵把我们剁碎喂狗"],
        )
        # 2. Do not inject a mid-word period inside a single subtitle card (e.g. 扬。言).
        self.assertEqual(
            transfer_punctuation("狗官刚才扬言要屠营诛京观", ["狗官刚才扬。", "言要屠营诛京观"]),
            "狗官刚才扬言要屠营诛京观",
        )
        # 3. Drop <=200ms 1-char unsubtitled ASR pops while keeping >=240ms genuine calls.
        cleaned = filter_non_speech_and_singing(
            [
                {"start_ms": 33504, "end_ms": 33664, "zh": "这。"},
                {"start_ms": 119006, "end_ms": 119086, "zh": "哼。"},
                {"start_ms": 525342, "end_ms": 525422, "zh": "自"},
                {"start_ms": 787678, "end_ms": 787918, "zh": "娘。"},
            ],
            np.zeros(SAMPLE_RATE * 2, dtype=np.float32),
        )
        self.assertEqual([r["zh"] for r in cleaned], ["娘。"])
        # 4. Character name reminder prevents translating 石头 literally as "rock"; slang cues work.
        bible = {"characters": [{"zh": "石头", "gender": "male"}, {"zh": "丫丫", "gender": "female"}], "glossary": []}
        prompt = dialogue_prompt([{"start_ms": 0, "end_ms": 1200, "zh": "石头，截马腿。", "gender": "male"}], 0, 0, bible=bible)
        self.assertIn("Character names in this line", prompt)
        self.assertIn("石头", prompt)
        self.assertTrue(any("ân công" in n for n in _lexical_cues("我不是恩公", "我不是恩公")))
        self.assertTrue(any("đôi mắt" in n for n in _lexical_cues("招子擦亮", "招子擦亮")))
        self.assertTrue(any("vũ khí" in n for n in _lexical_cues("带什么家伙", "官军带什么家伙")))

    def test_luudan_30min_qa_multicard_single_frame_overlaps_and_refine_guards(self):
        from refine import _has_visual_ocr_asr_hint, format_bible_for_prompt, is_valid_contextual_edit
        from subtitle_timeline import fuse

        # 1. Long merged ASR lines must be deduplicated against short/single-frame OCR cards with 0 overlaps,
        #    cross-boundary ASR splits, fuzzy dialect names, homophone-numeral OCR overrides, and 1-char homophones.
        lines = [
            {"start_ms": 295838, "end_ms": 297038, "zh": "破铜罐里取这两钨"},
            {"start_ms": 761790, "end_ms": 763630, "zh": "一连二排王福山"},
            {"start_ms": 897278, "end_ms": 901998, "zh": "开荒一队二十名青壮就位推轮"},
            {"start_ms": 903438, "end_ms": 905598, "zh": "都听。"},
            {"start_ms": 952046, "end_ms": 953000, "zh": "全营已破千二百人。"},
            {"start_ms": 986270, "end_ms": 988110, "zh": "前段余热顺道烘热后段冷坯"},
            {"start_ms": 1366168, "end_ms": 1366888, "zh": "出枪七一"},
            {"start_ms": 1495118, "end_ms": 1495598, "zh": "夫"},
            {"start_ms": 1665758, "end_ms": 1667598, "zh": "发现附近的两个村子全被烧光"},
            {"start_ms": 1667598, "end_ms": 1668158, "zh": "洗劫了。"},
        ]
        cues = [
            {"start_ms": 296000, "end_ms": 297000, "text": "破铜罐里取微量钨", "samples": 3, "confidence": 0.998},
            {"start_ms": 761667, "end_ms": 762666, "text": "连二排", "samples": 3, "confidence": 0.998},
            {"start_ms": 762667, "end_ms": 763666, "text": "王虎山", "samples": 3, "confidence": 1.0},
            {"start_ms": 897333, "end_ms": 898666, "text": "开荒一队20名青壮", "samples": 4, "confidence": 0.996},
            {"start_ms": 899000, "end_ms": 899666, "text": "就位推轮", "samples": 2, "confidence": 1.0},
            {"start_ms": 903333, "end_ms": 904333, "text": "走起", "samples": 3, "confidence": 1.0},
            {"start_ms": 952000, "end_ms": 952333, "text": "全营已破", "samples": 1, "confidence": 0.998},
            {"start_ms": 952333, "end_ms": 953000, "text": "千二百人", "samples": 2, "confidence": 1.0},
            {"start_ms": 986333, "end_ms": 987000, "text": "前段余热", "samples": 2, "confidence": 0.998},
            {"start_ms": 987000, "end_ms": 987333, "text": "顺道烘热", "samples": 1, "confidence": 0.996},
            {"start_ms": 987333, "end_ms": 988000, "text": "后段冷坯", "samples": 2, "confidence": 1.0},
            {"start_ms": 1366333, "end_ms": 1367000, "text": "出枪齐", "samples": 2, "confidence": 1.0},
            {"start_ms": 1495000, "end_ms": 1495666, "text": "服", "samples": 2, "confidence": 1.0},
            {"start_ms": 1665667, "end_ms": 1666666, "text": "发现附近的两个村子", "samples": 3, "confidence": 1.0},
            {"start_ms": 1667000, "end_ms": 1668000, "text": "全被烧光洗劫了", "samples": 3, "confidence": 1.0},
        ]
        fused = fuse(lines, {"kind": "ocr", "cues": cues}, 1700000, lambda pending: [r["zh"] for r in pending])
        self.assertEqual(
            [r["zh"] for r in fused],
            [
                "破铜罐里取微量钨", "连二排", "王虎山",
                "开荒一队20名青壮", "就位推轮", "走起",
                "全营已破", "千二百人",
                "前段余热", "顺道烘热", "后段冷坯",
                "出枪齐", "服",
                "发现附近的两个村子", "全被烧光洗劫了",
            ],
        )
        self.assertTrue(all(fused[i]["end_ms"] <= fused[i + 1]["start_ms"] for i in range(len(fused) - 1)))

        # 2. Refine guardrails must reject arbitrary non-homophone ASR swaps while keeping visual OCR fixes.
        self.assertFalse(is_valid_contextual_edit("制完滚珠轴承后", "吃完滚珠轴承后", ("吃完滚珠轴承后",)))
        self.assertFalse(is_valid_contextual_edit("走起", "都听", ("都听。",)))
        self.assertFalse(is_valid_contextual_edit("出红砖了", "铺红砖了", ("铺红砖了",)))
        self.assertFalse(is_valid_contextual_edit("营区一块都没有", "连取一块都没有", ("连取一块都没有",)))
        self.assertFalse(is_valid_contextual_edit("不能再挤了", "不能再挤唉", ("不能再挤唉",)))
        self.assertTrue(is_valid_contextual_edit("你要被理", "你要被埋", ("你要被埋",)))
        self.assertTrue(is_valid_contextual_edit("与之相控", "与之相抗", ("与之相抗",)))
        self.assertTrue(_has_visual_ocr_asr_hint("你要被理", "你要被埋"))
        self.assertFalse(_has_visual_ocr_asr_hint("制完滚珠轴承后", "吃完滚珠轴承后"))
        self.assertFalse(_has_visual_ocr_asr_hint("大汉三年无一粒赈粮", "大汉三年无一粒振粮"))

        # 3. Film Bible prompt must sanitize literal English place-name calques into neutral category tags.
        rendered = format_bible_for_prompt({
            "glossary": [
                {"zh": "黑石山", "meaning": "Black Stone Mountain"},
                {"zh": "黑风寨", "meaning": "Black Wind Fort"},
                {"zh": "滚珠", "meaning": "ball bearing"},
            ]
        })
        self.assertNotIn("Black Stone Mountain", rendered)
        self.assertNotIn("Black Wind Fort", rendered)
        self.assertIn("黑石山 (mountain name)", rendered)
        self.assertIn("黑风寨 (fortress name)", rendered)
        self.assertIn("滚珠 (ball bearing)", rendered)

    def test_universal_edge_fixes_pinyin_retry_spear_reply_shared_asr_and_bridge(self):
        import io
        from subtitle_timeline import fuse
        from translate import (
            _lexical_cues, build_clause_groups, detect_pinyin_leaks,
            dialogue_prompt, translate_line,
        )

        # 1. Multi-card split with 1-char truncated ASR tail (刘四 + 换便服随行护卫 vs 刘四换便服随行护)
        #    and abutting bridge ASR (周盘 + 照约定宝物全额结价 vs 周盘照约定) produce 0 duplicates & 0 overlaps.
        fused = fuse(
            [
                {"start_ms": 522222, "end_ms": 523582, "zh": "刘四换便服随行护"},
                {"start_ms": 704686, "end_ms": 706500, "zh": "女子话二狗子"},
                {"start_ms": 1548940, "end_ms": 1549667, "zh": "周盘照约定"},
                {"start_ms": 1549667, "end_ms": 1551000, "zh": "宝物全额结价"},
            ],
            {"kind": "ocr", "cues": [
                {"start_ms": 522333, "end_ms": 522666, "text": "刘四", "samples": 1, "confidence": 1.0},
                {"start_ms": 522667, "end_ms": 523666, "text": "换便服随行护卫", "samples": 3, "confidence": 0.999},
                {"start_ms": 702667, "end_ms": 704000, "text": "什么时候轮到你个女子说话了", "samples": 4, "confidence": 0.999},
                {"start_ms": 706000, "end_ms": 708000, "text": "二狗子从今以后", "samples": 6, "confidence": 0.999},
                {"start_ms": 1549000, "end_ms": 1549333, "text": "周盘", "samples": 1, "confidence": 1.0},
                {"start_ms": 1549667, "end_ms": 1551000, "text": "照约定宝物全额结价", "samples": 4, "confidence": 1.0},
            ]},
            1600000,
            lambda pending: [r["zh"] for r in pending],
        )
        self.assertEqual(
            [r["zh"] for r in fused],
            ["刘四", "换便服随行护卫", "什么时候轮到你个女子说话了", "二狗子从今以后", "周盘", "照约定宝物全额结价"],
        )
        self.assertTrue(all(fused[i]["end_ms"] <= fused[i + 1]["start_ms"] for i in range(len(fused) - 1)))

        # 2. Shared single-breath ASR chains consecutive OCR cards into one clause group.
        shared_asr = ["出的价钱足够贵地在城里换回三倍粗粮。"]
        trade_lines = [
            {"start_ms": 1121000, "end_ms": 1121666, "zh": "我出的价钱", "gender": "male", "subtitle_asr": shared_asr},
            {"start_ms": 1121667, "end_ms": 1122666, "zh": "足够贵地在城里", "gender": "male", "subtitle_asr": shared_asr},
            {"start_ms": 1122667, "end_ms": 1123666, "zh": "换回3倍粗粮。", "gender": "male", "subtitle_asr": shared_asr},
        ]
        self.assertEqual(build_clause_groups(trade_lines), [[0, 1, 2]])

        # 3. Historical spear cue fires for spear drills/compounds, never for firearms (火枪).
        self.assertTrue(any("spear/lance" in n for n in _lexical_cues("出枪齐", "长矛刺杀 角度30 出枪齐 再刺")))
        self.assertTrue(any("spear/lance" in n for n in _lexical_cues("枪头歪了三寸", "左翼第三排 枪头歪了三寸")))
        self.assertFalse(any("spear/lance" in n for n in _lexical_cues("火枪队准备", "火枪队准备 开火")))

        # 4. Short declarative reply after a question gets explicit anti-echo guidance.
        reply_lines = [
            {"start_ms": 1491667, "end_ms": 1492333, "zh": "服不服？", "gender": "male"},
            {"start_ms": 1495000, "end_ms": 1495666, "zh": "服", "gender": "male"},
        ]
        reply_prompt = dialogue_prompt(reply_lines, 1, 0)
        self.assertIn("direct declarative REPLY/ANSWER", reply_prompt)
        self.assertNotIn("direct declarative REPLY/ANSWER", dialogue_prompt(reply_lines, 0, 0))

        # 5. Universal Pinyin leak detection ignores valid Vietnamese/scientific terms and triggers retry.
        self.assertEqual(detect_pinyin_leaks("原蓟镇边军少官", "Quân biên giới Jizhen."), [("Jizhen", "蓟镇")])
        self.assertEqual(detect_pinyin_leaks("丫丫别怕", "Yaya đừng sợ."), [("Yaya", "丫丫")])
        self.assertEqual(detect_pinyin_leaks("重制成钨碳合金", "Hợp kim wolfram-carbon."), [])
        self.assertEqual(detect_pinyin_leaks("原蓟镇边军少官", "Quân biên giới Kế Trấn."), [])

        responses = iter([
            {"choices": [{"message": {"content": "Nguyên là sĩ quan quân biên giới Jizhen."}, "finish_reason": "stop"}]},
            {"choices": [{"message": {"content": "Nguyên là sĩ quan biên quân Kế Trấn."}, "finish_reason": "stop"}]},
        ])
        seen_prompts = []

        def fake_open(req, timeout=90):
            seen_prompts.append(json.loads(req.data.decode("utf-8"))["messages"][0]["content"])
            return io.StringIO(json.dumps(next(responses)))

        opener = SimpleNamespace(open=fake_open)
        row = translate_line(opener, "http://localhost", [{"start_ms": 0, "end_ms": 1500, "zh": "原蓟镇边军少官", "gender": "male"}], 0)
        self.assertEqual(row["vi"], "Nguyên là sĩ quan biên quân Kế Trấn.")
        self.assertEqual(len(seen_prompts), 2)
        self.assertIn("'Jizhen' for 蓟镇", seen_prompts[1])

    def test_full_film_ocr_cluster_dedup_dominant_bible_variants_and_single_syllable_pinyin(self):
        import numpy as np
        from refine import find_bible_variant_hints
        from subtitles import dedupe_double_subtitle_lines, select_subtitle_boxes
        from translate import detect_pinyin_leaks, dialogue_prompt

        def make_box(cy_f, cx_f, bh, bw, w=1080, h=1920):
            cx, cy = cx_f * w, cy_f * h
            pts = np.array([
                [cx - bw / 2, cy - bh / 2],
                [cx + bw / 2, cy - bh / 2],
                [cx + bw / 2, cy + bh / 2],
                [cx - bw / 2, cy + bh / 2],
            ], dtype=np.float32)
            return (cy, cx, bh, bw, pts)

        # 1. Drop far-left/far-right opposite props (康 + 褂), blueprint label, ledger label, and vertical signboard.
        selected = select_subtitle_boxes([
            make_box(0.639, 0.497, 90, 778),
            make_box(0.693, 0.500, 100, 300),
            make_box(0.936, 0.118, 162, 142),  # far-left prop
            make_box(0.952, 0.851, 168, 130),  # far-right prop on same row
            make_box(0.812, 0.557, 160, 88),   # vertical signboard (bh > bw * 1.35)
        ], 1080, 1920)
        self.assertEqual(len(selected), 2)
        self.assertEqual(sum(len(line) for line in selected), 2)

        # 2. Deduplicate double-burned subtitles while keeping normal 2-line wrapped subtitles intact.
        self.assertEqual(
            dedupe_double_subtitle_lines([("今日就找人补", 0.996, 86.0), ("今日就找人补", 0.999, 80.0)]),
            [("今日就找人补", 0.996, 86.0)],
        )
        self.assertEqual(
            dedupe_double_subtitle_lines([
                ("只要让铁钩够到玄", 0.997, 80.0),
                ("心石就行", 1.0, 80.0),
                ("只要让铁钩够到泉心石就行", 0.993, 72.0),
            ]),
            [("只要让铁钩够到玄", 0.997, 80.0), ("心石就行", 1.0, 80.0)],
        )
        wrapped = [("这些东西是不是你", 1.0, 90.0), ("搞的鬼", 0.999, 100.0)]
        self.assertEqual(dedupe_double_subtitle_lines(wrapped), wrapped)

        # 3. Dominant canonical Bible terms (>=2x count) flag repeated typos (北林口->北岭口) and 2-char suffix homophones (金蝉->金蟾).
        corpus = "\n".join(["北岭口"] * 6 + ["北林口"] * 2 + ["镇泉金蟾"] * 4 + ["金蟾"] * 8 + ["金蝉"] * 2)
        self.assertEqual(find_bible_variant_hints("北林口果然封了", ("北岭口",), corpus), [("北林口", "北岭口")])
        self.assertEqual(find_bible_variant_hints("小满金蝉要把泉心石给周家", ("镇泉金蟾",), corpus), [("金蝉", "金蟾")])

        # 4. Catch 1-syllable Pinyin leaks (A Shun, Zhou, Feng) and ensure prompt has NO cross-film example names.
        self.assertEqual(detect_pinyin_leaks("阿顺去河湾村", "A Shun đi làng Hà Loan."), [("Shun", "阿顺")])
        self.assertEqual(detect_pinyin_leaks("周老爷来了", "Ông Zhou đến rồi."), [("Zhou", "周")])
        self.assertEqual(detect_pinyin_leaks("阿顺去河湾村", "A Thuận đi làng Hà Loan."), [])
        prompt = dialogue_prompt([{"start_ms": 0, "end_ms": 1200, "zh": "小满吃饭了", "gender": "female"}], 0, 0)
        self.assertNotIn("Nha Nha", prompt)
        self.assertNotIn("Thạch Đầu", prompt)
        self.assertIn("Strictly preserve every Chinese negation", prompt)

        # 5. Long-prompt immediate-EOS recovery falls back to compact scene-only prompt (dropping heavy Bible).
        import io
        from translate import translate_line
        seen = []
        replies = iter([
            {"choices": [{"message": {"content": ""}, "finish_reason": "stop"}]},
            {"choices": [{"message": {"content": ""}, "finish_reason": "stop"}]},
            {"choices": [{"message": {"content": "Đợi sáng mai ngọc ngưng tụ lại"}, "finish_reason": "stop"}]},
        ])

        def fake_eos_open(req, timeout=90):
            seen.append(json.loads(req.data.decode("utf-8"))["messages"][0]["content"])
            return io.StringIO(json.dumps(next(replies)))

        big_bible = {"summary": "HUGE_BIBLE_MARKER", "characters": [], "glossary": []}
        recovered = translate_line(
            SimpleNamespace(open=fake_eos_open), "http://localhost",
            [{"start_ms": 0, "end_ms": 1500, "zh": "等明早全珠凝出来", "gender": "male"}],
            0, bible=big_bible,
        )
        self.assertEqual(recovered["vi"], "Đợi sáng mai ngọc ngưng tụ lại")
        self.assertIn("HUGE_BIBLE_MARKER", seen[0])
        self.assertNotIn("HUGE_BIBLE_MARKER", seen[2])

    def test_xianxia_glossary_pinyin_sanitization_compound_surnames_and_abutting_prefix(self):
        from refine import format_bible_for_prompt
        from subtitle_timeline import fuse, transfer_punctuation
        from translate import _lexical_cues, dialogue_prompt

        # 1. Sanitize Pinyin-leaking glossary notes (dantian sea, Qingzhou, Anchang County, yuan婴 cultivator).
        rendered = format_bible_for_prompt({
            "glossary": [
                {"zh": "丹田之海", "meaning": "dantian sea"},
                {"zh": "青州", "meaning": "Qingzhou"},
                {"zh": "安昌县", "meaning": "Anchang County"},
                {"zh": "元婴强者", "meaning": "yuan婴 cultivator"},
                {"zh": "飞剑", "meaning": "flying sword"},
            ]
        })
        self.assertNotIn("dantian", rendered.lower())
        self.assertNotIn("Qingzhou", rendered)
        self.assertNotIn("Anchang", rendered)
        self.assertNotIn("yuan婴", rendered)
        self.assertIn("青州 (prefecture name)", rendered)
        self.assertIn("安昌县 (county name)", rendered)
        self.assertIn("飞剑 (flying sword)", rendered)

        # 2. Drop abutting early-audio prefix duplicate (跪过当今龙兴圣皇帝 before 跪过当今龙兴圣皇帝你配吗)
        #    and avoid 1-char tail comma split (全部处，斩).
        fused = fuse(
            [
                {"start_ms": 263666, "end_ms": 264333, "zh": "跪过当今龙兴圣皇帝"},
                {"start_ms": 264333, "end_ms": 267333, "zh": "跪过当今龙兴圣皇帝你配吗"},
            ],
            {"kind": "ocr", "cues": [
                {"start_ms": 264333, "end_ms": 267333, "text": "跪过当今龙兴圣皇帝你配吗", "samples": 9, "confidence": 1.0},
            ]},
            280000,
            lambda _: [],
        )
        self.assertEqual([r["zh"] for r in fused], ["跪过当今龙兴圣皇帝你配吗"])
        self.assertEqual(transfer_punctuation("我一定把你们这些蠢货全部处斩", ["我一定把你们这些蠢货全部处", "斩。"]), "我一定把你们这些蠢货全部处斩。")

        # 3. Compound surnames (司马->Tư Mã, 姬->Cơ) and universal xianxia terminology (筑基->Trúc Cơ, 丹田->Đan Điền).
        p1 = dialogue_prompt([{"start_ms": 0, "end_ms": 1500, "zh": "司马义和姬仓都是筑基后期", "gender": "male"}], 0, 0)
        self.assertIn("司马 → Tư Mã", p1)
        self.assertIn("姬 → Cơ", p1)
        self.assertIn("筑基 → Trúc Cơ", p1)
        self.assertTrue(any("Đan Điền" in n for n in _lexical_cues("可丹田之海只增加半寸", "可丹田之海只增加半寸")))
        self.assertTrue(any("đại nhân" in n for n in _lexical_cues("两位大人长得一模一样", "两位大人长得一模一样")))

    def test_character_promotion_sino_vietnamese_resolution_and_object_guard(self):
        from refine import (
            extract_diminutive_nicknames, is_named_character_candidate,
            is_valid_character_vi_name, promote_person_glossary_entries,
        )
        from translate import _is_literal_object_use, dialogue_prompt, resolve_bible_character_names

        # 1. Promote person/nickname glossary entries (e.g. 蛛儿: spider girl) to characters without touching artifacts/realms.
        raw_bible = {
            "summary": "Plot",
            "characters": [{"zh": "大姐", "vi": "", "gender": "female", "role": "sister"}],
            "glossary": [
                {"zh": "蛛儿", "vi": "", "meaning": "spider girl"},
                {"zh": "元婴强者", "vi": "", "meaning": "cultivator"},
                {"zh": "飞剑", "vi": "", "meaning": "flying sword"},
            ],
        }
        promoted = promote_person_glossary_entries(raw_bible)
        self.assertIn("蛛儿", [c["zh"] for c in promoted["characters"]])
        self.assertNotIn("蛛儿", [g["zh"] for g in promoted["glossary"]])
        self.assertIn("飞剑", [g["zh"] for g in promoted["glossary"]])

        # 2. Deterministically detect recurring vocative X儿 nicknames missed by Pass 1, ignoring erhua nouns.
        lines = [
            {"zh": "莲儿"},
            {"zh": "莲儿，快跟我走"},
            {"zh": "这里有一点儿水"},
            {"zh": "那边有一朵花儿"},
            {"zh": "你去哪儿了"},
        ]
        extracted = extract_diminutive_nicknames(lines, {"summary": "", "characters": [], "glossary": []})
        self.assertEqual([c["zh"] for c in extracted["characters"]], ["莲儿"])

        # 3. Candidate filter skips generic roles, kinship, factions, and descriptive nicknames.
        self.assertTrue(is_named_character_candidate("蛛儿"))
        self.assertTrue(is_named_character_candidate("鼠参军"))
        self.assertTrue(is_named_character_candidate("彩衣娘娘"))
        self.assertTrue(is_named_character_candidate("司马义"))
        self.assertFalse(is_named_character_candidate("大姐"))
        self.assertFalse(is_named_character_candidate("兄长"))
        self.assertFalse(is_named_character_candidate("镇国军"))
        self.assertFalse(is_named_character_candidate("陈胖子"))
        self.assertFalse(is_named_character_candidate("大鹅"))

        # 4. Validate 1-for-1 Sino-Vietnamese character names: accept proper Hán-Việt, reject literal nouns / Pinyin / English / syllable mismatch.
        self.assertTrue(is_valid_character_vi_name("蛛儿", "Chu Nhi"))
        self.assertTrue(is_valid_character_vi_name("丫丫", "Nha Nha"))
        self.assertTrue(is_valid_character_vi_name("石头", "Thạch Đầu"))
        self.assertTrue(is_valid_character_vi_name("鼠参军", "Thử Tham Quân"))
        self.assertTrue(is_valid_character_vi_name("彩衣娘娘", "Thái Y Nương Nương"))
        self.assertFalse(is_valid_character_vi_name("蛛儿", "Con nhện"))
        self.assertFalse(is_valid_character_vi_name("蛛儿", "Zhuer"))
        self.assertFalse(is_valid_character_vi_name("蛛儿", "spider girl"))
        self.assertFalse(is_valid_character_vi_name("石头", "Hòn đá"))
        self.assertFalse(is_valid_character_vi_name("丫丫", "Yaya"))
        self.assertFalse(is_valid_character_vi_name("阿顺", "A Shun"))
        self.assertFalse(is_valid_character_vi_name("彩衣娘娘", "Bà Nữ Thần Áo Màu"))
        self.assertFalse(is_valid_character_vi_name("熊将军", "Tướng Quyền"))

        # 5. resolve_bible_character_names (Hy-MT2) resolves named characters, skips generics, and caches.
        with TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "translation.json.names.json"
            with patch("translate._resolve_single_character_name", side_effect=lambda o, e, z: {"蛛儿": "Chu Nhi"}.get(z, "")) as mocked:
                resolved = resolve_bible_character_names(None, None, promoted, cache_path=cache_path)
                self.assertEqual(mocked.call_count, 1)
                resolved_cached = resolve_bible_character_names(None, None, promoted, cache_path=cache_path)
                self.assertEqual(mocked.call_count, 1)  # served from cache
        by_zh = {c["zh"]: c["vi"] for c in resolved["characters"]}
        self.assertEqual(by_zh["蛛儿"], "Chu Nhi")
        self.assertEqual(by_zh["大姐"], "")  # generic kinship skipped
        self.assertEqual(resolved, resolved_cached)

        # 6. Classifier guard prevents forcing 石头->Thạch Đầu on literal stone phrases while keeping person uses.
        self.assertTrue(_is_literal_object_use("石头", "每人往罐里扔一块石头"))
        self.assertFalse(_is_literal_object_use("石头", "石头，截马腿"))
        stone_bible = {"characters": [{"zh": "石头", "vi": "Thạch Đầu", "gender": "male"}], "glossary": []}
        self.assertNotIn("石头 → Thạch Đầu", dialogue_prompt([{"start_ms": 0, "end_ms": 1000, "zh": "每人往罐里扔一块石头"}], 0, 0, bible=stone_bible))
        self.assertIn("石头 → Thạch Đầu", dialogue_prompt([{"start_ms": 0, "end_ms": 1000, "zh": "石头，截马腿"}], 0, 0, bible=stone_bible))
        self.assertIn("蛛儿 → Chu Nhi", dialogue_prompt([{"start_ms": 0, "end_ms": 1000, "zh": "蛛儿，我对你的心始终如一"}], 0, 0, bible=resolved))


if __name__ == "__main__":
    unittest.main()
