"""Subtitle OCR rules found by the full-clip post-check. Run with python -m unittest discover -s backend."""

from pathlib import Path
import sys
import unittest

BACKEND_DIR = str(Path(__file__).resolve().parent)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import cv2
import numpy as np

import ocr_repair
import subtitles
import subtitle_timeline
from subtitle_timeline import _same_syllable


def box(cx, cy, height, width):
    pts = np.array([[cx - width / 2, cy - height / 2], [cx + width / 2, cy - height / 2],
                    [cx + width / 2, cy + height / 2], [cx - width / 2, cy + height / 2]], dtype=np.float32)
    return (float(cy), float(cx), float(height), float(width), pts)


class FakeOcr:
    """Detector boxes are given; the recognizer answers by the left edge of each crop."""

    def __init__(self, boxes, readings):
        self.boxes, self.readings = boxes, readings

    def text_det(self, _image):
        return [item[4] for item in self.boxes], 0

    def get_crop_img_list(self, _image, points):
        return [int(round(float(p[:, 0].min()))) for p in points]

    def text_rec(self, crops):
        return [self.readings[left] for left in crops], 0


def read(boxes, readings, **kwargs):
    frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
    return subtitles.infer_full_frame(FakeOcr(boxes, readings), frame, 0.8, 1.0, 0, cv2, np, **kwargs)[0]


def cues_of(samples, step=333):
    group, cues = [], []
    for index, (text, score) in enumerate(list(samples) + [("", 0.0)]):
        subtitles.add_frame(group, cues, index * step, text, score, frame_ms=step)
    return cues


class ReadingTests(unittest.TestCase):
    def test_export_geometry_keeps_only_recognized_boxes_and_never_crosses_blank(self):
        line = box(960, 980, 70, 400)
        geometry = []
        text = read([line], {760: ("大部落", 0.99)}, geometry=geometry)
        self.assertEqual(text, "大部落")
        self.assertAlmostEqual(geometry[0], 760 / 1920)
        self.assertAlmostEqual(geometry[3], 1015 / 1080)
        group, cues = [], []
        subtitles.add_frame(group, cues, 0, text, 0.99, frame_ms=333, rect=geometry)
        subtitles.add_frame(group, cues, 333, "", 0.0, frame_ms=333)
        self.assertEqual(cues[0]["rect"], geometry)
        self.assertEqual(cues[0]["end_ms"], 333)

    def test_leading_one_is_restored_only_when_the_wider_reading_adds_exactly_it(self):
        line = box(999, 1000, 74, 694)  # right of centre: the stroke on the left was not detected
        left, mirrored = 652, 1920 - 1346
        self.assertEqual(read([line], {left: ("定会抓你回来", 0.99), mirrored: ("一定会抓你回来", 0.98)}), "一定会抓你回来")
        for other in ("定会抓你回来", "丨定会抓你回来", "一定会抓他回来"):
            self.assertEqual(read([line], {left: ("定会抓你回来", 0.99), mirrored: (other, 0.98)}), "定会抓你回来")
        # A centred line is never re-read: the mirrored key would raise if it were.
        self.assertEqual(read([box(960, 1000, 74, 600)], {660: ("定会抓你回来", 0.99)}), "定会抓你回来")

    def test_number_only_subtitle_must_be_sure_alone_and_centred(self):
        self.assertEqual(read([box(960, 1000, 90, 152)], {884: ("650", 0.999)}), "650")
        self.assertEqual(read([box(960, 1000, 66, 48)], {936: ("2", 0.999)}), "2")  # narrow lone digit
        self.assertEqual(read([box(960, 1000, 90, 152)], {884: ("650", 0.95)}), "")
        self.assertEqual(read([box(1300, 1000, 90, 152)], {1224: ("650", 0.999)}), "")

    def test_lone_glyph_away_from_the_centre_is_scene_text(self):
        self.assertEqual(read([box(960, 1000, 70, 70)], {925: ("跪", 0.999)}), "跪")
        self.assertEqual(read([box(1320, 1000, 70, 70)], {1285: ("读", 0.999)}), "")

    def test_digit_one_before_a_thousands_separator(self):
        self.assertEqual(subtitles.normalize_ocr_text("还剩I,300多文"), "还剩1,300多文")


