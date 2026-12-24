"""Deterministic post-check (hậu kiểm) of a finished job, line by line and stage by stage.

Every issue names the pipeline stage where it most likely arose, so a reviewer starts from the right
artifact: segment (timing), ocr, asr, fusion (choosing OCR vs ASR text), refine (homophone repair),
bible (names and terms), discourse (who speaks to whom, pronouns) or translate. No model is loaded;
the checks read the job's JSON artifacts only.
"""
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from difflib import SequenceMatcher
import re
import unicodedata

import hanviet
import ocr_repair
import vietphrase
from profiles import compose_name, profile_for_bible
from refine import AUTHORITY_SELF_RE, DEFERENCE_IN_LINE_RE, PROTECTED_HAN, _near_homophone_char, bare_name_vocative
from translate import COMPARATIVE_SELF, VI_SELF_COMPARED, ambush_reduced_to_killing, detect_follow_reversal, detect_kin_self_swap, detect_subject_swap, detect_vocative_flip, detect_dropped_negation, experiential_negation_reversed, forbidden_pronoun_pattern, detect_english_leaks, detect_foreign_words, detect_pinyin_leaks, mandarin

from translate import cultivation_group_split, impostor_reversed, impossibility_rendered_as_difficulty, possibility_stated_as_fact

STAGES = ("segment", "ocr", "asr", "fusion", "refine", "bible", "discourse", "translate")
HAN = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
VI_NEGATION = re.compile(r"\b(?:không|chẳng|chả|chưa|đừng|chớ|khỏi|đâu|làm gì có|vô|phi|bất)\b", re.IGNORECASE)
# Negation carried by a rhetorical question or an either/or frame: 才不会起疑 → "làm sao nghi ngờ được",
# 不是…就是 split over two lines → "hoặc là".
VI_IMPLIED_NEGATION = re.compile(r"\b(?:làm sao|sao mà|sao có thể|đâu có|nào có)\b.*\bđược\b|\bhoặc là\b", re.IGNORECASE)
ZH_NEGATION = re.compile(r"(?:没有|没|不是|不要|不能|不会|不可|不必|不用|别|未曾|未)")
ZH_NEGATION_EXEMPT = re.compile(
    r"(?:不如|不错|不得了|不过|不久|不少|不断|不管|不住|不禁|差不多|了不起|对不起|不一定|不然|要不|难道|岂|是不是|"
    r"能不能|会不会|要不要|有没有|是否|别人|别的|别说|分别|特别|告别|级别|区别|离别|未来|未必|没想到|没事|没关系|未免|不免|"
    r"无论|无非|别看|不得不|不愧|不知不觉|不三不四|"
    # Lexicalized: 没了 "gone", 没错 "right", 没少 "all there", 没命 "lose one's life", 不要命 "reckless",
    # 深不可测 "unfathomable", 别家 "other houses", 有别 "differ", 不是…就是 "either…or", 趁…还没 "before".
    r"[没未][^，,。！!？?]{0,8}[之以]前|没了|没错|没少|没命|没齿难忘|不要命|不可测|别家|别处|有别|不是[^，,。！!？?]{0,10}就是|趁[^，,。！!？?]{0,8}还没)"
)
# An approximate pair of neighbouring digits (一二十 = 10–20, 一两万 = 10–20 thousand, 三四个 = 3–4).
# 一两 is "one tael" ("少一两", "只要一两") unless a measure word or a unit follows it ("一两个", "一两天", "一两百").
TAEL_NOT_APPROX = "个些点天次回句位只条张样口遍件步年月日辈来种下声手眼招把根本双对部块粒颗名人里周夜晚会岁十百千万"
ONE_TAEL = re.compile(rf"(?<![零〇一二两三四五六七八九十百千万\d])一两(?![零〇一二两三四五六七八九\d{TAEL_NOT_APPROX}])")
ZH_APPROX = re.compile(r"(?<![零〇一二两三四五六七八九十百千万\d])(?!一两(?![零〇一二两三四五六七八九\d" + TAEL_NOT_APPROX + r"]))([一二两三四五六七八])([二两三四五六七八九])([十百千万]?)(?![零〇一二两三四五六七八九十\d钱银金斤])")
APPROX_UNIT_VI = {"": "", "十": "(?:chục|mươi)", "百": "trăm", "千": "(?:nghìn|ngàn)", "万": "(?:vạn|chục nghìn|chục ngàn)"}
# 数百 / 数千 'several hundred / thousand': an order of magnitude, never one exact figure.
ZH_SEVERAL = re.compile(r"(?<![无人次总分计])数([十百千万])(?![零〇一二两三四五六七八九十百千\d姓])")
ZH_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
ZH_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000}
# Number characters inside idioms that are not quantities (十分 "very", 万一 "in case", 千万 "by all means").
ZH_NUMBER_IDIOMS = re.compile(
    r"(?:十分|万分|十足|万一|千万|万万|三思|四处|四周|四面|百姓|百般|千方百计|一五一十|七上八下|乱七八糟|三番五次|"
    r"九死一生|五行|五脏|六腑|十有八九|十之八九|八九不离十|千刀万剐|"
    r"一些|一下|一点|万物|万事|千古|万古|千秋|八方|九泉|九天|隔三差五|三三两两|七七八八|"
    # Set phrases whose numeral is not a count: 并无二差, 二话不说, 三心二意, 一清二楚.
    r"独一无二|无二|二话|不二|说一不二|三心二意|一清二楚|一干二净|接二连三|三长两短|三言两语|两全其美|一举两得|"
    r"一石二鸟|不三不四|丢三落四|颠三倒四|低三下四|五花八门|四分五裂|七嘴八舌|千千万万|百发百中|一分为二|"
    r"略知一二|数一数二|两败俱伤|进退两难|三天两头|三番两次|两回事|没两样|五湖四海|十全十美|十万火急)"
)
ZH_NUMBER = re.compile(r"\d+(?:[.．]\d+)?[十百千万]|[零〇一二两三四五六七八九十百千万]{1,8}|\d+")
VI_DIGITS = {"không": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5,
             "sáu": 6, "bảy": 7, "tám": 8, "chín": 9}
VI_UNITS = {"mười": 10, "mươi": 10, "trăm": 100, "nghìn": 1000, "ngàn": 1000, "vạn": 10000, "triệu": 1_000_000}
# Explicit vocatives that fix the addressee's rank or kinship; "ngươi" contradicts all of them.
RESPECTFUL_VOCATIVES = ("哥", "兄", "姐", "师父", "师傅", "师尊", "师兄", "师姐", "前辈", "大人", "殿下", "陛下",
                        "娘娘", "王爷", "老爷", "爹", "娘", "爷爷", "奶奶", "叔", "伯", "婶", "姑", "舅", "公子", "将军")


@dataclass
class Issue:
    line: int
    stage: str
    code: str
    severity: str  # "error" changes meaning or names; "warn" needs a look
    message: str
    evidence: dict = field(default_factory=dict)


