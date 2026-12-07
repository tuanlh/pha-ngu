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


if __name__ == "__main__":
    unittest.main()
