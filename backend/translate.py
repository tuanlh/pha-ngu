"""Chinese to Vietnamese dialogue rules and checks shared by the cloud translator and the post-check.

run() is the Translate stage entry point; it hands the work to cloud_translate.py."""

import os
import re

from refine import parent_vocative_relation
from subtitle_timeline import _syllables


HAN = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF]")


SURNAME_MAP = {
    "司马": "Tư Mã", "欧阳": "Âu Dương", "诸葛": "Gia Cát", "上官": "Thượng Quan",
    "东方": "Đông Phương", "慕容": "Mộ Dung", "公孙": "Công Tôn", "皇甫": "Hoàng Phủ",
    "周": "Chu", "林": "Lâm", "陈": "Trần", "王": "Vương", "李": "Lý",
    "张": "Trương", "赵": "Triệu", "刘": "Lưu", "田": "Điền", "吴": "Ngô",
    "杨": "Dương", "黄": "Hoàng", "孙": "Tôn", "沈": "Thẩm", "许": "Hứa",
    "姬": "Cơ", "邢": "Hình",
}


SCENE_GAP_MS = 5000


def normalize_dialogue(lines):
    """Keep refine's homophone corrections and drop a correction that equals the raw text."""
    result = []
    for line in lines:
        normalized = dict(line)
        if normalized.get("zh_corrected") == line["zh"]:
            normalized.pop("zh_corrected", None)
        result.append(normalized)
    return result


def mandarin(line):
    return line.get("zh_corrected") or line.get("zh_punctuated") or line["zh"]


ASCII_WORD_RE = re.compile(r"\b[A-Za-z]{3,}\b")
NON_VIETNAMESE_PINYIN_RE = re.compile(r"^(?:sh|zh|[fjwz])|[fjwz]")
PINYIN_SAFE_LOANWORDS = frozenset({
    "wolfram", "carbon", "cacbon", "video", "meter", "gram", "kilogram", "metro",
    "oxide", "ammonia", "acid", "kali", "natri", "canxi", "magie", "titan", "niken",
    "sao", "nhung", "trong", "khong", "chung", "nguoi", "duoc", "cung", "nhieu",
    "thanh", "phong", "hoang", "chinh", "trung", "quoc", "binh", "minh", "linh",
    "long", "thang", "nhanh", "manh", "gianh", "lanh", "xanh", "canh", "danh",
    "hanh", "khanh", "sanh", "tinh", "kinh", "dinh", "ninh", "sinh", "vinh",
    "xinh", "dong", "cong", "hong", "mong", "nong", "rong", "song", "tong",
    "vong", "xong", "bung", "dung", "hung", "khung", "lung", "mung", "nung",
    "rung", "sung", "tung", "vung", "xung", "bang", "cang", "dang", "gang",
    "hang", "khang", "lang", "mang", "nang", "pang", "quang", "rang", "sang",
    "tang", "trang", "vang", "xang", "bich", "dich", "hich", "kich", "lich",
    "mich", "nich", "rich", "sich", "tich", "thich", "vich", "xich",
})


