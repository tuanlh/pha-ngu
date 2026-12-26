"""Deterministic checks and final text cleanup for translated dialogue."""

import re

from common import UNCLEAR_DIALOGUE
from translate import impostor_reversed

from translate import (HAN, ambush_reduced_to_killing, cultivation_group_split, detect_dropped_negation, detect_english_leaks,
                       detect_foreign_words, detect_pinyin_leaks, experiential_negation_reversed, fix_approx_tens,
                       fix_register_mix, impossibility_rendered_as_difficulty, mandarin, possibility_stated_as_fact, quantity_note,
                       question_rendered_as_statement)

SYLLABLES_PER_SECOND = 7.0
IMPOSTOR_NOTE = ("the speaker identifies themself as the impostor. Keep the first-person subject, "
                 "do not say that someone else impersonates the speaker")
IMPOSSIBILITY_NOTE = ("the source states inability or no chance of success; "
                      "preserve that certainty instead of saying it is difficult or likely. "
                      "For failed scrutiny, the subject cannot withstand inspection")
HYPOTHETICAL_RE = re.compile(r"^(?:要是|如果|假如|倘若)")
SHORT_FEASIBILITY_RE = re.compile(r"(?:也|还)(?:能|可以|行|够|管用|有效|顶用|救得|办得)")
REFUSAL_TO_TRY_RE = re.compile(r"(?:犯不着|用不着|没必要|不值得|白费|劝(?:你|您)别|根本(?:没用|不行))")


def contextual_question_missing(lines, index, vi, labels):
    """Check a short feasibility question when the listener's reply rejects trying it."""
    if not 0 < index < len(lines) - 1 or "?" in vi or "？" in vi:
        return False
    previous, line, following = lines[index - 1:index + 2]
    turn = labels.get(index) or line.get("seen", "")
    if ">" not in turn or "?" in turn:
        return False
    speaker, listener = turn.split(">", 1)
    if not speaker or not listener or speaker == listener:
        return False
    if ((labels.get(index - 1) or previous.get("seen")) != turn
            or not -100 <= line["start_ms"] - previous["end_ms"] <= 900
            or not -100 <= following["start_ms"] - line["end_ms"] <= 2500):
        return False
    source = mandarin(line)
    if (not HYPOTHETICAL_RE.match(mandarin(previous)) or len(HAN.findall(source)) > 12
            or not SHORT_FEASIBILITY_RE.search(source)):
        return False
    reply = []
    for i in range(index + 1, min(index + 4, len(lines))):
        if (labels.get(i) or lines[i].get("seen")) != f"{listener}>{speaker}":
            break
        reply.append(mandarin(lines[i]))
    return bool(REFUSAL_TO_TRY_RE.search("".join(reply)))


def seconds(line):
    return max(0.1, (line["end_ms"] - line["start_ms"]) / 1000)


PLURAL_ZH_RE = re.compile(r"(?:我们|咱们|我等|吾等)")
SINGULAR_ZH_RE = re.compile(r"(?<![您他她它])我(?![们等])|咱(?!们)|本将|本官|本座|本王|老夫|在下|属下|小人|卑职|末将")
VI_PLURAL_SELF_RE = re.compile(
    r"\b(?:chúng\s+(?:ta|tôi|mình|thuộc\s+hạ|tiểu\s+nhân|thần|đệ\s+tử)|"
    r"bọn\s+(?:ta|tôi|thuộc\s+hạ|tiểu\s+nhân|mình)|"
    r"mọi\s+người|đôi\s+ta|hai\s+ta|cả\s+đám|anh\s+em\s+ta|huynh\s+đệ\s+ta)\b",
    re.IGNORECASE,
)
VI_SINGULAR_ROLE_RE = re.compile(
    r"(?<!chúng )(?<!bọn )(?<!các )\b(?:(?:bổn|bản)\s+(?:tướng|quan|vương|tọa)|tại\s+hạ|thuộc\s+hạ|tiểu\s+nhân)\b",
    re.IGNORECASE,
)


