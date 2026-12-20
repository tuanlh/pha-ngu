import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project_bible
import project_bible_store


class ProjectBibleTests(unittest.TestCase):
    def test_corrupt_foreign_or_unreadable_bible_cannot_be_replaced(self):
        import json
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bible.json"
            good = project_bible.empty("p")
            for raw in ("{", "[]", "{}", json.dumps(dict(good, schema_version=3)),
                        json.dumps(dict(good, project_id="other")), json.dumps(dict(good, characters=[{}])),
                        json.dumps(dict(good, glossary="invalid")), json.dumps(dict(good, story_memory=[]))):
                path.write_text(raw, encoding="utf8")
                with self.assertRaises(ValueError):
                    project_bible.save(tmp, good)
                self.assertEqual(path.read_text(encoding="utf8"), raw)
            with patch("project_bible_store.read_json", side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    project_bible.load(tmp, "p")

    def test_stale_save_fails_and_worker_preserves_latest_manual_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = project_bible.empty("p")
            project_bible.save(tmp, original)
            manual = project_bible.load(tmp, "p")
            manual["story_memory"]["rolling_summary"] = "Manual"
            manual["glossary"].append({"zh": "甲", "vi": "Giáp", "locked": True})
            project_bible.save(tmp, manual)
            with self.assertRaises(ValueError):
                project_bible.save(tmp, original)
            project_bible.commit_episode(tmp, original, {"summary": "Auto",
                                                         "glossary": [{"zh": "甲", "vi": "Khác"}]},
                                         episode_id="ep")
            saved = project_bible.load(tmp, "p")
            self.assertEqual(saved["glossary"], manual["glossary"])
            self.assertEqual(saved["story_memory"]["rolling_summary"], "Manual")
            self.assertEqual(saved["story_memory"]["episode_summaries"][0]["summary"], "Auto")
            self.assertEqual(saved["pending_conflicts"][0]["new_value"], "Khác")
            self.assertEqual(project_bible_store.read_json(Path(tmp) / "snapshots/previous.json"), manual)

    def test_two_workers_merge_without_losing_an_episode(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as tmp:
            original = project_bible.empty("p")
            project_bible.save(tmp, original)
            with ThreadPoolExecutor(2) as pool:
                futures = [pool.submit(project_bible.commit_episode, tmp, original, {"summary": ep},
                                       episode_id=ep) for ep in ("one", "two")]
                for future in futures:
                    future.result()
            memory = project_bible.load(tmp, "p")["story_memory"]
            self.assertEqual({s["episode_id"] for s in memory["episode_summaries"]}, {"one", "two"})

    def test_homophone_votes_are_per_pair_and_episode(self):
        data = project_bible.empty("p")
        for episode, right in [("1", "B"), ("2", "C"), ("2", "C"), ("3", "C"), ("1", "B")]:
            fix = {"wrong": "A", "right": right}
            data = project_bible.merge_episode(data, {"homophone_fixes": [fix, fix]}, episode_id=episode)
        active, = data["homophone_fixes"]
        candidate, = data["pending_conflicts"]
        self.assertEqual((active["right"], active["count"], active["evidence_episodes"]), ("B", 1, ["1"]))
        self.assertEqual((candidate["new_value"], candidate["count"], candidate["evidence_episodes"]),
                         ("C", 2, ["2", "3"]))

    def test_legacy_counts_and_locked_mapping_survive_replay(self):
        data = project_bible.empty("p")
        data["homophone_fixes"] = [{"wrong": "A", "right": "B", "locked": True, "count": 8}]
        for right in ("B", "B", "C"):
            data = project_bible.merge_episode(data, {"homophone_fixes": [{"wrong": "A", "right": right}]},
                                               episode_id="new")
        active, = data["homophone_fixes"]
        self.assertEqual((active["right"], active["count"], active["locked"]), ("B", 9, True))

    def test_locked_entries_never_overwritten_and_conflicts_recorded(self):
        base = project_bible.empty("proj-1")
        base["characters"].append({
            "id": "char-1",
            "zh": "叶凡",
            "vi": "Diệp Phàm",
            "aliases": ["Tiểu Phàm"],
            "gender": "male",
            "role": "Chính",
            "locked": True,
            "portraits": [],
        })
        ep_bible = {
            "summary": "Tập 2 tại hang đá.",
            "characters": [
                {"zh": "叶凡", "vi": "Diệp Phiền", "aliases": ["Phàm ca"], "gender": "male"},
                {"zh": "林婉", "vi": "Lâm Uyển", "gender": "female", "role": "Sư muội"},
            ],
            "relationships": [
                {
                    "a": "叶凡",
                    "b": "林婉",
                    "relation": "Sư huynh muội",
                    "a_to_b": {"self_vi": "sư huynh", "other_vi": "sư muội"},
                    "b_to_a": {"self_vi": "muội", "other_vi": "sư huynh"},
                }
            ],
            "glossary": [{"zh": "青云宗", "vi": "Thanh Vân Tông", "proper": True, "meaning": "Tông môn"}],
            "homophone_fixes": [{"wrong": "清云宗", "right": "青云宗"}],
        }
        merged = project_bible.merge_episode(base, ep_bible, episode_id="ep-2", episode_title="Tập 2")
        ye = next(c for c in merged["characters"] if c["zh"] == "叶凡")
        self.assertEqual(ye["vi"], "Diệp Phàm")
        self.assertIn("Phàm ca", ye["aliases"])
        self.assertEqual(len(merged["characters"]), 2)
        self.assertEqual(len(merged["relationships"]), 1)
        self.assertEqual(len(merged["pending_conflicts"]), 1)
        self.assertEqual(merged["pending_conflicts"][0]["kind"], "ten_nhan_vat")

    def test_detects_hierarchy_inversion_and_enforces_locked_names(self):
        rel = {
            "hierarchy": "a_above_b",
            "a_to_b": {"self_vi": "bổn tọa", "other_vi": "ngươi"},
            "b_to_a": {"self_vi": "ta", "other_vi": "ngươi"},
        }
        self.assertIsNotNone(project_bible.detect_hierarchy_inversion(rel))

        prior, locked = project_bible.to_translation_prior({
            "characters": [{"id": "c1", "zh": "叶凡", "vi": "Diệp Phàm", "locked": True}],
            "glossary": [],
            "relationships": [],
            "homophone_fixes": [],
            "story_memory": {"rolling_summary": "Tóm tắt"},
        }, "叶凡")
        self.assertEqual(locked["叶凡"], "Diệp Phàm")
        self.assertEqual(len(prior["characters"]), 1)
        enforced = project_bible.enforce_locked_names({"characters": [{"zh": "叶凡", "vi": "Sai"}], "glossary": []}, locked)
        self.assertEqual(enforced["characters"][0]["vi"], "Diệp Phàm")

    def test_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = project_bible.empty("p1")
            data["story_memory"]["rolling_summary"] = "Câu chuyện"
            project_bible.save(tmp, data)
            loaded = project_bible.load(tmp, "p1")
            self.assertEqual(loaded["story_memory"]["rolling_summary"], "Câu chuyện")

    def test_reference_sheet_prefers_manual_portraits_within_the_character_limit(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            Image.new("RGB", (80, 80), "red").save(root / "manual.jpg")
            Image.new("RGB", (80, 80), "blue").save(root / "auto.jpg")
            data = {"characters": [
                {"zh": "甲", "portraits": [{"path": "auto.jpg", "source": "vision-auto"}]},
                {"zh": "乙", "portraits": [
                    {"path": "auto.jpg", "source": "vision-auto"},
                    {"path": "missing.jpg", "source": "manual"},
                    {"path": "manual.jpg", "source": "manual"},
                ]},
            ]}
            path = project_bible.build_reference_sheet(root, data, max_chars=1)
            with Image.open(path) as sheet:
                red, _, blue = sheet.getpixel((20, 20))
                self.assertGreater(red, blue)

    def test_confirmed_reference_is_available_without_a_spoken_name(self):
        import vision_speakers

        confirmed = {"id": "known", "zh": "周行", "vi": "Chu Hành", "gender": "male"}
        automatic = {"id": "guess", "zh": "沈林", "vi": "Thẩm Lâm"}
        core = [{"id": f"core-{i}", "zh": f"客{i}", "vi": f"Khách {i}"} for i in range(12)]
        project = {"characters": [*core, confirmed, automatic]}
        references = [(confirmed, Path("confirmed.jpg"), True), (automatic, Path("automatic.jpg"), False)]
        prior, _ = project_bible.to_translation_prior(project, "你来了", {"周行"})
        self.assertIn("周行", {row["zh"] for row in prior["characters"]})
        final = project_bible.add_confirmed_reference_cast({"characters": []}, references)
        self.assertIn("周行 (Chu Hành", vision_speakers.cast(final))
        self.assertNotIn("沈林", vision_speakers.cast(final))

    def test_merges_cloud_pair_relationships_and_emits_prior_pairs(self):
        base = project_bible.empty("p1")
        ep_bible = {
            "summary": "Đoạn 1",
            "characters": [
                {"zh": "二狗子", "vi": "Nhị Cẩu Tử", "gender": "male"},
                {"zh": "黄老爷", "vi": "Hoàng Lão Gia", "gender": "male"},
            ],
            "relationships": [
                {"pair": "二狗子 → 黄老爷", "self_vi": "tiểu nhân", "other_vi": "lão gia"},
                {"pair": "黄老爷 → 二狗子", "self_vi": "ta", "other_vi": "ngươi"},
            ],
            "glossary": [],
            "homophone_fixes": [],
        }
        merged = project_bible.merge_episode(base, ep_bible, episode_id="ep-1", episode_title="Đoạn 1")
        self.assertEqual(len(merged["relationships"]), 1)
        rel = merged["relationships"][0]
        self.assertIn(rel["hierarchy"], ("a_above_b", "b_above_a"))
        prior, _ = project_bible.to_translation_prior(merged, "二狗子 黄老爷")
        self.assertEqual(len(prior["relationships"]), 2)
        self.assertTrue(all("pair" in r for r in prior["relationships"]))

    def test_derives_vietnamese_name_for_role_only_speakers(self):
        base = project_bible.empty("p1")
        ep_bible = {
            "summary": "Đoạn 1",
            "characters": [{"zh": "二狗子", "vi": "Nhị Cẩu Tử", "gender": "male"}],
            "relationships": [
                {"pair": "二狗子 → 婶娘", "self_vi": "con", "other_vi": "thẩm nương"},
                {"pair": "婶娘 → 二狗子", "self_vi": "ta", "other_vi": "ngươi"},
            ],
            "glossary": [],
            "homophone_fixes": [],
        }
        merged = project_bible.merge_episode(base, ep_bible, episode_id="ep-1", episode_title="Đoạn 1")
        aunt = next(c for c in merged["characters"] if c["zh"] == "婶娘")
        self.assertEqual(aunt["vi"], "Thẩm Nương")

    def test_relationship_only_character_uses_hanviet_when_other_vi_is_generic(self):
        base = project_bible.empty("p1")
        ep_bible = {
            "summary": "Đoạn 1",
            "characters": [{"zh": "叶凡", "vi": "Diệp Phàm", "gender": "male"}],
            "relationships": [
                {"pair": "叶凡 → 黑市守卫", "self_vi": "ta", "other_vi": "ngươi"},
                {"pair": "黑市守卫 → 叶凡", "self_vi": "tại hạ", "other_vi": "đại nhân"},
            ],
            "glossary": [],
            "homophone_fixes": [],
        }
        merged = project_bible.merge_episode(base, ep_bible, episode_id="ep-1", episode_title="Đoạn 1")
        guard = next(c for c in merged["characters"] if c["zh"] == "黑市守卫")
        self.assertEqual(guard["vi"], "Hắc Thị Thủ Vệ")

    def test_extract_portraits_prefers_sustained_well_lit_frame_over_early_dark_vocative(self):
        import tempfile
        from PIL import Image
        import vision_speakers

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            frames_dir = tmp_path / "frames"
            frames_dir.mkdir()
            lines = [
                {"start_ms": 1000, "end_ms": 2000, "zh": "狗子哥"},
                {"start_ms": 3000, "end_ms": 4000, "zh": "他来了"},
                {"start_ms": 5000, "end_ms": 7000, "zh": "你快进来吧，外面风大。"},
                {"start_ms": 7500, "end_ms": 9500, "zh": "这事我早就跟你说过了。"},
                {"start_ms": 10000, "end_ms": 12000, "zh": "别在这里傻站着了。"},
            ]
            # Frame 0: dark & flat (door/night peek)
            dark = Image.new("RGB", (320, 180), (20, 20, 20))
            dark.save(frames_dir / vision_speakers.frame_name(lines[0]))

            # Frames 2..4: well-lit high-contrast face/scene
            bright = Image.new("RGB", (320, 180), (140, 120, 110))
            for x in range(80, 240):
                for y in range(20, 140):
                    bright.putpixel((x, y), (220, 190, 170) if (x + y) % 2 == 0 else (60, 50, 45))
            for i in (2, 3, 4):
                bright.save(frames_dir / vision_speakers.frame_name(lines[i]))

            pb = project_bible.empty("p1")
            pb["characters"].append({
                "id": "char-test",
                "zh": "小娥子",
                "vi": "Tiểu Nga Tử",
                "portraits": [],
            })
            seen = {
                0: ("小娥子>二狗子", "h"),
                1: ("二狗子>小娥子", "h"),
                2: ("小娥子>二狗子", "h"),
                3: ("小娥子>二狗子", "h"),
                4: ("小娥子>二狗子", "h"),
            }
            added = project_bible._extract_portraits(
                tmp_path, pb, seen, frames_dir, lines, "ep-1"
            )
            self.assertEqual(added, 1)
            self.assertEqual(pb["characters"][0]["portraits"][0]["timestamp_ms"], 8500)

    def test_refresh_project_portraits_replaces_auto_and_keeps_manual(self):
        import json
        import tempfile
        from PIL import Image
        import vision_speakers

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pdir = tmp_path / "proj"
            wdir = tmp_path / "work"
            jdir = wdir / "job-1"
            frames_dir = jdir / "vision-frames"
            frames_dir.mkdir(parents=True)

            lines = [
                {"start_ms": 1000, "end_ms": 2000, "zh": "快看"},
                {"start_ms": 3000, "end_ms": 5000, "zh": "这件事交给我来处理吧。"},
                {"start_ms": 5500, "end_ms": 7500, "zh": "你们都退下休息去。"},
            ]
            (jdir / "asr.json").write_text(json.dumps(lines, ensure_ascii=False), "utf-8")
            labels = {
                "0": {"seen": "李半仙>二狗子", "sure": "h"},
                "1": {"seen": "李半仙>二狗子", "sure": "h"},
                "2": {"seen": "李半仙>二狗子", "sure": "h"},
            }
            (jdir / "translation.json.vision-labels.json").write_text(
                json.dumps(labels, ensure_ascii=False), "utf-8"
            )
            Image.new("RGB", (320, 180), (15, 15, 15)).save(
                frames_dir / vision_speakers.frame_name(lines[0])
            )
            bright = Image.new("RGB", (320, 180), (150, 130, 120))
            for x in range(80, 240):
                for y in range(20, 140):
                    bright.putpixel((x, y), (220, 190, 170) if (x + y) % 2 == 0 else (60, 50, 45))
            for i in (1, 2):
                bright.save(frames_dir / vision_speakers.frame_name(lines[i]))

            pb = project_bible.empty("p1")
            pb["characters"].append({
                "id": "char-li",
                "zh": "李半仙",
                "vi": "Lý Bán Tiên",
                "portraits": [{"path": "portraits/old.jpg", "episode_id": "job-0", "timestamp_ms": 100, "source": "vision-auto"}],
            })
            pb["characters"].append({
                "id": "char-manual",
                "zh": "二狗子",
                "vi": "Nhị Cẩu Tử",
                "portraits": [{"path": "portraits/manual.jpg", "episode_id": "job-0", "timestamp_ms": 200, "source": "manual"}],
            })
            project_bible.save(pdir, pb)

            added = project_bible.refresh_project_portraits(pdir, wdir, ["job-1"])
            self.assertEqual(added, 1)
            reloaded = project_bible.load(pdir)
            li = next(c for c in reloaded["characters"] if c["id"] == "char-li")
            manual = next(c for c in reloaded["characters"] if c["id"] == "char-manual")
            self.assertEqual(len(li["portraits"]), 1)
            self.assertEqual(li["portraits"][0]["timestamp_ms"], 4000)
            self.assertEqual(manual["portraits"][0]["source"], "manual")


if __name__ == "__main__":
    unittest.main()