def _fold(text):
    """Lowercase, NFC, modern tone placement: for comparing Vietnamese renderings."""
    words = unicodedata.normalize("NFC", text or "").lower().split()
    return " ".join(hanviet.modern_tone(word) for word in words)


def _han(text):
    return "".join(HAN.findall(text or ""))


def _approx_pairs(text):
    """(low, high, unit) for each approximate pair whose digits are consecutive (一二十, 两三, 三四百)."""
    pairs = []
    for match in ZH_APPROX.finditer(text or ""):
        low, high = ZH_DIGITS[match.group(1)], ZH_DIGITS[match.group(2)]
        if high == low + 1:
            pairs.append((match, low, high, match.group(3)))
    return pairs


def _approx_in_vi(low, high, unit, vi, folded):
    """'Một hai vạn', 'mấy vạn', 'mười mấy văn' (for 一二十) or either bound spelled out."""
    scale = ZH_UNITS.get(unit, 1)
    if any(_number_in_vi(n, vi, folded) for n in (low * scale, high * scale) if n >= 2):
        return True
    unit_vi = APPROX_UNIT_VI[unit]
    spelled = f"{VI_ONES[low]} {VI_ONES[high]}"
    vague = r"(?:vài|mấy|dăm|đôi ba|một vài)"
    if unit == "十" and re.search(r"\bmười (?:mấy|mấy chục)\b", folded):
        return True
    # 'mười mấy vạn' is ten times too many for 一两万: the vague word must not follow mười/chục.
    pattern = rf"(?<!mười )(?<!chục )\b(?:{spelled}|{vague})\s*{unit_vi}\b" if unit_vi else rf"\b(?:{spelled}|{vague})\b"
    return bool(re.search(pattern, folded))


def zh_numbers(text):
    values = set()
    text = ZH_NUMBER_IDIOMS.sub("|", (text or "").replace("萬", "万"))  # first: 十有八九 holds an approximate pair
    text = ZH_APPROX.sub(lambda m: "|" if ZH_DIGITS[m.group(2)] == ZH_DIGITS[m.group(1)] + 1 else m.group(0), text)
    # 两 straight after an Arabic numeral is the tael unit (10两, 3000两), never the number two.
    text = re.sub(r"(?<=\d)两", "|", text)
    for token in ZH_NUMBER.findall(text):
        if token.isdigit():
            values.add(int(token))
            continue
        if token[0].isdigit():
            scaled = Decimal(token[:-1].replace("．", ".")) * ZH_UNITS[token[-1]]
            if scaled == scaled.to_integral_value():
                values.add(int(scaled))
            continue
        if len(token) > 1 and token.endswith("两"):
            token = token[:-1]  # 两 after a numeral is the tael unit (三百两)
        total, section, digit = 0, 0, None
        for char in token:
            if char in ZH_DIGITS:
                digit = ZH_DIGITS[char]
            else:
                unit = ZH_UNITS[char]
                if unit == 10000:
                    section = (section + (digit or 0)) * unit
                    total, section = total + section, 0
                else:
                    section += (digit if digit is not None else 1) * unit
                digit = None
        values.add(total + section + (digit or 0))
    return {value for value in values if value >= 2}


def vi_numbers(text):
    values = {int(token) for token in re.findall(r"\d+", (text or "").replace(".", ""))}
    words = _fold(text).replace(",", " ").split()
    current, total, seen = 0, 0, False
    for word in words + ["."]:
        if word in VI_DIGITS:
            current += VI_DIGITS[word]
            seen = True
        elif word in VI_UNITS:
            unit = VI_UNITS[word]
            if word == "triệu":
                total = max(total + current, 1) * unit
                current = 0
            elif unit >= 100:
                total += max(current, 1) * unit
                current = 0
            else:
                current = max(current, 1) * unit
            seen = True
        else:
            if seen:
                values.add(total + current)
            current, total, seen = 0, 0, False
    return values


VI_ONES = ("không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín")


def spell_vi(n):
    """Spelled Vietnamese forms of an integer (several accepted variants)."""
    if n < 10:
        return {VI_ONES[n]}
    if n < 100:
        tens, ones = divmod(n, 10)
        head = "mười" if tens == 1 else f"{VI_ONES[tens]} mươi"
        if ones == 0:
            return {head}
        tail = {1: "mốt" if tens > 1 else "một", 4: "tư" if tens > 1 else "bốn", 5: "lăm"}.get(ones, VI_ONES[ones])
        return {f"{head} {tail}", f"{head} {VI_ONES[ones]}"}
    for unit, names in ((1_000_000, ("triệu",)), (1000, ("nghìn", "ngàn")), (100, ("trăm",))):
        if n >= unit:
            high, rest = divmod(n, unit)
            heads = {f"{h} {name}" for h in spell_vi(high) for name in names}
            if high == 1 and unit < 1_000_000:
                heads |= set(names)
            if rest == 0:
                return heads
            return {f"{h} {r}" for h in heads for r in spell_vi(rest)} | heads
    return set()


def _number_in_vi(n, vi, folded):
    if re.search(rf"(?<!\d){n}(?!\d)", vi.replace(".", "").replace(",", "")):
        return True
    padded = " " + re.sub(r"[.,!?;:…\"'“”()\-]", " ", folded) + " "
    padded = " ".join(padded.split()).join("  ")
    return any(f" {form} " in padded for form in spell_vi(n))


def _is_vocative(source, token):
    """True when the token addresses the listener: at the start of the turn or right before a comma."""
    for match in re.finditer(re.escape(token), source):
        before, after = source[:match.start()], source[match.end():match.end() + 1]
        if (len(_han(before)) <= 3 and (not after or after in "，,！!？?。、你您")) or (after and after in "，,！!"):
            return True
    return False


def _chosen_ocr(cues, line):
    mid = (line["start_ms"] + line["end_ms"]) / 2
    return [cue for cue in cues if cue["start_ms"] <= mid <= cue["end_ms"] or (
        cue["start_ms"] < line["end_ms"] and line["start_ms"] < cue["end_ms"]
        and min(cue["end_ms"], line["end_ms"]) - max(cue["start_ms"], line["start_ms"]) >= 300)]


def check_segment(i, line, following):
    issues = []
    duration = max(1, line["end_ms"] - line["start_ms"])
    if following and following["start_ms"] < line["end_ms"] - 50:
        issues.append(Issue(i, "segment", "overlap", "warn", "Câu chồng thời gian với câu sau.",
                            {"end_ms": line["end_ms"], "next_start_ms": following["start_ms"]}))
    rate = len(_han(mandarin(line))) / (duration / 1000)
    if rate > 9:
        issues.append(Issue(i, "segment", "too_fast", "warn", f"{rate:.1f} chữ Hán/giây: mốc thời gian có thể quá ngắn.",
                            {"chars_per_s": round(rate, 1)}))
    words = len((line.get("vi") or "").split())
    if words > max(8, duration / 1000 * 5 * 2):
        issues.append(Issue(i, "translate", "too_long_for_shot", "info",
                            f"{words} từ cho {duration / 1000:.1f} giây, thuyết minh sẽ tràn cảnh.",
                            {"words": words, "seconds": round(duration / 1000, 1)}))
    return issues


