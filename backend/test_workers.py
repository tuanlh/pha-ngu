"""Independent model-worker contract tests. Run with python -m unittest discover -s backend."""

import contextlib
import io
from pathlib import Path
from importlib.util import find_spec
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
from describe import run as run_description, transcript_chunks
from gender import MAX_SAMPLES, MIN_SAMPLES, slice_audio
from pcm import PcmAudio, wav_format
from separate import MODEL_RATE, overlap_vocals, vocals_at_source_rate, write_stems
from translate import mandarin, normalize_dialogue
from tts import DEFAULT_BATCH_SIZE, journal_engine, run as run_tts, valid_audio
from voices import DEFAULT_VOICE_ID, VOICE_ASSETS, find_voice, selected_voice, voice_catalog


SCRIPT = ("今天天气很好", "我们回家吃饭", "他还没有回来", "城门已经关了", "把东西拿过来", "你到底是什么人",
          "这件事别告诉他", "山上下大雪了", "掌柜给我拿酒", "孩子们都睡了", "前面就是县城", "我替你去看看",
          "银子放在桌上", "马车停在门口", "先生说得很对", "明日一早出发", "井里没有水了", "快去请大夫来",
          "这把刀太重了", "院子里有棵树", "大家各自散去", "别在这里站着")


def ocr_cue(start, end, text, samples=4, confidence=0.999):
    return {"start_ms": start, "end_ms": end, "text": text, "samples": samples, "confidence": confidence}


def heard_line(start, end, zh):
    return {"start_ms": start, "end_ms": end, "zh": zh}


def fuse_after_script(cues, lines, script_heard=SCRIPT, decoded="啊"):
    """Fuse extra cards and heard lines that follow 22 steady cards; return the rows after the script.
    `decoded` is what the audio-only decoder hears under a card ("" for silence)."""
    from subtitle_timeline import fuse
    base_cues = [ocr_cue(2000 * k, 2000 * k + 1500, text) for k, text in enumerate(SCRIPT)]
    base_lines = [heard_line(2000 * k + 50, 2000 * k + 1450, text) for k, text in enumerate(script_heard)]
    rows = fuse(base_lines + lines, {"kind": "ocr", "cues": base_cues + cues}, 200_000,
                lambda pending: [decoded for _ in pending])
    return [row for row in rows if row["start_ms"] >= 55_000]


class DialogueTrackTests(unittest.TestCase):
    def test_clear_cards_stand_when_the_track_matches_the_speech(self):
        cues = [ocr_cue(60_000, 61_000, "螳臂当车"),                       # nothing heard
                ocr_cue(63_000, 64_000, "驾", samples=2),                   # one character, nothing heard
                ocr_cue(66_000, 67_300, "补锅漏水存不住"),                   # misheard
                ocr_cue(70_000, 70_333, "开钻", samples=1, confidence=1.0),  # one frame, other words heard
                ocr_cue(75_000, 76_000, "1238"),                            # digits nobody says
                ocr_cue(78_000, 79_000, "咳咳咳")]                            # a cough
        lines = [heard_line(66_050, 67_200, "不过漏水存不住"), heard_line(69_000, 70_600, "第一班青壮上前")]
        rows = fuse_after_script(cues, lines)
        shown = [row["zh"] for row in rows if row.get("subtitle_primary")]
        self.assertEqual(shown, ["螳臂当车", "驾", "补锅漏水存不住", "开钻"])

    def test_silent_titles_signs_and_panels_are_not_dialogue(self):
        cues = [ocr_cue(60_000, 61_500, "三年之后"), ocr_cue(63_000, 65_000, "本故事纯属虚构请勿模仿"),
                ocr_cue(68_000, 69_000, "酒", samples=3),
                ocr_cue(71_000, 71_333, "悦来客栈", samples=1, confidence=1.0),
                ocr_cue(75_000, 77_000, "恭喜宿主获得神级功法")]
        self.assertEqual(fuse_after_script(cues, [], decoded=""), [])

    def test_a_sign_never_replaces_other_speech(self):
        spoken = [heard_line(60_500, 61_900, "客官里面请"), heard_line(63_000, 64_000, "来壶好茶"),
                  heard_line(66_000, 67_000, "再切两斤肉"), heard_line(71_000, 71_800, "走吧"),
                  heard_line(73_500, 74_200, "快点"), heard_line(79_700, 81_800, "你怎么现在才回来")]
        cues = [ocr_cue(60_000, 80_000 - 12_000, "悦来客栈天字号房"),    # a sign that stays for seconds
                ocr_cue(70_500, 76_500, "悦来客栈天字号房"),
                ocr_cue(80_000, 81_000, "悦来客栈")]                      # a short one over a sentence
        rows = fuse_after_script(cues, spoken)
        self.assertEqual([row["zh"] for row in rows], [row["zh"] for row in spoken])

    def test_unsubtitled_lines_next_to_a_card_are_kept_whole(self):
        rows = fuse_after_script([ocr_cue(60_000, 62_000, "我先走一步了")],
                                 [heard_line(60_050, 61_300, "我先走一步了"), heard_line(61_400, 62_600, "记得喂马")])
        self.assertEqual([row["zh"] for row in rows], ["我先走一步了", "记得喂马"])
        rows = fuse_after_script([ocr_cue(60_000, 61_500, "我不会放过你")],
                                 [heard_line(60_050, 61_300, "我不会放过你"), heard_line(61_700, 63_500, "我不会放过你全家")])
        self.assertEqual([row["zh"] for row in rows], ["我不会放过你", "我不会放过你全家"])

    def test_clear_dialogue_card_over_competing_audio_requires_a_matching_retry(self):
        cue = ocr_cue(60_000, 61_000, "不可回头")
        lyric = heard_line(59_000, 63_200, "长风吹过山海再去远方")
        accepted = fuse_after_script([cue], [lyric], decoded="不可回头")
        card = next(row for row in accepted if row.get("subtitle_primary"))
        self.assertEqual((card["zh"], card["subtitle_retry"]), ("不可回头", "不可回头"))
        for retry in ("", "长风吹过山海"):
            self.assertEqual([row["zh"] for row in fuse_after_script([cue], [lyric], decoded=retry)],
                             [lyric["zh"]])

    def test_cards_that_do_not_match_the_speech_stay_unverified(self):
        unrelated = tuple("嗯好的知道了" for _ in SCRIPT)
        rows = fuse_after_script([ocr_cue(60_000, 61_000, "螳臂当车")], [], script_heard=unrelated)
        self.assertEqual(rows, [])

    def test_drifted_or_split_speech_is_not_repeated(self):
        cues = [ocr_cue(60_000, 62_000, "拜师一下就花掉十几贯"),
                ocr_cue(62_300, 63_000, "以后逢年过节还要送礼孝敬", samples=2),
                ocr_cue(70_000, 71_000, "金城县"), ocr_cue(71_300, 72_300, "离这不远啊"),
                ocr_cue(80_000, 81_700, "有没有什么关于武道的书")]
        lines = [heard_line(59_600, 61_100, "以后逢年过节还要送礼孝敬"),   # the aligner placed it early
                 heard_line(69_700, 71_450, "青城县离这儿不远"),          # one line over two cards
                 heard_line(79_500, 81_600, "你这儿有没有什么关于武道的书")]  # its first words have no card
        rows = [row["zh"] for row in fuse_after_script(cues, lines)]
        self.assertEqual(sum("逢年过节" in zh for zh in rows), 1)
        self.assertEqual([zh for zh in rows if "城县" in zh], ["金城县"])
        self.assertIn("你这儿", rows)
        self.assertEqual(sum("武道" in zh for zh in rows), 1)
        # A card that holds the start of the heard line leaves only the words after it, placed after it.
        rows = fuse_after_script([ocr_cue(60_000, 61_000, "这位大人的气场")],
                                 [heard_line(59_700, 61_900, "这位大人的气场太强了。")])
        self.assertEqual([row["zh"] for row in rows], ["这位大人的气场", "太强了"])

    def test_spoken_short_numbers_and_digit_cards(self):
        from subtitle_timeline import normalize_numbers
        self.assertEqual([normalize_numbers(t) for t in ("六百五", "两百二", "三千五", "六百零五", "一百一十")],
                         ["650", "220", "3500", "605", "110"])
        rows = fuse_after_script([ocr_cue(60_000, 61_000, "650")], [heard_line(60_100, 60_800, "六百五。")])
        self.assertEqual([row["zh"] for row in deduplicate(rows)], ["650"])