# "ta" that is not the speaker's own: chúng ta, người ta, hắn ta, ông ta ...
NOT_SELF_TA = ("chúng", "bọn", "người", "hắn", "y", "ông", "bà", "anh", "chị", "cô", "nàng", "gã", "lão", "ả", "họ",
               "nó", "mọi", "ngài", "thị", "bác", "chú", "thím", "cậu", "mợ")
SELF_TA_RE = re.compile(r"(?<!\w)ta(?!\w)", re.IGNORECASE)
SELF_TOI_RE = re.compile(r"(?<!\w)tôi(?!\w)", re.IGNORECASE)
ELDER_APOLOGY_RE = re.compile(r"(?:前辈.{0,8}(?:恕罪|见谅|抱歉)|(?:对不起|抱歉|冒犯|恕罪)[，,\s]*(?:老)?前辈)")
DEPARTURE_COMPLIANCE_RE = re.compile(r"(?:我|在下|晚辈)?(?:这就|马上|立刻|即刻)(?:滚|走|离开|告退)(?:[，,。！!\s]|$)")
BARE_DEPARTURE_IMPERATIVE_RE = re.compile(r"^(?:cút|biến)(?:\s+(?:ngay|đi|đây))*[.!…]*$", re.IGNORECASE)
IMPLICIT_CONDITION_RE = re.compile(r"^真(?:有|遇到|碰到|出了)[\u3400-\u9fff]{1,10}$")
IMMEDIATE_RESPONSE_RE = re.compile(r"^(?:我|我们|咱们)(?:就|便|立刻|马上|立即)")
EXPLICIT_CONDITION_RE = re.compile(r"^(?:[我你您他她它]\s*)?(?:若|如果|假如|倘若|要是)(?!干|何)")
CONSEQUENCE_RE = re.compile(r"^(?:[我你您他她它].{0,10})?(?:就|便|则|立刻|马上|立即|一定)")
VI_CONDITION_LINK_RE = re.compile(r"\b(?:nếu|hễ|lỡ|giả sử|thì|giá mà|(?:ta|hắn|nó|tôi|mình) mà)\b", re.IGNORECASE)
FIRST_STEP_RE = re.compile(r"^(?:我)?先(?:看|查|观察|试|探|确认)")


def _implicit_condition(source, consequence):
    return IMPLICIT_CONDITION_RE.fullmatch(source) and IMMEDIATE_RESPONSE_RE.match(consequence)


def condition_missing(line, following, vi, following_vi):
    if following["start_ms"] - line["end_ms"] > 900 or VI_CONDITION_LINK_RE.search(f"{vi} {following_vi}"):
        return False
    source, consequence = mandarin(line).rstrip("，, "), mandarin(following)
    return bool((EXPLICIT_CONDITION_RE.match(source) and CONSEQUENCE_RE.match(consequence))
                or _implicit_condition(source, consequence))


