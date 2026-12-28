"""Offline-only app stage, synthetic timings and opaque frame bytes."""
import os
from contextlib import nullcontext
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import grid4 as app
import cloud_translate as ct
from agy_client import AgyClient
from common import read_json, write_json


class OfflineRoute(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = self.root = Path(folder.name)
        self.out = root / "translation.json"
        self.src = root / "asr.json"
        self.lines = [{"zh": "你好", "start_ms": 1, "end_ms": 600},
                      {"zh": "再见", "start_ms": 901000, "end_ms": 901900}]
        write_json(self.src, self.lines)
        self.calls = []
        self.client = AgyClient(config={}, executable="offline-only")
        self.addCleanup(self.client.close)
        env = patch.dict(os.environ, {"DUB_CLOUD_VISION": "1", "DUB_TRANSLATION_MODE": "autonomous",
                                      "DUB_CLOUD_LOG": str(root/"log")})
        env.start()
        self.addCleanup(env.stop)
        self.frames = root / "vision-frames"
        self.frames.mkdir()
        for i, row in enumerate(self.lines):
            (self.frames / ct.vision_speakers.frame_name(row)).write_bytes(bytes([i+1]))

    def run_stage(self):
        with patch.object(self.client, "chat", side_effect=AssertionError("unexpected fallback")):
            ct.run(self.src, self.out, self.client)

    def test_grid4_translation_and_resume(self):
        from PIL import Image
        for path in self.frames.iterdir():
            Image.new("RGB", (192, 108), "red").save(path)

        def respond(evidence, ws, goal, **opts):
            self.calls.append(ws)
            self.assertTrue(opts["agent_led"])
            self.assertEqual(goal, app.task(len(self.lines)))
            self.assertIn("Có thể xem ảnh ghép 4×4", goal)
            self.assertNotIn("subagent", goal)
            self.assertNotIn("Bible", goal + opts["rules"])
            self.assertEqual({p.name for p in ws.iterdir()}, {"thoại.tsv", "out", "frames"})
            self.assertEqual([p.name for p in (ws / "frames").iterdir()], ["001-002.jpg"])
            (ws / "out/final.tsv").write_text("1\tChào!\n2\tTạm biệt.", encoding="utf8")
            return {}

        legacy = self.root / "old"
        legacy.mkdir()
        marker = legacy / "bible.json"
        marker.write_bytes(b"untouched")
        with patch.dict(os.environ, DUB_PROJECT_DIR=str(legacy), DUB_GRID4="0"), patch.object(self.client, "run_autonomous_task", respond):
            self.run_stage()
            self.run_stage()
            self.assertEqual(len(self.calls), 1)
            self.assertEqual(marker.read_bytes(), b"untouched")
            self.assertEqual(list(legacy.iterdir()), [marker])
            self.assertFalse((self.root / "project-sync.json").exists())
            self.assertEqual(read_json(self.out), [dict(x, vi=v) for x, v in zip(self.lines, ["Chào!", "Tạm biệt."])])
            Image.new("RGB", (192, 108), "green").save(next(self.frames.iterdir()))
            self.run_stage()
            self.assertEqual(len(self.calls), 2)
            (self.root / "autonomous/STOP").touch()
            with self.assertRaises(RuntimeError):
                self.run_stage()

    def test_legacy_editor_checkpoint_is_preserved_but_not_reused(self):
        write_json(self.root / "job.json", {"id": self.root.name, "project_id": "archived"})
        root = self.root / "autonomous"
        root.mkdir()
        goal = app.task(2, False)
        rules = (app.TEMPLATES / "rules.txt").read_text("utf8")
        lines = ct.normalize_dialogue(self.lines)
        key = app._hash(["grid4-editor-v4", self.client.model,
                         app.dialogue(lines), lines, [], goal, rules, app.AGENT_PROMPT])
        text = "1\tChào!\n2\tTạm biệt."
        saved = root / f"grid4-{key}.json"
        write_json(saved, {"tsv": text, "digest": app._hash([key, text])})
        original = saved.read_bytes()
        with patch.dict(os.environ, DUB_CLOUD_VISION="0"), patch.object(
                self.client, "run_autonomous_task", side_effect=RuntimeError("fresh translation required")) as launch:
            with self.assertRaisesRegex(RuntimeError, "fresh translation required"):
                self.run_stage()
            launch.assert_called_once()
            write_json(self.src, [dict(lines[0], zh="走吧"), lines[1]])
            with self.assertRaisesRegex(RuntimeError, "fresh translation required"):
                self.run_stage()
            self.assertEqual(saved.read_bytes(), original)

    def test_matches_three_abc_trials(self):
        # SHA-256 of each tested TASK before any manual confirmations.
        for size, digest in (
            (1142, "34054197fc95954edabcd02654506bada0d8d22f90e4048d3888e3a817ea8576"),
            (956, "da2a6b3e195635af10201af27a34299c7c1656bd592bdb20114325b48604db3e"),
            (244, "2ac631a9f785dc4f07a5c220ed38233217d06e8ae82a94a6860e8b93153851df"),
        ):
            with self.subTest(size=size):
                self.assertEqual(hashlib.sha256(app.task(size).encode()).hexdigest(), digest)

    def test_confirmed_without_images(self):
        approved = {"vi": "Xin chào!", "speaker": "A", "listener": "B"}
        lines = [dict(self.lines[0], confirmed_dialogue=approved), self.lines[1]]

        def respond(evidence, ws, goal, **options):
            self.assertIn("Không có ảnh.", goal)
            self.assertNotIn("frames", goal)
            self.assertFalse((ws / "frames").exists())
            self.assertIn("confirmed.json", goal)
            self.assertEqual(read_json(ws / "confirmed.json"), {"1": approved})
            (ws / "out/final.tsv").write_text("1\tChào!\n2\tTạm biệt.", encoding="utf8")
            return {}

        with patch.object(self.client, "run_autonomous_task", respond):
            rows, cached = app.translate(self.client, lines, self.out, False,
                                         lambda *_: None, lambda *_: nullcontext())
        self.assertFalse(cached)
        self.assertEqual(rows[0]["vi"], approved["vi"])
        self.assertEqual(rows[0]["speaker_guess"], "A>B")

    def test_missing_or_incomplete_final_does_not_cache(self):
        for value, error in [(None, FileNotFoundError), ("1\tChào!", ValueError)]:
            def respond(evidence, ws, goal, **options):
                if value is not None:
                    (ws / "out/final.tsv").write_text(value, encoding="utf8")
                return {}

            with patch.dict(os.environ, DUB_CLOUD_VISION="0"), patch.object(
                    self.client, "run_autonomous_task", respond), self.assertRaises(error):
                self.run_stage()
            self.assertFalse(list((self.root / "autonomous").glob("grid4-*.json")))
            self.assertFalse(self.out.exists())

    def test_invalid_tsv(self):
        for text in ["", "1\t1\t601\t甲\t?\tHello", "1\t1\t600\tbad\t?\tHello",
                     "1\t1\t600\t甲\t?\t "]:
            with self.assertRaises(ValueError):
                app.parse(text, self.lines[:1])

    def test_v47_checkpoint_is_not_overwritten(self):
        from test_cloud import FakeCloud
        fake = FakeCloud(lambda n: "Xin chào.")
        path = self.out.with_name("translation.json.chat-checkpoint.json")
        with patch.dict(os.environ, {"DUB_TRANSLATION_MODE": "chat", "DUB_CLOUD_VISION": "0"}):
            with patch.object(ct, "PROMPT_VERSION", "cloud-dialogue-v47"), patch.object(ct, "TURN_RULES", ""):
                ct.run(self.src, self.out, fake)
            original = path.read_bytes()
            sent = len(fake.prompts)
            self.out.unlink()
            with self.assertRaisesRegex(ValueError, "Checkpoint chat"):
                ct.run(self.src, self.out, fake)
            self.assertEqual(len(fake.prompts), sent)
            self.assertEqual(original, path.read_bytes())
            self.assertFalse(self.out.exists())

    def test_explicit_chat(self):
        with patch.dict(os.environ, {"DUB_TRANSLATION_MODE": "chat"}), \
                patch.object(ct, "dialogue_system", side_effect=RuntimeError("chat selected")), \
                patch.object(self.client, "run_autonomous_task") as launch:
            with self.assertRaisesRegex(RuntimeError, "chat selected"):
                ct.run(self.src, self.out, self.client)
            launch.assert_not_called()
