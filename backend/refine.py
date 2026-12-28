"""Homophone checks and address rules for Chinese dialogue."""

from functools import lru_cache
import json
import re



HAN_CHAR = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF]")


# Changes to numbers, units, negations and person references require stronger evidence.
PROTECTED_HAN = frozenset("零〇一二三四五六七八九十百千万亿两半斤钱不没无未非勿莫别你我他她它您")
KINSHIP_TERMS = frozenset({"娘", "妈", "妈妈", "母亲", "爹", "爸", "父亲", "婶娘", "婶婶", "大伯", "大哥"})
INVALID_ADDRESSEE_PRONOUNS = frozenset({"ta", "tôi", "mình", "tao", "bà đây", "bà này", "lão nương"})
INVALID_SELF_PRONOUNS = frozenset({"ngài", "mày", "ngươi", "các người", "các ngươi"})


@lru_cache(maxsize=2048)
def _pinyin_set(char):
    from pypinyin import Style, pinyin

    readings = pinyin(char, style=Style.TONE3, heteronym=True, errors="ignore")
    return frozenset(readings[0]) if readings else frozenset()


@lru_cache(maxsize=2048)
def _pinyin_base_set(char):
    from pypinyin import Style, pinyin

    readings = pinyin(char, style=Style.NORMAL, heteronym=True, errors="ignore")
    return frozenset(readings[0]) if readings else frozenset()


def _fuzzy_syllable(syl):
    """Collapse common Mandarin ASR/auto-subtitle confusions (zh/z, n/l, in/ing, yu/lv)."""
    if syl in ("yu", "lv", "nv"):
        return "v"
    s = syl
    for src, dst in (("zh", "z"), ("ch", "c"), ("sh", "s")):
        if s.startswith(src):
            s = dst + s[2:]
            break
    if s.startswith("l"):
        s = "n" + s[1:]
    if s == "hu":
        s = "fu"
    for src, dst in (("ing", "in"), ("eng", "en"), ("ang", "an")):
        if s.endswith(src):
            s = s[:-3] + dst
            break
    return s


def _near_homophone_char(a, b):
    if a == b:
        return True
    pa, pb = _pinyin_base_set(a), _pinyin_base_set(b)
    if not pa or not pb:
        return False
    if pa.intersection(pb):
        return True
    return bool({_fuzzy_syllable(s) for s in pa}.intersection({_fuzzy_syllable(s) for s in pb}))


def is_near_homophone_phrase(wrong, right):
    """True if two >=3-char Han phrases share >=1 char and differ in 1-2 fuzzy-homophonous chars."""
    if not wrong or not right or wrong == right or len(wrong) != len(right) or len(wrong) < 3:
        return False
    if not all(HAN_CHAR.fullmatch(ch) for ch in wrong) or not all(HAN_CHAR.fullmatch(ch) for ch in right):
        return False
    diffs = [(a, b) for a, b in zip(wrong, right, strict=True) if a != b]
    if not (1 <= len(diffs) <= 2) or len(wrong) - len(diffs) < 1:
        return False
    return all(a not in PROTECTED_HAN and b not in PROTECTED_HAN and _near_homophone_char(a, b) for a, b in diffs)


def effective_zh(line):
    return line.get("zh_corrected") or line.get("zh_punctuated") or line["zh"]


@lru_cache(maxsize=1)
def _t2s_converter():
    try:
        from opencc import OpenCC
        return OpenCC("t2s")
    except Exception:
        return None


def _to_simplified(text):
    conv = _t2s_converter()
    return conv.convert(text) if conv is not None else text


def is_valid_homophone_edit(original_zh, corrected_zh):
    if not isinstance(corrected_zh, str) or len(original_zh) != len(corrected_zh):
        return False
    # Never accept Simplified <-> Traditional script flips as homophone repairs (e.g. 云仅 -> 雲僅).
    if _to_simplified(original_zh) == _to_simplified(corrected_zh):
        return False
    if _to_simplified(original_zh) == original_zh and _to_simplified(corrected_zh) != corrected_zh:
        return False
    differences = [(a, b) for a, b in zip(original_zh, corrected_zh, strict=True) if a != b]
    if not differences or len(differences) > 2:
        return False
    return all(
        HAN_CHAR.fullmatch(a) and HAN_CHAR.fullmatch(b)
        and a not in PROTECTED_HAN and b not in PROTECTED_HAN
        and _pinyin_set(a).intersection(_pinyin_set(b))
        for a, b in differences
    )


