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


class DialogueMeaningRegressionTests(unittest.TestCase):
    def test_impostor_direction(self):
        for zh, vi, expected in [
            ("我这个冒牌货立刻露馅", "Kẻ giả ta lộ ngay.", True),
            ("我这冒牌货会暴露", "Tên giả mạo tôi sẽ bị lộ.", True),
            ("我这冒牌货会暴露", "Kẻ mạo danh này của tôi sẽ bị lộ.", True),
            ("我这冒牌货会暴露", "Ta, kẻ mạo danh này, sẽ bị lộ.", False),
            ("我这个冒牌货立刻露馅", "Kẻ giả mạo như ta sẽ lộ.", False),
            ("我这个冒牌货立刻露馅", "Ta sẽ lộ tẩy.", False),
            ("那个冒充我的人", "Kẻ giả ta.", False),
        ]:
            issue = ("translate", "impostor_reversed")
            self.assertEqual(issue in codes(run_checks([line(zh, vi)], TIEN_HIEP)[1]), expected)

    def test_scrutiny_does_not_reverse_who_can_withstand_it(self):
        from cloud_dialogue_checks import IMPOSSIBILITY_NOTE, meaning_problems, group_problems
        for source, draft in [
            ("他的证词经不起推敲。", "Lời khai của hắn khó kiểm chứng."),
            ("这份账本经不住细查。", "Sổ này rất khó tra kỹ."),
            ("他的谎言经不起调查。", "Lời nói dối của hắn khó bị phát hiện."),
            ("这份账本经不住细查。", "Sổ này khó lòng kiểm tra kỹ."),
            ("假的经不起查验。", "Đồ giả khó mà bị nhìn thấu."),
            ("我的伪装经不起细查", "Lớp ngụy trang khó tra kỹ,"),
        ]:
            self.assertIn(IMPOSSIBILITY_NOTE, meaning_problems(source, draft, {}))
            self.assertIn(("translate", "impossibility_weakened"),
                          codes(run_checks([line(source, draft)], TIEN_HIEP)[1]))
        for source, vi in [
            ("此事经不起细查。", "Tra kỹ là lộ."),
            ("此事经不起细查。", "Không khó bị phát hiện."),
            ("此事经不起细查。", "Nếu bị kiểm tra kỹ thì khó lòng qua được."),
            ("此事经不起细查。", "Soi kỹ thì khó mà giấu được."),
            ("此事经不起细查。", "Không chịu nổi tra xét."),
            ("这不是经不起细查。", "Việc này khó tra kỹ."),
            ("这案子很难调查。", "Vụ này khó điều tra."),
            ("经不起考验吗？", "Khó kiểm tra sao?"),
        ]:
            self.assertNotIn(IMPOSSIBILITY_NOTE, meaning_problems(source, vi, {}))
        grouped = group_problems([line("账本经不起细查", ""), line("只能先走。", "")],
                                 0, 2, {0: ("Sổ khó kiểm tra,", []), 1: ("đành đi trước.", [])}, {})
        self.assertTrue(any(IMPOSSIBILITY_NOTE in note for note in grouped))

    def test_negative_existence_idiom_keeps_negation(self):
        source = "去吧！我家里没有粮食。"
        _, kept = run_checks([line(source, "Đi đi! Nhà ta làm gì có lương thực.")], TIEN_HIEP)
        _, dropped = run_checks([line(source, "Đi đi! Nhà ta có lương thực.")], TIEN_HIEP)
        self.assertNotIn(("translate", "negation_dropped"), codes(kept))
        self.assertIn(("translate", "negation_dropped"), codes(dropped))

    def test_cultivation_rank_modifies_one_group(self):
        source = "它抓住的元婴妖兽不止一个。"
        _, bad = run_checks([line(source, "Nó bắt Nguyên Anh lẫn yêu thú, không chỉ một.")], TIEN_HIEP)
        _, good = run_checks([line(source, "Nó bắt hơn một yêu thú cảnh giới Nguyên Anh.")], TIEN_HIEP)
        self.assertIn(("translate", "cultivation_group_split"), codes(bad))
        self.assertNotIn(("translate", "cultivation_group_split"), codes(good))
        _, coordinated = run_checks([line("金丹修士和妖兽来了。", "Tu sĩ Kim Đan và yêu thú đến rồi.")], TIEN_HIEP)
        self.assertNotIn(("translate", "cultivation_group_split"), codes(coordinated))

    def test_definite_inability_is_not_difficulty(self):
        from cloud_dialogue_checks import IMPOSSIBILITY_NOTE, meaning_problems
        from translate import impossibility_rendered_as_difficulty

        for zh, draft, fixed in [
            ("这艘船跑不掉。", "Con thuyền này khó thoát.", "Con thuyền này không thể thoát."),
            ("我们绝无胜算。", "Chúng ta chắc thua.", "Chúng ta không thể thắng."),
        ]:
            with self.subTest(zh=zh):
                self.assertIn(IMPOSSIBILITY_NOTE, meaning_problems(zh, draft, {}))
                self.assertNotIn(IMPOSSIBILITY_NOTE, meaning_problems(zh, fixed, {}))
        self.assertFalse(impossibility_rendered_as_difficulty("跑不掉吗？", "Khó thoát à?"))
        self.assertFalse(impossibility_rendered_as_difficulty("很难逃脱。", "Khó thoát lắm."))
        self.assertFalse(impossibility_rendered_as_difficulty("这不是不可能。", "Có lẽ sẽ được."))
        self.assertFalse(impossibility_rendered_as_difficulty("他可能逃不掉。", "Có lẽ hắn khó thoát."))
        self.assertFalse(impossibility_rendered_as_difficulty("他觉得逃不掉。", "Hắn cho rằng khó thoát."))
        self.assertFalse(impossibility_rendered_as_difficulty("他逃不掉，追兵快到了。", "Hắn không thoát được, quân truy đuổi sắp đến."))

    def test_possibility_is_not_a_certainty(self):
        source = "也可能被困一辈子。"
        _, bad = run_checks([line(source, "Sẽ mắc kẹt cả đời.")], TIEN_HIEP)
        _, good = run_checks([line(source, "Có khi sẽ mắc kẹt cả đời.")], TIEN_HIEP)
        self.assertIn(("translate", "possibility_stated_as_fact"), codes(bad))
        self.assertNotIn(("translate", "possibility_stated_as_fact"), codes(good))