def check_sources(i, line, cues, neighbors=()):
    """OCR vs ASR vs the chosen source text."""
    issues = []
    nearby = "".join(_han(mandarin(row)) + _han(row.get("zh")) for row in neighbors)
    chosen = _han(line.get("zh"))
    asr = _han("".join(line.get("subtitle_asr") or ()))
    ocr = [cue for cue in _chosen_ocr(cues, line) if _han(cue.get("text"))]
    ocr_text = _han("".join(cue["text"] for cue in ocr))
    if not line.get("subtitle_primary") and ocr_text and chosen and SequenceMatcher(None, ocr_text, chosen).ratio() < 0.6:
        issues.append(Issue(i, "fusion", "asr_over_ocr", "warn",
                            "Có phụ đề trên hình nhưng câu nguồn lấy theo ASR và khác chữ trên hình.",
                            {"ocr": ocr_text, "chosen": chosen}))
    if line.get("subtitle_primary") and asr and chosen:
        extra = len(asr) - len(chosen)
        ratio = SequenceMatcher(None, chosen, asr).ratio()
        # A shared ASR segment often spans neighbouring cards; only speech that no card shows counts.
        unseen = asr
        for text in (chosen, nearby):
            for block in SequenceMatcher(None, unseen, text, autojunk=False).get_matching_blocks()[::-1]:
                if block.size >= 2:
                    unseen = unseen[:block.a] + unseen[block.a + block.size:]
        if extra >= 4 and ratio < 0.8 and len(unseen) >= 4:
            issues.append(Issue(i, "fusion", "speech_beyond_subtitle", "warn",
                                "ASR nghe thấy nhiều lời hơn phụ đề; câu nguồn có thể thiếu ý.",
                                {"chosen": chosen, "asr": asr}))
        elif ratio < 0.85 and len(chosen) == len(asr):
            pairs = [(a, b) for a, b in zip(chosen, asr) if a != b]
            kind = "homophone" if all(_near_homophone_char(a, b) for a, b in pairs) else "different"
            issues.append(Issue(i, "asr", f"asr_{kind}", "warn" if kind == "different" else "info",
                                "ASR khác phụ đề " + ("do đồng âm (phụ đề thắng)." if kind == "homophone" else "ở chữ không đồng âm."),
                                {"ocr": chosen, "asr": asr, "pairs": pairs[:6]}))
    if not ocr and not line.get("subtitle_primary") and chosen:
        issues.append(Issue(i, "asr", "asr_only", "info", "Câu chỉ có ASR, không có phụ đề đối chiếu.", {"asr": chosen}))
    return issues


def check_refine(i, line, bible_terms):
    corrected = line.get("zh_corrected")
    if not corrected or corrected == line.get("zh"):
        return []
    raw = line.get("zh_punctuated") or line["zh"]
    if zh_numbers(raw) == zh_numbers(corrected) and _han(ZH_NUMBER.sub("", raw)) == _han(ZH_NUMBER.sub("", corrected)):
        return []
    raw_han, new_han = _han(raw), _han(corrected)
    issues = []
    changed = [(a, b) for a, b in zip(raw_han, new_han) if a != b] if len(raw_han) == len(new_han) else []
    tā = set("他她它")
    if changed and all(a in tā and b in tā for a, b in changed):
        # 他/她/它 sound alike (tā): picking the gender from context is the repair's job, worth a look only.
        issues.append(Issue(i, "refine", "pronoun_gender_edit", "warn",
                            "Bước sửa đồng âm đổi giới của 他/她/它 theo ngữ cảnh.", {"before": raw, "after": corrected}))
    elif any(a in PROTECTED_HAN or b in PROTECTED_HAN for a, b in changed) or len(raw_han) != len(new_han):
        issues.append(Issue(i, "refine", "protected_edit", "error",
                            "Bước sửa đồng âm đổi số, phủ định, đại từ hoặc độ dài câu.",
                            {"before": raw, "after": corrected}))
    asr = "".join(line.get("subtitle_asr") or ())
    backed = any(b in asr for _, b in changed) or any(term in corrected and term not in raw for term in bible_terms)
    if changed and not backed and line.get("subtitle_primary"):
        issues.append(Issue(i, "refine", "unbacked_edit", "warn",
                            "Sửa chữ trên phụ đề mà không có ASR hay mục Bible làm bằng chứng.",
                            {"before": raw, "after": corrected}))
    return issues


def check_bible(bible, profile):
    issues = []
    for item in (bible or {}).get("characters") or []:
        zh, vi = str(item.get("zh", "")), str(item.get("vi", "")).strip()
        if not zh:
            continue
        if item.get("vi_source") in ("profile", "user", "foreign"):  # chosen wording, not a transliteration to check
            continue
        expected = compose_name(zh, profile, "person")
        if not vi:
            issues.append(Issue(-1, "bible", "name_empty", "warn", f"{zh} chưa có tên tiếng Việt.",
                                {"zh": zh, "suggest": expected}))
        elif hanviet.name_mismatches(zh, vi):
            issues.append(Issue(-1, "bible", "name_invalid_reading", "error",
                                f"{zh} → {vi}: có âm tiết không phải âm Hán-Việt của chữ tương ứng.",
                                {"zh": zh, "vi": vi, "suggest": expected,
                                 "mismatch": hanviet.name_mismatches(zh, vi)}))
        elif expected and item.get("vi_source") not in ("user", "series") and _fold(expected) != _fold(vi):
            issues.append(Issue(-1, "bible", "name_differs_from_hanviet", "info",
                                f"{zh} → {vi}, bảng Hán-Việt cho {expected}.", {"zh": zh, "vi": vi, "suggest": expected}))
        if item.get("vi_rejected"):
            issues.append(Issue(-1, "bible", "name_replaced", "info",
                                f"Tên {item['vi_rejected']} đã được thay bằng {vi}.", {"zh": zh}))
    return issues


DEFERENTIAL_ADDRESS = ("ngài", "điện hạ", "đại nhân", "bệ hạ", "nương nương", "sư phụ", "tướng quân", "tiền bối")


