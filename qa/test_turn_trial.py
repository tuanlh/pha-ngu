import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from turn_trial import proposals, attest, run_review


class AuditTests(unittest.TestCase):
    def test_success_without_reviewer_fails(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "out").mkdir()
            def fake(*args, **kwargs):
                self.assertTrue(kwargs["allow_subagent"])
                (root / "events.jsonl").write_text("", encoding="utf8")
                return {"status": "SUCCESS", "conversation_id": "test"}
            with patch("turn_trial.e.run_agent", side_effect=fake):
                with self.assertRaises(ValueError):
                    run_review(root, root, native=True)

    def test_no_reviewer(self):
        reads = [dict(tool_name="read_file", state="DONE", tool_info={"parameters":{"Path":"AGENTS.md"}})]
        attest(reads, False)
        with self.assertRaises(ValueError):
            attest(reads, True)
        with self.assertRaises(ValueError):
            attest(reads + [dict(tool_name="invoke_subagent", state="ERROR")], True)
        with self.assertRaises(ValueError):
            attest(reads + [dict(tool_name="invoke_subagent", state="DONE")], True)

    def test_parent_is_not_reviewer(self):
        steps = [dict(tool_name="read_file", state="DONE", tool_info={"parameters":{"Path":"AGENTS.md"}}),
                 dict(tool_name="invoke_subagent", state="DONE", subagent_info={
                     "subagents": [{"conversation_id": "parent", "log_uri": "fake"}]})]
        with self.assertRaises(ValueError):
            attest(steps, True, "parent")
        attest(steps, True, "other")

    def test_sparse(self):
        self.assertEqual(proposals("OK", 2), {})
        self.assertEqual(proposals("2\t甲\t?\tTa đi.\tngôi rõ", 2)[2][1], "?")
        for bad in ["", "3\t甲\t?\tTa đi.\tx", "1\t甲\t?\tTa\t", "1\t甲\t?\ta\tx\n1\t乙\t?\tb\tx"]:
            with self.assertRaises(ValueError):
                proposals(bad, 2)