def detect_pinyin_leaks(source_zh, vi_text):
    """Detect Mandarin Pinyin leaked into Vietnamese output:
    1) Concatenated 2-3 syllable Pinyin tokens (e.g. 'Jizhen', 'Yaya', 'Xiaoman', 'Liuxi').
    2) Capitalized 1-syllable Pinyin tokens impossible in Vietnamese orthography (f/j/w/z/sh-, e.g. 'Shun', 'Zhou', 'Feng')
       or 'A <Pinyin>' matching '阿<char>' in source (e.g. 'A Shun' for 阿顺).
    """
    if not source_zh or not vi_text:
        return []
    han_chars = [ch for ch in source_zh if HAN.fullmatch(ch)]
    if not han_chars:
        return []
    try:
        from pypinyin import lazy_pinyin
        syls = lazy_pinyin("".join(han_chars))
    except Exception:
        return []
    if len(syls) != len(han_chars):
        return []
    pinyin_to_zh = {}
    for span in (2, 3):
        for i in range(0, len(han_chars) - span + 1):
            token = "".join(syls[i:i + span]).lower()
            if token.isalpha() and len(token) >= 4 and token not in pinyin_to_zh:
                pinyin_to_zh[token] = "".join(han_chars[i:i + span])
    single_to_zh = {}
    a_prefix_to_zh = {}
    for i, (ch, syl) in enumerate(zip(han_chars, syls)):
        low_s = syl.lower()
        if low_s.isalpha() and len(low_s) >= 3 and low_s not in single_to_zh:
            single_to_zh[low_s] = ch
        if i > 0 and han_chars[i - 1] == "阿" and low_s.isalpha() and len(low_s) >= 3:
            a_prefix_to_zh[low_s] = "阿" + ch
    leaks = []
    seen = set()
    for match in ASCII_WORD_RE.finditer(vi_text):
        word = match.group(0)
        low = word.lower()
        if low in PINYIN_SAFE_LOANWORDS or low in seen:
            continue
        if len(word) >= 4 and low in pinyin_to_zh and (word[0].isupper() or len(word) >= 5):
            seen.add(low)
            leaks.append((word, pinyin_to_zh[low]))
            continue
        if word[0].isupper():
            before = vi_text[:match.start()]
            if low in a_prefix_to_zh and re.search(r"(?:^|\s)A\s+$", before):
                seen.add(low)
                leaks.append((word, a_prefix_to_zh[low]))
                continue
            if low in single_to_zh and NON_VIETNAMESE_PINYIN_RE.search(low):
                seen.add(low)
                leaks.append((word, single_to_zh[low]))
    return leaks


RHETORICAL_BUSHI_RE = re.compile(r"(?:是不是|岂不是|莫不是|若不是|要不是|可不是|哪不是|还不都是|不就是|不会是|难道不是)")
POTENTIAL_NEGATION_RE = re.compile(r"[㐀-鿿]不下去")
VI_NEGATION_RE = re.compile(
    r"\b(?:không|chẳng|chả|chưa|đừng|chớ|nào phải|đâu phải|nào có|đâu có|làm gì có|vô|phi|bất|khỏi|miễn|thiếu|mất|ngoại trừ|trừ khi|chỉ là)\b",
    re.IGNORECASE,
)


def question_rendered_as_statement(source, vi):
    """Detect lost interrogative form when Chinese grammar also supports the question mark."""
    source = source.rstrip()
    question_mark = source.endswith(("?", "？"))
    body = source.rstrip("?？ ")
    if not question_mark or not vi or body.endswith(("好吗", "行吗", "可以吗")):
        return False
    return bool(re.search(r"(?:吗|麼|么)$|有没有|是不是|能不能|要不要|可不可以|多少|哪(?:儿|里|位|个|一)|何时", body)
                and not re.search(r"[?？]|\b(?:ai|gì|nào|sao|đâu|mấy|bao\s+(?:giờ|nhiêu)|hay)\b"
                                  r"|\b(?:không|à|ư|hả|chứ|chăng|nhỉ)[.!…\s]*$", vi, re.I))


ENGLISH_LEAK_RE = re.compile(r"\b(?:realm|cultivation|cultivator|hehe+|tch|stage)\b", re.IGNORECASE)


def detect_english_leaks(vi_text):
    """Detect English prompt/glossary/chat words leaked into Vietnamese dialogue."""
    if not vi_text:
        return []
    return list(dict.fromkeys(m.group(0) for m in ENGLISH_LEAK_RE.finditer(vi_text)))


VI_PLAIN_SYLLABLE = re.compile(r"(?:ngh|ng|nh|ch|gh|gi|kh|ph|th|tr|qu|[bcdghklmnprstvx])?[aeiouy]{1,3}(?:ch|nh|ng|[cmnpt])?")


VI_LOAN_WORDS = frozenset(
    "carbon cacbon natri clorua silic dioxit wolfram vonfram hecta hydrocarbon polyvinyl chloride "
    "wifi virus vitamin internet online video email laser".split())