def check_discourse(i, line, bible=None, profile=None):
    disc = line.get("discourse") or {}
    source = mandarin(line)
    other = (disc.get("o") or "").lower()
    # A line that itself bows (陛下，本王有罪 / 大人说本官…) is deferential on purpose.
    historical = bool(getattr(profile, "historical", True))
    if (historical and other in DEFERENTIAL_ADDRESS and AUTHORITY_SELF_RE.search(source)
            and not DEFERENCE_IN_LINE_RE.search(source)):
        shown = re.search(rf"\b{re.escape(other)}\b", (line.get("vi") or "").lower())
        return [Issue(i, "discourse", "authority_deference", "error" if shown else "warn",
                      f"Người nói tự xưng {AUTHORITY_SELF_RE.search(source).group(0)} nhưng vai xưng hô gán '{other}' ({disc.get('rel')}).",
                      {"rel": disc.get("rel"), "o": other})]
    if other in DEFERENTIAL_ADDRESS and bible:
        name = bare_name_vocative(source, bible, profile)
        if name:
            shown = re.search(rf"\b{re.escape(other)}\b",(line.get("vi") or "").lower())
            return [Issue(i, "discourse", "bare_name_deference", "error" if shown else "warn",
                          f"Câu gọi thẳng tên {name} nhưng vai xưng hô gán '{other}' ({disc.get('rel')}).",
                          {"vocative": name, "rel": disc.get("rel"), "o": other})]
    if disc.get("rel") in ("mother_to_child", "father_to_child"):
        from refine import parent_vocative_relation
        if parent_vocative_relation(source):
            return [Issue(i, "discourse", "vocative_role_inverted", "error",
                          f"Câu gọi người nghe là cha/mẹ nhưng vai xưng hô gán {disc.get('rel')} (đảo vai).",
                          {"rel": disc.get("rel"), "s": disc.get("s"), "o": other})]
    if other not in ("ngươi", "các ngươi", "mày", "chúng mày"):
        return []
    plain = re.sub(r"[姑新]娘", "|", source)
    hits = [token for token in RESPECTFUL_VOCATIVES if token in plain and _is_vocative(plain, token)]
    if not hits:
        return []
    # An error only when the translation really uses the rude pronoun; otherwise the role is wrong but harmless.
    used = re.search(rf"\b{re.escape(other.split()[-1])}\b", (line.get("vi") or "").lower())
    return [Issue(i, "discourse", "vocative_conflict", "error" if used else "warn",
                  f"Câu gọi người nghe là {hits[0]} nhưng vai xưng hô gán '{other}' ({disc.get('rel')}).",
                  {"vocative": hits[0], "rel": disc.get("rel"), "o": other})]


def missing_numbers(source, vi, skip=()):
    """Quantities of the Chinese line that the Vietnamese does not carry (names and terms in `skip` ignored)."""
    folded = _fold(vi)
    numeric_source = source
    for zh in skip:
        numeric_source = numeric_source.replace(zh, "|")
    numeric_source = re.sub(r"几[十百千万]|[十百千万]几(?!乎)|第[零〇一二两三四五六七八九十百千\d]+", "|", numeric_source)
    several = ZH_SEVERAL.findall(numeric_source)
    numeric_source = ZH_SEVERAL.sub("|", numeric_source)
    numeric_source = re.sub(r"[零〇一二两三四五六七八九十]+(?=[哥姐弟妹叔伯爷娘婶舅姑])", "|", numeric_source)
    missing = [n for n in sorted(zh_numbers(numeric_source)) if not _number_in_vi(n, vi, folded)]
    missing += [high * ZH_UNITS.get(unit, 1) for _, low, high, unit in _approx_pairs(ZH_NUMBER_IDIOMS.sub("|", numeric_source))
                if not _approx_in_vi(low, high, unit, vi, folded)]
    missing += [ZH_UNITS[unit] for unit in several if not _several_in_vi(unit, folded)]
    return missing


def _several_in_vi(unit, folded):
    """'hàng trăm', 'mấy trăm': the unit is there without one exact figure in front of it."""
    word = APPROX_UNIT_VI[unit]
    exact = r"(?:\d|\b(?:một|hai|ba|bốn|năm|sáu|bảy|tám|chín))\s*" + word
    return bool(re.search(r"\b" + word + r"\b", folded)) and not re.search(exact, folded)


def _name_stands_alone(name, source):
    """False when every occurrence of a short name is the edge of a longer common word (有良 in 你有良知)."""
    if len(name) > 2:
        return True
    for match in re.finditer(re.escape(name), source):
        after = source[match.end() - 1:match.end() + 1]
        before = source[max(0, match.start() - 1):match.start() + 1]
        # The word before the name only counts when the name itself is no dictionary word (这小满 keeps 小满).
        joined_before = len(before) == 2 and vietphrase.lookup(before) and not vietphrase.lookup(name)
        if not ((len(after) == 2 and vietphrase.lookup(after)) or joined_before):
            return True
    return False


