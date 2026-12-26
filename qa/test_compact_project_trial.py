from contextlib import nullcontext
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from compact_project_trial import (TsvPolicy, boundary_context, continuing_speaker_conflicts, dialogue,
                                   echoed_question_risks, interrupt_conflicts, packet, parse)
from compact_vision_frames import frame_targets


class CompactTrialTest(unittest.TestCase):
    def test_continuous_turn_needs_consistent_vision_and_voice(self):
        rows = [
            {"start_ms": 0, "end_ms": 650, "zh": "师父，师叔", "gender": "male", "gender_confidence": 0.97},
            {"start_ms": 650, "end_ms": 1400, "zh": "我去拿茶", "gender": "male", "gender_confidence": 0.98},
            {"start_ms": 1400, "end_ms": 2200, "zh": "一会儿一起喝吧", "gender": "female"},
        ]
        draft = {1: ("甲", "乙", "Sư phụ, sư thúc,"),
                 2: ("丙", "乙", "để con đi lấy trà,"),
                 3: ("丙", "乙", "lát cả nhà cùng uống nhé.")}
        strong = {0: "甲>乙", 1: "甲>乙", 2: "甲>乙"}
        self.assertEqual(continuing_speaker_conflicts(rows, draft, strong), {2: ("甲", "乙"), 3: ("甲", "乙")})
        self.assertEqual(continuing_speaker_conflicts(rows, draft, strong | {2: "丙>乙"}), {})
        rows[1]["gender_confidence"] = 0.6
        self.assertEqual(continuing_speaker_conflicts(rows, draft, strong), {})

    def test_one_pass_frames_keep_rounded_seek_times_and_names(self):
        rows = [{"start_ms": 20, "end_ms": 46}, {"start_ms": 50, "end_ms": 84},
                {"start_ms": 52, "end_ms": 84}]
        self.assertEqual(frame_targets(rows, Fraction(30)), {
            1: {"000000033.jpg"},
            3: {"000000067.jpg", "000000068.jpg"},
        })

    def test_previous_segment_ids_cannot_enter_current_output(self):
        tail = "1\t100\t250\t甲\t乙\tĐoạn trước."
        self.assertEqual(boundary_context(tail, 250), f"TRUOC-{tail}")
        with self.assertRaisesRegex(ValueError, "overlaps"):
            boundary_context(tail, 249)
        with self.assertRaisesRegex(ValueError, "Invalid TSV row"):
            parse("TRUOC-1\t甲\t乙\tĐoạn trước.", range(1, 2))

    def test_echoed_question_flags_likely_change_of_speaker(self):
        rows = [
            {"start_ms": 0, "end_ms": 1200, "zh": "姑娘，这件衣裳怎么做？"},
            {"start_ms": 1500, "end_ms": 2100, "zh": "衣裳怎么做啊？"},
            {"start_ms": 2150, "end_ms": 3100, "zh": "我也没试过"},
            {"start_ms": 3500, "end_ms": 4200, "zh": "哪有这个本事。"},
        ]
        draft = {1: ("甲", "乙", "Cô ơi, áo này may thế nào?"),
                 2: ("乙", "?", "Áo này may sao nhỉ?"),
                 3: ("乙", "?", "Mình cũng chưa thử bao giờ,"),
                 4: ("乙", "?", "lấy đâu ra bản lĩnh đó.")}
        self.assertEqual(echoed_question_risks(rows, draft), {3: 4})
        self.assertEqual(echoed_question_risks(rows, draft | {3: ("丙", "乙", "Ta cũng chưa thử.")}), {})
        self.assertEqual(echoed_question_risks(rows, draft | {1: ("乙", "甲", "Áo này may thế nào?")}), {})

    def test_text_only_prompt_omits_role_hint_column(self):
        rows = [{"start_ms": 0, "end_ms": 1200, "zh": "你好"}]

        class FakeClient:
            def chat(self, *args, **kwargs):
                return next(replies), False

        replies = iter(["1\t?\t?\tChào bạn", "OK"])
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "requests.jsonl").write_text(json.dumps({
                "pool": "text", "ok": True, "conversation_id": "fixture",
                "step_types": ["user_input", "agent_response"],
            }), encoding="utf8")
            with patch("compact_project_trial.measured", return_value=nullcontext()), patch("compact_project_trial.gate"):
                dialogue(root, FakeClient(), rows, {}, 0, None, "", {})
            logged = [json.loads(line)["body"] for line in
                      (root / "dialogue-prompts.jsonl").read_text(encoding="utf8").splitlines()]
            self.assertNotIn("gợi ý vai", TsvPolicy({}, "", include_role_hints=False).header)
            for body in logged:
                source = next(line for line in body.splitlines() if line.startswith("1\t0\t"))
                self.assertEqual(len(source.split("\t")), 6)

    def test_interrupt_conflict_reopens_reversed_resumption(self):
        rows = [
            {"start_ms": 0, "end_ms": 1200, "zh": "你还没有回答我"},
            {"start_ms": 1500, "end_ms": 2100, "zh": "你"},
            {"start_ms": 5000, "end_ms": 5800, "zh": "我问的就是你"},
        ]
        draft = {1: ("甲", "乙", "Câu hỏi"), 2: ("乙", "甲", "Ngươi"), 3: ("乙", "甲", "Nói tiếp")}
        strong = {0: "甲>乙", 1: "乙>甲", 2: "甲>乙"}
        self.assertEqual(interrupt_conflicts(rows, draft, strong), {3: ("甲", "乙")})
        self.assertEqual(interrupt_conflicts(rows, draft, {}), {})
        self.assertEqual(interrupt_conflicts(rows, draft, strong | {2: "乙>甲"}), {})
        self.assertEqual(interrupt_conflicts(rows, draft | {3: ("甲", "乙", "Nói tiếp")}, strong), {})
        rows[1]["zh"] = "你不要问了"
        self.assertEqual(interrupt_conflicts(rows, draft, strong), {})

    def test_tsv_round_trip_keeps_quotes_and_rejects_missing_rows(self):
        title = '"Một câu \\ thoại"'
        self.assertEqual(parse(packet([(1, "甲", "乙", title)]), range(1, 2)), {1: ("甲", "乙", title)})
        with self.assertRaises(ValueError):
            parse(packet([(1, "甲", "乙", title)]), range(1, 3))

    def test_review_may_not_reintroduce_a_speaker_conflict(self):
        rows = [
            {"start_ms": 0, "end_ms": 1200, "zh": "你还没有回答我"},
            {"start_ms": 1500, "end_ms": 2100, "zh": "你"},
            {"start_ms": 5000, "end_ms": 5800, "zh": "我问的就是你"},
        ]
        strong = {0: "甲>乙", 1: "乙>甲", 2: "甲>乙"}
        replies = iter(["1\t甲\t乙\tCâu hỏi\n2\t乙\t甲\tNgươi\n3\t甲\t乙\tNói tiếp",
                        "3\t乙\t甲\tNói tiếp"])

        class FakeClient:
            def chat(self, *args, **kwargs):
                return next(replies), False

        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "requests.jsonl").write_text(json.dumps({
                "pool": "text", "ok": True, "conversation_id": "fixture",
                "step_types": ["user_input", "agent_response"],
            }), encoding="utf8")
            with patch("compact_project_trial.measured", return_value=nullcontext()), patch("compact_project_trial.gate"):
                with self.assertRaisesRegex(ValueError, "conflict remains after review"):
                    dialogue(root, FakeClient(), rows, {}, 0, strong, "", strong)


if __name__ == "__main__":
    unittest.main()