def detect_foreign_words(vi_text):
    """Words that cannot be Vietnamese: four or more plain letters that do not form one syllable
    ('Lifting soil', 'garrison'). Loan words stay, and so does a capitalized name inside a Vietnamese line."""
    words = re.findall(r"[^\W\d_]+", vi_text or "")
    vietnamese = any(not word.isascii() for word in words)
    return list(dict.fromkeys(
        word for word in words
        if len(word) >= 4 and word.isascii() and (word.islower() or not vietnamese)
        and word.lower() not in VI_LOAN_WORDS and not VI_PLAIN_SYLLABLE.fullmatch(word.lower())))


def numeric_line(source):
    """A subtitle that is only a number needs no model; a thousands comma would be read out as a decimal."""
    if not any(ch.isdigit() for ch in source or "") or any(ch.isalpha() for ch in source):
        return ""
    text = re.sub(r"(?<=\d)[,，](?=\d{3}(?!\d))", "", source)
    return text.translate(str.maketrans("。？！，", ".?!,")).strip()


# A declarative "has never done X" can be over-compressed into "X is forbidden".
# Look for experiential 过 after a common action, not lexical 过 in 过问/超过/反应过来.
EXPERIENTIAL_NEGATION_RE = re.compile(
    r"(?:从未|未曾|不曾|没(?:有)?(?:来|去|进|出|离开|到|见|遇见|听说|做|用|试|吃|喝|读|说|买|拿|接待|发生|经历)过(?!来|去))"
)
CHINESE_PROHIBITION_RE = re.compile(r"(?:别|不要|不许|不准|禁止|不得)")
VI_PROHIBITION_RE = re.compile(r"\b(?:cấm|đừng|chớ|không được|không cho phép)\b", re.I)
VI_PAST_EXPERIENCE_RE = re.compile(r"\b(?:chưa|từng|bao giờ|trước giờ|xưa nay|cho đến nay)\b", re.I)


def experiential_negation_reversed(source, vi):
    """Separate a claim about past events from a command banning an action."""
    return bool(
        EXPERIENTIAL_NEGATION_RE.search(source or "")
        and not CHINESE_PROHIBITION_RE.search(source or "")
        and VI_PROHIBITION_RE.search(vi or "")
        and not VI_PAST_EXPERIENCE_RE.search(vi or "")
    )


AMBUSH_ZH_RE = re.compile(r"(?:劫杀|截杀|伏杀|埋伏截杀)")
VI_KILL_RE = re.compile(r"\b(?:giết|sát hại|hạ sát|giết chết)\b", re.I)
VI_AMBUSH_RE = re.compile(
    r"\b(?:phục kích|mai phục|chặn(?: đường| đánh)?|chặn giết|đón đường|tập kích|đánh úp|"
    r"cướp giết|ám sát|mưu|hòng|định|nhằm|toan|suýt|truy sát)\b", re.I
)


def ambush_reduced_to_killing(source, vi):
    """A bare killing loses the ambush and may assert a death the speaker never reported."""
    return bool(
        AMBUSH_ZH_RE.search(source or "")
        and VI_KILL_RE.search(vi or "")
        and not VI_AMBUSH_RE.search(vi or "")
    )


CULTIVATION_RANKS = {"炼气": "luyện khí", "练气": "luyện khí", "筑基": "trúc cơ", "金丹": "kim đan",
                     "元婴": "nguyên anh", "化神": "hóa thần", "炼虚": "luyện hư", "合体": "hợp thể", "大乘": "đại thừa"}
CULTIVATION_GROUPS = {"修士": "tu sĩ", "修者": "tu giả", "强者": "cường giả", "妖兽": "yêu thú",
                      "妖族": "yêu tộc", "海族": "hải tộc", "蛟龙": "giao long", "魔修": "ma tu", "弟子": "đệ tử"}