def check_translation(i, line, profile, names, terms, character_zh=(), alternatives=None):
    alternatives = alternatives or {}
    vi = line.get("vi") or ""
    source = mandarin(line)
    issues = []
    if not vi.strip():
        return [Issue(i, "translate", "empty", "error", "Không có bản dịch.")]
    folded = _fold(vi)
    if HAN.search(vi):
        issues.append(Issue(i, "translate", "han_in_output", "error", "Bản Việt còn chữ Hán.", {"vi": vi}))
    leaks = detect_pinyin_leaks(source, vi)
    if leaks:
        issues.append(Issue(i, "translate", "pinyin_leak", "error", "Rò Pinyin: " + ", ".join(w for w, _ in leaks),
                            {"leaks": leaks}))
    english = detect_english_leaks(vi)
    if english:
        issues.append(Issue(i, "translate", "english_leak", "error", "Rò tiếng Anh: " + ", ".join(english)))
    foreign = [word for word in detect_foreign_words(vi) if word not in english]
    if foreign:
        issues.append(Issue(i, "translate", "foreign_word", "info", "Từ không phải tiếng Việt: " + ", ".join(foreign)))
    for zh, vi_name in names.items():
        if zh in source and vi_name and _fold(vi_name) not in folded and _name_stands_alone(zh, source):
            # A name may be dropped legitimately (pronoun reference); a different rendering is not.
            core = _fold(vi_name.split()[-1]) if vi_name.split() else ""
            # Another character's name in its place is a substitution, not a pronoun reference.
            swapped = any(other != zh and other not in source and other_vi and len(other_vi) > 2
                          and _fold(other_vi) in folded for other, other_vi in names.items())
            severity = "error" if (core and core in folded) or swapped else "warn"
            issues.append(Issue(i, "translate", "name_not_followed", severity,
                                f"{zh} phải là '{vi_name}'.", {"zh": zh, "expected": vi_name}))
    proper_terms = {zh: vi_term for zh, vi_term in terms.items() if any(ch.isupper() for ch in vi_term)}
    for zh, vi_term in terms.items():
        forms = [vi_term] + list(alternatives.get(zh, ()))
        if zh in source and not any(_fold(form) in folded for form in forms) and not any(zh in name for name in names if name in source):
            # Another proper name of this film in its place (青州 → 'quận Tam Dương') is a substitution.
            swapped = zh in proper_terms and any(
                other not in source and len(other_vi) > 2 and _fold(other_vi) in folded
                and not any(other in z or z in other for z in terms if z in source)
                for other, other_vi in proper_terms.items() if other != zh)
            issues.append(Issue(i, "translate", "term_not_followed", "error" if swapped else "warn",
                                f"Thuật ngữ {zh} → '{vi_term}' không có trong bản dịch.", {"zh": zh, "expected": vi_term}))
    if experiential_negation_reversed(source, vi):
        issues.append(Issue(i, "translate", "past_negation_as_prohibition", "error",
                            "Câu nguồn nói việc chưa từng xảy ra, nhưng bản Việt biến thành lệnh cấm.",
                            {"zh": source, "vi": vi}))
    elif detect_dropped_negation(source, vi) or (
            ZH_NEGATION.search(ZH_NEGATION_EXEMPT.sub("", source)) and not VI_NEGATION.search(vi)
            and not VI_IMPLIED_NEGATION.search(vi) and not source.rstrip().endswith(("?", "？"))
            and not (re.search(r"没(?:有)?多少了?[。！!\s]*$", source) and re.search(r"\bcòn\s+ít\b", vi, re.I))
            and not (re.fullmatch(r"没{1,2}有了[。！!\s]*", source.strip()) and re.search(r"\bhết\s+rồi\b", vi, re.I))):
        issues.append(Issue(i, "translate", "negation_dropped", "error", "Câu nguồn phủ định nhưng bản Việt không có từ phủ định.",
                            {"zh": source, "vi": vi}))
    if ambush_reduced_to_killing(source, vi):
        issues.append(Issue(i, "translate", "ambush_reduced_to_killing", "error",
                            "Câu Việt mất ý chặn đường/phục kích và có thể khẳng định nhầm nạn nhân đã chết.",
                            {"zh": source, "vi": vi}))
    if cultivation_group_split(source, vi):
        issues.append(Issue(i, "translate", "cultivation_group_split", "error",
                            "Bản Việt tách cảnh giới và nhóm tu luyện thành hai đối tượng.", {"zh": source, "vi": vi}))
    if possibility_stated_as_fact(source, vi):
        issues.append(Issue(i, "translate", "possibility_stated_as_fact", "error",
                            "Bản Việt biến khả năng trong câu nguồn thành điều chắc chắn.", {"zh": source, "vi": vi}))
    if impostor_reversed(source, vi):
        issues.append(Issue(i, "translate", "impostor_reversed", "error",
                            "Người nói tự nhận mình là kẻ giả mạo nhưng bản dịch đảo vai.",
                            {"zh": source, "vi": vi}))
    if impossibility_rendered_as_difficulty(source, vi):
        issues.append(Issue(i, "translate", "impossibility_weakened", "error",
                            "Bản Việt làm nhẹ ý không thể hoặc không có cơ hội thành khó hoặc có lẽ.",
                            {"zh": source, "vi": vi}))
    missing = missing_numbers(source, vi, list(names) + list(terms) + list(character_zh))
    if missing:
        conflicting = sorted(n for n in vi_numbers(vi) - zh_numbers(source) if n >= 2)
        issues.append(Issue(i, "translate", "number_mismatch", "error" if conflicting else "warn",
                            f"Số lượng {missing} không có trong bản Việt"
                            + (f", bản Việt lại có {conflicting}." if conflicting else "."),
                            {"zh_numbers": sorted(zh_numbers(source)), "vi_numbers": sorted(vi_numbers(vi))}))
    low = vi.lower()
    if profile.historical:
        for word in profile.forbidden_pronouns:
            if re.search(forbidden_pronoun_pattern(word), low):
                issues.append(Issue(i, "translate", "forbidden_pronoun", "error",
                                    f"Đại từ hiện đại '{word}' trong phim {profile.label.lower()}.", {"word": word}))
        if re.search(r"\bthầy\s+mo\b", low):
            issues.append(Issue(i, "translate", "thay_mo_in_historical", "warn",
                                "Dùng 'thầy mo' trong phim Trung Quốc cổ trang/xuyên không/tiên hiệp; dùng 'Vu sư', 'Vu y' hoặc 'Đại Vu'.",
                                {"vi": vi}))
    if re.search(r"\btôi\b", low) and re.search(r"\bngươi\b", low):
        issues.append(Issue(i, "translate", "register_mix", "error", "Trộn 'tôi' với 'ngươi' trong một câu."))
    disc = line.get("discourse") or {}
    if disc.get("o") and any(p in source for p in ("你", "您")) and disc["o"].lower() not in low and not (
            disc["o"].lower() in ("ngươi",) and re.search(r"\b(?:các ngươi|mày)\b", low)):
        issues.append(Issue(i, "translate", "pronoun_not_followed", "info",
                            f"Ngôi hai gán '{disc['o']}' nhưng bản Việt dùng cách gọi khác.", {"o": disc["o"]}))
    if detect_vocative_flip(source, vi, disc):
        issues.append(Issue(i, "translate", "vocative_flipped", "error",
                            f"Câu gọi người nghe nhưng bản dịch gọi bằng từ tự xưng '{disc.get('s')}'.",
                            {"s": disc.get("s"), "o": disc.get("o")}))
    if detect_kin_self_swap(source, vi, disc):
        issues.append(Issue(i, "translate", "subject_swapped", "error",
                            f"Người nói tự xưng '{disc.get('s')}' làm chủ ngữ nhưng bản dịch để '{disc.get('o')}' hành động.",
                            {"s": disc.get("s"), "o": disc.get("o")}))
    if detect_subject_swap(source, vi, disc):
        issues.append(Issue(i, "translate", "subject_swapped", "error",
                            f"Câu nguồn hỏi người nghe (你) nhưng bản Việt lấy '{disc.get('s')}' làm chủ ngữ.",
                            {"s": disc.get("s"), "o": disc.get("o")}))
    if detect_follow_reversal(source, vi, disc):
        issues.append(Issue(i, "translate", "follow_reversed", "error",
                            "跟我/随我 là bảo người nghe đi theo, bản Việt lại để người nói đi theo.", {"zh": source, "vi": vi}))
    if COMPARATIVE_SELF.search(source) and VI_SELF_COMPARED.search(vi):
        issues.append(Issue(i, "translate", "comparison_subject_reversed", "error",
                            "Câu so sánh bị đảo chủ thể: người nói tự so với chính mình.", {"zh": source, "vi": vi}))
    return issues


# ---- Who is above whom: self-reference and address registers (reversed hierarchy) ------------------------------
# A Chinese line that names the speaker's own rank (属下, 老夫) says how the Vietnamese must call the speaker:
# an inferior never says "ta" to a superior and a superior never says "thuộc hạ" to an inferior.
ZH_INFERIOR_SELF = ("属下", "卑职", "下官", "奴婢", "奴才", "末将")
# Words that are also ordinary Chinese (小人 a villain, 小的时候 as a child, 在下面 below) only warn, and a rank word
# that belongs to someone else (他的属下, 你们的弟子) is not the speaker's own.
ZH_INFERIOR_SELF_SOFT = ("小人", "小的", "在下", "晚辈", "草民", "罪民", "小老儿", "学生")
NOT_OWN = "他她它你您们的个"
NOT_SELF_FOLLOW = ("时候", "的时候", "面", "边", "方", "头")
ZH_LORDLY_SELF = ("老夫", "本座", "本官", "本将", "本王", "本宫", "本帅", "本尊", "朕", "孤王")
VI_INFERIOR_SELF = re.compile(
    r"\b(?:thuộc hạ|hạ quan|tiểu nhân|nô tỳ|nô tì|nô tài|nô bộc|tại hạ|vãn bối|mạt tướng|ti chức|ty chức|"
    r"đệ tử|thảo dân|tiện nô|tiểu đệ|tiểu nữ|kẻ hèn)\b", re.IGNORECASE)