def restore_split_meaning(lines, index, vi, labels=None):
    """Resolve narrow elliptical continuations using the adjoining source card."""
    line = lines[index]
    if line.get("confirmed_dialogue"):
        return vi
    original = mandarin(line).strip()
    source = original.rstrip("。.!！")
    count = re.fullmatch(r"致命的([1-9][0-9]?)处", source)
    if count and index:
        previous = lines[index - 1]
        if (0 <= line["start_ms"] - previous["end_ms"] <= 900
                and re.search(r"不致命的?(?:要穴|穴位)", mandarin(previous))):
            from postcheck_rules import spell_vi, vi_numbers

            value = int(count[1])
            if value not in vi_numbers(vi) or not re.search(r"tử huyệt|chỗ chí mạng|huyệt chí mạng", vi, re.I):
                return f"{sorted(spell_vi(value))[0].capitalize()} tử huyệt."
    if (labels and index + 1 < len(lines) and not original.endswith(("。", ".", "！", "!", "？", "?", "…"))
            and re.match(r"^chắc(?: chắn)?\s+", vi, re.I)
            and not re.search(r"\b(?:không|chẳng|chưa|chả)\b", vi, re.I)):
        following = lines[index + 1]
        if (labels.get(index) and labels[index] == labels.get(index + 1)
                and 0 <= following["start_ms"] - line["end_ms"] <= 900
                and re.fullmatch(r".{0,8}不会(?:认出|发现|看见|听见|记得|知道).{0,4}我.{0,4}", source)
                and re.fullmatch(r"(?:还)?(?:要|想|打算)(?:和|跟|朝|向)我.{1,12}吧[。？?]?", mandarin(following).strip())):
            return re.sub(r"^chắc(?: chắn)?\s+", "Lẽ nào ", vi, count=1, flags=re.I)
    return vi


def restore_split_lineage(lines, translated, bible):
    """Keep the underworld title with the named parent when cards split the genealogy."""
    revisions = {}
    people = {}
    for item in bible.get("characters") or ():
        if item.get("vi"):
            for name in (item.get("zh"), *(item.get("aliases") or [])):
                if name:
                    people.setdefault(name, set()).add(item["vi"])
    places = {item["zh"]: item["vi"] for item in bible.get("glossary") or ()
              if item.get("zh") and item.get("vi")}
    for index in translated:
        if index + 1 not in translated:
            continue
        first, second = lines[index:index + 2]
        if (first.get("confirmed_dialogue") or second.get("confirmed_dialogue")
                or not 0 <= second["start_ms"] - first["end_ms"] <= 350):
            continue
        title = re.fullmatch(r"(?:([\u3400-\u9fff]{2,6})是)?(?:咱们|我们)?"
                             r"([\u3400-\u9fff]{1,8})地下世界老大[，,]?", mandarin(first).strip())
        kin = re.fullmatch(r"([\u3400-\u9fff]{1,12})的(?:公子|儿子)[，,、\s]*([\u3400-\u9fff，,、\s]{0,14})[，,。]?",
                           mandarin(second).strip())
        if not title or not kin or title[2] not in places:
            continue
        place = places[title[2]]
        parent = people.get(kin[1], set())
        child_name = re.sub(r"[，,、\s]+", "", kin[2])
        if title[1] and not child_name:
            child = people.get(title[1], set())
            if len(child) == len(parent) == 1 and child != parent:
                revisions[index] = f"{next(iter(child))} là con trai {next(iter(parent))},"
                revisions[index + 1] = f"ông trùm giới ngầm {place}."
            continue
        if title[1]:
            continue
        child = set(people.get(child_name, ()))
        for boundary in range(2, len(child_name) - 1):
            child.update(people.get(child_name[:boundary], set()) & people.get(child_name[boundary:], set()))
        if len(parent) != 1 or len(child) != 1 or parent == child:
            continue
        revisions[index] = f"Trùm giới ngầm {place} là {next(iter(parent))}."
        revisions[index + 1] = f"Con trai ông ấy, {next(iter(child))},"
    return revisions


def conditional_plan_labels(lines, start, end, labels):
    """Keep a single speaker through a plan, condition, and immediate first-person action."""
    revisions = {}
    for i in range(max(1, start - 1), min(len(lines) - 1, end)):
        if (not FIRST_STEP_RE.match(mandarin(lines[i - 1]))
                or not _implicit_condition(mandarin(lines[i]).rstrip("，, "), mandarin(lines[i + 1]))
                or lines[i]["start_ms"] - lines[i - 1]["end_ms"] > 2500
                or lines[i + 1]["start_ms"] - lines[i]["end_ms"] > 900):
            continue
        previous = labels.get(i - 1, "")
        speaker, _, listener = previous.partition(">")
        if speaker in {"", "?", "？"} or listener in {"", "?", "？", speaker}:
            continue
        if labels.get(i) == labels.get(i + 1) == f"{listener}>{speaker}":
            for j in (i, i + 1):
                if start <= j < end and not lines[j].get("confirmed_dialogue"):
                    revisions[j] = previous
    return revisions


