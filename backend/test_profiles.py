"""Tests for Hán-Việt readings, genre profiles, deterministic bible names and the series glossary."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import hanviet
import profiles
import series_glossary
from profiles import compose_name, detect_profile_id, load_profile, profile_for_bible, resolve_profile_id
from refine import finalize_bible_names


class HanVietTests(unittest.TestCase):
    def test_contextual_pinyin_selects_polyphone_reading(self):
        self.assertEqual(hanviet.transliterate("长老"), "Trưởng Lão")
        self.assertEqual(hanviet.transliterate("长生"), "Trường Sinh")
        self.assertEqual(hanviet.transliterate("音乐"), "Âm Nhạc")
        self.assertEqual(hanviet.transliterate("行者"), "Hành Giả")

    def test_simplified_characters_and_name_preferences(self):
        self.assertEqual(hanviet.transliterate("齐"), "Tề")
        self.assertEqual(hanviet.transliterate("司马义"), "Tư Mã Nghĩa")
        self.assertEqual(hanviet.transliterate("元婴"), "Nguyên Anh")

    def test_modern_tone_placement(self):
        self.assertEqual(hanviet.transliterate("火"), "Hỏa")
        self.assertEqual(hanviet.transliterate("水"), "Thủy")
        self.assertEqual(hanviet.modern_tone("quả"), "quả")

    def test_name_validation_flags_wrong_reading_only(self):
        self.assertEqual(hanviet.name_mismatches("齐王殿下", "Đích Vương Điện Hạ")[0]["zh"], "齐")
        self.assertEqual(hanviet.name_mismatches("齐王殿下", "Tề Vương Điện Hạ"), [])
        self.assertEqual(hanviet.name_mismatches("火灵草", "Hoả Linh Thảo"), [])
        # A descriptive rendering is not syllable-aligned and cannot be judged character by character.
        self.assertEqual(hanviet.name_mismatches("齐王殿下", "điện hạ"), [])

    def test_unknown_characters_return_empty(self):
        self.assertEqual(hanviet.transliterate("abc"), "")
        self.assertEqual(hanviet.transliterate(""), "")


class ProfileTests(unittest.TestCase):
    def test_inheritance_merges_terms_titles_and_rules(self):
        xianxia = load_profile("tien-hiep")
        self.assertEqual(xianxia.chain, ("tien-hiep", "co-trang", "base"))
        self.assertIsNotNone(xianxia.term("灵根"))
        self.assertIsNotNone(xianxia.term("知府"))
        self.assertIsNotNone(xianxia.term("葫芦"))
        self.assertIn("cậu", xianxia.forbidden_pronouns)
        self.assertTrue(xianxia.historical)
        self.assertFalse(load_profile("hien-dai").historical)
        # Child entries override the parent entry with the same key (山 is Sơn in tiên hiệp, núi elsewhere).
        self.assertEqual(next(p for p in xianxia.place_types if p["zh"] == "山")["style"], "hanviet")
        self.assertEqual(next(p for p in load_profile("co-trang").place_types if p["zh"] == "山")["style"], "native")

    def test_terms_respect_context_blocks_and_longest_match(self):
        xianxia = load_profile("tien-hiep")
        self.assertEqual([zh for zh, _, _ in xianxia.terms_in("石碑上刻了五行字")], [])
        self.assertEqual([zh for zh, _, _ in xianxia.terms_in("我还在炼气期")], ["炼气期"])

    def test_legacy_value_and_auto_detection(self):
        self.assertEqual(resolve_profile_id("historical"), "tien-hiep")
        self.assertEqual(profile_for_bible({"profile": "historical-v1"}).id, "tien-hiep")
        self.assertEqual(profile_for_bible({"setting": "historical"}).id, "co-trang")
        self.assertEqual(profile_for_bible(None).id, "base")
        self.assertEqual(detect_profile_id("筑基修士 金丹 灵根 将军"), "tien-hiep")
        self.assertEqual(detect_profile_id("将军 大人 殿下 县令"), "co-trang")
        self.assertEqual(detect_profile_id("今天天气不错"), "base")
        with self.assertRaises(ValueError):
            resolve_profile_id("kiem-hiep")

    def test_fingerprint_changes_with_profile_data(self):
        load_profile.cache_clear()
        before = load_profile("tien-hiep").fingerprint
        original = profiles._read

        def patched(profile_id):
            data = original(profile_id)
            if profile_id == "tien-hiep":
                data = {**data, "terms": data["terms"] + [{"zh": "测试", "vi": "thử"}]}
            return data

        with mock.patch.object(profiles, "_read", patched):
            load_profile.cache_clear()
            self.assertNotEqual(load_profile("tien-hiep").fingerprint, before)
        load_profile.cache_clear()

    def test_every_profile_file_loads(self):
        for profile_id in profiles.PROFILE_IDS:
            with self.subTest(profile_id=profile_id):
                self.assertTrue(load_profile(profile_id).label)


class NamingTests(unittest.TestCase):
    def test_profile_vocabulary_is_not_renamed_as_a_person(self):
        from refine import finalize_bible_names
        bible = {"characters": [{"zh": "金蟾", "vi": "Kim Thiềm", "gender": "M", "role": "spirit"},
                                {"zh": "小满", "vi": ""}], "glossary": []}
        done = finalize_bible_names(bible, load_profile("co-trang"))
        toad, girl = done["characters"]
        self.assertEqual((toad["vi"], toad["vi_source"], toad["role"]), ("cóc vàng", "profile", "spirit"))
        self.assertEqual(girl["vi"], "Tiểu Mãn")
        # The person's own spelling from the user or the series is never overridden.
        kept = finalize_bible_names({"characters": [{"zh": "金蟾", "vi": "Kim Thiềm", "vi_source": "user"}]},
                                    load_profile("co-trang"))
        self.assertEqual(kept["characters"][0]["vi"], "Kim Thiềm")

    def test_titles_are_split_and_ordered_vietnamese_style(self):
        xianxia = load_profile("tien-hiep")
        self.assertEqual(compose_name("齐王殿下", xianxia), "Tề vương điện hạ")
        self.assertEqual(compose_name("陈将军", xianxia), "Trần tướng quân")
        self.assertEqual(compose_name("邢队长", xianxia), "đội trưởng Hình")
        self.assertEqual(compose_name("李长老", xianxia), "Lý trưởng lão")
        self.assertEqual(compose_name("司马公子", xianxia), "Tư Mã công tử")

    def test_places_follow_profile_style(self):
        self.assertEqual(compose_name("青云山", load_profile("tien-hiep"), "term"), "Thanh Vân Sơn")
        self.assertEqual(compose_name("青云山", load_profile("co-trang"), "term"), "núi Thanh Vân")
        self.assertEqual(compose_name("梅岭村", load_profile("co-trang"), "term"), "làng Mai Lĩnh")

    def test_ordinary_terms_are_left_to_the_translator(self):
        xianxia = load_profile("tien-hiep")
        self.assertEqual(compose_name("玉佩", xianxia, "term"), "")
        self.assertEqual(compose_name("镇国军", xianxia, "term"), "")
        self.assertEqual(compose_name("火灵草", xianxia, "term"), "Hỏa Linh Thảo")

    def test_finalize_fills_and_replaces_invalid_names_but_keeps_user_names(self):
        bible = {
            "characters": [
                {"zh": "齐王殿下", "vi": "Đích Vương Điện Hạ"},
                {"zh": "姬仓", "vi": ""},
                {"zh": "邢队长"},
                {"zh": "林小满", "vi": "Lâm Tiểu Mạn", "vi_source": "user"},
            ],
            "glossary": [{"zh": "筑基", "meaning": "stage"}, {"zh": "血魄丹"}, {"zh": "玉佩"}],
        }
        result = finalize_bible_names(bible, load_profile("tien-hiep"))
        names = {item["zh"]: item for item in result["characters"]}
        self.assertEqual(names["齐王殿下"]["vi"], "Tề vương điện hạ")
        self.assertEqual(names["齐王殿下"]["vi_rejected"], "Đích Vương Điện Hạ")
        self.assertEqual(names["姬仓"]["vi"], "Cơ Thương")
        self.assertEqual(names["邢队长"]["vi"], "đội trưởng Hình")
        self.assertEqual(names["林小满"]["vi"], "Lâm Tiểu Mạn")
        terms = {item["zh"]: item.get("vi", "") for item in result["glossary"]}
        # 玉佩 is an ordinary noun with no profile entry: the community VietPhrase table fills it.
        self.assertEqual(terms, {"筑基": "Trúc Cơ", "血魄丹": "Huyết Phách Đan", "玉佩": "ngọc bội"})
        self.assertEqual({item["zh"]: item.get("vi_source") for item in result["glossary"]}["玉佩"], "vietphrase")
        # A profile title beats VietPhrase's everyday sense (参军 = tham quân, not "tòng quân").
        titled = finalize_bible_names({"glossary": [{"zh": "参军"}, {"zh": "储物袋"}]}, load_profile("co-trang"))
        self.assertEqual([item["vi"] for item in titled["glossary"]], ["tham quân", "túi trữ vật"])
        import vietphrase
        self.assertEqual(vietphrase.lookup("不存在的词语"), "")
        # A one-character core before a place word is an ordinary word; 州 names read Hán-Việt order.
        places = finalize_bible_names({"glossary": [{"zh": "京城"}, {"zh": "青州"}, {"zh": "皇城"}]}, load_profile("tien-hiep"))
        self.assertEqual([item["vi"] for item in places["glossary"]], ["kinh thành", "Thanh Châu", "hoàng thành"])
        from profiles import compose_name
        profile = load_profile("xuyen-khong")
        # A person is never a mountain; a grade before a title is not a surname; 师傅 is a title.
        self.assertEqual([compose_name(zh, profile, "person") for zh in ("王虎山", "大掌柜", "老掌柜", "王师傅", "陈将军")],
                         ["Vương Hổ Sơn", "đại chưởng quầy", "lão chưởng quầy", "Vương sư phụ", "Trần tướng quân"])
        # An administrative place listed among the characters is still a place.
        self.assertEqual(compose_name("青城县", load_profile("tien-hiep"), "person"), "huyện Thanh Thành")
        tien_hiep = load_profile("tien-hiep")
        self.assertEqual([compose_name(zh, tien_hiep, "term") for zh in ("闻弦境", "迎风刀法", "镇魔司", "凡境")],
                         ["Văn Huyền Cảnh", "Nghênh Phong Đao Pháp", "Trấn Ma Tư", ""])
        import hanviet
        self.assertEqual(hanviet.name_mismatches("阿贵", "A Quý"), [])
        self.assertTrue(hanviet.name_mismatches("阿贵", "A Quế"))

    def test_historical_terms_and_confusions_present(self):
        co_trang = load_profile("co-trang")
        self.assertTrue(co_trang.version.startswith("co-trang@2"))
        terms = {item["zh"]: item["vi"] for item in co_trang.terms}
        for zh, expected in (("育婴馆", "dục anh đường"), ("摊派", "phụ thu"), ("矿脉", "mạch khoáng"), ("作坊", "công phường"), ("高姓大名", "cao tính đại danh")):
            self.assertEqual(terms.get(zh), expected)
        self.assertIn(("界石", "届时"), co_trang.confusions)
        self.assertIn(("逐张", "逐章"), co_trang.confusions)
        tien_hiep = load_profile("tien-hiep")
        self.assertIn(("炼气", "炼天"), tien_hiep.confusions)


class SeriesGlossaryTests(unittest.TestCase):
    def test_series_key_strips_episode_and_format_tags(self):
        first = series_glossary.series_key("Phần 1 - Tập 1 - Tạo Hóa Linh Hồ - Phàm Nhân_1080p.mp4")
        second = series_glossary.series_key("Phần 2 - Tập 3 - Tạo Hóa Linh Hồ - Phàm Nhân_720p.mkv")
        self.assertEqual(first, second)
        self.assertEqual(series_glossary.series_key("某剧 第12集"), series_glossary.series_key("某剧 第3集"))
        self.assertNotEqual(first, series_glossary.series_key("Another Show - Tập 1"))
        self.assertEqual(series_glossary.series_key("Truyện Thử P1T2"), series_glossary.series_key("Truyện Thử P2T1"))

    def test_record_apply_and_user_override_priority(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"DUB_SERIES_DIR": tmp}):
            key = series_glossary.series_key("Phần 1 - Tập 1 - Truyện Thử")
            episode_one = {"characters": [{"zh": "姬仓", "vi": "Cơ Thương", "vi_source": "hanviet"},
                                          {"zh": "某人", "vi": "Ai Đó", "vi_source": "llm"}],
                           "glossary": [{"zh": "血魄丹", "vi": "Huyết Phách Đan", "vi_source": "hanviet"}]}
            series_glossary.record(key, episode_one, "姬仓 姬仓 某人 某人 血魄丹 血魄丹", episode="T1")
            entries = series_glossary.load(key)
            self.assertEqual(set(entries), {"姬仓", "血魄丹"})  # LLM-only names are not shared
            # Episode two: the bible missed 血魄丹 and spelled 姬仓 differently; the series layer wins.
            episode_two = {"characters": [{"zh": "姬仓", "vi": "Cơ Sảng", "vi_source": "llm"}], "glossary": []}
            applied = series_glossary.apply(episode_two, entries, "姬仓来了 血魄丹")
            self.assertEqual(applied["characters"][0]["vi"], "Cơ Thương")
            self.assertEqual(applied["glossary"][0]["vi"], "Huyết Phách Đan")
            # An automatic series name never replaces the genre profile's vocabulary.
            vocab = {"characters": [{"zh": "血魄丹", "vi": "huyết phách đan", "vi_source": "profile"}], "glossary": []}
            self.assertEqual(series_glossary.apply(vocab, entries, "血魄丹")["characters"][0]["vi"], "huyết phách đan")
            # A user override beats everything.
            Path(tmp, Path(series_glossary._path(key, ".overrides")).name).write_text(
                '{"姬仓": "Cơ Thương Nhi"}', encoding="utf-8")
            applied = series_glossary.apply(episode_two, series_glossary.load(key), "姬仓")
            self.assertEqual(applied["characters"][0]["vi"], "Cơ Thương Nhi")
            self.assertEqual(applied["characters"][0]["vi_source"], "user")

    def test_historical_profiles_include_two_layer_shaman_terms(self):
        for pid in ("co-trang", "xuyen-khong", "tien-hiep"):
            prof = load_profile(pid)
            self.assertEqual(prof.term("大巫")["vi"], "Đại Vu")
            self.assertEqual(prof.term("巫师")["vi"], "Vu sư")
            self.assertEqual(prof.term("巫医")["vi"], "Vu y")
            self.assertEqual(prof.term("巫术")["vi"], "vu thuật")
        self.assertTrue(load_profile("co-trang").version.startswith("co-trang@2"))


if __name__ == "__main__":
    unittest.main()