class WorkerTests(unittest.TestCase):
    def test_separate_writes_subtitles_to_the_job_with_stems_elsewhere(self):
        import cpu_affinity
        import worker

        with TemporaryDirectory() as temp:
            root = Path(temp)
            job, stems = root / "job", root / "stems"
            job.mkdir()
            stems.mkdir()
            source = job / "original.wav"
            source.touch()
            video = job / "video.mp4"
            captured = Event()

            def read_subtitles(source_video, output, on_frames):
                self.assertEqual(source_video, video)
                write_json(output, {"kind": "text", "cues": [ocr_cue(0, 1000, "我们回家")]})
                on_frames(1)
                captured.set()

            for explicit in (True, False):
                with self.subTest(explicit=explicit):
                    dest = (job if explicit else stems) / "subtitles.json"
                    args = ["worker.py", "separate", "--input", str(source), "--output", str(stems / "backing.wav"),
                            "--subtitle-video", str(video)]
                    if explicit:
                        args.extend(["--subtitle-output", str(dest)])
                    captured.clear()
                    with patch.object(sys, "argv", args), patch.dict(os.environ), patch.dict(sys.modules, {
                        "separate": SimpleNamespace(run=lambda *_: None),
                        "subtitles": SimpleNamespace(run=read_subtitles),
                    }), patch.object(cpu_affinity, "prefer_performance_cores") as affinity:
                        self.assertEqual(worker.main(), 0)
                    affinity.assert_called_once_with("separate")
                    self.assertTrue(captured.is_set())
                    self.assertEqual(read_json(dest)["cues"][0]["text"], "我们回家")
                    if explicit:
                        self.assertFalse((stems / "subtitles.json").exists())

    def test_a_line_said_twice_in_a_row_keeps_both_cards(self):
        from subtitle_timeline import fuse
        cue = lambda start, end, text: {"start_ms": start, "end_ms": end, "text": text, "samples": 4, "confidence": 0.999}
        heard = lambda start, end, zh: {"start_ms": start, "end_ms": end, "zh": zh}
        evidence = {"kind": "ocr", "cues": [cue(1000, 2300, "不要再过来"), cue(3300, 4300, "不要再过来"),
                                           cue(6000, 7300, "石像怎么会说话"), cue(8000, 9600, "石像不会说话")]}
        lines = [heard(1060, 2100, "不要再过来！"), heard(3380, 4260, "不要再过来！"),
                 heard(5900, 7100, "石像怎么会说话？"), heard(7900, 9500, "石像不会说话")]
        rows = fuse(lines, evidence, 10000, lambda pending: ["" for _ in pending])
        self.assertEqual([r["zh"] for r in rows], ["不要再过来", "不要再过来", "石像怎么会说话", "石像不会说话"])
        self.assertTrue(all(r.get("subtitle_primary") for r in rows))
        # One utterance that OCR read as two cards in a row stays one line.
        twice = {"kind": "ocr", "cues": [cue(1000, 2000, "不要再过来"), cue(2000, 2600, "不要再过来")]}
        rows = fuse([heard(1060, 2100, "不要再过来！")], twice, 10000, lambda pending: ["" for _ in pending])
        self.assertEqual([r["zh"] for r in rows], ["不要再过来"])

    def test_empty_asr_replaces_raw_and_fused_artifacts(self):
        import wave
        from asr import run
        with TemporaryDirectory() as temp:
            root = Path(temp)
            wav = root / "silence.wav"
            with wave.open(str(wav), "wb") as audio:
                audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                audio.writeframes(bytes(3200))
            raw = root / "asr.raw.json"
            write_json(raw, [{"zh": "old"}])
            with patch("asr.require_cuda"), patch("asr.speech_chunks", return_value=[]), \
                    patch("asr.progress"), patch.dict(sys.modules, {"qwen_asr": SimpleNamespace(Qwen3ASRModel=None)}):
                run(wav, root / "asr.json")
            self.assertEqual(read_json(raw), [])
            self.assertEqual(read_json(root / "asr.json"), [])

    def test_description_uses_head_middle_and_tail_then_reuses_checkpoint(self):
        lines = [
            {"start_ms": i * 150_000, "zh": marker, "vi": marker + " từ" * 950}
            for i, marker in enumerate(("ĐẦU", "GIỮA", "CUỐI"))
        ]
        # A whole film fits one cloud request; a transcript over the limit is summarised in parts.
        self.assertEqual(len(transcript_chunks(lines)), 1)
        small = (patch("describe.INPUT_BYTES", 13_000), patch("describe.WINDOW_MS", 150_000))
        with small[0], small[1]:
            chunks = transcript_chunks(lines)
        self.assertGreater(len(chunks), 2)
        self.assertTrue(all(len(chunk.encode("utf-8")) <= 13_000 for chunk in chunks))
        with TemporaryDirectory() as folder:
            source = Path(folder) / "translation.json"
            output = Path(folder) / "description.json"
            write_json(source, lines)
            prompts = []

            class FakeClient:
                model = "fake-model"

                def chat(self, system, prompt, **kwargs):
                    prompts.append(prompt)
                    response = next(
                        (m for m in ("ĐẦU", "GIỮA", "CUỐI") if m in prompt), ""
                    ) if len(prompts) <= 3 else " ".join(["chữ"] * 510)
                    return json.dumps({"description": response}), False

            with patch("describe.Client", FakeClient), patch("describe.progress"), \
                    patch("describe.INPUT_BYTES", 13_000), patch("describe.WINDOW_MS", 150_000):
                run_description(source, output)
                self.assertEqual(len(prompts), 4)
                for marker in ("ĐẦU", "GIỮA", "CUỐI"):
                    self.assertIn(marker, prompts[-1])
                self.assertEqual(len(read_json(output)["description"].split()), 500)
                output.unlink()
                run_description(source, output)
                self.assertEqual(len(prompts), 4)

    def test_description_note_cut_by_token_limit_is_salvaged_and_budget_is_larger(self):
        lines = [{"start_ms": i * 150_000, "zh": "x", "vi": "lời " * 1500} for i in range(3)]
        long_note = " ".join(["sự kiện"] * 300)
        calls = []

        class FakeClient:
            model = "fake-model"

            def chat(self, system, prompt, **kwargs):
                calls.append(kwargs["max_tokens"])
                if len(calls) <= 3:
                    return '{"description": "' + long_note[:900], True  # cut before the JSON closes
                return json.dumps({"description": "tổng hợp " * 120}), False

        with TemporaryDirectory() as folder:
            source = Path(folder) / "translation.json"
            output = Path(folder) / "description.json"
            write_json(source, lines)
            with patch("describe.Client", FakeClient), patch("describe.progress"), \
                    patch("describe.INPUT_BYTES", 13_000), patch("describe.WINDOW_MS", 150_000):
                run_description(source, output)
            self.assertTrue(output.exists())
        self.assertGreaterEqual(min(calls[:3]), 1600)
        self.assertEqual(len(calls), 4)

    def test_one_voice_is_selected_and_separates_checkpoints(self):
        with patch.dict(os.environ, {}, clear=True):
            default = selected_voice()
        self.assertEqual(default["id"], DEFAULT_VOICE_ID)
        self.assertEqual(default["gender"], "male")
        self.assertEqual(
            journal_engine(default, DEFAULT_BATCH_SIZE),
            f"{TTS_REVISION}:{CODEC_REVISION}:voice={DEFAULT_VOICE_ID}:v3:t2",
        )
        self.assertTrue(journal_engine(default, DEFAULT_BATCH_SIZE * 2).endswith(f":batch={DEFAULT_BATCH_SIZE * 2}"))
        with patch.dict(os.environ, {"DUB_VOICE_ID": "mai-anh"}, clear=True):
            other = selected_voice()
        self.assertEqual(other["name"], "Mai Anh")
        self.assertNotEqual(journal_engine(default, DEFAULT_BATCH_SIZE), journal_engine(other, DEFAULT_BATCH_SIZE))
        with patch.dict(os.environ, {"DUB_TTS_PREPARE": "0"}, clear=True):
            self.assertTrue(journal_engine(default, DEFAULT_BATCH_SIZE).endswith(":v3:raw"))

    def test_default_voice_is_a_deep_male_preset(self):
        self.assertEqual(find_voice(DEFAULT_VOICE_ID)["gender"], "male")
        self.assertEqual(find_voice("mai-anh")["gender"], "female")

    def test_invalid_voice_fails_before_model_loading(self):
        with patch.dict(os.environ, {"DUB_VOICE_ID": "unlisted-voice"}, clear=True):
            with self.assertRaisesRegex(ValueError, "unlisted-voice"):
                run_tts(None, None)

    @unittest.skipUnless(find_spec("vieneu"), "needs the vieneu package (the full model runtime)")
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

    @unittest.skipUnless(find_spec("faster_whisper"), "needs the faster-whisper package (the full model runtime)")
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

    def test_asr_repetition_guard_requires_a_sustained_token_cycle(self):
        import asr

        self.assertTrue(asr.repeated_generation_tail([91, 13, 14] + [16, 17] * 32))
        self.assertTrue(asr.repeated_generation_tail([10] * 64))
        self.assertFalse(asr.repeated_generation_tail([16, 17] * 31))
        self.assertFalse(asr.repeated_generation_tail([16, 17] * 32 + [35]))
        self.assertFalse(asr.repeated_generation_tail(list(range(64))))

    def test_asr_drops_aligner_tokens_outside_the_speech_chunk(self):
        items = [
            SimpleNamespace(text="嗯", start_time=0.1, end_time=0.3),
            SimpleNamespace(text="多", start_time=2, end_time=2.1),
        ]
        rows = split_aligned_utterances("嗯。多", items, 175398, 176058)
        self.assertEqual(rows, [{"start_ms": 175498, "end_ms": 175698, "zh": "嗯。"}])

    def test_asr_batches_similar_lengths_and_restores_source_order_and_bounds(self):
        from asr import SAMPLE_RATE, transcribe_chunks

        words = "甲乙丙丁戊己庚辛壬癸"
        lengths = [4, 1, 2, 4, 1, 3, 2, 3, 4, 1]
        chunks = [(i * 5 * SAMPLE_RATE, (i * 5 + length) * SAMPLE_RATE)
                  for i, length in enumerate(lengths)]
        audio = [None] * chunks[-1][1]
        for (start, _), word in zip(chunks, words, strict=True):
            audio[start] = word
        calls = []

        def transcribe(clips, **options):
            self.assertEqual(options, {"context": "", "language": "Chinese", "return_time_stamps": True})
            calls.append("".join(clip[0] for clip, rate in clips))
            return [SimpleNamespace(text=clip[0], time_stamps=[
                SimpleNamespace(text=clip[0], start_time=0, end_time=10),
            ]) for clip, rate in clips]

        model = SimpleNamespace(transcribe=transcribe)
        with patch("asr.progress") as progress:
            rows = transcribe_chunks(model, audio, chunks, duration_ms=45_500, batch_size=2)
        self.assertEqual(calls, ["乙戊", "丙庚", "己辛", "甲丁", "壬癸"])
        self.assertEqual("".join(row["zh"] for row in rows), words)
        self.assertEqual([row["start_ms"] for row in rows], [i * 5000 for i in range(len(words))])
        self.assertEqual([row["end_ms"] for row in rows],
                         [min(45_500, end * 1000 // SAMPLE_RATE) for _, end in chunks])
        self.assertAlmostEqual(progress.call_args.args[0], 0.82)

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

    def test_translation_prompt_lists_only_the_bible_entries_the_scene_says(self):
        from cloud_translate import batch_user
        from profiles import load_profile

        bible = {
            "characters": [{"zh": "姬哥", "vi": "Cơ Ca"}, {"zh": "王小虎", "vi": "Vương Tiểu Hổ"},
                           {"zh": "陈时珍", "vi": "Trần Thời Trân"}, {"zh": "齐王殿下", "vi": "Tề vương điện hạ"},
                           {"zh": "李大哥", "vi": "Lý đại ca"}],
            "glossary": [{"zh": "钻杆", "vi": "cần khoan"}, {"zh": "干粮", "vi": "lương khô"}],
        }

        def prompt(*texts, index=0):
            rows = [{"start_ms": i * 1000, "end_ms": i * 1000 + 900, "zh": zh} for i, zh in enumerate(texts)]
            return batch_user(rows, index, index + 1, {}, bible, load_profile("base"))

        # Nothing here is said: a near word must not be offered the rendering of another one.
        unrelated = prompt("大姐，枪杆子和粮食都得抓住", "李先生请进")
        for foreign in ("Cơ Ca", "cần khoan", "lương khô", "Vương Tiểu Hổ", "Trần Thời Trân", "Lý đại ca"):
            self.assertNotIn(foreign, unrelated)
        self.assertIn("干粮 → lương khô", prompt("带上干粮"))
        # A term said only in a neighbouring line stays out; a person named there stays in.
        around = prompt("带上粮食", "干粮给姬哥", index=0)
        self.assertNotIn("lương khô", around)
        self.assertIn("姬哥 → Cơ Ca", around)
        # Given name alone, a homophone spelling and the name without its title still find the person.
        self.assertIn("王小虎 → Vương Tiểu Hổ", prompt("小虎过来"))
        self.assertIn("陈时珍 → Trần Thời Trân", prompt("去把陈世珍叫来"))
        self.assertIn("齐王殿下 → Tề vương điện hạ", prompt("若亮出齐王身份"))
        # The family of a person and the place a post is named after keep the same spelling of the name.
        bible["characters"] += [{"zh": "姜月初", "vi": "Khương Nguyệt Sơ"}, {"zh": "绥德卫总旗", "vi": "Tuy Đức Vệ tổng kỳ"}]
        bible["glossary"] += [{"zh": "安昌县令", "vi": "huyện lệnh An Xương"}]
        self.assertIn("姜月初", prompt("姜家一案早已定性"))
        self.assertIn("绥德卫总旗", prompt("去绥德买粮"))
        self.assertIn("安昌县令", prompt("安昌的人口"))
        self.assertNotIn("姜月初", prompt("姜汤趁热喝"))
        # A title or kinship word after a surname is said to anyone, and a short form is not matched by sound.
        bible["characters"] += [{"zh": "王大人", "vi": "Vương đại nhân"}, {"zh": "王师傅", "vi": "Vương sư phụ"},
                                {"zh": "陈将军", "vi": "Trần tướng quân"}]
        for line, name in (("大人饶命", "王大人"), ("师傅请", "王师傅"), ("我去禀告将军", "陈将军"),
                           ("大哥快走", "李大哥"), ("这是真的吗", "陈时珍")):
            self.assertNotIn(name + " →", prompt(line), line)
        self.assertIn("王大人 →", prompt("王大人到"))
        self.assertIn("陈时珍 →", prompt("时祯领命"))  # the given name, spelled with other characters

    def test_normalize_dialogue_keeps_raw_text_and_drops_identity_corrections(self):
        lines = [
            {"start_ms": 0, "end_ms": 1000, "zh": "沈娘在家"},
            {"start_ms": 1000, "end_ms": 2000, "zh": "镇权金蝉", "zh_corrected": "镇泉金蟾"},
            {"start_ms": 2000, "end_ms": 3000, "zh": "葫芦成精了", "zh_corrected": "葫芦成精了"},
        ]
        normalized = normalize_dialogue(lines)
        self.assertEqual([line["zh"] for line in normalized], [line["zh"] for line in lines])
        self.assertEqual(normalized[0], lines[0])
        self.assertEqual(normalized[1]["zh_corrected"], "镇泉金蟾")
        self.assertNotIn("zh_corrected", normalized[2])
        self.assertEqual([(l["start_ms"], l["end_ms"]) for l in normalized], [(l["start_ms"], l["end_ms"]) for l in lines])

    def test_runtime_modules_hold_no_film_specific_rules(self):
        import json
        fixture = json.loads((Path(__file__).parent / "fixtures" / "film_regressions.json").read_text(encoding="utf-8"))
        import re as _re
        here = Path(__file__).parent
        modules = ("translate.py", "refine.py", "asr.py", "subtitles.py", "subtitle_timeline.py", "subtitle_evidence.py",
                   "profiles.py", "series_glossary.py", "hanviet.py", "postcheck_rules.py",
                   "ocr_repair.py", "vietphrase.py")
        # Comments and docstrings may cite past cases; only executable code and prompt strings may not hold them.
        code = ""
        for name in modules:
            text = (here / name).read_text(encoding="utf-8")
            text = _re.sub(r'(?m)^\s*#.*$|  # .*$', "", text)
            code += _re.sub(r'"""[\s\S]*?"""', "", text)
        for rule in fixture["removed_runtime_rules"]:  # genre vocabulary (金蟾 → cóc vàng) may stay in profile data
            for zh in rule["zh"]:
                self.assertFalse(zh in code, f"{zh} still drives {rule['where']}")
        code += "".join(p.read_text(encoding="utf-8") for p in (here / "profiles").glob("*.json"))
        for case in fixture["direct_translations"]:
            if len(case["expect_vi"]) > 8:  # short interjections such as "Ôi..." are general cues
                self.assertFalse(case["expect_vi"] in code, case["expect_vi"])
        for name in fixture["film_specific_names"]:
            self.assertFalse(name in code, name)
        self.assertNotIn("historical-v1\"", Path(__file__).with_name("refine.py").read_text(encoding="utf-8"))

    def test_film_regression_fixture_is_well_formed(self):
        import json
        fixture = json.loads((Path(__file__).parent / "fixtures" / "film_regressions.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(fixture["direct_translations"]), 15)
        for case in fixture["homophone_repairs"]:
            self.assertEqual(len(case["raw"]), len(case["expect_zh"]))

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

    def test_tts_uses_one_voice_for_every_line_and_keeps_the_gender_tag(self):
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
            with patch.dict(os.environ, {"DUB_VOICE_ID": "hai-dang", "DUB_TTS_BATCH": "3"}, clear=True), \
                 patch("tts.require_cuda", return_value=fake_torch), \
                 patch("tts.load_model", return_value=FakeModel()), \
                 patch("tts.progress"):
                run_tts(source, output)

            manifest = read_json(output / "manifest.json")
            self.assertEqual([row["vi"] for row in manifest], ["Nam một", "Nam hai", "Nữ một", "Di sản"])
            self.assertEqual([row.get("gender") for row in manifest], ["male", "male", "female", None])
            self.assertEqual({row["voice_id"] for row in manifest}, {"hai-dang"})
            self.assertEqual([row["audio"] for row in manifest], ["000001.wav", "000002.wav", "000003.wav", "000004.wav"])
            self.assertEqual([row["audio_ms"] for row in manifest], [100, 100, 100, 100])
            self.assertEqual(
                calls,
                [
                    ("voice:Hải Đăng", ["Nam một", "Nam hai", "Nữ một", "Di sản"], 3),
                ],
            )

            # Choosing another voice starts the checkpoint over; the same voice resumes without synthesis.
            calls.clear()
            with patch.dict(os.environ, {"DUB_VOICE_ID": "hai-dang", "DUB_TTS_BATCH": "3"}, clear=True), \
                 patch("tts.require_cuda", return_value=fake_torch), \
                 patch("tts.load_model", return_value=FakeModel()), \
                 patch("tts.progress"):
                run_tts(source, output)
            self.assertEqual(calls, [])
            with patch.dict(os.environ, {"DUB_VOICE_ID": "quang-son", "DUB_TTS_BATCH": "3"}, clear=True), \
                 patch("tts.require_cuda", return_value=fake_torch), \
                 patch("tts.load_model", return_value=FakeModel()), \
                 patch("tts.progress"):
                run_tts(source, output)
            self.assertEqual([call[0] for call in calls], ["voice:Quang Sơn"])
            self.assertEqual({row["voice_id"] for row in read_json(output / "manifest.json")}, {"quang-son"})

    def test_tts_reads_the_prepared_text_and_records_it(self):
        import numpy as np

        spoken = []

        class FakeModel:
            def get_preset_voice(self, name):
                return name

            def infer_batch(self, texts, *, voice, batch_size):
                spoken.extend(texts)
                return [np.full(4800, 0.25, dtype=np.float32) for _ in texts]

        fake_torch = SimpleNamespace(manual_seed=lambda _seed: None)
        lines = [{"start_ms": 0, "end_ms": 2000, "zh": "甲", "vi": "Ta cứ nghĩ... khí linh còn đó"},
                 {"start_ms": 2500, "end_ms": 3500, "zh": "乙", "vi": "Thế à"},
                 {"start_ms": 4000, "end_ms": 4500, "zh": "丙", "vi": "…"}]
        with TemporaryDirectory() as folder:
            source = Path(folder) / "translation.json"
            write_json(source, lines)
            with patch.dict(os.environ, {}, clear=True), patch("tts.require_cuda", return_value=fake_torch), \
                 patch("tts.load_model", return_value=FakeModel()), patch("tts.progress"):
                run_tts(source, Path(folder) / "voice")
            manifest = read_json(Path(folder) / "voice" / "manifest.json")
            import soundfile
            silence, rate = soundfile.read(Path(folder) / "voice" / manifest[-1]["audio"])
            self.assertEqual(rate, 48000)
            self.assertTrue(np.all(silence == 0))
        self.assertEqual(spoken, ["Ta cứ nghĩ, khí linh còn đó", "Thế à?"])
        self.assertEqual([row["speech"] for row in manifest], [*spoken, ""])
        self.assertEqual([row["vi"] for row in manifest], ["Ta cứ nghĩ... khí linh còn đó", "Thế à", "…"])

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

    def test_bounded_ocr_cues_keep_absolute_times_and_clip_both_edges(self):
        from subtitles import crop_cues

        cues = [{"start_ms": 0, "end_ms": 300, "text": "开门"},
                {"start_ms": 500, "end_ms": 900, "text": "关门"},
                {"start_ms": 1000, "end_ms": 1400, "text": "稍等"}]
        self.assertEqual(crop_cues(cues, 10100, 10700, offset_ms=10000), [
            {**cues[0], "start_ms": 10100, "end_ms": 10300},
            {**cues[1], "start_ms": 10500, "end_ms": 10700},
        ])
        self.assertEqual(crop_cues(cues, 200, 600), [
            {**cues[0], "start_ms": 200},
            {**cues[1], "end_ms": 600},
        ])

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

    def test_ocr_normalization_converts_traditional_and_repairs_digit_il(self):
        from subtitles import normalize_ocr_text

        self.assertEqual(normalize_ocr_text(" 別打了 "), "别打了")
        self.assertEqual(normalize_ocr_text("哪里能找到干凈的活水"), "哪里能找到干净的活水")
        self.assertEqual(normalize_ocr_text("何況山中一共只有9株"), "何况山中一共只有9株")
        self.assertEqual(normalize_ocr_text("养了你I0年"), "养了你10年")
        self.assertEqual(normalize_ocr_text("干了整整l2年"), "干了整整12年")

    def test_punctuation_requires_aligned_context_on_both_sides(self):
        from subtitle_timeline import transfer_punctuation

        self.assertEqual(transfer_punctuation("块茎地下部分是连着的", ["快，棕地下部分是连着的。"]),
                         "块茎地下部分是连着的。")
        self.assertEqual(transfer_punctuation("道路前面有危险", ["道，绿前面有危险。"]),
                         "道路前面有危险。")
        self.assertEqual(transfer_punctuation("不行前面有危险", ["不行，前面有危险。"]),
                         "不行，前面有危险。")
        self.assertEqual(transfer_punctuation("娘你慢点走", ["娘，妳慢点走。"]),
                         "娘，你慢点走。")
        self.assertEqual(transfer_punctuation("得我再说一遍", ["得，好再说一遍。"]),
                         "得，我再说一遍。")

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

    def test_asr_filters_louder_syllables_inside_sustained_background_singing(self):
        import numpy as np
        import soundfile
        from asr import SAMPLE_RATE, filter_non_speech_and_singing

        vocals = np.full(18 * SAMPLE_RATE, 0.28, dtype=np.float32)
        backing = np.full_like(vocals, 0.05)
        rows = []
        for second in range(14):
            start = second * 1000 + (2500 if second >= 6 else 0)
            row = heard_line(start, start + 700, "我们回家")
            rows.append(row)
            if second < 5 or second == 12:
                row["subtitle_primary"] = "ocr"
            if 5 <= second <= 13 and second != 11:
                span = slice(start * SAMPLE_RATE // 1000, (start + 1000) * SAMPLE_RATE // 1000)
                vocals[span] = 0.09 if 6 <= second <= 9 else 0.16
                backing[span] = 0.18 if 6 <= second <= 9 else 0.15
                if second in (8, 9):
                    vocals[span] = 0.13  # music dominates, but neither row would be dropped on its own
                    backing[span] = 0.20

        with TemporaryDirectory() as folder:
            stem = Path(folder) / "backing.wav"
            soundfile.write(stem, backing, SAMPLE_RATE, subtype="FLOAT")
            cleaned = filter_non_speech_and_singing(rows, vocals, stem)

        # Drop the two louder bouts along with the four quiet ones. Preserve foreground speech and
        # the weak lines next to an OCR-confirmed turn, which are not part of a long lyric run.
        self.assertEqual([row["start_ms"] for row in cleaned],
                         [0, 1000, 2000, 3000, 4000, 13500, 14500, 15500])

    def test_asr_filters_lyric_runs_split_into_three_long_rows(self):
        import numpy as np
        import soundfile
        from asr import SAMPLE_RATE, filter_non_speech_and_singing

        vocals = np.full(23 * SAMPLE_RATE, 0.28, dtype=np.float32)
        backing = np.full_like(vocals, 0.05)
        anchors = [{**heard_line(i * 1000, i * 1000 + 700, "我们回家"), "subtitle_primary": "ocr"} for i in range(5)]
        music = [heard_line(6000, 8000, "一路向前"), heard_line(9000, 13000, "我们寻找月亮"),
                 heard_line(14_000, 16_000, "不再回头")]
        for row, vocal in zip(music, (0.13, 0.09, 0.09), strict=True):
            span = slice(row["start_ms"] * SAMPLE_RATE // 1000, row["end_ms"] * SAMPLE_RATE // 1000)
            vocals[span] = vocal
            backing[span] = 0.20
        speech = heard_line(18_000, 20_000, "走之前要把门锁好")
        with TemporaryDirectory() as folder:
            stem = Path(folder) / "backing.wav"
            soundfile.write(stem, backing, SAMPLE_RATE, subtype="FLOAT")
            self.assertEqual(filter_non_speech_and_singing(anchors + music + [speech], vocals, stem), anchors + [speech])

    def test_pronoun_guidance_is_source_gated_and_compound_commas_are_avoided(self):
        from subtitle_timeline import protected_conflict, transfer_punctuation

        self.assertEqual(transfer_punctuation("竟然养了你这么一只白眼狼", ["竟然了你这", "只白眼狼！"]), "竟然养了你这么一只白眼狼！")
        self.assertEqual(transfer_punctuation("你早就饿死了", ["你早就饿死。"]), "你早就饿死了。")
        self.assertEqual(transfer_punctuation("现在不种更多", ["现在不种更。"]), "现在不种更多。")
        self.assertFalse(protected_conflict("25文一升", "二叔，一声。"))

    def test_dropped_negation_in_an_inability_to_continue(self):
        from translate import detect_dropped_negation

        self.assertTrue(detect_dropped_negation("实在撑不下去时", "Nếu còn trụ được."))
        self.assertFalse(detect_dropped_negation("实在撑不下去时", "Nếu thật sự không trụ nổi."))
        self.assertFalse(detect_dropped_negation("实在撑得下去时", "Nếu còn trụ được."))

    def test_numeral_syllable_fusion_bible_dedupe_and_scene_splitting(self):
        from refine import deduplicate_bible, is_near_homophone_phrase
        from subtitle_timeline import fuse, near_match, numbers_to_cn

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

    def test_30min_qa_regressions_tael_overlap_recurring_protection_and_classical_units(self):
        from subtitle_timeline import fuse, normalize_numbers, transfer_punctuation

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

    def test_fuse_collapses_a_flickering_long_caption_but_keeps_heard_repetition(self):
        from subtitle_timeline import collapse_unvoiced_ocr_echoes

        text = "巡查使重新翻阅库房的旧账"
        rows = [
            {"start_ms": 1000, "end_ms": 2800, "zh": text, "subtitle_primary": "ocr",
             "subtitle_asr": [], "subtitle_retry": "啊！"},
            {"start_ms": 2801, "end_ms": 3100, "zh": "库房的旧账", "subtitle_primary": "ocr",
             "subtitle_asr": [], "subtitle_retry": "啊。"},
            {"start_ms": 3101, "end_ms": 4100, "zh": text, "subtitle_primary": "ocr",
             "subtitle_asr": [], "subtitle_retry": "嗯。"},
        ]
        self.assertEqual(collapse_unvoiced_ocr_echoes(rows), [{**rows[0], "end_ms": 4100}])
        spoken = [*rows[:2], {**rows[2], "subtitle_asr": [text]}]
        self.assertEqual(collapse_unvoiced_ocr_echoes(spoken), spoken)
        separate = [rows[0], {**rows[2], "start_ms": 3300}]
        self.assertEqual(collapse_unvoiced_ocr_echoes(separate), separate)

    def test_dense_ocr_flash_without_lexical_speech_is_not_narrated(self):
        from subtitle_timeline import drop_unspoken_caption_flashes

        captions = [
            {"start_ms": i * 400, "end_ms": (i + 1) * 400, "zh": text,
             "subtitle_primary": "ocr", "subtitle_asr": [], "subtitle_retry": "嗯。"}
            for i, text in enumerate(("老两口决定暂不告诉女儿", "掌柜决定明早再通知商队", "村长写完家信准备出发了"))
        ]
        self.assertEqual(drop_unspoken_caption_flashes(captions), [])
        repeated = {**captions[0], "start_ms": 4000, "end_ms": 4400}
        spoken_repeat = {**repeated, "start_ms": 5000, "end_ms": 5400,
                         "subtitle_asr": [captions[0]["zh"]]}
        self.assertEqual(drop_unspoken_caption_flashes([*captions, repeated, spoken_repeat]), [spoken_repeat])
        self.assertEqual(drop_unspoken_caption_flashes([captions[0], repeated]), [captions[0], repeated])
        self.assertEqual(drop_unspoken_caption_flashes(captions[:2]), captions[:2])
        heard = [captions[0], {**captions[1], "subtitle_retry": "掌柜决定"}, captions[2]]
        self.assertEqual(drop_unspoken_caption_flashes(heard), heard)
        transcript = [{**row, "subtitle_primary": "text"} for row in captions]
        self.assertEqual(drop_unspoken_caption_flashes(transcript), transcript)

    def test_caption_suffix_and_expansion_share_one_spoken_request(self):
        from subtitle_timeline import merge_shared_speech_caption_suffixes

        short = {"start_ms": 0, "end_ms": 333, "zh": "让他转800万过来",
                 "subtitle_primary": "ocr", "subtitle_asr": ["让他转八百万过来。"]}
        expanded = {**short, "start_ms": 333, "end_ms": 1050, "zh": "刘老板让他转800万过来"}
        self.assertEqual(merge_shared_speech_caption_suffixes([short, expanded]),
                         [{**short, "end_ms": 1050}])
        another_utterance = {**expanded, "subtitle_asr": ["刘老板，让他转八百万过来。"]}
        self.assertEqual(merge_shared_speech_caption_suffixes([short, another_utterance]), [short, another_utterance])

    def test_ocr_preview_requires_two_spoken_parts_and_independent_audio_check(self):
        from subtitle_timeline import drop_ocr_preview_echoes

        preview = {"start_ms": 0, "end_ms": 650, "zh": "哥哥你真的没有骗我呀",
                   "subtitle_primary": "ocr", "subtitle_asr": []}
        call = {**preview, "start_ms": 1100, "end_ms": 1600, "zh": "哥哥", "subtitle_retry": "哥哥。"}
        reply = {**preview, "start_ms": 1900, "end_ms": 3000, "zh": "你真的没有骗我呀",
                 "subtitle_asr": ["你真的没有骗我。"]}
        rows = [preview, call, reply]
        self.assertEqual(drop_ocr_preview_echoes(rows, lambda _: ["嗯。"]), [call, reply])
        self.assertEqual(drop_ocr_preview_echoes(rows, lambda _: ["真的没有"]), rows)
        self.assertEqual(drop_ocr_preview_echoes(rows, lambda _: [None]), rows)
        self.assertEqual(drop_ocr_preview_echoes(rows, lambda _: ["…"]), rows)
        self.assertEqual(drop_ocr_preview_echoes(rows[:2], lambda _: self.fail("Unconfirmed echo retried")), rows[:2])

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

    def test_luudan_30min_qa_multicard_single_frame_overlaps_and_refine_guards(self):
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

    def test_universal_edge_fixes_pinyin_retry_spear_reply_shared_asr_and_bridge(self):
        from subtitle_timeline import fuse
        from translate import detect_pinyin_leaks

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


        # 5. Universal Pinyin leak detection ignores valid Vietnamese/scientific terms and triggers retry.
        self.assertEqual(detect_pinyin_leaks("原蓟镇边军少官", "Quân biên giới Jizhen."), [("Jizhen", "蓟镇")])
        self.assertEqual(detect_pinyin_leaks("丫丫别怕", "Yaya đừng sợ."), [("Yaya", "丫丫")])
        self.assertEqual(detect_pinyin_leaks("重制成钨碳合金", "Hợp kim wolfram-carbon."), [])
        self.assertEqual(detect_pinyin_leaks("原蓟镇边军少官", "Quân biên giới Kế Trấn."), [])

    def test_full_film_ocr_cluster_dedup_dominant_bible_variants_and_single_syllable_pinyin(self):
        import numpy as np
        from subtitles import dedupe_double_subtitle_lines, select_subtitle_boxes
        from translate import detect_pinyin_leaks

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


        # 4. Catch 1-syllable Pinyin leaks (A Shun, Zhou, Feng).
        self.assertEqual(detect_pinyin_leaks("阿顺去河湾村", "A Shun đi làng Hà Loan."), [("Shun", "阿顺")])
        self.assertEqual(detect_pinyin_leaks("周老爷来了", "Ông Zhou đến rồi."), [("Zhou", "周")])
        self.assertEqual(detect_pinyin_leaks("阿顺去河湾村", "A Thuận đi làng Hà Loan."), [])

    def test_xianxia_glossary_pinyin_sanitization_compound_surnames_and_abutting_prefix(self):
        from subtitle_timeline import fuse, transfer_punctuation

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

    def test_character_promotion_sino_vietnamese_resolution_and_object_guard(self):
        from refine import is_named_character_candidate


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

    def test_animal_and_official_pruning_and_dropped_negation_guard(self):
        from refine import _prune_unattested_bible
        from translate import detect_dropped_negation

        # 1. Prune animal/flock nouns (preceded by 只/头/匹/条/群) and generic roles from Bible characters.
        bible = {
            "summary": "Plot",
            "characters": [
                {"zh": "大鹅", "vi": "", "gender": "male", "role": "rebel fighter"},
                {"zh": "县令", "vi": "", "gender": "male", "role": "county magistrate"},
                {"zh": "司马义", "vi": "", "gender": "male", "role": "rebel leader"},
            ],
            "glossary": [],
        }
        lines = [
            {"zh": "上次四十二只大鹅参战"},
            {"zh": "县令想活便会咬死司马家"},
            {"zh": "司马义能听到我说话吗"},
        ]
        pruned = _prune_unattested_bible(bible, lines)
        self.assertEqual([c["zh"] for c in pruned["characters"]], ["司马义"])

        # 3. detect_dropped_negation catches dropped declarative 不是 and ignores rhetorical forms / preserved negations.
        self.assertTrue(detect_dropped_negation("我上次修不是水渠", "Lần trước tôi sửa là đường dẫn nước mà."))
        self.assertFalse(detect_dropped_negation("我上次修不是水渠", "Lần trước tôi sửa không phải là mương nước."))
        self.assertFalse(detect_dropped_negation("若不是蛛儿挡在前面", "Nếu trừ khi Chu Nhi chặn phía trước"))
        self.assertFalse(detect_dropped_negation("你是不是疯了？", "Cậu điên rồi sao?"))

    def test_t2s_guard_interjections_and_english_leak_guard(self):
        from refine import is_valid_homophone_edit
        from translate import detect_english_leaks

        # 1. Pass 2 never converts Simplified Chinese into Traditional Chinese (e.g. 云仅 -> 雲僅).
        self.assertFalse(is_valid_homophone_edit("空中云仅是微微", "空中雲僅是微微"))

        # 3. English leak detector catches leaked prompt/chat words without flagging Vietnamese.
        self.assertEqual(detect_english_leaks("vài người ở Kim Đan realm."), ["realm"])
        self.assertEqual(detect_english_leaks("Hehe, tình đồng đội sâu đậm thật."), ["Hehe"])
        self.assertEqual(detect_english_leaks("Lão Hồ trở về rồi, hề hề."), [])
        from translate import detect_foreign_words
        self.assertEqual(detect_foreign_words("Lifting soil"), ["Lifting", "soil"])
        self.assertEqual(detect_foreign_words("Bọn lính garrison chưa nhận lương."), ["garrison"])
        for vietnamese in ("Khoai lang", "Anh trai.", "Giao cho ta.", "Chu Nhi", "Nghieng minh xin thua quy ngai",
                           "Anh John và David đến rồi.", "Sắt vụn cung cấp carbon.", "Rút ra natri clorua."):
            self.assertEqual(detect_foreign_words(vietnamese), [])

    def test_vocatives_and_authority_self_reference(self):
        # A turn that hails someone by bare name is never deferential (no 'ngài'), whatever the model says;
        # titled or kinship forms of address keep the model's relation.
        from refine import bare_name_vocative
        named_bible = {"summary": "", "characters": [{"zh": "阿福", "vi": "A Phúc"}, {"zh": "王大叔", "vi": "Vương đại thúc"},
                                                     {"zh": "陈将军", "vi": "Trần tướng quân"}]}
        self.assertEqual(bare_name_vocative("阿福你跑哪去了", named_bible), "阿福")
        self.assertEqual(bare_name_vocative("阿福的鞋呢", named_bible), "")
        self.assertEqual(bare_name_vocative("王大叔，你来了", named_bible), "")
        self.assertEqual(bare_name_vocative("陈将军，救我", named_bible), "")
        # A title or honorific hailed on its own is a respectful form of address, never a bare name.
        titles_bible = {"profile": {"id": "tien-hiep"}, "characters": [
            {"zh": zh} for zh in ("师尊", "道长", "仙子", "公主", "韩老", "城主", "王妃", "总旗大人")]}
        for hail in ("师尊，弟子知错了", "道长，救命", "仙子，留步", "公主，你", "韩老，您来了", "城主，你",
                     "王妃，你", "总旗大人，你"):
            self.assertEqual(bare_name_vocative(hail, titles_bible), "", hail)
        # Words that merely contain 本官/本王 are not self-reference, and a subordinate's reply or a '我…' line next
        # to the official keeps its own relation.
        from refine import AUTHORITY_SELF_RE
        for word in ("日本官方已经回应了你", "日本官员", "书本王子", "根本官司"):
            self.assertIsNone(AUTHORITY_SELF_RE.search(word), word)
        # 本 = "originally" after a pronoun, a classifier or 笔记本 is not self-reference; real titles still are.
        for word in ("我本将心托明月", "他本将离去", "一本座右铭", "我本帅哥", "笔记本王牌"):
            self.assertIsNone(AUTHORITY_SELF_RE.search(word), word)
        for word in ("本将军在此", "本帅命你", "你竟敢冒充本官", "本座"):
            self.assertIsNotNone(AUTHORITY_SELF_RE.search(word), word)


if __name__ == "__main__":
    unittest.main()