def deferential_departure(lines, i, speaker_pair, labels):
    """Read a short promise to leave as compliance when the same pair just exchanged an apology."""
    speaker, _, listener = str(speaker_pair or "").partition(">")
    if (speaker in {"", "?"} or listener in {"", "?", speaker}
            or not DEPARTURE_COMPLIANCE_RE.match(mandarin(lines[i]).strip())):
        return False
    for j in range(i - 1, max(-1, i - 14), -1):
        if lines[i]["start_ms"] - lines[j]["end_ms"] > 30_000:
            break
        if labels.get(j, lines[j].get("seen")) == speaker_pair and ELDER_APOLOGY_RE.search(mandarin(lines[j])):
            return True
    return False


def keep_deferential_departure(vi):
    if BARE_DEPARTURE_IMPERATIVE_RE.fullmatch(vi.strip()) or re.match(r"^ta\s+(?:cút|biến)\b", vi, re.IGNORECASE):
        return "Vãn bối đi ngay ạ."
    return re.sub(r"^ta\b", "Vãn bối", vi, flags=re.IGNORECASE)


def self_words(vi):
    """{'ta', 'tôi'} for the first-person words of a Vietnamese line ('ta' after chúng/người/hắn ... is not one)."""
    words = set()
    if SELF_TOI_RE.search(vi):
        words.add("tôi")
    for match in SELF_TA_RE.finditer(vi):
        before = re.findall(r"\w+", vi[:match.start()].lower())
        if not before or before[-1] not in NOT_SELF_TA:
            words.add("ta")
    return words


AT_TYPO_RE = re.compile(
    r"\b(ất)\b(?=\s+(?:sẽ|phải|có|là|không|chẳng|hẳn|nhất\s+định|thành|bị|được|sắp|đã|gặp|chết|thua|mất|nhận|tự)\b)",
    re.IGNORECASE,
)


def _plural_collapsed(source, vi):
    """True when an exclusively plural first-person Chinese pronoun was translated as singular."""
    if not PLURAL_ZH_RE.search(source) or SINGULAR_ZH_RE.search(source):
        return False
    if VI_PLURAL_SELF_RE.search(vi):
        return False
    return bool(self_words(vi) & {"ta", "tôi"} or VI_SINGULAR_ROLE_RE.search(vi))


def direct_address(source, vi, characters):
    """Drop a mismatched redundant pronoun only after an unambiguous named vocative."""
    if not re.search(r"[你您](?!们)", source):
        return vi
    matches = [c for c in characters if any(
        len(form) >= 2 and re.match(rf"^\s*{re.escape(form)}[\s，,！!、]*[你您](?!们|的)", source)
        for form in [c.get("zh") or "", *(c.get("aliases") or [])] if form)]
    if len(matches) != 1:
        return vi
    name = matches[0].get("vi")
    wrong = {"male": "cô|chị|nàng|bà", "female": "anh|chàng|ông"}.get(matches[0].get("gender"))
    if not name or not wrong:
        return vi
    # Do not eat kinship nouns or titles such as cô nương, anh trai, ông nội.
    verbs = r"đã|đang|sẽ|chết|đi|đến|làm|sao|đừng|hãy|có|muốn|biết|mau|ở|về|chạy|nghe"
    return re.sub(rf"^(\s*{re.escape(name)}\s*[,!]\s*)(?:{wrong})\s+(?=(?:{verbs})\b)",
                  r"\1", vi, count=1, flags=re.I)


