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
        self.assertTrue(options["agent_led"])
        self.assertNotIn("require_draft", options)
        self.assertNotIn("read_file", goal)
        self.assertNotIn("draft.tsv", goal)
        self.assertTrue((ws / "frames/001.jpg").is_file())
        self.assertTrue((ws / "Bible.json").is_file())
        rows = [line.split("\t") for line in (ws / "thoại.tsv").read_text(encoding="utf8").splitlines()[1:]]
        row = rows[0]
        text = "\n".join("\t".join(cells[:3] + ["甲", "?", "Xin chào."]) for cells in rows)
        (ws / "out/final.tsv").write_text(text, encoding="utf8")
        (ws / "out/summary.txt").write_text("Xin chào.", encoding="utf8")
        write_json(ws / "out/bible-update.json",
                   dict(characters=[], relationships=[], glossary=[], uncertain=[],
                        summary_refs=[int(row[0])]))
        return {}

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
            self.assertIn("biên tập viên", goal)
            self.assertIn("4×4", goal)
            self.assertNotIn("Bible", goal + opts["rules"])
            self.assertEqual({p.name for p in ws.iterdir()}, {"thoại.tsv", "out", "frames"})
            self.assertEqual([p.name for p in (ws / "frames").iterdir()], ["001-002.jpg"])
            (ws / "out/final.tsv").write_text("1\tChào!\n2\tTạm biệt.", encoding="utf8")
            return {}

        with patch.dict(os.environ, DUB_GRID4="1"), patch.object(self.client, "run_autonomous_task", respond):
            self.run_stage()
            self.run_stage()
            self.assertEqual(len(self.calls), 1)
            self.assertEqual(read_json(self.out), [dict(x, vi=v) for x, v in zip(self.lines, ["Chào!", "Tạm biệt."])])
            Image.new("RGB", (192, 108), "green").save(next(self.frames.iterdir()))
            self.run_stage()
            self.assertEqual(len(self.calls), 2)
            (self.root / "autonomous/STOP").touch()
            with self.assertRaises(RuntimeError):
                self.run_stage()

    def test_resume_image_hash_and_stop(self):
        with patch.object(self.client, "run_autonomous_task", side_effect=RuntimeError("interrupted")):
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
            self.assertEqual(len(read_json(self.out)), 2)
            self.run_stage()
            self.assertEqual(len(self.calls), 1)
            (self.frames / ct.vision_speakers.frame_name(self.lines[1])).write_bytes(b"changed")
            self.run_stage()
            self.assertEqual(len(set(self.calls)), 2)

    def test_agent_owns_wording_and_has_source_evidence(self):
        evidence = {"kind": "ocr", "cues": [{"start_ms": 1, "end_ms": 600, "text": "原文"}]}
        with patch.object(ct, "load_evidence", return_value=evidence), \
                patch.object(ct, "apply_evidence", side_effect=AssertionError), \
                patch.object(ct, "guard_unclear_dialogue", side_effect=AssertionError), \
                patch.object(ct, "restore_split_lineage", side_effect=AssertionError), \
                patch.object(ct.name_variants, "consolidate", side_effect=AssertionError), \
                patch.object(self.client, "run_autonomous_task", side_effect=self.fake):
            self.run_stage()
            self.assertEqual(read_json(self.calls[0]/"subtitles.json"), evidence["cues"])
            self.assertEqual(read_json(self.out)[0]["vi"], "Xin chào.")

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
            self.assertEqual(len(saved["e_history"]), 1)
            self.assertEqual(read_json(self.calls[0]/"Bible.json")["notes"], "notes")
            self.run_stage()
            self.run_stage()
            self.assertEqual(len(self.calls), 1)
            self.assertEqual(project_bible.load(project, "p"), saved)
            saved["story_memory"]["rolling_summary"] = "manual"
            project_bible.save(project, saved)
            self.run_stage()
            self.assertEqual(len(self.calls), 2)
            self.assertEqual(read_json(self.calls[-1]/"Bible.json")["project_overview"], "manual")
            self.assertEqual(len(project_bible.load(project, "p")["e_history"]), 1)

    def test_one_goal_across_old_limits_and_project_isolation(self):
        lines = [dict(zh="你好", start_ms=i*1000+1, end_ms=i*1000+600) for i in range(416)]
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
            self.assertEqual(len(self.calls), 1)
            self.assertEqual(len(read_json(self.out)), 417)
            self.assertTrue((self.calls[0]/"frames/417.jpg").is_file())
            journal = read_json(self.root / "project-sync.json")
            self.assertEqual(journal["state"], "synced")
            self.assertEqual(len(journal["bible"]["e_sections"]), 1)
            self.assertEqual(read_json(project / "bible.json")["project_id"], "p")

    def test_invalid_final_update_does_not_publish_partial_bible(self):
        def invalid(evidence, ws, goal, **options):
            result = self.fake(evidence, ws, goal, **options)
            if len(self.calls) == 1:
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
            self.assertEqual(len(self.calls), 2)
            self.assertEqual(len(read_json(project / "bible.json")["e_history"]), 1)

    def test_manual_edits_and_project_portrait_reach_agent(self):
        import project_bible
        project = self.root/"projects"/"p"
        book = project_bible.empty("p")
        book["characters"].append(dict(id="who", zh="甲", vi="Giáp", locked=True,
                                       portraits=[dict(path="face.jpg", source="manual")]))
        project_bible.save(project, book)
        (project/"face.jpg").write_bytes(b"face")
        manual = self.root/"manual.json"
        write_json(manual, [dict(zh="你好", start_ms=1, vi="Đã duyệt", speaker="乙", listener="甲")])
        with patch.dict(os.environ, {"DUB_PROJECT_DIR": str(project), "DUB_PROJECT_ID": "p",
                                    "DUB_CONFIRMED_DIALOGUE": str(manual)}), \
                patch.object(self.client, "run_autonomous_task", side_effect=self.fake):
            self.run_stage()
            ws = self.calls[0]
            portrait = read_json(ws/"Bible.json")["portraits"][0]
            self.assertTrue(portrait["manual"])
            self.assertEqual((ws/portrait["file"]).read_bytes(), b"face")
            row = read_json(self.out)[0]
            self.assertEqual((row["vi"], row["speaker_guess"]), ("Đã duyệt", "乙>甲"))
            with patch.dict(os.environ, {"DUB_PROJECT_VISION_REFS": "0"}):
                self.run_stage()
                self.assertFalse((self.calls[-1]/"portraits").exists())

    def test_pinned_fixture_keeps_original_scope_before_any_tool_call(self):
        import hashlib
        job = self.root/"qa-locked-work"/"job"
        job.mkdir(parents=True)
        manifest = job/"qa-input.json"
        write_json(manifest, dict(model="test", project="p", job="job", count=len(self.lines)))
        with patch.dict(os.environ, {"DUB_QA_MODEL":"test", "DUB_PROJECT_ID":"p", "DUB_EPISODE_ID":"job",
                                    "DUB_QA_SHA256":hashlib.sha256(manifest.read_bytes()).hexdigest()}):
            with self.assertRaisesRegex(ValueError, "Unexpected QA job"):
                app.locked_inputs(manifest, job/"translation.json", self.src, self.lines)

    def test_confirmed_ocr_variant_and_bible_replay_keep_source(self):
        line = dict(zh="这不是周家的镇泉金蝉吗？", start_ms=900, end_ms=2200)
        cue = dict(text="这不是周家的镇泉金蟾吗", start_ms=1000, end_ms=2000, samples=4, confidence=.98)
        support = {**cue, "text": "他们供的金蟾", "start_ms": 8000, "end_ms": 9500}
        manual = self.root/"manual.json"
        write_json(manual, [dict(zh=cue["text"], start_ms=900, vi="Đã xác nhận.")])
        write_json(self.src, [line])
        (self.frames/ct.vision_speakers.frame_name(line)).write_bytes(b"face")
        project = self.root/"projects"/"p"

        def fake(evidence, ws, goal, **options):
            response = self.fake(evidence, ws, goal, **options)
            path = ws/"out/bible-update.json"
            item = dict(zh="金蟾", vi="Kim Thiềm", kind="term", meaning="Cóc vàng", refs=[1])
            write_json(path, {**read_json(path), "glossary": [item]})
            return response

        with patch.dict(os.environ, {"DUB_PROJECT_DIR": str(project), "DUB_PROJECT_ID": "p",
                                    "DUB_CONFIRMED_DIALOGUE": str(manual)}), \
                patch.object(ct, "load_evidence", return_value={"kind":"ocr", "cues":[cue, support]}), \
                patch.object(self.client, "run_autonomous_task", side_effect=fake):
            self.run_stage()
        self.assertIn(line["zh"], (self.calls[0]/"thoại.tsv").read_text(encoding="utf8"))
        row = read_json(self.out)[0]
        self.assertEqual(row["vi"], "Đã xác nhận.")
        self.assertEqual(row["source_subtitles"], [cue["text"]])
        self.assertEqual(read_json(project/"bible.json")["glossary"][0]["zh"], "金蟾")

    def test_film_translator_role_is_part_of_normal_task(self):
        for images in (False, True):
            goal = app.task(337, images)
            self.assertTrue(goal.startswith("Bạn là chuyên gia biên dịch và biên tập lời thoại phim Trung Quốc sang tiếng Việt"))
            self.assertIn("dụng ý của nguyên tác", goal)
            self.assertIn("toàn quyền lựa chọn", goal)
            self.assertIn("337 câu", goal)
            self.assertNotIn(app.FILM_TRANSLATOR_ROLE, app.task(337, images, locked=True))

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