VI_LORDLY_SELF = re.compile(
    r"(?<!chúng )(?<!bọn )(?<!các )(?<!của )(?<!anh )(?<!ông )(?<!bà )(?<!cô )(?<!chị )(?<!hắn )(?<!nó )(?<!y )"
    r"(?<!gã )(?<!thằng )(?<!người )(?<!lão )(?<!cậu )(?<!bác )(?<!chú )\b(?:ta|lão phu|bổn tọa|bản tọa|bổn tướng|bản tướng|bổn quan|bản quan|"
    r"bổn vương|bản vương|trẫm|lão tử|bổn cung|bản cung)\b", re.IGNORECASE)
# Same classes for the xưng hô pairs of the Film Bible (self_vi / other_vi of a speaker → listener pair).
PAIR_SELF_INFERIOR = frozenset({
    "thuộc hạ", "hạ quan", "tiểu nhân", "nô tỳ", "nô tì", "nô tài", "tại hạ", "vãn bối", "mạt tướng", "ti chức",
    "đệ tử", "thảo dân", "tiện nô", "tiểu đệ", "đệ", "con", "cháu", "em", "muội", "thần", "tôi"})
PAIR_SELF_LORDLY = frozenset({"ta", "lão phu", "bổn tọa", "bản tọa", "bổn tướng", "bản tướng", "bổn quan", "bản quan",
                              "bổn vương", "bản vương", "trẫm", "lão tử", "tao"})
PAIR_OTHER_ELDER = frozenset({"huynh", "ca", "đại ca", "tỷ", "tỷ tỷ", "chị", "sư huynh", "sư tỷ", "sư phụ", "sư tôn",
                              "tiền bối", "bá", "bác", "thúc", "ngài", "đại nhân", "tướng quân", "bệ hạ",
                              "điện hạ", "đông gia", "lão gia", "ân công", "chủ nhân", "đường chủ", "đà chủ"})


def _term_class(term):
    term = (term or "").strip().lower()
    if term in PAIR_SELF_LORDLY:
        return "lordly"
    if term in PAIR_SELF_INFERIOR:
        return "inferior"
    return ""


def bible_pair_issues(bible):
    """Film-level: a pair whose address terms contradict each other cannot give every line the right register."""
    issues = []
    pairs = {}
    for item in (bible or {}).get("relationships") or []:
        names = [part.strip() for part in str(item.get("pair", "")).split("→")]
        if len(names) == 2 and all(names):
            pairs[tuple(names)] = item
    for (speaker, listener), item in pairs.items():
        self_vi, other_vi = str(item.get("self_vi", "")).strip().lower(), str(item.get("other_vi", "")).strip().lower()
        if _term_class(self_vi) == "lordly" and other_vi in PAIR_OTHER_ELDER:
            issues.append(Issue(-1, "bible", "pair_self_inverted", "error",
                                f"{speaker} → {listener}: gọi người nghe là '{other_vi}' (bậc trên) nhưng tự xưng '{self_vi}'.",
                                {"pair": f"{speaker} → {listener}", "self_vi": self_vi, "other_vi": other_vi}))
        back = pairs.get((listener, speaker))
        if back and other_vi in PAIR_OTHER_ELDER and str(back.get("other_vi", "")).strip().lower() in PAIR_OTHER_ELDER \
                and other_vi not in ("ngài", "huynh", "đại nhân", "anh") and str(back.get("other_vi", "")).strip().lower() == other_vi:
            issues.append(Issue(-1, "bible", "pair_both_defer", "warn",
                                f"{speaker} ↔ {listener}: hai bên cùng gọi nhau là '{other_vi}', một bên phải là bậc dưới.",
                                {"pair": f"{speaker} → {listener}", "other_vi": other_vi}))
    return issues


def _pair_names(bible):
    """{alias or name: canonical zh} so a speaker_guess like 张二苟>陈将军 finds the Bible pair."""
    names = {}
    for item in (bible or {}).get("characters") or []:
        zh = str(item.get("zh", "")).strip()
        if zh:
            names[zh] = zh
            for alias in item.get("aliases") or []:
                names.setdefault(str(alias).strip(), zh)
    return names


def _own_rank_word(source, words):
    """The first of `words` the speaker says about themself: not 他的属下, not 小的时候, not 在下面."""
    for word in words:
        start = source.find(word)
        while start >= 0:
            before = source[start - 1] if start else ""
            after = source[start + len(word):]
            # 小的 / 小人 are the speaker's own word only at the start of a clause (比我小的母老虎 is "smaller than me")
            starts_clause = not before or before in "，。！？、,.!? "
            if (not (before and before in NOT_OWN) and not after.startswith(NOT_SELF_FOLLOW)
                    and (starts_clause or word not in ("小的", "小人"))):
                return word
            start = source.find(word, start + 1)
    return ""


# 'thuộc hạ' / 'tại hạ' the speaker says about themself, where the Chinese has no word for it: the speaker label may be wrong
# (the superior's line given to the subordinate), so a person must check who speaks.
VI_HUMBLE_UNMARKED = re.compile(
    r"(?<!các )(?<!những )(?<!bọn )(?<!đám )(?<!chúng )(?<!của )(?<!người )(?<!nhiều )(?<!mấy )(?<!hai )(?<!ba )"
    r"\b(?:thuộc hạ|tại hạ|hạ quan|mạt tướng|ti chức|ty chức)\b(?! của)", re.IGNORECASE)
ZH_RANK_WORDS = ("属下", "下属", "手下", "部下", "下官", "卑职", "末将", "小人", "小的", "在下", "奴", "仆", "属", "部属",
                 "麾下", "帐下", "门下", "弟子", "晚辈", "卑", "职")


def check_unmarked_humble(i, line):
    """A humble self word with no rank word in the Chinese: flag it for a check of the speaker label."""
    vi = line.get("vi") or ""
    match = VI_HUMBLE_UNMARKED.search(vi)
    if not match or any(word in mandarin(line) for word in ZH_RANK_WORDS):
        return []
    return [Issue(i, "discourse", "self_humble_unmarked", "warn",
                  f"Bản Việt có '{match.group(0)}' nhưng chữ Hán không có từ chỉ cấp bậc: kiểm lại ai đang nói câu này.",
                  {"zh": mandarin(line), "vi": vi, "speaker_guess": line.get("speaker_guess")})]