def unverified_short_fragment(line, source):
    """A clipped OCR fragment with a modal and a bare numeral needs matching audio."""
    fragment = re.fullmatch(r"[该該应應须須需]([〇零一二两兩三四五六七八九十0-9])[。！!…]*", source.strip())
    if line.get("subtitle_primary") != "ocr" or not fragment:
        return False
    from subtitle_timeline import normalize_numbers

    number = normalize_numbers(fragment[1])
    heard = [*(line.get("subtitle_asr") or []), line.get("subtitle_retry") or ""]
    return not any(number in re.findall(r"\d+", normalize_numbers(text)) for text in heard)


def unsupported_short_count(line, source, vi):
    if not unverified_short_fragment(line, source):
        return False
    return re.search(r"\b(?:[0-9]+|một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười)\b", vi, re.I) is not None


def guard_unclear_dialogue(line, vi):
    return UNCLEAR_DIALOGUE if unverified_short_fragment(line, mandarin(line)) else vi


FUTURE_SELF_TITLE_RE = re.compile(
    r"(?:有一天|总有一天|将来|迟早|日后|以后|早晚)[^，。！？]{0,16}叫我(?:一声)?(?:师兄|师姐|师叔|前辈)"
)
SENIOR_HAIL_RE = re.compile(r"(?:师兄|师姐|师叔|前辈)[，。！？、,.!?\s]*$")
JUNIOR_LISTENER_RE = re.compile(
    r"\b(?:đệ|muội|con|cháu|em)\s+(?:cũng\s+)?(?:(?:sẽ|phải)\s+){1,2}gọi\b", re.I
)
FUTURE_RANK_NOTE = "a future rank claim does not reverse how the speaker addresses the senior listener now"


def future_rank_inversion(previous, line, vi, previous_label, label):
    """Use an adjacent, short senior vocative from the same verified direction."""
    if not label or label != previous_label or "?" in label or ">" not in label:
        return False
    previous_source = mandarin(previous)
    return bool(
        -100 <= line["start_ms"] - previous["end_ms"] <= 900
        and len(HAN.findall(previous_source)) <= 9
        and SENIOR_HAIL_RE.search(previous_source)
        and FUTURE_SELF_TITLE_RE.search(mandarin(line))
        and JUNIOR_LISTENER_RE.search(vi)
    )


def line_problems(line, vi, bible, grouped=False):
    """Deterministic problems of one translated line, as retry notes (hard problems first).

    In a sentence cut over several cards (`grouped`) negation and numbers may sit in a neighbouring piece:
    group_problems checks those on the whole sentence instead."""
    source = mandarin(line)
    if not vi or (HAN.search(source) and not any(ch.isalpha() for ch in vi)):
        return ["the line is empty"]
    problems = []
    if impostor_reversed(source, vi):
        problems.append(IMPOSTOR_NOTE)
    if unsupported_short_count(line, source, vi):
        problems.append("this short OCR-only fragment has no evidence of a counted person or thing; "
                        "do not invent a count, use context to render the uncertain utterance")
    if "\ufffd" in vi:
        # The API cut a multi-byte character in two: the line is cut off and would be read aloud as noise.
        problems.append("it contains a broken character (U+FFFD) and may be cut off; write the whole line again")
    if re.search(r"[>＞]|\(\?\)", vi):
        problems.append("it contains a speaker label; write only the Vietnamese in the last column")
    if HAN.search(vi):
        problems.append("it contains Chinese characters; write Vietnamese only")
    leaks = detect_pinyin_leaks(source, vi)
    if leaks:
        problems.append("Pinyin " + ", ".join(f"'{w}' for {zh}" for w, zh in leaks) + "; use Sino-Vietnamese")
    foreign = list(dict.fromkeys(detect_english_leaks(vi) + detect_foreign_words(vi)))
    if foreign:
        problems.append("non-Vietnamese words " + ", ".join(f"'{w}'" for w in foreign))
    if not grouped:
        problems += meaning_problems(source, vi, bible)
        if question_rendered_as_statement(source, vi):
            problems.append("the Chinese asks a question; use a Vietnamese question, not a statement")
        if _plural_collapsed(source, vi):
            problems.append("the Chinese uses plural first-person (我们/咱们/我等) — keep it plural (e.g. 'chúng ta', 'bọn thuộc hạ'), not singular")
    if direct_address(source, vi, (bible or {}).get("characters") or []) != vi:
        problems.append("the pronoun conflicts with the named listener's gender. Keep the name and omit the pronoun")
    hail = respectful_hail(source)
    if hail and re.search(r"\bngươi\b", vi.lower()):
        problems.append(f"the line respectfully addresses {hail}; do not call them 'ngươi'")
    syllables = len(vi.split())
    if line.get("budget"):
        if syllables > line["budget"] * 1.25 + 1:
            problems.append(f"too long: {syllables} syllables but the narrator has room for {line['budget']}; say it more briefly")
    elif syllables > seconds(line) * SYLLABLES_PER_SECOND + 4:
        problems.append(f"too long to read in {seconds(line):.1f}s; say it more briefly")
    return problems