CULTIVATION_GROUP_RE = re.compile(rf"({'|'.join(CULTIVATION_RANKS)})(?:期|境)?({'|'.join(CULTIVATION_GROUPS)})")
ZH_STANDALONE_POSSIBILITY_RE = re.compile(r"^\s*(?:也|仍|还|就|则|才|更)?(?:很|极)?(?:可能|也许|或许)(?!性)")
VI_POSSIBILITY_RE = re.compile(r"\b(?:có thể|có khi|có lẽ|có khả năng|khả năng|có nguy cơ|e|sợ rằng|"
                               r"chưa chắc|biết đâu|chẳng chắc|lỡ|rủi|nhỡ|nguy cơ|họa chăng|chắc gì|hẳn|may ra)\b", re.I)


def cultivation_group_split(source, vi):
    """Detect a cultivation rank and its people rendered as two coordinated groups."""
    for rank, people in CULTIVATION_GROUP_RE.findall(source or ""):
        rank_vi, people_vi = CULTIVATION_RANKS[rank], CULTIVATION_GROUPS[people]
        if re.search(rf"\b{rank_vi}\s+(?:lẫn|và|cùng)\s+{people_vi}\b", vi or "", re.I):
            return True
    return False


def possibility_stated_as_fact(source, vi):
    """Flag an explicit modal at the head of a declarative subtitle without Vietnamese uncertainty."""
    return bool(ZH_STANDALONE_POSSIBILITY_RE.match(source or "") and not re.search(r"[？?吗]", source)
                and vi and not VI_POSSIBILITY_RE.search(vi))


ZH_IMPOSSIBILITY_RE = re.compile(
    r"(?:绝无(?:胜算|可能|机会)|绝不可能|不可能|[逃走跑冲闯飞]不出|[逃跑]不掉)"
)
VI_WEAK_IMPOSSIBILITY_RE = re.compile(
    r"\b(?:khó\s+(?:mà\s+)?(?:thoát|chạy|ra|thắng|có cơ hội)|chắc\s+(?:thua|sẽ thua))\b", re.I
)
ZH_QUALIFIES_IMPOSSIBILITY_RE = re.compile(
    r"[，,。！？?；;吗]|可能|也许|或许|大概|恐怕|怕是|未必|不一定|说|认为|觉得|以为|难道"
)


ZH_FAILS_SCRUTINY = re.compile(
    r"(?<!不是)(?<!并非)(?:经|禁)不(?:起|住)(?:细查|详查|查验|审查|调查|核查|推敲|检验|考验)"
)
VI_DIFFICULT_TO_INSPECT = re.compile(
    r"\b(?<!không )(?<!chẳng )(?<!đâu )khó\s+(?:(?:mà|lòng)\s+)?(?:bị\s+)?"
    r"(?:tra|điều tra|kiểm (?:tra|chứng|nghiệm)|phát hiện|nhìn thấu|vạch trần|"
    r"xác minh|xem xét|soi xét|rà soát|thẩm tra|thử thách)\b", re.I
)


def impostor_reversed(source, vi):
    """First-person apposition identifies the impostor, not the target."""
    return bool(re.search(r"我(?:这|那)(?:个|名)?(?:冒牌货|冒牌者|假货|冒充者|假冒者)", source or "")
                and re.search(r"\b(?:kẻ|người|tên|đứa|thằng|gã)\s+(?:giả(?: mạo| làm)?|mạo danh|đóng giả)"
                              r"\s+(?:(?:này\s+)?của\s+)?(?:ta|tôi|mình|bản quan|bổn quan|trẫm|tại hạ)\b",
                              vi or "", re.I))