def extract_json_object(text):
    """Extract the first valid JSON object from an LLM response (handles markdown fences)."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            cleaned = cleaned[start:end + 1]
    return json.loads(cleaned)


GENERIC_ROLE_ONLY = frozenset({
    "先生", "老爷", "老太爷", "东家", "掌柜", "老掌柜", "县令", "县太爷", "县尊",
    "大姐", "二姐", "三姐", "四姐", "大哥", "二哥", "三哥", "四哥", "小弟", "小妹",
    "兄长", "兄弟", "师兄", "师姐", "师弟", "师妹", "师父", "师傅",
    "娘", "爹", "母亲", "父亲", "妈", "爸", "婶娘", "婶婶", "大伯", "叔", "伯",
    "将军", "参军", "队长", "总旗", "千户", "百户", "郎中", "大夫", "大人", "殿下",
    "皇上", "陛下", "皇子", "皇帝", "太子", "王爷", "太监", "衙役", "官兵",
    "大鹅", "小鹅", "老头", "老太", "村长", "族长", "宗主", "掌门", "长老",
    "夫人", "小姐", "公子", "娘娘", "大侠", "前辈", "晚辈", "恩公", "小兄弟", "大哥哥",
    "何方妖孽",
})


def is_named_character_candidate(zh):
    if not zh or len(zh) < 2 or len(zh) > 4:
        return False
    if zh in GENERIC_ROLE_ONLY or zh in KINSHIP_TERMS:
        return False
    if zh.endswith((
        "家", "族", "一族", "家族", "妖孽", "卫队", "国军", "大军", "护卫队", "商队", "军队", "兵团",
        "帮", "派", "宗", "教", "门", "营", "卫",
        "胖子", "瘦子", "矮子", "瞎子", "瘸子", "疯子", "傻子",
        "先生", "老爷", "老太爷", "掌柜", "东家", "县令", "队长", "总旗",
        "大姐", "二姐", "三姐", "大哥", "二哥", "三哥", "大伯", "大叔", "大婶", "大娘", "夫人",
        "师兄", "师姐", "师父", "师傅",
    )):
        return False
    return all(HAN_CHAR.fullmatch(ch) for ch in zh)


AUTHORITY_SELF_RE = re.compile(r"(?<![日根基书资版课剧原样账记一两几这那我你他她它们])"
                               r"(?:本官(?![员方司僚网])|本王(?![子朝国牌])|本座(?![位椅右])"
                               r"|本宫|本将(?:军|(?![心来要是会就欲]))|本帅(?![哥气])|本府(?![县城])|本县(?![城人])|本侯|本尊|朕|寡人)")
# Respect in the line itself: a turn that says 您 or bows to the listener is not part of a scolding run.
DEFERENCE_IN_LINE_RE = re.compile(r"您|大人|殿下|陛下|前辈|恩公|饶命|饶了|息怒|恕罪|降罪")
# Kinship or honorific last characters: 李大哥 / 王婶 / 张伯 are respectful forms of address, not bare names.
# 韩老 / 李公 / 张君 address an elder or a gentleman respectfully.
PARENT_VOCATIVE_RE = re.compile(r"^[\s\"'“‘「『]*(?:(娘亲|娘|妈妈|妈|母亲)|(爹爹|爹|爸爸|爸|父亲))(?=大人|[\s，,！!、。？?你您]|$)")


def parent_vocative_relation(line_zh):
    """child_to_mother / child_to_father when the line addresses a parent, else ''."""
    match = PARENT_VOCATIVE_RE.match(line_zh or "")
    if not match:
        return ""
    return "child_to_mother" if match.group(1) else "child_to_father"