class StyleTests(unittest.TestCase):
    def learned(self, fill=0.25):
        style = subtitles.SubtitleStyle()
        for _ in range(subtitles.STYLE_SAMPLES):
            style.observe(fill, 90, 935)
        return style

    def kept(self, style, *items, width=1920):
        """Which of the (box, fill) pairs of one frame survive."""
        fills = {id(item[4]): fill for item, fill in items}
        survivors = style.keep([item for item, _ in items], lambda item: fills[id(item[4])], width)
        return [any(s[4] is item[4] for s in survivors) for item, _ in items]

    def test_scene_text_is_rejected_once_the_film_style_is_known(self):
        style = self.learned()
        line = (box(962, 937, 86, 410), 0.22)
        for scene_text in ((box(1337, 1049, 58, 66), 0.05),    # gold effect glyph
                           (box(1517, 931, 58, 242), 0.0),     # panel text beside the line
                           (box(857, 914, 72, 526), 0.0),      # long panel text, off centre
                           (box(1121, 982, 28, 30), 0.3),      # far too small
                           (box(960, 600, 90, 600), 0.0)):     # centred, far above the subtitle rows
            self.assertEqual(self.kept(style, line, scene_text), [True, False], scene_text[0][:4])
        self.assertEqual(self.kept(style, (box(540, 1040, 56, 60), 0.2), width=1080), [True])  # short second line

    def test_captions_in_another_colour_pass_when_centred_on_or_next_to_the_usual_row(self):
        style = self.learned()
        self.assertEqual(self.kept(style, (box(960, 935, 90, 600), 0.0)), [True])
        self.assertEqual(self.kept(style, (box(960, 937, 74, 128), 0.0)), [True])  # two faint characters
        # Two-line caption, and one line the detector split in two.
        self.assertEqual(self.kept(style, (box(960, 835, 90, 600), 0.0), (box(960, 940, 90, 500), 0.0)), [True, True])
        self.assertEqual(self.kept(style, (box(790, 935, 90, 300), 0.0), (box(1130, 935, 90, 300), 0.0)), [True, True])

    def test_nothing_is_rejected_before_the_style_is_known_or_for_coloured_subtitles(self):
        stray = (box(1337, 1049, 58, 66), 0.0)
        self.assertEqual(self.kept(subtitles.SubtitleStyle(), stray), [True])
        self.assertEqual(self.kept(self.learned(fill=0.02), stray), [True])

    def test_outlined_fill_separates_white_outlined_text_from_coloured_text(self):
        frame = np.zeros((100, 200, 3), dtype=np.uint8)
        frame[20:80, 20:60] = (255, 255, 255)
        frame[20:80, 120:160] = (0, 200, 255)  # gold
        white = subtitles.outlined_fill(frame, box(40, 50, 80, 60)[4], cv2, np)
        self.assertGreater(white, 0.1)
        self.assertEqual(subtitles.outlined_fill(frame, box(140, 50, 80, 60)[4], cv2, np), 0.0)