def impossibility_rendered_as_difficulty(source, vi):
    """Catch a definite inability softened to difficulty or a probable outcome."""
    source = (source or "").strip().rstrip("。！!")
    # Failing scrutiny is the opposite of being difficult to inspect.
    if (ZH_FAILS_SCRUTINY.search(source) and not re.search(r"[？?吗]", source)
            and VI_DIFFICULT_TO_INSPECT.search(vi or "")):
        return True
    marker = ZH_IMPOSSIBILITY_RE.search(source)
    return bool(marker
                and not source[:marker.start()].endswith(("并非", "不是"))
                and not ZH_QUALIFIES_IMPOSSIBILITY_RE.search(source[:marker.start()] + source[marker.end():])
                and VI_WEAK_IMPOSSIBILITY_RE.search(vi or "")
                and not re.search(r"\b(?:chắc chắn|không thể|không tài nào|chẳng thể|vô phương|"
                                  r"(?:không|chẳng) có (?:cửa|cơ hội)|"
                                  r"(?:không|chẳng)\s+\w+\s+(?:nổi|được))\b", vi, re.I))


def detect_dropped_negation(source_zh, vi_text):
    """Detect high-confidence negation loss in a declarative clause."""
    if source_zh and re.fullmatch(r"(?:我|臣|属下|小人|草民)?不是不敢[。.!！]*", source_zh.strip()):
        return False
    # A direct claim of daring reverses 不敢. Avoid questions, double negatives
    # and idioms like "nào dám" that already express a refusal.
    if (source_zh and vi_text and re.search(r"^(?:属下|小人|草民|奴才|卑职|我|臣)?(?:也|再)?不敢[。.!！]*$", source_zh.strip())
            and re.fullmatch(r"(?:thuộc hạ|thảo dân|hạ thần|nô tài|tiểu nhân|ta|tôi|thần|con)?\s*(?:cũng\s+)?dám[.!]*",
                             vi_text.strip(), re.I)):
        return True
    if not source_zh or not vi_text or ("不是" not in source_zh and not POTENTIAL_NEGATION_RE.search(source_zh)):
        return False
    if "?" in source_zh or "？" in source_zh or RHETORICAL_BUSHI_RE.search(source_zh):
        return False
    # 不是A就是B "either A or B" (often split over two subtitle lines) → "hoặc (là) A".
    if re.search(r"\bhoặc\b", vi_text, re.IGNORECASE):
        return False
    return not bool(VI_NEGATION_RE.search(vi_text))


# "bạn" is also the noun "friend" (người bạn, kết bạn, bạn bè); only the pronoun use is forbidden.
FORBIDDEN_PRONOUN_EXCEPTIONS = {
    "bạn": (r"(?<!người )(?<!kết )(?<!làm )(?<!những )(?<!các )(?<!là )", r"(?!\s+(?:bè|đồng|học|đời|tù|cũ|thân))"),
}


def forbidden_pronoun_pattern(word):
    before, after = FORBIDDEN_PRONOUN_EXCEPTIONS.get(word, ("", ""))
    return before + rf"\b{re.escape(word)}\b" + after


FOLLOW_ME_RE = re.compile(r"(?:^|[，,！!。])\s*(?:快|都|你们?)?(?:跟|随)(?:着)?我(?:去|走|来|回|上|进|出|到)")
COMPARATIVE_SELF = re.compile(r"(?:不如|胜过|强过|弱于|比不上)我(?:们)?(?:[，。！？、,.!?]|$)")
# "Tôi … không bằng tôi" with nothing else as subject: no third person and no speech/perception verb before it.
VI_SELF_COMPARED = re.compile(
    r"^\s*(tôi|ta)\b(?:(?!\b(?:hắn|nó|y|họ|người|kẻ|ai|tên|gã|thằng|con|đó|kia|ấy|anh ta|cô ta|thấy|nói|bảo|nghĩ|biết|xem|tin|e|sợ|đoán)\b).)*?"
    r"\b(?:bằng|hơn|như)\s+(tôi|ta)\b", re.IGNORECASE)
