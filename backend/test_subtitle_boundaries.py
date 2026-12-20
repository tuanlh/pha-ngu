import unittest

import numpy as np

from subtitle_boundaries import CueWindows, refine_edge


class SubtitleBoundaryTests(unittest.TestCase):
    def test_starts_before_first_ocr_tick_and_ends_before_next_tick(self):
        visible = np.zeros((20, 20), dtype=bool)
        visible[4:16, 7:10] = True
        blank = np.zeros_like(visible)
        samples = [(at, visible if 958 <= at < 1417 else blank)
                   for at in [917, 958, 1000, 1042, 1083, 1125, 1167, 1208, 1250, 1292,
                              1333, 1375, 1417, 1458, 1500, 1542]]
        self.assertEqual(refine_edge(samples, 1000, 1500, True), 958)
        self.assertEqual(refine_edge(samples, 1500, 1000, False), 1417)

    def test_uncertain_edges_preserve_ocr_cue_with_small_margin(self):
        cue = CueWindows({"start_ms": 1000, "end_ms": 1500, "rect": [.2, .8, .7, .9]})
        result = cue.result(1000 / 24, 3000)
        self.assertEqual((result["start_ms"], result["end_ms"]), (1000, 1500))
        self.assertEqual((result["mask_start_ms"], result["mask_end_ms"]), (830, 1670))
        self.assertFalse(result["matched_start"])
        self.assertFalse(result["matched_end"])