class ReversedHierarchyTests(unittest.TestCase):
    """The register of the self word must fit the rank the Chinese names (属下 humble, 老夫 lordly)."""

    def issues(self, zh, vi, **extra):
        profile, found = run_checks([line(zh, vi, **extra)], TIEN_HIEP)
        return [i for i in found if i.code in ("self_register_inverted", "pair_self_register", "pair_self_inverted")]

    def test_a_subordinate_who_says_ta_is_flagged(self):
        found = self.issues("属下侥幸未死", "Ta may mắn chưa chết.")
        self.assertEqual([i.severity for i in found], ["error"])
        self.assertEqual(self.issues("属下侥幸未死", "Thuộc hạ may mắn chưa chết."), [])

    def test_a_superior_who_says_thuoc_ha_is_flagged(self):
        self.assertEqual([i.severity for i in self.issues("老夫喜欢大鱼", "Thuộc hạ thích cá lớn")], ["error"])
        self.assertEqual(self.issues("老夫喜欢大鱼", "Lão phu thích cá lớn"), [])

    def test_the_pair_of_the_bible_decides_when_the_line_says_nothing(self):
        bible = {**TIEN_HIEP, "characters": [{"zh": "二狗", "vi": "Nhị Cẩu"}, {"zh": "东家", "vi": "Đông Gia"}],
                 "relationships": [{"pair": "二狗 → 东家", "self_vi": "con", "other_vi": "đông gia"}]}
        _, found = run_checks([line("我准时来", "Ta đến đúng giờ.", speaker_guess="二狗>东家")], bible)
        self.assertIn("pair_self_register", {i.code for i in found})
        _, found = run_checks([line("我准时来", "Con đến đúng giờ.", speaker_guess="二狗>东家")], bible)
        self.assertNotIn("pair_self_register", {i.code for i in found})

    def test_a_bible_pair_that_calls_the_listener_elder_but_says_ta_is_an_error(self):
        bible = {**TIEN_HIEP, "relationships": [{"pair": "二狗 → 陈哥", "self_vi": "ta", "other_vi": "huynh"}]}
        _, found = run_checks([], bible)
        self.assertIn("pair_self_inverted", {i.code for i in found})

    def test_ordinary_chinese_and_vietnamese_words_are_not_a_register_clash(self):
        for zh, vi in (("我小的时候很调皮", "Hồi nhỏ ta rất nghịch."), ("他的属下来了", "Người của anh ta đến rồi."),
                       ("他是个小人", "Hắn là đồ hèn, ta ghét hắn."), ("他在下面等你", "Ta nghe người ta nói thế."),
                       ("你们的弟子很听话", "Học trò của ông ta rất nghe lời."), ("他的属下来了", "Thuộc hạ của hắn ta đến rồi."),
                       ("比我小的母老虎也子孙满堂", "Hổ cái nhỏ hơn ta cũng đầy con cháu.")):
            self.assertEqual(self.issues(zh, vi), [], zh)

    def test_a_humble_self_word_with_no_rank_word_in_the_chinese_is_flagged_for_a_speaker_check(self):
        def codes(zh, vi):
            _, found = run_checks([line(zh, vi)], TIEN_HIEP)
            return [i.code for i in found if i.code == "self_humble_unmarked"]
        self.assertEqual(codes("我已经凑齐4种", "Thuộc hạ đã gom đủ bốn loại."), ["self_humble_unmarked"])
        self.assertEqual(codes("属下已经凑齐4种", "Thuộc hạ đã gom đủ bốn loại."), [])      # the Chinese says it
        self.assertEqual(codes("他们都来了", "Các thuộc hạ của hắn đều đến rồi."), [])      # a noun, not the speaker
        self.assertEqual(codes("我已经凑齐4种", "Ta đã gom đủ bốn loại."), [])

    def test_a_real_clash_is_still_flagged_next_to_ordinary_words(self):
        found = self.issues("大人，属下来迟了", "Đại nhân, ta đến muộn rồi.")
        self.assertEqual([i.severity for i in found], ["error"])
        self.assertEqual([i.severity for i in self.issues("在下姓王", "Ta họ Vương.")], ["warn"])