class MergeTests(unittest.TestCase):
    def test_one_sure_sample_keeps_a_one_character_subtitle(self):
        self.assertEqual([c["text"] for c in cues_of([("跪", 0.999)])], ["跪"])
        self.assertEqual(cues_of([("跪", 0.97)]), [])

    def test_stable_subtitle_preserves_rare_measure_word(self):
        from unittest.mock import patch

        with patch.object(ocr_repair, "misreads", return_value=[(1, "笼", "龙", 0.9), (3, "永", "水", 0.9)]):
            self.assertEqual(ocr_repair.repair("一笼春永", "一龙春水", protect_measures=True),
                             ("一笼春水", [("永", "水")]))
            self.assertEqual(ocr_repair.repair("一笼春永", "一龙春水"),
                             ("一龙春水", [("笼", "龙"), ("永", "水")]))

    @unittest.skipUnless(ocr_repair._font(), "needs a CJK font")
    def test_look_alike_misread_does_not_split_a_four_character_subtitle(self):
        # One cue, and the clearly surer reading beats the repeated misread.
        cues = cues_of([("点火放铳", 0.957), ("点火放统", 0.88), ("点火放统", 0.87)])
        self.assertEqual([(c["text"], round(c["confidence"], 3)) for c in cues], [("点火放铳", 0.957)])
        # An equally sure minority does not overrule the majority.
        self.assertEqual(cues_of([("点火放铳", 0.99), ("点火放统", 0.98), ("点火放统", 0.98)])[0]["text"], "点火放统")
        # One different character that looks nothing alike is another subtitle.
        self.assertEqual(len(cues_of([("往左一点", 0.99), ("往左一点", 0.99), ("往右一点", 0.99), ("往右一点", 0.99)])), 2)

    @unittest.skipUnless(ocr_repair._font(), "needs a CJK font")
    def test_evenly_split_look_alike_readings_keep_the_surer_one(self):
        wrong, right = ("点火放统", 0.98), ("点火放铳", 0.99)
        for samples, read in (([wrong, right], 1), ([right, wrong], 1), ([wrong, wrong, right, right], 2)):
            self.assertEqual([(c["text"], c["samples"]) for c in cues_of(samples)], [("点火放铳", read)])

    def test_a_stray_bad_sample_does_not_split_a_subtitle(self):
        line = "斩杀生物获得道行"
        cues = cues_of([(line, 0.99), (line, 0.99), ("沂杀生物斩杀生物", 0.78), (line, 0.99)])
        self.assertEqual([(c["text"], c["samples"], c["end_ms"]) for c in cues], [(line, 3, 1332)])
        # The same words said twice with a real pause stay two subtitles.
        repeated = cues_of([("快走", 0.99), ("快走", 0.99), ("", 0), ("", 0), ("", 0), ("快走", 0.99)])
        self.assertEqual(len(repeated), 2)


def card(zh, heard, **extra):
    return {"start_ms": 0, "end_ms": 1000, "zh": zh, "subtitle_primary": "ocr", "subtitle_asr": [heard], **extra}


def reconciled(rows):
    return [row["zh"] for row in ocr_repair.reconcile_variants(rows, _same_syllable)]


