"""Offline-only app stage, synthetic timings and opaque frame bytes."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import autonomous_translate as app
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

    def fake(self, evidence, ws, goal, **options):
        self.calls.append(ws)
        self.assertTrue(options["require_draft"])
        self.assertTrue((ws / "frames/001.jpg").is_file())
        self.assertTrue((ws / "Bible.json").is_file())
        rows = [line.split("\t") for line in (ws / "thoại.tsv").read_text(encoding="utf8").splitlines()[1:]]
        row = rows[0]
        text = "\n".join("\t".join(cells[:3] + ["甲", "?", "Xin chào."]) for cells in rows)
        for name in ["draft.tsv", "final.tsv", "review.txt"]:
            (ws / "out" / name).write_text(text, encoding="utf8")
        (ws / "out/summary.txt").write_text("Xin chào.", encoding="utf8")
        write_json(ws / "out/bible-update.json",
                   dict(characters=[], relationships=[], glossary=[], uncertain=[],
                        summary_refs=[list(map(int, row[:3]))]))
        return {}

    def run_stage(self):
        with patch.object(self.client, "chat", side_effect=AssertionError("unexpected fallback")):
            ct.run(self.src, self.out, self.client)

    def test_resume_context_image_hash_and_stop(self):
        def interrupt(*args, **kwargs):
            if self.calls:
                raise RuntimeError("interrupted")
            return self.fake(*args, **kwargs)
        with patch.object(self.client, "run_autonomous_task", side_effect=interrupt):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                self.run_stage()
        self.assertFalse(self.out.exists())
        stop = self.root / "autonomous/STOP"
        stop.touch()
        with patch.object(self.client, "run_autonomous_task", side_effect=self.fake):
            with self.assertRaisesRegex(RuntimeError, "STOP"):
                self.run_stage()
            stop.unlink()
            self.run_stage()
            self.assertEqual(len(self.calls), 2)
            self.assertIn("TRUOC-1", (self.calls[1] / "context.tsv").read_text(encoding="utf8"))
            self.assertEqual(read_json(self.calls[1] / "Bible.json")["summary"], "Xin chào.")
            self.assertEqual(len(read_json(self.out)), 2)
            self.run_stage()
            self.assertEqual(len(self.calls), 2)
            (self.frames / ct.vision_speakers.frame_name(self.lines[1])).write_bytes(b"changed")
            self.run_stage()
            self.assertEqual(len(self.calls), 3)
            self.assertEqual(len(set(self.calls)), 3)

    def test_resume_after_project_commit_ignores_own_changes_only(self):
        import project_bible
        project = self.root / "projects" / "p"
        with patch.dict(os.environ, {"DUB_PROJECT_DIR": str(project), "DUB_PROJECT_ID": "p",
                                    "DUB_EPISODE_ID": self.root.name, "DUB_PROJECT_NOTES": "notes"}), \
                patch.object(self.client, "run_autonomous_task", side_effect=self.fake):
            from project_sync import write_json as send
            def lose_ack(path, value):
                if value.get("state") == "synced":
                    raise OSError("lost acknowledgement")
                send(path, value)
            with patch("project_sync.write_json", side_effect=lose_ack):
                self.run_stage()
            self.assertEqual(read_json(self.root/"project-sync.json")["state"], "pending")
            saved = project_bible.load(project, "p")
            self.assertEqual(len(saved["e_history"]), 2)
            self.assertEqual(read_json(self.calls[0]/"Bible.json")["notes"], "notes")
            self.run_stage()
            self.run_stage()
            self.assertEqual(len(self.calls), 2)
            self.assertEqual(project_bible.load(project, "p"), saved)
            saved["story_memory"]["rolling_summary"] = "manual"
            project_bible.save(project, saved)
            self.run_stage()
            self.assertEqual(len(self.calls), 4)
            self.assertEqual(read_json(self.calls[-1]/"Bible.json")["project_overview"], "manual")
            self.assertEqual(len(project_bible.load(project, "p")["e_history"]), 2)

    def test_exactly_eight_previous_lines_and_project_isolation(self):
        lines = [dict(zh="你好", start_ms=i*1000+1, end_ms=i*1000+600) for i in range(10)]
        write_json(self.src, lines + self.lines[1:])
        for line in lines:
            (self.frames / ct.vision_speakers.frame_name(line)).write_bytes(b"frame")
        project = self.root / "projects" / "p"
        with patch.dict(os.environ, {"DUB_PROJECT_DIR": str(project), "DUB_PROJECT_ID": "other",
                                    "DUB_EPISODE_ID": self.root.name, "DUB_SERIES_TITLE": "Same title"}), \
                patch.object(self.client, "run_autonomous_task", side_effect=self.fake), \
                patch.object(ct.series_glossary, "record", side_effect=AssertionError("cross-project")):
            with self.assertRaises(ValueError):
                self.run_stage()
            self.assertFalse(self.calls)
            os.environ["DUB_PROJECT_ID"] = "p"
            self.run_stage()
            context = (self.calls[1] / "context.tsv").read_text(encoding="utf8").splitlines()
            self.assertEqual([s.split("\t")[0] for s in context], [f"TRUOC-{i}" for i in range(3, 11)])
            self.assertEqual(len(read_json(self.out)), 11)
            self.assertEqual(read_json(project / "bible.json")["project_id"], "p")

    def test_invalid_second_update_does_not_publish_partial_bible(self):
        def invalid(evidence, ws, goal, **options):
            result = self.fake(evidence, ws, goal, **options)
            if len(self.calls) == 2:
                path = ws / "out/bible-update.json"
                write_json(path, {**read_json(path), "project_id": "foreign"})
            return result

        project = self.root / "projects" / "p"
        with patch.dict(os.environ, {"DUB_PROJECT_DIR": str(project), "DUB_PROJECT_ID": "p",
                                    "DUB_EPISODE_ID": self.root.name}), \
                patch.object(self.client, "run_autonomous_task", side_effect=invalid):
            with self.assertRaises(ValueError):
                self.run_stage()
            self.assertFalse((project / "bible.json").exists())
            self.assertFalse((self.root / "project-sync.json").exists())
            self.assertFalse(self.out.exists())
            self.run_stage()
            self.assertEqual(len(self.calls), 3)
            self.assertEqual(len(read_json(project / "bible.json")["e_history"]), 2)

    def test_invalid_tsv(self):
        for text in ["", "1\t1\t601\t甲\t?\tHello", "1\t1\t600\tbad\t?\tHello",
                     "1\t1\t600\t甲\t?\t "]:
            with self.assertRaises(ValueError):
                app.validate(text, self.lines[:1])

    def test_v47_checkpoint_is_not_overwritten(self):
        from test_cloud import FakeCloud
        fake = FakeCloud({"summary": "S", "genre": "co-trang", "characters": [], "glossary": [],
                          "relationships": [], "homophone_fixes": []}, lambda n: "Xin chào.")
        path = self.out.with_name("translation.json.cloud-checkpoint.json")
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
                patch.object(ct, "bible_with_frames", side_effect=RuntimeError("chat selected")), \
                patch.object(self.client, "run_autonomous_task") as launch:
            with self.assertRaisesRegex(RuntimeError, "chat selected"):
                ct.run(self.src, self.out, self.client)
            launch.assert_not_called()