# Verbs whose subject is the unstated speaker: 求你 / 谢谢你 / 告诉你 / 给你 … ("con xin mẹ" is right).
SPEAKER_ACTS_ON_YOU = re.compile(r"(?:求|谢谢?|告诉|给|拜托|恳请|劝|请|帮|陪|问|叫|让|带|教|送|还|跟|替|向|对|喊)(?:求)?你")
# The self pronoun as the subject of a clause, not a classifier ("con gà"): it is followed by a verb word.
VI_SUBJECT_VERB = r"(?:không|chưa|chẳng|chả|có|đã|sẽ|đang|vẫn|cũng|lại|còn|mới|vừa|định|muốn|phải|nghe|thấy|biết|cứ|hãy|đợi|chờ|yên tâm|nghỉ)\b"


def detect_subject_swap(source_zh, vi_text, discourse=None):
    """'娘你没有听见吗' → 'Mẹ ơi, con không nghe thấy sao?': after calling the listener, the line makes the
    speaker the subject although the Chinese has 你 and no 我."""
    disc = discourse or {}
    self_pro, other_pro = (disc.get("s") or "").strip().lower(), (disc.get("o") or "").strip().lower()
    if not (source_zh and vi_text and self_pro and other_pro and self_pro != other_pro):
        return False
    if not any(p in source_zh for p in ("你", "您")) or any(p in source_zh for p in ("我", "咱", "俺")):
        return False
    if SPEAKER_ACTS_ON_YOU.search(source_zh):
        return False
    pattern = rf"^\W*{re.escape(other_pro)}(?:\s+ơi)?\W+{re.escape(self_pro)}\s+{VI_SUBJECT_VERB}"
    return bool(re.search(pattern, vi_text.lower()))


# Kin words a parent or elder uses for themself (娘就去… = "mother will go …").
KIN_SELF_WORDS = {"mẹ": ("娘", "妈", "母亲"), "cha": ("爹", "爸", "父亲"), "bố": ("爹", "爸", "父亲"),
                  "ông": ("爷爷",), "bà": ("奶奶",)}


def detect_kin_self_swap(source_zh, vi_text, discourse=None):
    """'娘就去请陈婶给你量尺寸' → 'Con đi mời …': the parent names themself as subject, but the line makes the
    listener ('con') the one who acts."""
    disc = discourse or {}
    self_pro, other_pro = (disc.get("s") or "").strip().lower(), (disc.get("o") or "").strip().lower()
    words = KIN_SELF_WORDS.get(self_pro)
    if not (source_zh and vi_text and words and other_pro and other_pro != self_pro):
        return False
    source = re.sub(r"^[\s\"'“‘「『]+", "", source_zh)
    word = next((w for w in words if source.startswith(w)), "")
    rest = source[len(word):len(word) + 1]
    # 娘，… / 娘你… is a vocative; 娘子 or 娘家 is another word.
    if (not word or not rest or rest in "，,！!、。？?你您子亲家娘们的妈爹爸" or parent_vocative_relation(source)
            or source[len(word):len(word) + 2] == "大人"):
        return False
    low = vi_text.lower()
    return bool(re.match(rf"^\W*{re.escape(other_pro)}\b(?![\s,]*ơi)", low)
                and not re.search(rf"\b{re.escape(self_pro)}\b", low))


def detect_vocative_flip(source_zh, vi_text, discourse=None):
    """'娘你已经数了十几遍' → 'Con, mẹ đã đếm …': the line calls the listener by the speaker's own word."""
    disc = discourse or {}
    self_pro, other_pro = (disc.get("s") or "").strip().lower(), (disc.get("o") or "").strip().lower()
    if not (source_zh and vi_text and self_pro and other_pro and self_pro != other_pro):
        return False
    if not parent_vocative_relation(source_zh):
        return False
    return bool(re.match(r"^\W*" + re.escape(self_pro) + r"(?:\s+ơi)?\s*[,!]", vi_text.lower()))