class ReconcileVariantTests(unittest.TestCase):
    """One on-screen spelling that differs from the speech by a non-homophone, while another spelling of the
    same words recurs in the film and sounds like what was heard (玄珠 on screen, 全珠 spoken, 泉珠 elsewhere)."""

    def film(self, extra=()):
        # The ASR hears 泉 as 全 throughout this film, and the subtitles mostly show 泉珠.
        return [card("泉珠有什么用", "全珠有什么用"), card("将泉珠放入空碗", "将全珠放入空碗"),
                card("一颗泉珠便会化成一两白银", "一颗全珠便会化成一两白银"), card("泉珠所化之物是白银", "泉珠所化之物是白银"),
                *extra]

    def test_the_variant_the_film_shows_often_and_the_audio_supports_wins(self):
        rows = self.film([card("这是玄珠", "这是全珠。", zh_punctuated="这是玄珠。"),
                          card("每日清晨会凝出8颗玄珠", "每日清晨会凝出八颗全珠")])
        out = ocr_repair.reconcile_variants(rows, _same_syllable)
        self.assertEqual([row["zh"] for row in out[4:]], ["这是泉珠", "每日清晨会凝出8颗泉珠"])
        self.assertEqual(out[4]["zh_punctuated"], "这是泉珠。")
        self.assertEqual(out[4]["ocr_variant_repairs"], [["玄", "泉"]])
        self.assertIn(["玄", "泉"], out[4]["ocr_repairs"])
        self.assertEqual(rows[4]["zh"], "这是玄珠")  # the input is not modified
        self.assertEqual(out[:4], rows[:4])

    def test_a_variant_that_recurs_less_than_three_times_is_left_alone(self):
        rows = self.film()[:2] + [card("这是玄珠", "这是全珠")]
        self.assertEqual(reconciled(rows)[2], "这是玄珠")

    def test_the_audio_must_be_known_to_hear_the_variant_that_way(self):
        # 爷有 recurs, 也 is heard where 已 is shown, but this film never showed 爷 where 也 was heard.
        rows = [card("老爷有话说", "老爷有话说")] * 3 + [card("如今每天已有48两", "如今每天也有四十八两")]
        self.assertEqual(reconciled(rows)[3], "如今每天已有48两")

    def test_a_spelling_the_speech_confirms_elsewhere_is_a_real_word(self):
        # The family is 司马家 (said and shown), the person 司马义 (shown) is heard as 司马懿 in this film.
        rows = [card("我和司马义也到了极限", "我和司马懿也到了极限"), card("这个司马义更是里应外合", "这个司马懿更是里应外合"),
                card("司马义只是看起来凶", "司马懿只是看起来凶"), card("司马义能听到我说话吗", "司马懿能听到我说话吗"),
                card("司马家私吞赈灾粮", "司马家私吞赈灾粮"), card("可司马家私吞赈灾粮", "可司马懿私吞赈灾粮")]
        self.assertEqual(reconciled(rows)[5], "可司马家私吞赈灾粮")

    def test_a_character_inside_dictionary_words_is_a_real_word_even_without_other_lines(self):
        # A short clip: the only 司马家 line has nothing else to confirm it, but 司马家 is a dictionary word.
        rows = [card("我和司马义也到了极限", "我和司马懿也到了极限"), card("这个司马义更是里应外合", "这个司马懿更是里应外合"),
                card("司马义只是看起来凶", "司马懿只是看起来凶"), card("司马义能听到我说话吗", "司马懿能听到我说话吗"),
                card("可司马家私吞赈灾粮", "可司马懿私吞赈灾粮")]
        self.assertEqual(reconciled(rows)[4], "可司马家私吞赈灾粮")

    def test_the_heard_character_never_overrules_the_subtitle(self):
        rows = [card("田地放在那里", "田地放在那里")] * 3 + [card("我名下的田契便能免税", "我名下的田地便能免税")]
        self.assertEqual(reconciled(rows)[3], "我名下的田契便能免税")

    def test_a_homophone_or_an_equal_reading_is_not_this_passes_business(self):
        rows = self.film([card("泉珠很多", "泉珠很多"), card("全珠很多", "全珠很多")])
        self.assertEqual(reconciled(rows), [row["zh"] for row in rows])

    def test_lines_without_both_readings_or_of_another_length_are_kept(self):
        rows = self.film([{"start_ms": 0, "end_ms": 1, "zh": "这是玄珠"},
                          card("这是玄珠", ""), card("这是玄珠", "全珠"), card("玄珠", "全珠")])
        self.assertEqual(reconciled(rows)[4:7], ["这是玄珠"] * 3)

    def test_a_film_without_subtitle_cards_is_untouched(self):
        rows = [{"start_ms": 0, "end_ms": 1, "zh": "这是玄珠", "subtitle_asr": ["这是全珠"]}]
        self.assertEqual(reconciled(rows), ["这是玄珠"])

    def test_fuse_applies_the_reconciliation_to_the_finished_timeline(self):
        pairs = [("泉珠有什么用", "全珠有什么用"), ("将泉珠放入空碗", "将全珠放入空碗"),
                 ("一颗泉珠便会化成一两白银", "一颗全珠便会化成一两白银"), ("泉珠所化之物是白银", "泉珠所化之物是白银"),
                 ("这是玄珠", "这是全珠")]
        cues = [{"start_ms": 3000 * k, "end_ms": 3000 * k + 2000, "text": shown, "confidence": 0.99, "samples": 6}
                for k, (shown, _) in enumerate(pairs)]
        lines = [{"start_ms": 3000 * k, "end_ms": 3000 * k + 2000, "zh": heard} for k, (_, heard) in enumerate(pairs)]
        fused = subtitle_timeline.fuse(lines, {"kind": "ocr", "cues": cues}, 20000, lambda rows: [""] * len(rows))
        self.assertEqual([row["zh"] for row in fused][-2:], ["泉珠所化之物是白银", "这是泉珠"])
        self.assertEqual(fused[-1]["subtitle_asr"], ["这是全珠"])

    def test_fuse_drops_short_ocr_transition_overlap_cue(self):
        cues = [
            {"start_ms": 1000, "end_ms": 3000, "text": "带领全村人来到这里", "confidence": 0.99, "samples": 6},
            {"start_ms": 3000, "end_ms": 3333, "text": "带领全村人来到这里他们原本求咱们打县城", "confidence": 0.99, "samples": 1},
            {"start_ms": 3333, "end_ms": 5000, "text": "他们原本求咱们打县城", "confidence": 0.99, "samples": 5},
        ]
        lines = [
            {"start_ms": 1000, "end_ms": 3000, "zh": "带领全村人来到这里"},
            {"start_ms": 3333, "end_ms": 5000, "zh": "他们原本求咱们打县城"},
        ]
        fused = subtitle_timeline.fuse(lines, {"kind": "ocr", "cues": cues}, 6000, lambda rows: [""] * len(rows))
        self.assertEqual([row["zh"] for row in fused], ["带领全村人来到这里", "他们原本求咱们打县城"])
        self.assertEqual(fused[1]["subtitle_asr"], ["他们原本求咱们打县城"])

    def test_fuse_keeps_normal_short_ocr_cue(self):
        cues = [
            {"start_ms": 1000, "end_ms": 2000, "text": "快走吧", "confidence": 0.99, "samples": 3},
            {"start_ms": 2050, "end_ms": 2400, "text": "别回头", "confidence": 0.99, "samples": 2},
            {"start_ms": 2450, "end_ms": 4000, "text": "前面危险", "confidence": 0.99, "samples": 4},
        ]
        lines = [
            {"start_ms": 1000, "end_ms": 2000, "zh": "快走吧"},
            {"start_ms": 2050, "end_ms": 2400, "zh": "别回头"},
            {"start_ms": 2450, "end_ms": 4000, "zh": "前面危险"},
        ]
        fused = subtitle_timeline.fuse(lines, {"kind": "ocr", "cues": cues}, 5000, lambda rows: [""] * len(rows))
        self.assertEqual([row["zh"] for row in fused], ["快走吧", "别回头", "前面危险"])