def _is_historical_bible(bible):
    if not isinstance(bible, dict):
        return False
    if bible.get("setting") == "historical":
        return True
    profile = bible.get("profile")
    pid = profile.get("id") if isinstance(profile, dict) else profile
    return pid in ("co-trang", "xuyen-khong", "tien-hiep")


def meaning_problems(source, vi, bible):
    problems = []
    if experiential_negation_reversed(source, vi):
        problems.append("the Chinese negation describes a past experience, not a prohibition; "
                        "keep who or what it concerns, the place if stated, and what has never happened")
    elif detect_dropped_negation(source, vi):
        problems.append("the Chinese clause is negative but the Vietnamese is affirmative; keep the negation with its verb")
    if ambush_reduced_to_killing(source, vi):
        problems.append("the Chinese describes an ambush or interception; keep that action "
                        "and do not assert the target was killed unless the scene establishes it")
    if cultivation_group_split(source, vi):
        problems.append("the cultivation level modifies the people or creatures immediately after it; "
                        "keep one group at that level, not two groups joined by 'và', 'lẫn' or 'cùng'")
    if possibility_stated_as_fact(source, vi):
        problems.append("the Chinese says this outcome is possible, not certain; keep 'có thể', 'có khi' or an equivalent")
    if impossibility_rendered_as_difficulty(source, vi):
        problems.append(IMPOSSIBILITY_NOTE)
    note = quantity_note(source, vi, bible)
    if note:
        problems.append(note.replace("CRITICAL: ", ""))
    if _is_historical_bible(bible) and re.search(r"\bthầy\s+mo\b", vi, re.I):
        problems.append(
            "never use 'thầy mo' in a Chinese historical/tribal/xianxia setting; "
            "use 'Vu sư' (class/profession), 'Vu y' (healer), or 'Đại Vu' (supreme shaman or direct address)"
        )
    return problems


def respectful_hail(source):
    """The respectful form of address the line calls its listener by (师父，… / 大哥你…), or ''."""
    from postcheck_rules import RESPECTFUL_VOCATIVES, _is_vocative  # postcheck imports translate: load lazily

    plain = re.sub(r"[姑新]娘", "|", source)
    return next((token for token in RESPECTFUL_VOCATIVES if token in plain and _is_vocative(plain, token)), "")


