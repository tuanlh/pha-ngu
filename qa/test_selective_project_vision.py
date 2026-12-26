import unittest

from selective_project_vision import select_vision_cues


class SelectiveVisionTest(unittest.TestCase):
    def test_image_selection_distributes_budget_and_keeps_short_exchange(self):
        rows = [{"start_ms": i * 1400, "end_ms": i * 1400 + (500 if i == 7 else 1100)}
                for i in range(35)]
        evidence = {str(i): [{"shot": i // 6, "clusters": [i // 6]}] for i in range(35)}
        evidence.pop("34")
        solos = {i: i // 6 for i in range(35)}

        selected = select_vision_cues(rows, evidence, {}, solos, {8, 19})

        self.assertEqual(len([i for i in selected if i < 16]), 4)
        self.assertEqual(len([i for i in selected if 16 <= i < 32]), 4)
        self.assertEqual(selected[-2:], [32, 33])
        self.assertTrue({6, 7, 8}.issubset(selected))


if __name__ == "__main__":
    unittest.main()
