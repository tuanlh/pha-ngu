"""Film-wide consolidation of one name written several ways by speech-recognised subtitles."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import name_variants


def row(zh, asr=None):
    return {"start_ms": 0, "end_ms": 1000, "zh": zh, "subtitle_primary": "ocr", "subtitle_asr": [asr or zh]}


def film():
    lines = [row("安昌县的县太爷来了") for _ in range(7)]
    lines += [row("安昌县的人都在逃", "安城县的人都在逃") for _ in range(4)]   # audio hears the other spelling
    lines += [row("安城县出了大事", "安城县出了大事") for _ in range(3)]
    lines += [row("安平县百姓安居乐业")]                                         # one-off misspelling, rare
    lines += [row("还有丹药吗", "还有丹药吗") for _ in range(2)] + [row("这颗还真丹很贵") for _ in range(8)]
    return lines


BIBLE = {"glossary": [
    {"zh": "安昌县", "vi": "An Xương Huyện", "meaning": "the county town"},
    {"zh": "安城县", "vi": "An Thành Huyện", "meaning": "variant name for the county"},
    {"zh": "还真丹", "vi": "Hoàn Chân Đan", "meaning": "a pill"}]}


class NameVariantTests(unittest.TestCase):
    def test_one_character_variants_become_one_spelling(self):
        lines, merged = name_variants.consolidate(film(), BIBLE)
        # 安昌县 is the spelling the screen and the audio show most; the audio disagrees with the screen about
        # 安城县 in four lines. 安平县 is a rare one-off but 安平 is a dictionary word and the audio agrees with the
        # screen there, so it stays.
        self.assertEqual(merged, {"安城县": "安昌县"})
        texts = {line.get("zh_corrected") or line["zh"] for line in lines}
        self.assertFalse(any("安城县" in t for t in texts))
        self.assertTrue(any("安平县" in t for t in texts))
        repaired = [line for line in lines if line.get("name_variant_repairs")]
        self.assertEqual(len(repaired), 3)   # the three lines that showed 安城县
        self.assertTrue(all(r["name_variant_repairs"][0][1] == "安昌县" for r in repaired))

    def test_a_real_phrase_one_character_from_a_name_is_left_alone(self):
        lines, merged = name_variants.consolidate(film(), BIBLE)
        self.assertNotIn("还有丹", merged)
        self.assertTrue(any(line["zh"] == "还有丹药吗" and "zh_corrected" not in line for line in lines))

    def test_two_different_names_both_common_and_never_clashing_stay_apart(self):
        lines = [row("安昌县很大") for _ in range(8)] + [row("安城县很小") for _ in range(8)]
        bible = {"glossary": [{"zh": "安昌县", "vi": "A", "meaning": "county one"},
                              {"zh": "安城县", "vi": "B", "meaning": "county two"}]}
        _, merged = name_variants.consolidate(lines, bible)
        self.assertEqual(merged, {})

    def test_a_line_holding_both_spellings_names_two_things(self):
        lines = [row("玄影宗弟子来了") for _ in range(8)] + [row("玄幽宗弟子来了"), row("玄影宗和玄幽宗打仗")]
        bible = {"glossary": [{"zh": "玄影宗", "vi": "Huyền Ảnh Tông", "meaning": "a sect"}]}
        self.assertEqual(name_variants.consolidate(lines, bible)[1], {})
        self.assertEqual(name_variants.consolidate(lines[:-1], bible)[1], {"玄幽宗": "玄影宗"})

    def test_people_are_not_touched(self):
        lines = [row("司马义来了") for _ in range(8)] + [row("司马刚来了")]
        bible = {"glossary": [{"zh": "司马义", "vi": "Tư Mã Nghĩa", "meaning": "person"}]}
        _, merged = name_variants.consolidate(lines, bible)
        self.assertEqual(merged, {})



class NameReviewTests(unittest.TestCase):
    """The cloud review of near-identical names (cloud_translate.review_names), with a scripted model."""

    class Model:
        model = "scripted"

        def __init__(self, answer):
            self.answer, self.prompts = answer, []

        def chat(self, system, user, **kwargs):
            import json
            self.prompts.append((user, kwargs))
            return json.dumps(self.answer(user) if callable(self.answer) else self.answer, ensure_ascii=False), False

    @staticmethod
    def review(model, lines, bible, series=None):
        import tempfile
        import cloud_translate
        with tempfile.TemporaryDirectory() as folder:
            return cloud_translate.review_names(model, lines, bible, series or {}, Path(folder) / "translation.json")

    def lines(self):
        # Neither spelling is ever contradicted by the audio, so the counting rule alone would leave them apart.
        return [row("安昌县很大") for _ in range(7)] + [row("安城县很热闹") for _ in range(6)]

    def bible(self):
        return {"summary": "A county story.", "glossary": [{"zh": "安昌县", "vi": "An Xương", "meaning": "county"},
                                                          {"zh": "安城县", "vi": "An Thành", "meaning": "county"}]}

    def test_the_model_joins_spellings_it_is_sure_are_one_name(self):
        model = self.Model({"groups": [{"id": 1, "canonical": "安昌县", "variants": ["安城县"], "confidence": "high", "reason": "x"}]})
        mapping, unsure = self.review(model, self.lines(), self.bible())
        self.assertEqual(mapping, {"安城县": "安昌县"})
        self.assertEqual(unsure, [])
        user, kwargs = model.prompts[0]
        self.assertEqual(kwargs.get("reasoning"), "low")
        self.assertIn("安昌县", user)
        self.assertIn('"screen": 7', user)

    def test_the_model_can_keep_two_real_places_apart(self):
        model = self.Model({"groups": [{"id": 1, "canonical": "", "variants": [], "confidence": "high", "reason": "two towns"}]})
        self.assertEqual(self.review(model, self.lines(), self.bible())[0], {})

    def test_a_name_settled_by_an_earlier_film_is_a_hint_even_when_this_film_never_writes_it(self):
        series = {"安昌县": {"vi": "An Xương", "source": "auto"}}
        lines = [row("安城县很热闹") for _ in range(8)]
        bible = {"summary": "", "glossary": [{"zh": "安城县", "vi": "An Thành", "meaning": "county"}]}
        model = self.Model({"groups": [{"id": 1, "canonical": "安昌县", "variants": ["安城县"], "confidence": "high", "reason": "series"}]})
        mapping, _ = self.review(model, lines, bible, series)
        self.assertEqual(mapping, {"安城县": "安昌县"})
        self.assertIn("An Xương", model.prompts[0][0])

    def test_a_name_the_viewer_chose_is_always_the_canonical_one(self):
        series = {"安城县": {"vi": "An Thành", "source": "user"}}
        model = self.Model({"groups": [{"id": 1, "canonical": "安昌县", "variants": ["安城县"], "confidence": "high", "reason": "x"}]})
        mapping, _ = self.review(model, self.lines(), self.bible(), series)
        self.assertEqual(mapping, {"安昌县": "安城县"})

    def test_an_unsure_model_falls_back_to_the_counting_rule_and_flags_the_group(self):
        model = self.Model({"groups": [{"id": 1, "canonical": "安昌县", "variants": ["安城县"], "confidence": "low", "reason": "?"}]})
        mapping, unsure = self.review(model, self.lines(), self.bible())
        self.assertEqual(mapping, {})            # the rule finds no contradiction between screen and audio
        self.assertEqual(unsure, [["安城县", "安昌县"]])
        lines = film()
        model = self.Model({"groups": [{"id": 1, "canonical": "安城县", "variants": ["安昌县"], "confidence": "low", "reason": "?"}]})
        mapping, _ = self.review(model, lines, BIBLE)
        self.assertEqual(mapping.get("安城县"), "安昌县")   # the rule saw four lines where the audio disagrees

    def test_a_model_that_fails_leaves_the_rule_in_charge(self):
        class Broken(self.Model):
            def chat(self, system, user, **kwargs):
                return "not json", False
        mapping, _ = self.review(Broken({}), film(), BIBLE)
        self.assertEqual(mapping.get("安城县"), "安昌县")

    def test_a_line_that_holds_both_spellings_blocks_the_join(self):
        lines = self.lines() + [row("安昌县和安城县不是一个地方")]
        model = self.Model({"groups": [{"id": 1, "canonical": "安昌县", "variants": ["安城县"], "confidence": "high", "reason": "x"}]})
        self.assertEqual(self.review(model, lines, self.bible())[0], {})

    def test_a_group_the_model_is_unsure_of_merges_only_what_the_counting_rule_merges(self):
        lines = [row("安昌县很大") for _ in range(10)] + [row("安昌县很大", "安城县很大") for _ in range(3)]
        lines += [row("安平县很小") for _ in range(6)]
        bible = {"glossary": [{"zh": n, "vi": n, "meaning": "county"} for n in ("安昌县", "安城县", "安平县")]}
        for answer in ({"groups": [{"id": 1, "canonical": "安昌县", "variants": ["安城县", "安平县"], "confidence": "low"}]},
                       {"groups": {"a": 1}}, {"groups": []}):
            mapping, _ = self.review(self.Model(answer), lines, bible)
            self.assertEqual(mapping, {"安城县": "安昌县"}, answer)   # 安平县 is a place of its own

    def test_the_fallback_keeps_two_unrelated_names_apart(self):
        lines = [row("青云山门很大") for _ in range(8)] + [row("青风山门很小") for _ in range(8)]
        lines += [row("青云玄门来人")] + [row("青风玄门来人")]
        bible = {"glossary": [{"zh": n, "vi": n, "meaning": "sect"} for n in ("青云山门", "青风山门")]}
        for answer in ("not json", {"groups": []}, {"groups": [{"id": 1, "canonical": "青云山门",
                                                                  "variants": ["青风山门"], "confidence": "low"}]}):
            mapping, _ = self.review(self.Model(answer), lines, bible)
            self.assertEqual(mapping, {"青云玄门": "青云山门", "青风玄门": "青风山门"}, answer)

    def test_a_malformed_answer_never_crashes_the_run(self):
        for group in ({"id": 1, "canonical": ["安昌县"], "variants": ["安城县"], "confidence": "high"},
                      {"id": 1, "canonical": "安昌县", "variants": 5, "confidence": "high"},
                      {"id": 1, "canonical": "安昌县", "variants": [["安城县"]], "keep": 5, "confidence": "high"},
                      {"id": "x", "confidence": "high"}, "text", None):
            mapping, _ = self.review(self.Model({"groups": [group]}), film(), BIBLE)
            self.assertIsInstance(mapping, dict)
        for answer in ([1], "garbage", {"groups": "x"}, 7):
            mapping, _ = self.review(self.Model(answer), film(), BIBLE)
            self.assertEqual(mapping.get("安城县"), "安昌县")   # the counting rule still repairs the film

    def test_the_answer_is_cached_next_to_the_output(self):
        import tempfile
        import cloud_translate
        model = self.Model({"groups": [{"id": 1, "canonical": "安昌县", "variants": ["安城县"], "confidence": "high", "reason": "x"}]})
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "translation.json"
            cloud_translate.review_names(model, self.lines(), self.bible(), {}, output)
            cloud_translate.review_names(model, self.lines(), self.bible(), {}, output)
        self.assertEqual(len(model.prompts), 1)


if __name__ == "__main__":
    unittest.main()