def detect_follow_reversal(source_zh, vi_text, discourse=None):
    """'跟我去X' ordered the listener to follow; 'Tôi theo ngươi đến X' turns it around.

    The leading pronoun counts as the speaker only when it is the speaker's pronoun for this turn
    (tôi/ta when unknown) and not the listener's ('Con đi theo mẹ' from a mother is right)."""
    if not (source_zh and vi_text and FOLLOW_ME_RE.search(source_zh)):
        return False
    disc = discourse or {}
    self_pro, other_pro = (disc.get("s") or "").strip().lower(), (disc.get("o") or "").strip().lower()
    speakers = {self_pro} if self_pro else {"tôi", "ta"}
    speakers.discard(other_pro)
    match = re.match(r"^\W*(\w+(?:\s+\w+)?)\s+(?:sẽ\s+|đi\s+)?(?:theo|đi theo)\b", vi_text.lower())
    if not match:
        return False
    lead = match.group(1)
    return lead in speakers or lead.split()[0] in speakers


def fix_approx_tens(source_zh, vi_text):
    """Last resort after retries: X多 with X a round ten of 20 or more ('20多岁') is 'more than X', never
    'mười mấy' (ten-odd), which the model tends to write. The first 'mười mấy' becomes 'hơn hai mươi'."""
    from postcheck_rules import missing_numbers, spell_vi
    match = re.search(r"(\d+)多", source_zh or "")
    if not match or "mười mấy" not in (vi_text or "").lower():
        return vi_text
    value = int(match.group(1))
    if value < 20 or value % 10 or value not in missing_numbers(source_zh, vi_text):
        return vi_text
    spelled = next(iter(sorted(spell_vi(value), key=len)))
    return re.sub(r"(?i)mười mấy", lambda m: ("H" if m.group(0)[0].isupper() else "h") + "ơn " + spelled,
                  vi_text, count=1)


def fix_register_mix(vi_text):
    """Last resort after retries: 'tôi' beside 'ngươi' becomes the classical 'ta'."""
    if not (re.search(r"\btôi\b", vi_text, re.IGNORECASE) and re.search(r"\bngươi\b", vi_text, re.IGNORECASE)):
        return vi_text
    return re.sub(r"\b([Tt])ôi\b", lambda m: "Ta" if m.group(1) == "T" else "ta", vi_text)


TITLE_SUFFIXES = ("殿下", "陛下", "大人", "娘娘", "将军", "队长", "师傅", "姑娘", "前辈")
REGION_MARKS = "卫县州府郡"
# Titles and kinship words that follow a surname but are said to anyone: 大人 does not name 王大人.
GENERIC_ADDRESS = frozenset(TITLE_SUFFIXES) | frozenset(
    "大哥 大姐 大嫂 大叔 大伯 大爷 大娘 大妈 大婶 大师 师兄 师姐 师弟 师妹 师叔 师伯 公子 小姐 先生 夫人 老爷 "
    "少爷 太爷 掌柜 县令 知府 太守 道长 道友 长老 宗主 门主 帮主 总管 管家 都尉 统领 教头 总旗 兄弟 老弟 老哥 "
    "哥哥 姐姐 弟弟 妹妹 叔叔 婶婶 婶子 伯伯 爷爷 奶奶 老头 老汉 老人 老师 医生 老板 经理 主任".split())


def _place_forms(zh):
    """The term, and the bare place name of a post or unit named after it (绥德卫总旗 is also said as 绥德)."""
    return [zh, zh[:2]] if len(zh) >= 3 and zh[2] in REGION_MARKS else [zh]


# The kind of place or rank a term ends with; dialogue often drops it (闻弦境 is also said as 闻弦).
CATEGORY_MARKS = "境界城山宗门派阁殿谷峰村镇岛"


def _term_forms(zh):
    """How dialogue says a glossary term: as written, its place name (_place_forms), or without its kind."""
    forms = _place_forms(zh)
    if len(zh) >= 3 and zh[-1] in CATEGORY_MARKS:
        forms.append(zh[:-1])
    return forms


def _name_forms(zh):
    """The ways dialogue says a character: the full name, the given name alone, the name without its title
    and the place a post is named after."""
    forms = _place_forms(zh)
    # 赵老财 is "rich old Zhao": an epithet after the surname (老财, 老三) is a common word, not a given name.
    if len(zh) == 3 and zh[:1] in SURNAME_MAP and zh[1:] not in GENERIC_ADDRESS and zh[1] != "老":
        forms.append(zh[1:])
    if zh.endswith(TITLE_SUFFIXES) and len(zh) >= 4:
        forms.append(zh[:-2])
    return [form for form in forms if form]


