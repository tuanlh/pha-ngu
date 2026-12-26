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
        self.assertEqual(len(new["pending_conflicts"]), 3)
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
            self.assertEqual(len(updated["pending_conflicts"]), 1)
            self.assertEqual(updated["characters"], self.book["characters"])
        self.assertFalse(self.merge()["pending_conflicts"])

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
