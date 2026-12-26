import unittest
import cloud_translate as ct
from agy_client import TURN_RULES, AgySession
from test_cloud import line, FakeCloud, run_batch, load_profile


class TurnTests(unittest.TestCase):
    def test_punctuation_does_not_establish_a_reply(self):
        class Dialogue(FakeCloud):
            def chat(self, system, user, **kwargs):
                if "Lines to review" in user:
                    return "2|乙>甲|Có cơ hội này.", False
                return "1|甲>?|Cô muốn đi không?\n2|甲>?|Có cơ hội này,\n3|甲>?|lại được học.", False
        rows = [line(0, "你愿意去吗"), line(2000, "有这样的机会"), line(4000, "又能学习")]
        words, roles, _ = run_batch(Dialogue({}, None), rows)
        self.assertEqual(roles[1], "甲>?")
        self.assertEqual(words[1], "Có cơ hội này.")

    def test_pair_kinship_is_directional(self):
        pairs = {("甲", "乙"): {"self_vi": "dì"}, ("甲", "丙"): {"self_vi": "mẹ"}}
        self.assertTrue(ct.address_notes("Mẹ sẽ mắng nó.", "甲>乙", pairs, "老娘要骂他"))
        self.assertFalse(ct.address_notes("Mẹ sẽ mắng nó.", "甲>丙", pairs, "老娘要骂他"))
        self.assertFalse(ct.address_notes("Mẹ sẽ mắng nó.", "甲>?", pairs, "老娘要骂他"))
        self.assertFalse(ct.address_notes("Mẹ tôi sẽ mắng nó.", "甲>乙", pairs, "我娘要骂他"))

    def test_batch_review_relabels_whole_reply(self):
        class Dialogue(FakeCloud):
            def chat(self, system, user, **kwargs):
                if "Lines to review" in user:
                    return "2|乙>?|Có cơ hội này,\n3|乙>?|lại được học,", False
                return ("1|甲>乙|Cô muốn đi không?\n2|甲>乙|Có cơ hội này,\n"
                        "3|甲>乙|lại được học,\n4|乙>甲|đương nhiên tôi muốn đi."), False
        rows = [line(0, "你愿意去吗"), line(2000, "有这样的机会"), line(4000, "又能学习"),
                line(6000, "我当然想去")]
        _, roles, stats = run_batch(Dialogue({}, None), rows)
        self.assertEqual([roles[1], roles[2]], ["乙>?", "乙>?"])
        self.assertEqual(stats["reply_relabels"], 2)

    def test_workspace_and_prompts(self):
        session = AgySession("offline", executable="unused")
        try:
            self.assertIn(TURN_RULES, (session.workspace / "AGENTS.md").read_text(encoding="utf8"))
        finally:
            session.close()
        self.assertIn(TURN_RULES, ct.dialogue_system({}, load_profile("base")))
        prompt = ct.review_user([line(0, "老子要教训他")], 0, 1, {0: "Cha sẽ dạy nó."},
                                {}, load_profile("base"), {0: "甲>乙"}, {})
        self.assertIn(TURN_RULES, prompt)
        self.assertIn("third party", prompt)

    def test_corroboration(self):
        rows = [line(0, "你愿意吗"), line(2000, "这么好的机会"), line(4000, "当然愿意")]
        labels = {0: "甲>乙", 1: "甲>乙", 2: "乙>甲"}
        self.assertTrue(ct.reply_supported(rows, 1, labels, "乙>?"))
        for revised in ("甲>乙", "丙>甲", "?>?", "乙>丙"):
            self.assertFalse(ct.reply_supported(rows, 1, labels, revised))
        for pair in ("甲>?", "甲>甲", "甲>丙"):
            self.assertFalse(ct.reply_supported(rows, 1, {**labels, 0: pair}, "乙>?"))
        self.assertFalse(ct.reply_supported(rows, 1, {**labels, 2: "甲>乙"}, "乙>?"))
        self.assertFalse(ct.reply_supported([line(0, "他说"), *rows[1:]], 1, labels, "乙>?"))

