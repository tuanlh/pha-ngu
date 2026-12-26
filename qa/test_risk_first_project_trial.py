import unittest

from risk_first_project_trial import freeze, risks, split_flags


class RiskFirstTest(unittest.TestCase):
    def test_flags_are_separate_from_the_translation_and_bound_to_the_block(self):
        self.assertEqual(split_flags("1\t?\t?\tXin chào\nRISKS\n1\tVai"), ("1\t?\t?\tXin chào", "1\tVai"))
        self.assertEqual(split_flags("1\t?\t?\tXin chào\nRISKS")[1], "")
        self.assertEqual(risks("1\tVai", range(1, 2)), {1: "Vai"})
        with self.assertRaisesRegex(ValueError, "outside"):
            risks("2\tVai", range(1, 2))

    def test_freeze_keeps_independent_flags_and_limits_nearby_images(self):
        lines = [{"start_ms": 0, "end_ms": 100}, {"start_ms": 900, "end_ms": 1500},
                 {"start_ms": 10000, "end_ms": 11000}, {"start_ms": 11300, "end_ms": 12500}]
        frozen = freeze(lines, {2: "vai"}, {4: "nghĩa"})
        self.assertEqual(frozen["risk_cues"], [2, 4])
        self.assertEqual(frozen["frame_cues"], [1, 2, 3, 4])
        self.assertEqual(freeze(lines, {2: "vai"}, {})["frame_cues"], [1, 2])