def group_problems(lines, first, last, best, bible):
    """Negation and numbers checked on one sentence cut over the cards lines[first:last]."""
    if last - first < 2 or any(i not in best for i in range(first, last)):
        return []
    from postcheck_rules import VI_IMPLIED_NEGATION, VI_NEGATION, ZH_NEGATION, ZH_NEGATION_EXEMPT

    zh = "".join(mandarin(lines[i]) for i in range(first, last))
    vi = " ".join(best[i][0] for i in range(first, last))
    problems = meaning_problems(zh, vi, bible)
    negated = ZH_NEGATION.search(ZH_NEGATION_EXEMPT.sub("", zh))
    if (negated and not re.search(r"[？?吗呢]", zh) and not VI_NEGATION.search(vi) and not VI_IMPLIED_NEGATION.search(vi)
            and not any("negation" in p for p in problems)):
        problems.append(f"the sentence says {negated.group(0)} (negation) but the Vietnamese pieces lost it")
    return [f"in the sentence over lines {first + 1}-{last}: {p}" for p in problems]


def _match_case(template, replacement):
    if template.isupper():
        return replacement.upper()
    if template[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def _fix_common_typos(vi, historical=False):
    vi = AT_TYPO_RE.sub(lambda m: _match_case(m.group(1), "ắt"), vi)
    if historical:
        vi = re.sub(r"\b(mỏ mạch)\b", lambda m: _match_case(m.group(1), "mạch khoáng"), vi, flags=re.IGNORECASE)
        vi = re.sub(r"\b(cao danh đại tính)\b", lambda m: _match_case(m.group(1), "cao tính đại danh"), vi, flags=re.IGNORECASE)
    return vi


def finish_line(line, vi, profile, characters=(), *, subordinate=False, uncertain_rank=False):
    source = mandarin(line)
    if unsupported_short_count(line, source, vi):
        return UNCLEAR_DIALOGUE
    if re.fullmatch(r"\s*我[，,。…]*\s*", source):
        self_word = vi.strip().rstrip(".,…").casefold()
        # An isolated "I" provides no formal status, and a known junior cannot claim the senior's "ta".
        if self_word in {"thuộc hạ", "nô tài", "nô tỳ", "tiểu nhân", "mạt tướng", "bề tôi"} or (
                (subordinate or uncertain_rank) and self_word in {"ta", "tao"}):
            vi = "Tôi…"
    if re.search(r"(?:我们|咱们|我等|吾等)的人[。！!？?…\s]*$", source):
        vi = re.sub(r"(?<!của )\bngười ta(?=[.!?…\s]*$)",
                    lambda m: _match_case(m[0], "người của chúng ta"), vi, flags=re.I)
    if re.match(r"(?:我们|咱们|我等|吾等)这(?:些|群|帮)人", source):
        vi = re.sub(r"^những người này\b", lambda m: _match_case(m[0], "chúng ta"), vi, flags=re.I)
    vi = direct_address(source, vi, characters)
    if re.match(r"^老夫(?!人)", source.strip()) and not re.search(r"\blão\s+phu\b", vi, re.I):
        # The wording is first-person even when Vision or the translator names the wrong speaker.
        for item in characters:
            name = item.get("vi") or ""
            if name and not any(form and form in source for form in (item.get("zh"), *(item.get("aliases") or []))):
                revised = re.sub(rf"^\s*{re.escape(name)}(?=\s|[,.!?]|$)", "Lão phu", vi, count=1, flags=re.I)
                if revised != vi:
                    vi = revised
                    break
    vi = fix_approx_tens(source, vi)
    if profile.historical:
        vi = fix_register_mix(vi)
    vi = _fix_common_typos(vi, historical=profile.historical)
    if HAN.search(vi):
        vi = " ".join(HAN.sub("", vi).split())
    # Every line is a separate voice-over card: start it with a capital like the subtitle exports expect.
    # (A line that opens on a figure, "98 người đều xếp trước ngươi", keeps its lowercase word.)
    first = next((k for k, ch in enumerate(vi) if not ch.isspace() and not ch in "\"'“”‘’([«-—…"), None)
    if first is not None and vi[first].isalpha() and vi[first].islower():
        vi = vi[:first] + vi[first].upper() + vi[first + 1:]
    return vi
