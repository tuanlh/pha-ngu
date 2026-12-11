import unittest

from tts_text import prepare_text


class PrepareTextTests(unittest.TestCase):
    def test_hesitation_inside_a_line_is_a_comma_and_a_trailing_one_is_a_full_stop(self):
        self.assertEqual(prepare_text("Ta cứ nghĩ… khí linh còn đó."), "Ta cứ nghĩ, khí linh còn đó.")
        self.assertEqual(prepare_text("Ta cứ nghĩ... khí linh còn đó"), "Ta cứ nghĩ, khí linh còn đó")
        self.assertEqual(prepare_text("Ta cứ nghĩ..."), "Ta cứ nghĩ.")
        self.assertEqual(prepare_text("…Ta không biết"), "Ta không biết")
        self.assertEqual(prepare_text("Thật sao…?"), "Thật sao?")

    def test_quotes_and_dashes_do_not_cut_a_phrase_in_two(self):
        self.assertEqual(prepare_text('Phim “Tam Quốc” rất hay'), "Phim Tam Quốc rất hay")
        self.assertEqual(prepare_text("— Đi thôi!!"), "Đi thôi!")
        self.assertEqual(prepare_text("Hán-Việt - đúng thế"), "Hán-Việt, đúng thế")

    def test_repeated_marks_collapse_and_a_question_wins(self):
        self.assertEqual(prepare_text("Thật sao?!"), "Thật sao?")
        self.assertEqual(prepare_text("Đừng!!!"), "Đừng!")
        self.assertEqual(prepare_text("Ừ ,được , đi thôi"), "Ừ, được, đi thôi")

    def test_a_question_without_a_mark_gets_one_only_for_clear_question_endings(self):
        self.assertEqual(prepare_text("Thế à"), "Thế à?")
        self.assertEqual(prepare_text("Ngươi đúng là thế phải không"), "Ngươi đúng là thế phải không?")
        self.assertEqual(prepare_text("Ta không biết gì"), "Ta không biết gì")
        self.assertEqual(prepare_text("Nuôi thêm ít ngày"), "Nuôi thêm ít ngày")
        self.assertEqual(prepare_text("Thế à."), "Thế à.")

    def test_a_long_run_on_line_gets_one_comma_before_a_clause_word(self):
        line = "Ta đã chờ ngươi rất lâu nhưng ngươi vẫn không chịu đến gặp ta"
        self.assertEqual(prepare_text(line), "Ta đã chờ ngươi rất lâu, nhưng ngươi vẫn không chịu đến gặp ta")
        self.assertEqual(prepare_text(line + "."), "Ta đã chờ ngươi rất lâu, nhưng ngươi vẫn không chịu đến gặp ta.")
        self.assertEqual(prepare_text("Ta chờ lâu nhưng ngươi không đến"), "Ta chờ lâu nhưng ngươi không đến")
        self.assertEqual(prepare_text("Ngươi vì sao lại đến đây gặp ta hôm nay"), "Ngươi vì sao lại đến đây gặp ta hôm nay")
        self.assertEqual(prepare_text("Chưởng của Tướng Quân Hùng dù vậy cũng chưa đánh trúng cháu"),
                         "Chưởng của Tướng Quân Hùng dù vậy cũng chưa đánh trúng cháu")

    def test_no_comma_is_added_when_the_slot_has_no_room(self):
        line = "Ta đã chờ ngươi rất lâu nhưng ngươi vẫn không chịu đến gặp ta"
        self.assertEqual(prepare_text(line, 2000), line)
        self.assertIn(", nhưng", prepare_text(line, 4000))
        self.assertIn(", nhưng", prepare_text(line, None))

    def test_a_line_that_already_has_punctuation_is_left_alone(self):
        line = "Ta đã chờ ngươi, nhưng ngươi vẫn không chịu đến gặp ta."
        self.assertEqual(prepare_text(line), line)

    def test_trailing_comma_and_spaced_ellipsis_are_normalised(self):
        self.assertEqual(prepare_text("Em yêu anh,"), "Em yêu anh.")
        self.assertEqual(prepare_text("Sợ lắm. . . thật"), "Sợ lắm, thật")
        self.assertEqual(prepare_text("Sợ lắm. . ."), "Sợ lắm.")

    def test_a_zero_length_slot_has_no_room_for_a_pause(self):
        line = "Ta đã chờ ngươi rất lâu nhưng ngươi vẫn không chịu đến gặp ta"
        self.assertEqual(prepare_text(line, 0), line)

    def test_unknown_bracket_tags_are_dropped_with_their_text(self):
        self.assertEqual(prepare_text("Anh nói [vỗ tay] rằng tôi sẽ đến"), "Anh nói rằng tôi sẽ đến")

    def test_only_known_non_verbal_cues_survive(self):
        self.assertEqual(prepare_text("Chuyện này [thở dài] thôi vậy."), "Chuyện này [thở dài] thôi vậy.")
        self.assertEqual(prepare_text("Ông [M] ấy"), "Ông ấy")

    def test_words_are_never_changed_and_empty_input_is_safe(self):
        for line in ("Trần huynh, các huynh đi khắp Tam Dương Quận", "Ba mươi bốn đứa, cuối cùng loại chín phần."):
            self.assertEqual(prepare_text(line), line)
        self.assertEqual(prepare_text(""), "")
        self.assertEqual(prepare_text("   "), "")
        self.assertEqual(prepare_text(None), "")


if __name__ == "__main__":
    unittest.main()
