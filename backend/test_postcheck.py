"""Tests for the deterministic stage-by-stage post-check."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from postcheck_rules import run_checks, spell_vi, summarize, vi_numbers, zh_numbers


def line(zh, vi, start=0, end=2000, **extra):
    return {"start_ms": start, "end_ms": end, "zh": zh, "vi": vi, "subtitle_primary": "ocr", **extra}


def codes(issues, line_index=None):
    return {(i.stage, i.code) for i in issues if line_index is None or i.line == line_index}


TIEN_HIEP = {"profile": {"id": "tien-hiep"}, "setting": "historical"}


class NumberTests(unittest.TestCase):
    def test_chinese_and_vietnamese_numbers(self):
        self.assertEqual(zh_numbers("九个人追着20多个筑基杀"), {9, 20})
        self.assertEqual(zh_numbers("三百二十五两银子"), {325})
        self.assertEqual(zh_numbers("十分厉害，万一出事"), set())
        self.assertEqual(vi_numbers("ba trăm hai mươi lăm lượng"), {325})
        self.assertIn("hai mươi mốt", spell_vi(21))
        self.assertIn("một nghìn", spell_vi(1000))


class HanVietNameTests(unittest.TestCase):
    def test_surname_preference_and_titles_outside_historical_profiles(self):
        import hanviet
        from profiles import compose_name, load_profile
        self.assertEqual(hanviet.transliterate("曾国藩"), "Tăng Quốc Phiên")
        self.assertEqual(compose_name("陈将军", load_profile("hien-dai")), "Trần tướng quân")
        self.assertEqual(compose_name("鼠参军", load_profile("tien-hiep")), "Thử tham quân")


class StageBlameTests(unittest.TestCase):
    def test_bible_name_with_wrong_reading_is_blamed_on_bible(self):
        bible = {**TIEN_HIEP, "characters": [{"zh": "齐王殿下", "vi": "Đích Vương Điện Hạ"}]}
        _, issues = run_checks([line("参见齐王殿下", "Tham kiến Đích Vương Điện Hạ")], bible)
        self.assertIn(("bible", "name_invalid_reading"), codes(issues))
        suggestion = next(i for i in issues if i.code == "name_invalid_reading").evidence["suggest"]
        self.assertEqual(suggestion, "Tề vương điện hạ")

    def test_profile_vocabulary_name_is_not_checked_as_hanviet(self):
        bible = {"profile": {"id": "co-trang"}, "characters": [{"zh": "金蟾", "vi": "cóc vàng", "vi_source": "profile"}]}
        _, issues = run_checks([line("金蟾说话了", "Cóc vàng nói rồi.")], bible)
        self.assertEqual([i for i in issues if i.stage in ("bible", "translate") and i.severity != "info"], [])

    def test_reordered_title_is_not_a_wrong_reading(self):
        bible = {**TIEN_HIEP, "characters": [{"zh": "陈将军", "vi": "Tướng quân Trần"}]}
        _, issues = run_checks([line("陈将军到了", "Tướng quân Trần đến rồi")], bible)
        self.assertNotIn(("bible", "name_invalid_reading"), codes(issues))

    def test_vocative_conflict_is_blamed_on_discourse(self):
        row = line("十四哥，别杀我！", "Thập Tứ ca, đừng giết ta!",
                   discourse={"s": "ta", "o": "ngươi", "rel": "enemy"})
        _, issues = run_checks([row], TIEN_HIEP)
        self.assertEqual([i.severity for i in issues if i.code == "vocative_conflict"], ["warn"])  # vi never says ngươi
        rude = line("十四哥，别杀我！", "Thập Tứ ca, ngươi đừng giết ta!", discourse={"s": "ta", "o": "ngươi", "rel": "enemy"})
        _, issues = run_checks([rude], TIEN_HIEP)
        self.assertEqual([i.severity for i in issues if i.code == "vocative_conflict"], ["error"])
        third_person = line("我去找熊将军", "Ta đi tìm Hùng tướng quân", discourse={"s": "ta", "o": "ngươi", "rel": "enemy"})
        _, issues = run_checks([third_person], TIEN_HIEP)
        self.assertNotIn(("discourse", "vocative_conflict"), codes(issues))

    def test_bare_name_vocative_cannot_be_deferential(self):
        bible = {**TIEN_HIEP, "characters": [{"zh": "二狗子", "vi": "Nhị Cẩu Tử"}, {"zh": "李大哥", "vi": "Lý đại ca"},
                                            {"zh": "陈将军", "vi": "Trần tướng quân"}]}
        rude = line("二狗子你死哪去了", "Nhị Cẩu Tử, ngài chết đi đâu rồi?", discourse={"s": "tôi", "o": "ngài", "rel": "to_superior"})
        titled = line("陈将军，救救我", "Trần tướng quân, cứu tôi với", 2000, 4000,
                      discourse={"s": "tôi", "o": "ngài", "rel": "to_superior"})
        kin = line("李大哥，你来了", "Lý đại ca, ngài đến rồi", 4000, 6000, discourse={"s": "tôi", "o": "ngài", "rel": "to_superior"})
        _, issues = run_checks([rude, titled, kin], bible)
        self.assertIn(("discourse", "bare_name_deference"), codes(issues, 0))
        self.assertNotIn(("discourse", "bare_name_deference"), codes(issues, 1))
        self.assertNotIn(("discourse", "bare_name_deference"), codes(issues, 2))

    def test_titles_hailed_alone_are_not_bare_names(self):
        bible = {**TIEN_HIEP, "characters": [{"zh": "道长"}, {"zh": "师尊"}, {"zh": "阿福"}]}
        rows = [line("道长，你救救我们", "Đạo trưởng, xin ngài cứu chúng tôi.", discourse={"s": "tôi", "o": "ngài", "rel": "to_superior"}),
                line("师尊，弟子知错了", "Sư tôn, đệ tử biết sai rồi.", 2000, 4000, discourse={"s": "đệ tử", "o": "ngài", "rel": "to_superior"}),
                line("阿福你去哪了", "A Phúc, con đi đâu rồi?", 4000, 6000, discourse={"s": "tôi", "o": "ngài", "rel": "to_superior"})]
        _, issues = run_checks(rows, bible)
        self.assertEqual([(i.line, i.severity) for i in issues if i.code == "bare_name_deference"], [(2, "warn")])

    def test_translation_meaning_checks(self):
        rows = [
            line("筑基后期，力量却不如我", "Tôi ở Trúc Cơ hậu kỳ mà sức mạnh lại không bằng tôi."),
            line("我这里没有灵石", "Ở đây ta có linh thạch.", 2000, 4000),
            line("九个人追着二十多个筑基", "Chín người đuổi theo hơn ba mươi Trúc Cơ.", 4000, 6000),
            line("你跟我走", "Cậu đi theo tôi.", 6000, 8000),
            line("再偷我就剁你的手", "Trộm nữa thì tôi chặt tay ngươi.", 8000, 10000),
        ]
        _, issues = run_checks(rows, TIEN_HIEP)
        self.assertIn(("translate", "comparison_subject_reversed"), codes(issues, 0))
        self.assertIn(("translate", "negation_dropped"), codes(issues, 1))
        self.assertIn(("translate", "number_mismatch"), codes(issues, 2))
        self.assertIn(("translate", "forbidden_pronoun"), codes(issues, 3))
        self.assertIn(("translate", "register_mix"), codes(issues, 4))

    def test_subject_swap_and_retry_hints(self):
        from translate import _lexical_cues, detect_pronoun_violation, fix_register_mix
        swapped = line("娘你没有听见吗", "Mẹ ơi, con không nghe thấy sao?", discourse={"s": "con", "o": "mẹ", "rel": "child_to_mother"})
        right = line("娘你没有听见吗", "Mẹ ơi, mẹ không nghe thấy sao?", 2000, 4000,
                     discourse={"s": "con", "o": "mẹ", "rel": "child_to_mother"})
        _, issues = run_checks([swapped, right], TIEN_HIEP)
        self.assertIn(("translate", "subject_swapped"), codes(issues, 0))
        self.assertNotIn(("translate", "subject_swapped"), codes(issues, 1))
        # The translator retries on each of these, and keeps 'ta' with 'ngươi' when every retry fails.
        self.assertTrue(detect_pronoun_violation("再偷我就剁手", "Trộm nữa tôi chặt tay ngươi.", {}, historical=True))
        self.assertTrue(detect_pronoun_violation("力量却不如我", "Tôi mà sức mạnh không bằng tôi.", {}, historical=True))
        self.assertEqual(detect_pronoun_violation("你跟我走", "Ngươi đi theo ta.", {}, historical=True), "")
        self.assertEqual(fix_register_mix("Tôi theo ngươi, ngươi nghe tôi."), "Ta theo ngươi, ngươi nghe ta.")
        self.assertTrue(any("Theo ta" in note for note in _lexical_cues("跟我去野狼沟", "")))
        self.assertFalse(any("Theo ta" in note for note in _lexical_cues("他跟我说了", "")))
        _, issues = run_checks([line("跟我去野狼沟", "Tôi theo ngài đến Dã Lang Câu."),
                                line("跟我去野狼沟", "Theo ta đến Dã Lang Câu.", 2000, 4000)], TIEN_HIEP)
        self.assertIn(("translate", "follow_reversed"), codes(issues, 0))
        self.assertNotIn(("translate", "follow_reversed"), codes(issues, 1))
        self.assertTrue(detect_pronoun_violation("跟我去野狼沟", "Ta theo ngươi đến Dã Lang Câu.", {}, historical=True))

    def test_new_detectors_stay_silent_on_correct_lines(self):
        from translate import (detect_comparison_reversal, detect_follow_reversal, detect_pronoun_violation,
                               detect_subject_swap)
        child = {"s": "con", "o": "mẹ"}
        for zh, vi in (("娘，你的鸡呢", "Mẹ ơi, con gà của mẹ đâu?"), ("娘，求你别走", "Mẹ ơi, con xin mẹ đừng đi."),
                       ("娘，告诉你个好消息", "Mẹ ơi, con báo mẹ tin vui."), ("娘，谢谢你", "Mẹ, con cảm ơn mẹ.")):
            self.assertFalse(detect_subject_swap(zh, vi, child), zh)
        self.assertFalse(detect_subject_swap("哥，给你", "Anh, em đưa anh này.", {"s": "em", "o": "anh"}))
        mother = {"s": "mẹ", "o": "con"}
        self.assertFalse(detect_follow_reversal("你跟我走", "Con đi theo mẹ.", mother))
        self.assertFalse(detect_follow_reversal("跟我回家", "Con theo mẹ về nhà", mother))
        self.assertFalse(detect_follow_reversal("快跟我走", "Cháu theo bác đi mau", {"s": "bác", "o": "cháu"}))
        self.assertTrue(detect_follow_reversal("跟我去野狼沟", "Tôi theo ngài đến Dã Lang Câu.", {"s": "tôi", "o": ""}))
        self.assertFalse(detect_comparison_reversal("我看他不如我", "Tôi thấy hắn không bằng tôi."))
        self.assertFalse(detect_comparison_reversal("我说过，他比不上我", "Ta đã nói, hắn không bằng ta."))
        self.assertTrue(detect_comparison_reversal("筑基后期，力量却不如我", "Tôi ở Trúc Cơ hậu kỳ mà sức mạnh lại không bằng tôi."))
        for zh, vi in (("汝可知罪", "Ngươi có biết tội không?"), ("找死！", "Ngươi muốn chết!"), ("站住", "Ngươi đứng lại!"),
                       ("还敢狡辩", "Ngươi còn dám biện minh sao?"), ("给老娘滚出来干活", "Bà đây bảo ngươi ra làm việc!")):
            self.assertEqual(detect_pronoun_violation(zh, vi, {}, historical=True), "", zh)

    def test_authority_self_reference_is_not_deferential(self):
        row = line("本官亲自拿下你", "Bản quan sẽ tự tay bắt ngài.", discourse={"s": "tôi", "o": "ngài", "rel": "to_superior"})
        ok = line("本官亲自拿下你", "Bản quan sẽ tự tay bắt ngươi.", 2000, 4000,
                  discourse={"s": "bản quan", "o": "ngươi", "rel": "superior_to_inferior"})
        _, issues = run_checks([row, ok], TIEN_HIEP)
        self.assertIn(("discourse", "authority_deference"), codes(issues, 0))
        self.assertEqual([i.severity for i in issues if i.code == "authority_deference"], ["error"])
        self.assertNotIn(("discourse", "authority_deference"), codes(issues, 1))
        from translate import detect_comparison_reversal, detect_pronoun_violation
        for zh, vi in (("我不会放过", "Ta sẽ không tha cho ngươi."), ("我给过机会了", "Ta đã cho ngươi cơ hội rồi.")):
            self.assertEqual(detect_pronoun_violation(zh, vi, {}, historical=True), "", zh)
        self.assertFalse(detect_comparison_reversal("这天下谁能胜过我", "Ta tin thiên hạ này không ai hơn ta."))
        self.assertFalse(detect_comparison_reversal("他不如我", "Ta e rằng tên đó không bằng ta."))
        for zh, vi in (("陛下，本王有罪", "Bệ hạ, bản vương có tội."), ("大人说本官要见你", "Đại nhân nói muốn gặp ngài."),
                       ("日本官员来了", "Quan chức Nhật đến rồi, ngài.")):
            row = line(zh, vi, discourse={"s": "tôi", "o": "ngài", "rel": "to_superior"})
            _, issues = run_checks([row], TIEN_HIEP)
            self.assertNotIn(("discourse", "authority_deference"), codes(issues), zh)
        for zh, vi in (("我送了他一把刀", "Ta tặng ngươi một thanh đao."), ("我去救她", "Ta đi cứu ngươi."),
                       ("我给自己留了后路", "Ta đã để lại đường lui cho ngươi.")):
            self.assertTrue(detect_pronoun_violation(zh, vi, {}, historical=True), zh)

    def test_correct_translations_raise_no_errors(self):
        bible = {**TIEN_HIEP, "characters": [{"zh": "姬仓", "vi": "Cơ Thương"}]}
        rows = [
            line("姬仓已经是筑基后期", "Cơ Thương đã là Trúc Cơ hậu kỳ.", 0, 1800),
            line("一个不会骗人的朋友", "Một người bạn chẳng bao giờ lừa dối.", 2000, 4000),
            line("我这里没事了", "Bên ta không sao rồi.", 4000, 6000),
            line("活了一千多年", "Sống hơn một nghìn năm rồi.", 6000, 8000),
            line("我是安昌县令", "Ta là quan huyện An Xương.", 8000, 10000),
        ]
        _, issues = run_checks(rows, bible)
        self.assertEqual([i for i in issues if i.severity == "error"], [])
        self.assertNotIn(("translate", "term_not_followed"), codes(issues))

    def test_name_not_followed_and_refine_protected_edit(self):
        bible = {**TIEN_HIEP, "characters": [{"zh": "姬仓", "vi": "Cơ Thương"}]}
        rows = [line("姬仓来了", "Cơ Sảng đến rồi."),
                line("我有三块灵石", "Ta có ba khối linh thạch.", 2000, 4000, zh_corrected="我有五块灵石")]
        _, issues = run_checks(rows, bible)
        self.assertIn(("translate", "name_not_followed"), codes(issues, 0))
        self.assertIn(("refine", "protected_edit"), codes(issues, 1))

    def test_fusion_and_asr_checks(self):
        cues = [{"start_ms": 0, "end_ms": 2000, "text": "他的神识很强"}]
        asr_line = {"start_ms": 0, "end_ms": 2000, "zh": "他的身世很强", "vi": "Thân thế hắn rất mạnh."}
        _, issues = run_checks([asr_line], TIEN_HIEP, cues)
        self.assertNotIn(("fusion", "asr_over_ocr"), codes(issues))  # one char differs: still similar
        far = {"start_ms": 0, "end_ms": 2000, "zh": "今天天气好", "vi": "Hôm nay trời đẹp."}
        _, issues = run_checks([far], TIEN_HIEP, cues)
        self.assertIn(("fusion", "asr_over_ocr"), codes(issues))
        homophone = line("他的神识很强", "Thần thức hắn rất mạnh.", subtitle_asr=["他的身世很强"])
        _, issues = run_checks([homophone], TIEN_HIEP, cues)
        self.assertIn(("asr", "asr_homophone"), codes(issues))

    def test_summary_counts_by_stage(self):
        bible = {**TIEN_HIEP, "characters": [{"zh": "齐王", "vi": "Đích Vương"}]}
        _, issues = run_checks([line("你跟我走", "Cậu đi theo tôi.")], bible)
        summary = summarize(issues)
        self.assertEqual(summary["by_stage"]["bible"]["error"], 1)
        self.assertEqual(summary["by_stage"]["translate"]["error"], 1)


if __name__ == "__main__":
    unittest.main()