def check_register(i, line, bible=None, pairs=None):
    """Reversed hierarchy: the self-reference or the address the Vietnamese uses does not fit who speaks to whom.

    Evidence 1 (error): the Chinese itself names the speaker's rank (属下 / 老夫) and the Vietnamese uses the
    opposite register. Evidence 2 (warn): the speaker and listener the pipeline labelled have a Film Bible pair
    whose self term is humble ('thuộc hạ', 'con', 'đệ') but the line says 'ta', or the reverse."""
    vi = line.get("vi") or ""
    source = mandarin(line)
    low = vi.lower()
    inferior = VI_INFERIOR_SELF.search(vi)
    lordly = VI_LORDLY_SELF.search(vi)
    issues = []
    hard_in = _own_rank_word(source, ZH_INFERIOR_SELF)
    soft_in = _own_rank_word(source, ZH_INFERIOR_SELF_SOFT)
    lord_in = _own_rank_word(source, ZH_LORDLY_SELF)
    if (hard_in or soft_in) and lordly and not inferior and not lord_in:
        issues.append(Issue(i, "discourse", "self_register_inverted", "error" if hard_in else "warn",
                            f"Người nói tự xưng {hard_in or soft_in} (bậc dưới) nhưng bản Việt tự xưng '{lordly.group(0)}'.",
                            {"zh": source, "vi": vi}))
    elif lord_in and inferior and not lordly and not hard_in:
        issues.append(Issue(i, "discourse", "self_register_inverted", "error",
                            f"Người nói tự xưng {lord_in} (bậc trên) nhưng bản Việt tự xưng '{inferior.group(0)}'.",
                            {"zh": source, "vi": vi}))
    if issues or not pairs:
        return issues
    spoken = str(line.get("speaker_guess") or "")
    if ">" not in spoken:
        return issues
    names = _pair_names(bible)
    speaker, listener = (names.get(part.strip()) for part in spoken.split(">", 1))
    from cloud_translate import BARE_COMPLIANCE_RE, is_superior_over
    if speaker and listener and BARE_COMPLIANCE_RE.match(source.strip()) and is_superior_over(speaker, listener, pairs):
        issues.append(Issue(i, "discourse", "compliance_role_reversed", "error",
                            f"{speaker} ở vai trên nhưng lại nói câu vâng lệnh '{source.strip()}' với {listener}.",
                            {"speaker": speaker, "listener": listener, "zh": source, "vi": vi}))
        return issues
    pair = pairs.get((speaker, listener)) if speaker and listener else None
    if not pair or not re.search(r"[我咱俺]", source) and not (hard_in or soft_in or lord_in):
        return issues
    klass = _term_class(pair.get("self_vi"))
    if klass == "inferior" and lordly and not inferior and pair.get("self_vi", "").lower() not in low:
        issues.append(Issue(i, "discourse", "pair_self_register", "warn",
                            f"{speaker} nói với {listener} (cặp xưng hô: '{pair.get('self_vi')}') nhưng bản Việt tự xưng '{lordly.group(0)}'.",
                            {"pair": pair.get("pair"), "self_vi": pair.get("self_vi")}))
    elif klass == "lordly" and inferior and not lordly:
        issues.append(Issue(i, "discourse", "pair_self_register", "warn",
                            f"{speaker} nói với {listener} (cặp xưng hô: '{pair.get('self_vi')}') nhưng bản Việt tự xưng '{inferior.group(0)}'.",
                            {"pair": pair.get("pair"), "self_vi": pair.get("self_vi")}))
    return issues


OCR_LOW_CONFIDENCE = 0.9
OCR_STATIC_SECONDS = 12


def _overlaps(a_start, a_end, b_start, b_end, minimum=200):
    return min(a_end, b_end) - max(a_start, b_start) >= minimum


def check_ocr(lines, cues):
    """The OCR stage on its own: doubtful cues, text that is not dialogue, subtitles OCR missed, misreads."""
    issues = []
    if not cues:
        return issues
    cues = sorted((c for c in cues if _han(c.get("text"))), key=lambda c: c["start_ms"])
    subtitled = sum(1 for line in lines if line.get("subtitle_primary"))
    film_is_subtitled = bool(lines) and subtitled / len(lines) >= 0.6
    by_text = {}
    for k, cue in enumerate(cues):
        text = _han(cue["text"])
        by_text.setdefault(text, []).append(cue)
        index = next((i for i, line in enumerate(lines)
                      if _overlaps(cue["start_ms"], cue["end_ms"], line["start_ms"], line["end_ms"])), -1)
        evidence = {"text": cue["text"], "start_ms": cue["start_ms"], "end_ms": cue["end_ms"]}
        confidence = cue.get("confidence")
        if confidence is not None and confidence < OCR_LOW_CONFIDENCE:
            issues.append(Issue(index, "ocr", "ocr_low_confidence", "warn",
                                f"OCR không chắc chữ trên hình (độ tin {confidence:.2f}).",
                                {**evidence, "confidence": round(confidence, 3)}))
        seconds = (cue["end_ms"] - cue["start_ms"]) / 1000
        if seconds >= OCR_STATIC_SECONDS:
            issues.append(Issue(index, "ocr", "ocr_static_text", "warn",
                                f"Chữ đứng yên {seconds:.0f} giây: có thể là tiêu đề, logo hoặc biển hiệu, không phải phụ đề.",
                                evidence))
        if index < 0 and len(text) >= 2:
            issues.append(Issue(-1, "ocr", "ocr_unspoken", "info",
                                "Chữ trên hình không trùng câu thoại nào: chữ không phải phụ đề, hoặc ASR bỏ sót lời.",
                                evidence))
        nxt = cues[k + 1] if k + 1 < len(cues) else None
        if nxt and 0 <= nxt["start_ms"] - cue["end_ms"] <= 300:
            following = _han(nxt["text"])
            if following == text:
                issues.append(Issue(index, "ocr", "ocr_split_cue", "info",
                                    "Một phụ đề bị tách thành hai thẻ liền nhau.", evidence))
            elif len(text) >= 2 and following.startswith(text):
                issues.append(Issue(index, "ocr", "ocr_partial_cue", "info",
                                    "Thẻ OCR chỉ là phần đầu của phụ đề kế tiếp (chữ hiện dần).",
                                    {**evidence, "next": nxt["text"]}))
    # The same words seen again and again far apart (a watermark or a channel name) are not dialogue.
    for text, seen in by_text.items():
        # Only cues that no dialogue line overlaps: a line said again (咳咳咳, 走吧) is still dialogue.
        seen = [cue for cue in seen if not any(_overlaps(cue["start_ms"], cue["end_ms"], line["start_ms"], line["end_ms"])
                                               for line in lines)]
        if len(seen) >= 3 and len(text) >= 2 and seen[-1]["start_ms"] - seen[0]["start_ms"] > 120_000:
            issues.append(Issue(-1, "ocr", "ocr_repeated_text", "warn",
                                f"Chữ '{text}' hiện {len(seen)} lần rải rác: có thể là logo/watermark lọt vào phụ đề.",
                                {"text": text, "count": len(seen)}))
    for i, line in enumerate(lines):
        asr_raw = "".join(line.get("subtitle_asr") or ())
        asr = _han(asr_raw)
        heard = _han(line.get("zh"))
        covered = any(_overlaps(c["start_ms"], c["end_ms"], line["start_ms"], line["end_ms"]) for c in cues)
        if film_is_subtitled and not line.get("subtitle_primary") and not covered and len(heard) >= 4:
            issues.append(Issue(i, "ocr", "ocr_missed", "warn",
                                "Phim có phụ đề nhưng OCR không đọc được thẻ nào cho câu này (chỉ còn ASR).",
                                {"asr": heard}))
        if line.get("ocr_repairs"):
            issues.append(Issue(i, "ocr", "ocr_repaired", "info",
                                "OCR đọc nhầm chữ gần hình; bước ghép nguồn đã sửa theo chữ ASR nghe được.",
                                {"pairs": [list(pair) for pair in line["ocr_repairs"]]}))
        if line.get("subtitle_primary") and asr and not re.search(r"[0-9０-９]", (line.get("zh") or "") + asr_raw):
            shown = _han(line.get("zh"))
            doubts = ocr_repair.word_doubts(shown, asr, _near_homophone_char)
            alike = [d for d in doubts if d[3] >= ocr_repair.GLYPH_SIMILAR]
            if alike:
                issues.append(Issue(i, "ocr", "ocr_misread", "warn",
                                    "Chữ trên hình không thành từ, chữ ASR nghe được thì thành từ và hai chữ gần hình: OCR đọc nhầm.",
                                    {"ocr": shown, "asr": asr, "pairs": [[d[1], d[2], d[3]] for d in alike][:6]}))
            elif doubts:
                issues.append(Issue(i, "ocr", "ocr_word_doubt", "info",
                                    "Chữ trên hình không thành từ nhưng không gần hình với chữ ASR: có thể là tên riêng hoặc ASR sai.",
                                    {"ocr": shown, "asr": asr, "pairs": [[d[1], d[2], d[3]] for d in doubts][:6]}))
    return issues