def _family_forms(zh):
    """How dialogue names the family of a three-character name (姜月初 → 姜家). Matched as written only."""
    if len(zh) != 3 or zh[0] in "老小大阿":
        return []
    return [zh[0] + "家", zh[0] + "府"]


def _toned(text):
    from pypinyin import Style, lazy_pinyin
    return tuple(lazy_pinyin(text, style=Style.TONE3))


def _contains(heard, sounds):
    return bool(sounds) and any(heard[k:k + len(sounds)] == sounds for k in range(len(heard) - len(sounds) + 1))


def _said(forms, text):
    """True when the text writes or sounds one of the forms. The first form is the full name, matched without
    tones (the ASR writes 陈世珍 for 陈时珍). A shorter form is a common sound, so its tones must agree too:
    时祯 is 时珍, 是真 is not."""
    if any(form in text for form in forms):
        return True
    return any(len(form) >= 2 and _contains(*(
        (_syllables(text), _syllables(form)) if position == 0 else (_toned(text), _toned(form))))
        for position, form in enumerate(forms))


def scene_bible(bible, focus, nearby):
    """The part of the Film Bible this prompt may show.

    A listed name or term that the line never says gets used for a near word (枪杆子 → the rendering of 钻杆,
    大姐 → another person's name), so a glossary term has to be in the translated text itself (`focus`) and a
    character has to be named there or in the dialogue around it (`nearby`)."""
    if not bible:
        return bible
    def named(item):
        zh = str(item.get("zh", "")).strip()
        # An alias (狗子哥, 陈先生) counts only as written: a short form matched by sound would hit common words.
        return (_said(_name_forms(zh), nearby) or any(form in nearby for form in _family_forms(zh))
                or any(alias in nearby for alias in item.get("aliases") or []))

    return {**bible,
            "characters": [c for c in bible.get("characters") or [] if named(c)],
            "glossary": [g for g in bible.get("glossary") or []
                         if (term := str(g.get("zh", "")).strip()) and any(form in focus for form in _term_forms(term))]}


def quantity_note(source_zh, vi_text, bible=None):
    """A retry hint when a quantity of the Chinese line is missing or changed (20多岁 → 'mười mấy tuổi')."""
    from postcheck_rules import ONE_TAEL, missing_numbers  # postcheck imports this module: load it lazily

    if ONE_TAEL.search(source_zh or "") and re.search(r"\bmột,? hai\b|\bvài\b|\bdăm\b|\bhai (?:lạng|lượng)\b",
                                                   (vi_text or "").lower()):
        return ("CRITICAL: 一两 here is one tael (a weight or an amount of silver): write 'một lượng' (money) or "
                "'một lạng' (weight), not 'một hai' or 'vài'.")
    skip = [str(item.get("zh", "")) for group in ("characters", "glossary")
            for item in ((bible or {}).get(group) or []) if isinstance(item, dict) and item.get("zh")]
    skip += [str(alias) for item in ((bible or {}).get("characters") or []) if isinstance(item, dict)
             for alias in item.get("aliases") or []]
    missing = missing_numbers(source_zh, vi_text, skip)
    if not missing:
        return ""
    return ("CRITICAL: keep every quantity of the Chinese line exactly: "
            + ", ".join(str(n) for n in missing)
            + " (X多 = 'hơn X', 一两个/一两天 and 两三 = 'một hai'/'vài', but 一两 as a unit (一两银子, 少一两) = 'một lượng', 十几 = 'mười mấy', 几十 = 'mấy chục', 数百 = 'hàng trăm').")


def run(source, output):
    """Translate stage: runs exclusively through Antigravity CLI (`agy`)."""
    import cloud_translate

    import agy_timing
    with agy_timing.span("worker"):
        return cloud_translate.run(source, output)