class NumberTests(unittest.TestCase):
    def test_arabic_number_with_chinese_scale_before_an_adverb(self):
        from postcheck_rules import missing_numbers

        self.assertEqual(zh_numbers("30万几乎要抽空三郡劳力。"), {300000, 3})
        self.assertEqual(missing_numbers("30万几乎要抽空三郡劳力。", "Ba trăm nghìn người rút cạn sức lao động ba quận."), [])
        self.assertEqual(zh_numbers("2.5萬人"), {25000})

    def test_implicit_vietnamese_negation_preserves_scarcity_and_exhaustion(self):
        cases = [("仓库也没多少了。", "Trong kho còn ít."), ("没没有了。", "Hết rồi.")]
        for source, vi in cases:
            _, issues = run_checks([line(source, vi)], TIEN_HIEP)
            self.assertNotIn(("translate", "negation_dropped"), codes(issues))
        _, issues = run_checks([line("仓库也没多少了。", "Trong kho còn rất nhiều.")], TIEN_HIEP)
        self.assertIn(("translate", "negation_dropped"), codes(issues))

    def test_chinese_and_vietnamese_numbers(self):
        self.assertEqual(zh_numbers("九个人追着20多个筑基杀"), {9, 20})
        self.assertEqual(zh_numbers("三百二十五两银子"), {325})
        self.assertEqual(zh_numbers("十分厉害，万一出事"), set())
        self.assertEqual(vi_numbers("ba trăm hai mươi lăm lượng"), {325})
        self.assertIn("hai mươi mốt", spell_vi(21))
        self.assertIn("một nghìn", spell_vi(1000))

    def test_million_units_distinguish_a_missing_quantity_from_a_correct_translation(self):
        from postcheck_rules import missing_numbers

        self.assertEqual(vi_numbers("Dân số một triệu người"), {1_000_000})
        self.assertEqual(missing_numbers("大约一百万人", "Khoảng một triệu người."), [])
        self.assertEqual(missing_numbers("大约一百万人", "Khoảng hai triệu người."), [1_000_000])

    def test_thirty_minute_round_numbers(self):
        # 两 after an Arabic numeral is the tael unit; 一两七钱 is one tael seven qian.
        self.assertEqual(zh_numbers("一年接近3000两。"), {3000})
        self.assertEqual(zh_numbers("此后每年白银10两"), {10})
        self.assertNotIn(2, zh_numbers("一两七钱"))
        from postcheck_rules import missing_numbers
        # Approximate pairs: either bound or a vague word of the same magnitude.
        self.assertEqual(missing_numbers("还得再加一二十文。", "vẫn phải trả thêm mười mấy văn nữa."), [])
        self.assertEqual(missing_numbers("两三天", "vài ngày"), [])
        self.assertEqual(missing_numbers("一两万人", "một hai vạn người"), [])
        self.assertTrue(missing_numbers("一两万人", "mười mấy vạn người"))
        self.assertTrue(missing_numbers("20多岁结丹也不难。", "Mười mấy tuổi kết đan cũng chẳng khó."))
        self.assertEqual(missing_numbers("20多岁结丹也不难。", "Hơn hai mươi tuổi kết đan cũng chẳng khó."), [])
        # 数百 is 'hundreds': an exact figure in its place is wrong, 'hàng trăm' is right.
        for vi in ("Búa sắt nặng hàng trăm cân", "Búa nặng mấy trăm cân"):
            self.assertEqual(missing_numbers("数百斤的铁锤", vi), [])
        for vi in ("Búa nặng 300 cân", "Búa nặng 100 cân", "Búa nặng ba trăm cân", "Búa sắt rất nặng"):
            self.assertEqual(missing_numbers("数百斤的铁锤", vi), [100])
        self.assertEqual(missing_numbers("无数百姓流离失所", "Vô số dân chúng lưu lạc"), [])
        # Fixed expressions are not quantities.
        self.assertEqual(missing_numbers("十有八九是皇族。", "Tám chín phần là hoàng tộc."), [])
        self.assertEqual(missing_numbers("早该千刀万剐了", "Lẽ ra đã phải chặt thây từ lâu rồi."), [])
        from translate import quantity_note
        from translate import fix_approx_tens
        self.assertEqual(fix_approx_tens("20多岁结丹也不难。", "Mười mấy tuổi kết đan cũng chẳng khó."),
                         "Hơn hai mươi tuổi kết đan cũng chẳng khó.")
        for zh, vi in (("十多岁", "Mười mấy tuổi."), ("20多岁", "Hơn hai mươi tuổi."), ("25多岁", "mười mấy tuổi")):
            self.assertEqual(fix_approx_tens(zh, vi), vi)
        self.assertIn("20", quantity_note("20多岁结丹也不难。", "Mười mấy tuổi kết đan."))
        self.assertEqual(quantity_note("此后每年白银10两", "Mỗi năm 10 lượng bạc."), "")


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
        from translate import fix_register_mix
        swapped = line("娘你没有听见吗", "Mẹ ơi, con không nghe thấy sao?", discourse={"s": "con", "o": "mẹ", "rel": "child_to_mother"})
        right = line("娘你没有听见吗", "Mẹ ơi, mẹ không nghe thấy sao?", 2000, 4000,
                     discourse={"s": "con", "o": "mẹ", "rel": "child_to_mother"})
        _, issues = run_checks([swapped, right], TIEN_HIEP)
        self.assertIn(("translate", "subject_swapped"), codes(issues, 0))
        self.assertNotIn(("translate", "subject_swapped"), codes(issues, 1))
        # The translator retries on each of these, and keeps 'ta' with 'ngươi' when every retry fails.
        self.assertEqual(fix_register_mix("Tôi theo ngươi, ngươi nghe tôi."), "Ta theo ngươi, ngươi nghe ta.")
        _, issues = run_checks([line("跟我去野狼沟", "Tôi theo ngài đến Dã Lang Câu."),
                                line("跟我去野狼沟", "Theo ta đến Dã Lang Câu.", 2000, 4000)], TIEN_HIEP)
        self.assertIn(("translate", "follow_reversed"), codes(issues, 0))
        self.assertNotIn(("translate", "follow_reversed"), codes(issues, 1))

    def test_new_detectors_stay_silent_on_correct_lines(self):
        from translate import detect_follow_reversal, detect_subject_swap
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

    def test_authority_self_reference_is_not_deferential(self):
        row = line("本官亲自拿下你", "Bản quan sẽ tự tay bắt ngài.", discourse={"s": "tôi", "o": "ngài", "rel": "to_superior"})
        ok = line("本官亲自拿下你", "Bản quan sẽ tự tay bắt ngươi.", 2000, 4000,
                  discourse={"s": "bản quan", "o": "ngươi", "rel": "superior_to_inferior"})
        _, issues = run_checks([row, ok], TIEN_HIEP)
        self.assertIn(("discourse", "authority_deference"), codes(issues, 0))
        self.assertEqual([i.severity for i in issues if i.code == "authority_deference"], ["error"])
        self.assertNotIn(("discourse", "authority_deference"), codes(issues, 1))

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

    def test_thirty_minute_round_false_positives(self):
        # Lexicalized negation words, rhetorical negation and either/or are not dropped negations.
        for zh, vi in (("包子吃完就没了", "Ăn hết bánh bao là hết ngay."), ("颗也没少。", "Hạt nào cũng đủ."),
                       ("路子没错。", "Cách làm này đúng rồi."), ("却会没命。", "thì sẽ mất mạng ngay."),
                       ("真不要命了", "Thật là liều lĩnh quá."), ("此人深不可测。", "Kẻ này thật khó lường."),
                       ("别家最低也要三成", "Nhà khác ít nhất cũng lấy ba phần mười."), ("人妖有别", "Người và yêu khác nhau."),
                       ("他才不会起疑。", "Hắn làm sao nghi ngờ được."),
                       ("药材不是断在路上", "Linh dược hoặc là bị tắc trên đường"),
                       ("蛛儿，趁大姐还没回来走。", "Chu Nhi, đi trước khi đại tỷ trở về.")):
            _, issues = run_checks([line(zh, vi)], TIEN_HIEP)
            self.assertNotIn(("translate", "negation_dropped"), codes(issues), zh)
        _, issues = run_checks([line("伤没有搞好之前", "Trước khi vết thương lành hẳn.")], TIEN_HIEP)
        self.assertNotIn(("translate", "negation_dropped"), codes(issues))
        _, issues = run_checks([line("带6个汉子去打水", "Dẫn sáu người đi lấy nước.", zh_corrected="带六个汉子去打水")], TIEN_HIEP)
        self.assertNotIn(("refine", "protected_edit"), codes(issues))
        _, issues = run_checks([line("姑娘，你一直这样看我", "Cô nương, sao ngươi cứ nhìn ta?",
                                     discourse={"s": "ta", "o": "ngươi", "rel": "enemy"})], TIEN_HIEP)
        self.assertNotIn(("discourse", "vocative_conflict"), codes(issues))
        _, issues = run_checks([line("娘，你一直这样看我", "Mẹ, sao ngươi cứ nhìn ta?",
                                     discourse={"s": "ta", "o": "ngươi", "rel": "enemy"})], TIEN_HIEP)
        self.assertIn(("discourse", "vocative_conflict"), codes(issues))
        # A child calling 娘 cannot be the mother speaking.
        _, issues = run_checks([line("娘你已经数了十几遍", "Mẹ, con đã đếm hơn mười lần rồi.",
                                     discourse={"s": "mẹ", "o": "con", "rel": "mother_to_child"})], TIEN_HIEP)
        self.assertIn(("discourse", "vocative_role_inverted"), codes(issues))
        _, issues = run_checks([line("老娘今天不走了", "Hôm nay mẹ không đi nữa.",
                                     discourse={"s": "mẹ", "o": "con", "rel": "mother_to_child"})], TIEN_HIEP)
        self.assertNotIn(("discourse", "vocative_role_inverted"), codes(issues))
        mother = {"s": "mẹ", "o": "con", "rel": "mother_to_child"}
        _, issues = run_checks([line("娘就去请村里的陈婶给你量尺寸", "Con đi mời thím Trần trong làng đo cho con.",
                                     discourse=mother)], TIEN_HIEP)
        self.assertIn(("translate", "subject_swapped"), codes(issues))
        from translate import detect_kin_self_swap
        father = {"s": "cha", "o": "con", "rel": "father_to_child"}
        for zh, vi, disc in (("妈妈，你回来了", "Con về rồi à.", mother), ("爹爹，你别走", "Con đừng đi.", father),
                             ("爸爸你看", "Con nhìn này.", father), ("母亲大人请坐", "Con mời mẫu thân ngồi.", mother),
                             ("父亲大人", "Con chào phụ thân.", father)):
            self.assertFalse(detect_kin_self_swap(zh, vi, disc), zh)
        for zh, vi in (("娘娘驾到", "Con xin bái kiến nương nương."), ("娘们儿都过来", "Con gái đều qua đây."),
                       ("妈的，你给我滚", "Con mẹ nó, cút đi."),
                       ("娘就去请村里的陈婶给你量尺寸", "Mẹ đi mời thím Trần trong làng đo cho con."),
                       ("娘子，你来了", "Con đến rồi à."), ("娘你慢一点", "Con ơi, chậm thôi.")):
            _, issues = run_checks([line(zh, vi, discourse=mother)], TIEN_HIEP)
            self.assertNotIn(("translate", "subject_swapped"), codes(issues), zh)
        child = {"s": "con", "o": "mẹ", "rel": "child_to_mother"}
        _, issues = run_checks([line("娘你已经数了十几遍", "Con, mẹ đã đếm hơn mười lần rồi.", discourse=child)], TIEN_HIEP)
        self.assertIn(("translate", "vocative_flipped"), codes(issues))
        for zh, vi in (("娘你已经数了十几遍", "Mẹ ơi, mẹ đã đếm hơn mười lần rồi."),
                       ("娘先给你做一双新棉鞋", "Con, mẹ sẽ làm cho con một đôi giày mới.")):
            _, issues = run_checks([line(zh, vi, discourse=child)], TIEN_HIEP)
            self.assertNotIn(("translate", "vocative_flipped"), codes(issues), zh)
        _, issues = run_checks([line("娘你等着", "Mẹ, con đợi một chút.", discourse=child)], TIEN_HIEP)
        self.assertIn(("translate", "subject_swapped"), codes(issues))
        _, issues = run_checks([line("他不会来", "Hắn sẽ đến.")], TIEN_HIEP)
        self.assertIn(("translate", "negation_dropped"), codes(issues))
        # 他/她/它 sound alike: a gender repair is a warning, not a protected edit.
        _, issues = run_checks([line("我的神识就压不住他。", "Ta không áp chế nổi nàng.", zh_corrected="我的神识就压不住她。")],
                               TIEN_HIEP)
        self.assertNotIn(("refine", "protected_edit"), codes(issues))
        self.assertIn(("refine", "pronoun_gender_edit"), codes(issues))
        # A short Bible name at the edge of a longer word (有良 in 你有良知) is not that name.
        bible = {**TIEN_HIEP, "characters": [{"zh": "有良", "vi": "Hữu Lương"}, {"zh": "小满", "vi": "Tiểu Mãn"}]}
        _, issues = run_checks([line("你有良知", "Ngươi vẫn còn lương tâm."),
                                line("这小满来了", "Cái con bé đó đến rồi.", 2000, 4000)], bible)
        self.assertNotIn(("translate", "name_not_followed"), codes(issues, 0))
        self.assertIn(("translate", "name_not_followed"), codes(issues, 1))
        # Another character's name in place of the one spoken is an error.
        bible = {**TIEN_HIEP, "characters": [{"zh": "陈将军", "vi": "Trần tướng quân"}, {"zh": "夏明远", "vi": "Hạ Minh Viễn"}]}
        _, issues = run_checks([line("青州总兵夏明远是我大表哥", "Trần tướng quân ở Thanh Châu là biểu ca của ta.")], bible)
        self.assertEqual([i.severity for i in issues if i.code == "name_not_followed"], ["error"])
        places = {**TIEN_HIEP, "glossary": [{"zh": "青州", "vi": "Thanh Châu"}, {"zh": "三阳郡", "vi": "quận Tam Dương"}]}
        _, issues = run_checks([line("青州边境的陈将军", "Trần tướng quân ở biên giới quận Tam Dương.")], places)
        self.assertEqual([i.severity for i in issues if i.code == "term_not_followed"], ["error"])

    def test_ocr_stage_checks(self):
        import ocr_repair
        if ocr_repair._font() is None:
            self.skipTest("no CJK font for glyph similarity")
        # Look-alike misreads that form no word are repaired from what was heard; punctuation stays.
        self.assertEqual(ocr_repair.repair("林家一直靠东井吃永。", "林家一直靠东井吃水"),
                         ("林家一直靠东井吃水。", [("永", "水")]))
        self.assertEqual(ocr_repair.repair("虎山神点晴成功", "虎山神点睛成功")[0], "虎山神点睛成功")
        # A different-looking character (a name, or the ASR being wrong) is never replaced.
        for shown, heard in (("我是安昌县令", "我是安城县令"), ("县令一句话你便信", "县令一句话你别信"),
                             ("点火放铳", "点火放炮"), ("以前20两也买不到一亩", "以前二十两也买不到一亩")):
            self.assertEqual(ocr_repair.repair(shown, heard), (shown, []), shown)
        self.assertGreater(ocr_repair.glyph_similarity("己", "已"), 0.85)
        self.assertLess(ocr_repair.glyph_similarity("昌", "城"), 0.85)
        lines = [line("林家一直靠东井吃永", "Nhà họ Lâm dựa vào giếng đông.", 0, 2000, subtitle_primary="ocr",
                      subtitle_asr=["林家一直靠东井吃水"]),
                 line("我是安昌县令", "Ta là huyện lệnh An Xương.", 3000, 5000, subtitle_primary="ocr",
                      subtitle_asr=["我是安城县令"]),
                 line("剩下的灵药还没成熟", "Linh dược còn lại chưa chín.", 6000, 8000, subtitle_primary=None),
                 line("我眼花了", "Ta hoa mắt rồi.", 9000, 10000, subtitle_primary="ocr")]
        cues = [{"start_ms": 0, "end_ms": 2000, "text": "林家一直靠东井吃永", "confidence": 0.99, "samples": 6},
                {"start_ms": 3000, "end_ms": 5000, "text": "我是安昌县令", "confidence": 0.99, "samples": 6},
                {"start_ms": 9000, "end_ms": 10000, "text": "我眼花了", "confidence": 0.85, "samples": 3},
                {"start_ms": 20000, "end_ms": 40000, "text": "某某影视出品", "confidence": 0.99, "samples": 60}]
        _, issues = run_checks(lines, TIEN_HIEP, cues)
        self.assertIn(("ocr", "ocr_misread"), codes(issues, 0))
        self.assertIn(("ocr", "ocr_word_doubt"), codes(issues, 1))
        self.assertNotIn(("ocr", "ocr_misread"), codes(issues, 1))
        self.assertIn(("ocr", "ocr_missed"), codes(issues, 2))
        self.assertIn(("ocr", "ocr_low_confidence"), codes(issues, 3))
        film = [(i.code, i.evidence.get("text")) for i in issues if i.line == -1]
        self.assertIn(("ocr_static_text", "某某影视出品"), film)
        # A line spoken again and again (咳咳咳) is dialogue, not a watermark; unspoken repeats are.
        spoken = [line("咳咳咳", "Khụ khụ.", k * 100000, k * 100000 + 1000, subtitle_primary="ocr") for k in range(3)]
        coughs = [{"start_ms": k * 100000, "end_ms": k * 100000 + 1000, "text": "咳咳咳", "confidence": 0.99, "samples": 3}
                  for k in range(3)]
        marks = [{"start_ms": k * 100000 + 50000, "end_ms": k * 100000 + 51000, "text": "某某影视", "confidence": 0.99,
                  "samples": 3} for k in range(3)]
        _, issues = run_checks(spoken, TIEN_HIEP, coughs + marks)
        repeated = [i.evidence["text"] for i in issues if i.code == "ocr_repeated_text"]
        self.assertEqual(repeated, ["某某影视"])
        self.assertIn(("ocr_unspoken", "某某影视出品"), film)
        repaired = [line("我娘喝了多久的毒水", "Mẹ con uống nước độc bao lâu rồi?", subtitle_primary="ocr",
                         subtitle_asr=["我娘喝了多久的毒水"], ocr_repairs=[["永", "水"]])]
        _, issues = run_checks(repaired, TIEN_HIEP, cues[:1])
        self.assertIn(("ocr", "ocr_repaired"), codes(issues, 0))
        self.assertNotIn(("ocr", "ocr_misread"), codes(issues, 0))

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

    def test_compliance_role_reversed_is_error(self):
        bible = {
            **TIEN_HIEP,
            "characters": [{"zh": "家主", "vi": "Gia Chủ"}, {"zh": "护卫", "vi": "Hộ Vệ"}],
            "relationships": [
                {"pair": "家主 → 护卫", "self_vi": "ta", "other_vi": "ngươi"},
                {"pair": "护卫 → 家主", "self_vi": "thuộc hạ", "other_vi": "gia chủ"},
            ],
        }
        bad = line("是。", "Được.", speaker_guess="家主>护卫")
        _, issues = run_checks([bad], bible)
        self.assertIn(("discourse", "compliance_role_reversed"), codes(issues, 0))
        self.assertEqual([i.severity for i in issues if i.code == "compliance_role_reversed"], ["error"])
        good = line("是。", "Vâng.", speaker_guess="护卫>家主")
        _, good_issues = run_checks([good], bible)
        self.assertNotIn(("discourse", "compliance_role_reversed"), codes(good_issues, 0))

    def test_thay_mo_in_historical_warns_only_for_historical_profiles(self):
        xuyen_khong = {**TIEN_HIEP, "profile": {"id": "xuyen-khong"}}
        _, issues = run_checks([line("他是部落的巫。", "Hắn là thầy mo của bộ lạc.")], xuyen_khong)
        self.assertIn(("translate", "thay_mo_in_historical"), codes(issues, 0))

        _, ok_issues = run_checks([line("他是部落的巫。", "Hắn là Vu sư của bộ lạc.")], xuyen_khong)
        self.assertNotIn(("translate", "thay_mo_in_historical"), codes(ok_issues, 0))

        modern = {"setting": "modern", "profile": {"id": "hien-dai"}}
        _, mod_issues = run_checks([line("他是部落的巫。", "Hắn là thầy mo của bộ lạc.")], modern)
        self.assertNotIn(("translate", "thay_mo_in_historical"), codes(mod_issues, 0))


if __name__ == "__main__":
    unittest.main()