class ParallelScanTests(unittest.TestCase):
    def test_scan_frames_parallel_matches_sequential_and_reports_every_frame(self):
        import io
        import os
        from unittest import mock

        w, h, n_frames = 320, 240, 6
        raw_frames = []
        for idx in range(n_frames):
            frame = np.zeros((h, w, 3), dtype=np.uint8)
            if idx in (0, 1, 2):
                frame[210:230, 100:220] = 255
                frame[208:210, 100:220] = 0
            elif idx in (4, 5):
                frame[205:225, 110:210] = 255
                frame[203:205, 110:210] = 0
            raw_frames.append(frame.tobytes())
        stream_bytes = b"".join(raw_frames)

        class FakeProc:
            def __init__(self, data):
                self.stdout = io.BytesIO(data)
            def wait(self):
                return 0
            def poll(self):
                return 0
            def kill(self):
                pass
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        def fake_infer(ocr, img, y_min, y_max, det_max, cv2_mod, np_mod, **kwargs):
            # Distinguish frames by bright pixel x-range in bottom band
            if img[210:230, 100:105].mean() > 200:
                return ("这是第一句", 0.99)
            return ("这是第二句", 0.99)

        video = {"index": 0, "width": w, "height": h}
        results = {}
        callbacks = {}
        for workers in ("1", "3"):
            seen_frames = []
            with (
                mock.patch.dict(os.environ, {"DUB_OCR_WORKERS": workers, "DUB_OCR_FPS": "3"}),
                mock.patch.object(subtitles, "_load_ocr_engines", return_value=(object(), None, 640)),
                mock.patch.object(subtitles, "infer_full_frame", side_effect=fake_infer),
                mock.patch.object(subtitles.subprocess, "Popen", side_effect=lambda *a, **kw: FakeProc(stream_bytes)),
            ):
                results[workers] = subtitles.scan_frames("dummy.mp4", video, "ffmpeg", seen_frames.append)
                callbacks[workers] = seen_frames

        self.assertEqual(results["1"], results["3"])
        self.assertEqual([c["text"] for c in results["3"]], ["这是第一句", "这是第二句"])
        self.assertEqual(callbacks["1"], list(range(1, n_frames + 1)))
        self.assertEqual(callbacks["3"], list(range(1, n_frames + 1)))

    def test_subtitle_style_is_thread_safe(self):
        import concurrent.futures

        style = subtitles.SubtitleStyle()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(style.observe, 0.25, 90, 935) for _ in range(40)]
            for f in futs:
                f.result()
        self.assertIsNotNone(style.typical())


if __name__ == "__main__":
    unittest.main()
