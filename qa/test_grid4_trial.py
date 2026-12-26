from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import grid4_trial as trial


class GridTrial(unittest.TestCase):
    def test_rows(self):
        line = dict(start_ms=120, end_ms=1590, zh="你好")
        self.assertEqual(trial.parse("1\tChào!", [line]), [dict(line, id=1, vi="Chào!")])
        for text in ("", "1\t ", "2\tChào", "1\tA\tB", "1\tA\n2\tB"):
            with self.assertRaises(ValueError):
                trial.parse(text, [line])

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg")
    def test_grid_and_mock_turn(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            inputs = base / "inputs"
            inputs.mkdir()
            workspace = base / "autonomous/01/workspace"
            (workspace / "out").mkdir(parents=True)
            lines = [dict(start_ms=i*1000, end_ms=i*1000+900, zh="你好") for i in range(17)]
            for i in range(1, 18):
                Image.new("RGB", (192, 108), "red").save(inputs / f"{i:03d}.jpg")
            grid = trial.sheets(inputs, workspace / "frames", 17)
            self.assertEqual(set(grid), {"001-016.jpg", "017-017.jpg"})
            with Image.open(workspace / "frames/017-017.jpg") as image:
                self.assertEqual(image.size, (768, 432))
                self.assertGreater(image.getpixel((120, 80))[0], 200)
                self.assertGreater(image.crop((0, 0, 90, 70)).getextrema()[1][1], 180)
                self.assertLess(image.getpixel((312, 80))[0], 30)
            trial.save(base / "grid.json", grid)
            trial.save(base / "manifest.json", {})
            (workspace / "thoại.tsv").write_text(trial.dialogue(lines), encoding="utf8")

            def respond(root, ws, goal, **kwargs):
                self.assertTrue(kwargs["agent_led"])
                (ws / "AGENTS.md").write_text(kwargs["rules"], encoding="utf8")
                (ws / "TASK.md").write_text(goal, encoding="utf8")
                self.assertIn("4×4", goal)
                self.assertIn("17 câu", goal)
                self.assertIn("biên tập viên", goal)
                self.assertNotIn("Bible", goal + (ws / "AGENTS.md").read_text("utf8"))
                (ws / "out/final.tsv").write_text("".join(f"{i}\tChào!\n" for i in range(1, 18)), encoding="utf8")
                return {"usage": {"total_tokens": 42}}

            with patch.object(trial.cloud_translate, "Client") as client:
                client.return_value.model = trial.MODEL
                client.return_value.run_autonomous_task.side_effect = respond
                trial.run(base, workspace, lines)
            self.assertEqual(len(trial.load(base / "translation.json")), 17)
            for path, digest in trial.load(base / "frozen.json").items():
                self.assertEqual(trial.digest(base / path), digest)