def run_checks(lines, bible, cues=()):
    """All issues for one job, plus per-line records for the report."""
    from cloud_dialogue_checks import (condition_missing, contextual_question_missing, deferential_departure, future_rank_inversion,
                                       keep_deferential_departure)
    from vision_speakers import cast_characters, contested_death_roles, without_dead_participant

    profile = profile_for_bible(bible)
    bible = bible or {}
    names = {str(c["zh"]): str(c.get("vi", "")).strip() for c in bible.get("characters") or [] if c.get("zh")}
    terms = {str(g["zh"]): str(g.get("vi", "")).strip() for g in bible.get("glossary") or []
             if g.get("zh") and str(g.get("vi", "")).strip()}
    character_zh = tuple(names)
    names = {zh: vi for zh, vi in names.items() if vi}
    text = "\n".join(mandarin(l) for l in lines)
    term_data = {}
    for item in list(profile.titles) + list(profile.terms):  # a term's alt/check wins over a bare title entry
        term_data[item["zh"]] = {**term_data.get(item["zh"], {}), **item}
    all_terms = {**{zh: vi for zh, vi, _ in profile.all_terms_in(text) if term_data.get(zh, {}).get("check", True)}, **terms}
    alternatives = {zh: tuple(item.get("alt", ())) for zh, item in term_data.items()}
    bible_terms = tuple(names) + tuple(all_terms)
    pairs = {}
    for item in bible.get("relationships") or []:
        names_pair = [part.strip() for part in str(item.get("pair", "")).split("→")]
        if len(names_pair) == 2 and all(names_pair):
            pairs[tuple(names_pair)] = item
    issues = check_bible(bible, profile) + bible_pair_issues(bible) + check_ocr(lines, cues)
    speaker_labels = {i: line["speaker_guess"] for i, line in enumerate(lines) if line.get("speaker_guess")}
    cast = cast_characters(bible)
    dead_roles = contested_death_roles(lines, cast, mandarin)
    for i, blocked in dead_roles.items():
        label = speaker_labels.get(i)
        if without_dead_participant(label, blocked, cast) != label:
            issues.append(Issue(i, "discourse", "dead_participant", "error",
                                "Nhãn thoại gán người đã chết vào cuộc trao đổi sau đó.",
                                {"zh": mandarin(lines[i]), "speaker_guess": label}))
    for i, line in enumerate(lines):
        following = lines[i + 1] if i + 1 < len(lines) else None
        issues += check_segment(i, line, following)
        issues += check_sources(i, line, cues, lines[max(0, i - 2):i] + lines[i + 1:i + 3])
        issues += check_refine(i, line, bible_terms)
        issues += check_discourse(i, line, bible, profile)
        if line.get("vi") and contextual_question_missing(lines, i, line["vi"], speaker_labels):
            issues.append(Issue(i, "translate", "contextual_question_lost", "warn",
                                "Câu sau giả thiết có thể là câu hỏi. Người đối thoại đáp rằng làm vậy vô ích.",
                                {"zh": mandarin(line), "vi": line["vi"]}))
        if "vi" in line and profile.historical:
            issues += check_register(i, line, bible, pairs)
            if (keep_deferential_departure(line["vi"]) != line["vi"]
                    and deferential_departure(lines, i, speaker_labels.get(i), speaker_labels)):
                issues.append(Issue(i, "discourse", "deferential_departure", "error",
                                    "Người vừa xin lỗi tiền bối phải đáp lời bằng cách xưng hô nhún nhường.",
                                    {"zh": mandarin(line), "vi": line["vi"]}))
            if i > 0 and future_rank_inversion(
                lines[i - 1], line, line["vi"], lines[i - 1].get("speaker_guess"), line.get("speaker_guess")
            ):
                issues.append(Issue(i, "discourse", "future_rank_inversion", "error",
                                    "Bản Việt đảo vai hiện tại trong lời nói về vai vế tương lai.",
                                    {"zh": mandarin(line), "vi": line["vi"]}))
            issues += check_unmarked_humble(i, line)
        if "vi" in line:
            if following and condition_missing(line, following, line["vi"], following.get("vi", "")):
                issues.append(Issue(i, "translate", "conditional_as_fact", "error",
                                    "Câu nêu điều kiện cho hành động tiếp theo đang được dịch thành lời khẳng định.",
                                    {"zh": mandarin(line), "vi": line["vi"]}))
            issues += check_translation(i, line, profile, names, all_terms, character_zh, alternatives)
    return profile, issues


def summarize(issues):
    by_stage = {stage: {"error": 0, "warn": 0, "info": 0} for stage in STAGES}
    by_code = {}
    for issue in issues:
        by_stage[issue.stage][issue.severity] += 1
        by_code[issue.code] = by_code.get(issue.code, 0) + 1
    return {"by_stage": by_stage, "by_code": dict(sorted(by_code.items(), key=lambda kv: -kv[1]))}


def as_dict(issue):
    return asdict(issue)
