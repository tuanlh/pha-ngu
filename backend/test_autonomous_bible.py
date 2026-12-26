from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import autonomous_bible as ab
import project_bible as pb
import project_sync
from common import read_json, write_json


class Evidence(unittest.TestCase):
    def setUp(self):
        self.lines = [dict(zh="林河小河林公子王松到北城", start_ms=40, end_ms=100)]
        ref = [[1, 40, 100]]
        self.delta = dict(characters=[
            dict(zh="林河", vi="Lâm Hà", aliases=["小河"], titles=["林公子"], role="anh", refs=ref),
            dict(zh="王松", vi="Vương Tùng", aliases=[], titles=[], role="", refs=ref)],
            relationships=[dict(a="林河", b="王松", hierarchy="a_above_b", relation="anh em",
                a_to_b=dict(self_vi="ta", other_vi="đệ"), b_to_a=dict(self_vi="đệ", other_vi="huynh"), refs=ref)],
            glossary=[dict(zh="北城", vi="Bắc Thành", kind="place", meaning="địa danh", refs=ref)],
            uncertain=[], summary_refs=ref)
        self.section = dict(start=0, delta=self.delta, summary="Đến Bắc Thành.")
        self.book = pb.empty("p")

    def merge(self, policy="auto_merge_safe"):
        ab.validate(self.delta, self.lines, self.section["summary"])
        return ab.merge(self.book, [self.section], "job", "Episode", policy)

    def test_evidence_and_scope(self):
        for key, wrong in [("refs", [[True, 40, 100]]), ("refs", [[1, 40, 101]]),
                           ("refs", [[2, 40, 100]]), ("aliases", ["某人"]),
                           ("titles", [None]), ("locked", True), ("project_id", "q"), ("zh", "不存在")]:
            with self.subTest(key=key), patch.dict(self.delta["characters"][0], {key: wrong}):
                with self.assertRaises(ValueError):
                    self.merge()
        with patch.dict(self.delta, {"uncertain": [{"note":"unlinked", "refs":[]}]}):
            with self.assertRaises(ValueError):
                self.merge()
        with self.assertRaises(ValueError):
            ab.validate(self.delta, self.lines, "")

    def test_manual_conflicts_history_and_unknowns(self):
        self.book = self.merge()
        self.book["characters"][0].update(vi="Sửa tay", locked=True)
        self.book["glossary"][0]["vi"] = "Tên cũ"
        self.delta["relationships"][0]["b_to_a"]["other_vi"] = "ngài"
        self.delta["uncertain"].append(dict(note="unverified", refs=[[1,40,100]]))
        self.section["summary"] = "unverified"
        new = self.merge()
        for field in ("characters", "relationships", "glossary", "e_summary"):
            self.assertEqual(new[field], self.book[field])
        self.assertEqual(new["e_history"][-1]["statuses"]["characters"], ["uncertain", "uncertain"])
        self.delta["uncertain"].clear()
        self.assertEqual(len(self.merge()["e_history"][-1]["conflicts"]), 3)
        self.assertEqual(new["e_history"][-1]["statuses"]["uncertain"], ["uncertain"])
        self.assertNotIn("unverified", str(ab.effective(new, {}, "", [])))
        self.assertEqual(self.book["relationships"][0]["b_to_a"]["other_vi"], "huynh")

    def test_reversed_pair_and_policy(self):
        self.book = self.merge()
        rel = self.delta["relationships"][0]
        rel.update(a=rel["b"], b=rel["a"], a_to_b=rel["b_to_a"], b_to_a=rel["a_to_b"], hierarchy="b_above_a")
        self.delta["characters"][0]["aliases"].append("林公子")
        for policy in ("ask_before_overwrite", "strict_lock"):
            updated = self.merge(policy)
            self.assertEqual(len(updated["e_history"][-1]["conflicts"]), 1)
            self.assertEqual(updated["characters"], self.book["characters"])
        self.assertFalse(self.merge()["e_history"][-1]["conflicts"])

    def test_timeline_requires_later_source_and_unchanged_pair(self):
        self.book = self.merge()
        self.lines[0].update(zh="林河王松今日结拜", start_ms=180, end_ms=240)
        self.delta.update(characters=[], glossary=[], summary_refs=[[1,180,240]])
        rel = self.delta["relationships"][0]
        rel.update(relation="kết nghĩa", refs=[[1,180,240]], transition_zh="今日结拜")
        rel["a_to_b"]["other_vi"] = "hiền đệ"
        changed = self.merge()
        events = ab.effective(changed, {}, "", [])["relationship_history"]
        self.assertEqual([x["status"] for x in events], ["provisional", "transition"])
        self.assertEqual(events[-1]["a_to_b"]["other_vi"], "hiền đệ")
        self.assertEqual(changed["relationships"], self.book["relationships"])
        original = self.book
        self.book = changed
        self.lines[0].update(zh="林河王松恢复原状", start_ms=300, end_ms=430)
        self.delta["summary_refs"] = [[1,300,430]]
        rel.update(relation="anh em", refs=[[1,300,430]], transition_zh="恢复原状")
        rel["a_to_b"]["other_vi"] = "đệ"
        restored = ab.effective(self.merge(), {}, "", [])["relationship_history"]
        self.assertEqual(len(restored), 3)
        self.assertEqual(restored[-1]["a_to_b"]["other_vi"], "đệ")
        self.book = original
        changed["relationships"][0]["locked"] = True
        self.assertEqual(ab.effective(changed, {}, "", [])["relationship_history"], [])
        self.book["relationships"][0]["relation_type"] = "manual"
        self.assertEqual(self.merge()["e_history"][-1]["statuses"]["relationships"], ["pending"])
        rel.update(transition_zh="没有")
        with self.assertRaises(ValueError):
            self.merge()

    def test_locked_alias_is_not_a_new_place(self):
        self.book = self.merge()
        self.book["characters"][0]["locked"] = True
        self.delta["glossary"][0]["zh"] = "小河"
        new = self.merge()
        self.assertEqual(new["glossary"], self.book["glossary"])
        self.assertEqual(new["e_history"][-1]["statuses"]["glossary"], ["pending"])
        self.assertFalse(new["pending_conflicts"])

    def test_uncertain_same_source_unrelated_summary_and_title_collision(self):
        self.delta["characters"][0]["role"] = "doctor"
        self.delta["uncertain"].append(dict(note="Unclear role", refs=[[1,40,100]]))
        self.assertNotIn("doctor", str(ab.effective(self.merge(), {}, "", [])))
        self.delta["uncertain"].clear()
        self.section["summary"] = "The emperor died."
        self.assertFalse(ab.effective(self.merge(), {}, "", [])["summary"])
        self.delta["characters"][0]["titles"] = ["王松"]
        self.assertFalse(self.merge()["characters"])
        self.delta.update(characters=[], glossary=[], relationships=[])
        self.assertFalse(ab.effective(self.merge(), {}, "", [])["summary"])

    def test_title_collision_and_stale_overview(self):
        self.book = self.merge()
        self.book["story_memory"]["rolling_summary"] = "Bản cũ"
        self.delta["characters"][1]["titles"] = ["小河"]
        new = self.merge()
        self.assertEqual(new["e_history"][-1]["statuses"]["characters"][1], "pending")
        effective = ab.effective(new, {}, "", [])
        self.assertEqual(effective["summary"], self.section["summary"])
        self.assertEqual(effective["project_overview"], "Bản cũ")

    def test_agent_can_revise_after_draft_and_cite_by_id(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"out/bible-update.json"
            write_json(path, {})
            (path.parent/"draft.tsv").touch()
            self.delta["characters"][0]["refs"] = [1]
            write_json(path, self.delta)
            update = ab.read_update(path, self.lines)
            self.assertEqual(update["characters"][0]["refs"], [[1, 40, 100]])
            ab.validate(update, self.lines, "Đến Bắc Thành.")
            for bad in [0, 2, -1, True, [1, 40, 101]]:
                write_json(path, {**self.delta, "summary_refs": [bad]})
                with self.assertRaises(ValueError):
                    ab.validate(ab.read_update(path, self.lines), self.lines, "Đến Bắc Thành.")

    def test_ambiguity_does_not_erase_unrelated_claims_on_same_cue(self):
        self.section["agent_led"] = True
        self.delta["uncertain"].append(dict(note="Chưa rõ người đi cùng", refs=[[1,40,100]]))
        self.section["summary"] = "Hai người đến thành."
        new = self.merge()
        self.assertEqual(len(new["relationships"]), 1)
        self.assertEqual(len(new["characters"]), 2)
        self.assertEqual(new["e_summary"], self.section["summary"])
        self.assertNotIn("Chưa rõ", str(ab.effective(new, {}, "", [])))
        self.assertEqual(new["e_history"][-1]["statuses"]["uncertain"], ["uncertain"])

    def test_address_instead_of_names_requires_grounded_pair_and_matching_cue(self):
        self.lines.append(dict(zh="兄长慢走", start_ms=200, end_ms=400, speaker_guess="王松>林河"))
        self.delta["relationships"][0]["refs"] = [[2, 200, 400]]
        self.section["agent_led"] = True

        def check(rows):
            ab.validate(self.delta, self.lines, "Hai anh em.", translated=rows)

        check(self.lines)
        for bad in [dict(speaker_guess="王松>他"), dict(speaker_guess="?>林河"),
                    dict(start_ms=201), dict(speaker_guess="林河>王松>林河")]:
            with self.assertRaises(ValueError):
                check([self.lines[0], {**self.lines[1], **bad}])
        with patch.dict(self.delta, {"characters": self.delta["characters"][:1]}):
            with self.assertRaises(ValueError):
                check(self.lines)
        with patch.dict(self.delta["relationships"][0], {"transition_zh": "不存在"}):
            with self.assertRaises(ValueError):
                check(self.lines)
        with tempfile.TemporaryDirectory() as tmp:
            job, project = Path(tmp)/"job", Path(tmp)/"p"
            write_json(job/"translation.json", self.lines)
            project_sync.queue(job, self.book, dict(e_sections=[self.section]), "job", "title",
                               "auto_merge_safe", None, [], translated=self.lines)
            project_sync.retry(job, project, "p", "job")
            self.assertEqual(len(pb.load(project, "p")["relationships"]), 1)

    def test_visual_only_observations_are_not_confirmed(self):
        self.delta["characters"][0]["zh"] = "张林河"
        self.delta["relationships"][0]["a"] = "张林河"
        self.delta["glossary"][0]["zh"] = "京城"
        args = self.delta, self.lines, "两人入城", self.lines
        with self.assertRaises(ValueError):
            ab.section_evidence(*args, False)
        flags = ab.section_evidence(*args, True)
        self.assertEqual(flags["unverified"], {"characters":[0], "relationships":[0], "glossary":[0]})
        self.section.update(agent_led=True, **flags)
        book = ab.merge(self.book, [self.section], "job", "Episode", "auto_merge_safe")
        self.assertEqual([x["zh"] for x in book["characters"]], ["王松"])
        self.assertFalse(book["relationships"] or book["glossary"])
        self.assertEqual(ab.effective(book, {}, "", [])["unverified_visual"]["glossary"][0]["zh"], "京城")
        with patch.dict(self.delta["characters"][0], {"refs":[[1,40,999]]}):
            with self.assertRaises(ValueError):
                ab.section_evidence(*args, True)

    def test_one_way_address_keeps_unknown_reverse_pair_empty(self):
        rel = self.delta["relationships"][0]
        rel["b_to_a"] = dict(self_vi="", other_vi="")
        self.assertEqual(self.merge()["relationships"][0]["b_to_a"], rel["b_to_a"])
        with patch.dict(rel, {"a_to_b": rel["b_to_a"]}):
            with self.assertRaises(ValueError):
                self.merge()

    def test_long_role_direction_and_visual_summary(self):
        self.delta["characters"][0]["role"] = "mô tả " * 40 + "nhân vật"
        self.lines.append(dict(zh="兄长", start_ms=200, end_ms=400, speaker_guess="王松>林河"))
        rel = self.delta["relationships"][0]
        rel.update(refs=[[2,200,400]], b_to_a=dict(self_vi="", other_vi=""))
        args = self.delta, self.lines, "Đến Kinh Thành.", self.lines
        with self.assertRaises(ValueError):
            ab.section_evidence(*args, False)
        self.lines[-1]["speaker_guess"] = "林河>王松"
        self.delta["glossary"][0].update(zh="京城", vi="Kinh Thành")
        self.section.update(agent_led=True, summary=args[2], **ab.section_evidence(*args, True))
        book = ab.merge(self.book, [self.section], "job", "Episode", "auto_merge_safe")
        self.assertFalse(book["story_memory"]["episode_summaries"])
        self.assertFalse(ab.effective(book, {}, "", [])["summary"])
        self.assertEqual(len(book["relationships"]), 1)

    def test_visual_relationship_summary_is_separate(self):
        self.lines.append(dict(zh="兄长慢走", start_ms=200, end_ms=400, speaker_guess="?>?"))
        self.delta["relationships"][0]["refs"] = self.delta["summary_refs"] = [[2,200,400]]
        summary = "Hai người là anh em."
        flags = ab.section_evidence(self.delta, self.lines, summary, self.lines, True)
        self.section.update(agent_led=True, summary=summary, **flags)
        book = ab.merge(self.book, [self.section], "job", "Episode", "auto_merge_safe")
        self.assertFalse(book["story_memory"]["episode_summaries"])
        effective = ab.effective(book, {}, "", [])
        self.assertFalse(effective["summary"])
        self.assertEqual(effective["unverified_visual"]["provisional_summary"], summary)

    def test_retry_respects_new_policy(self):
        with tempfile.TemporaryDirectory() as temp:
            job, project = Path(temp)/"job", Path(temp)/"p"
            self.book = self.merge()
            self.book["characters"][0]["aliases"] = []
            pb.save(project, self.book)
            write_json(job/"translation.json", self.lines)
            def queue(policy):
                project_sync.queue(job, self.book, dict(e_sections=[self.section]), "job", "title",
                                   policy, None, [], translated=self.lines)
            queue("auto_merge_safe")
            queue("strict_lock")
            self.assertEqual(read_json(job/"project-sync.json")["policy"], "strict_lock")
            queue("auto_merge_safe")
            project_sync.retry(job, project, "p", "job", current_policy="strict_lock")
            self.assertEqual(pb.load(project, "p")["characters"][0]["aliases"], [])

    def test_replay_binding_and_lost_ack(self):
        with tempfile.TemporaryDirectory() as temp:
            job, project = Path(temp)/"job", Path(temp)/"p"
            write_json(job/"translation.json", self.lines)
            project_sync.queue(job, self.book, dict(e_sections=[self.section]), "job", "title",
                               "auto_merge_safe", None, [], translated=self.lines)
            pb.save(project, self.book)
            self.book["story_memory"]["rolling_summary"] = "Manual"
            pb.save(project, self.book)
            for folder, pid, episode in [(project,"q","job"), (project,"p","other"), (job,"p","job")]:
                with self.assertRaises(ValueError):
                    project_sync.retry(job, folder, pid, episode)
            write_json(job/"translation.json", [])
            with self.assertRaises(ValueError):
                project_sync.retry(job, project, "p", "job")
            write_json(job/"translation.json", self.lines)
            with patch.object(project_sync, "write_json", side_effect=OSError):
                with self.assertRaises(OSError):
                    project_sync.retry(job, project, "p", "job")
            saved = pb.load(project, "p")
            self.assertEqual(saved["story_memory"]["rolling_summary"], "Manual")
            self.assertEqual(len(saved["e_history"]), 1)
            project_sync.retry(job, project, "p", "job")
            self.assertEqual(pb.load(project, "p"), saved)
            self.assertEqual(read_json(job/"project-sync.json")["state"], "synced")
