"""Build a subtitle-led dialogue timeline before classifying the voices."""

from bisect import bisect_left, bisect_right
from difflib import SequenceMatcher
from functools import lru_cache
from collections import Counter
import re

from subtitle_evidence import units
import ocr_repair


CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
             "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}
CN_NUM_RUN = re.compile(r"[零〇一二两三四五六七八九十百千]+")
SOUND_EFFECT = re.compile(r"^[咳哈嘿嘻呜呵]{2,}$")
FILLER_CHAR = frozenset("啊哦嗯呃额唉哎呀哇啦咯了")
PUNCT_CHARS = set("，,、；;：:。！？!?")
# A video's OCR cards count as its dialogue script once enough steady cards agree with the speech.
TRACK_MIN_CARDS = 20
TRACK_AGREEMENT = 0.75


def compact(text):
    return "".join(match[0] for match in units(text))


def _cn_to_int(token):
    """Convert simple spoken Chinese numerals (<10000) to an Arabic integer string."""
    if not token:
        return token
    if all(ch in CN_DIGITS for ch in token):
        return "".join(str(CN_DIGITS[ch]) for ch in token)
    total = 0
    current = 0
    for ch in token:
        if ch in CN_DIGITS:
            current = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            unit = CN_UNITS[ch]
            if current == 0:
                current = 1
            total += current * unit
            current = 0
        else:
            return token
    # Spoken short form: a digit right after 百/千 counts the next place down (六百五 is 650, 六百零五 is 605).
    if len(token) >= 2 and token[-1] in CN_DIGITS and CN_UNITS.get(token[-2], 0) >= 100:
        current *= CN_UNITS[token[-2]] // 10
    return str(total + current)


# Protect 两 when it is the weight/silver unit (tael/lạng), e.g. 一两, 6两, 八两银, 两七钱,
# so normalize_numbers does not turn 一两 into 12 or 6两 into 62.
TAEL_UNIT_RE = re.compile(
    r"(?<=[零〇一二三四五六七八九十百千万\d])两|两(?=[银钱分厘白肥瘦肉猪]|[一二三四五六七八九\d]钱)"
)
TAEL_PLACEHOLDER = "\uE000"


def normalize_numbers(text):
    """Normalize Chinese numerals to Arabic digits while preserving 两 used as the tael unit."""
    masked = TAEL_UNIT_RE.sub(TAEL_PLACEHOLDER, text)
    normalized = CN_NUM_RUN.sub(lambda m: _cn_to_int(m.group(0)), masked)
    return normalized.replace(TAEL_PLACEHOLDER, "两")


def is_sound_effect(text):
    return bool(SOUND_EFFECT.fullmatch(compact(text)))


ARABIC_NUM_RUN = re.compile(r"\d+")
CN_DIGIT_STR = "零一二三四五六七八九"


def _int_to_cn(token):
    """Convert an Arabic integer (<10000) to spoken Mandarin characters for phonetic alignment."""
    if not token.isdigit():
        return token
    n = int(token)
    if n >= 10000:
        return "".join(CN_DIGIT_STR[int(d)] for d in token)
    if n == 0:
        return "零"
    parts = []
    for unit_val, unit_ch in ((1000, "千"), (100, "百"), (10, "十"), (1, "")):
        digit, n = divmod(n, unit_val)
        if digit:
            if unit_val == 10 and digit == 1 and not parts:
                parts.append(unit_ch)
            else:
                parts.append(CN_DIGIT_STR[digit] + unit_ch)
        elif parts and n and parts[-1] != "零":
            parts.append("零")
    return "".join(parts)


def numbers_to_cn(text):
    """Expand Arabic digits to spoken Chinese so pypinyin produces Mandarin syllables for numbers."""
    return ARABIC_NUM_RUN.sub(lambda m: _int_to_cn(m.group(0)), text)


@lru_cache(maxsize=2048)
def _syllables(text):
    from pypinyin import lazy_pinyin
    return tuple(lazy_pinyin(numbers_to_cn(text)))


def _same_syllable(a, b):
    """Two characters read alike (toneless): a homophone, which is the ASR's kind of error, not OCR's."""
    return _syllables(a) == _syllables(b)


def _fuzzy_syl(syl):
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


@lru_cache(maxsize=2048)
def _fuzzy_syllables(text):
    return tuple(_fuzzy_syl(s) for s in _syllables(text))


def _is_subtuple(sub, seq):
    n = len(sub)
    return n > 0 and any(seq[i:i + n] == sub for i in range(len(seq) - n + 1))


def _part_of_long_asr(cap_text, asr_text):
    """True when an OCR card is a verified clause/name slice inside a longer merged ASR turn."""
    if len(asr_text) < len(cap_text) + 1 or len(cap_text) < 2:
        return False
    cn, an = normalize_numbers(cap_text), normalize_numbers(asr_text)
    if cn in an:
        return True
    sc, sa = _fuzzy_syllables(cap_text), _fuzzy_syllables(asr_text)
    if len(sc) >= 2 and _is_subtuple(sc, sa):
        return True
    if len(cap_text) < 3:
        return False
    char_m = sum(b.size for b in SequenceMatcher(None, cn, an, autojunk=False).get_matching_blocks())
    if char_m >= len(cn) * 0.75:
        return True
    if len(sc) >= 3:
        syl_m = sum(b.size for b in SequenceMatcher(None, sc, sa, autojunk=False).get_matching_blocks())
        if syl_m >= len(sc) * 0.75:
            return True
    return False


def _homophone_numeral_asr_override(cue, kind, text, spoken):
    """Allow high-confidence multi-frame OCR to win when ASR misheard Han chars as Chinese numerals
    (e.g. 破铜罐里取微量钨 vs 破铜罐里取这两钨, 出枪齐 vs 出枪七一)."""
    if kind != "ocr" or cue["samples"] < 2 or cue["confidence"] < 0.985:
        return False
    if not near_match(text, spoken):
        return False
    na = normalize_numbers(KINSHIP_NUM_RE.sub("", text))
    nb = normalize_numbers(KINSHIP_NUM_RE.sub("", spoken))
    if re.findall(r"\d+", na):
        return False
    if re.findall(r"[不没无未非]", na) != re.findall(r"[不没无未非]", nb):
        return False
    text_syls = set(_fuzzy_syllables(text))
    spoken_nums = [ch for ch in re.findall(r"[零〇一二两三四五六七八九十百千]", spoken) if ch not in text]
    return bool(spoken_nums) and any(syl in text_syls for ch in spoken_nums for syl in _fuzzy_syllables(ch))


def near_match(caption, observed):
    if not observed:
        return False
    cap_n = normalize_numbers(caption)
    obs_n = normalize_numbers(observed)
    score = SequenceMatcher(None, cap_n, obs_n, autojunk=False)
    longest = score.find_longest_match().size
    if score.ratio() >= 0.66 or (longest >= 3 and longest == len(obs_n)):
        return True
    if len(cap_n) == 2 and len(obs_n) >= 2 and (cap_n in obs_n or obs_n in cap_n):
        return True
    # Also allow phonetic match when ASR heard homophones (e.g. 金蝉 vs 金蟾, 青心草 vs 清心草,
    # or fast-spoken numerals like 25文一升 vs 二叔一声).
    syl_c = _syllables(caption)
    syl_o = _syllables(observed)
    if min(len(syl_c), len(syl_o)) >= 2:
        syl_score = SequenceMatcher(None, syl_c, syl_o, autojunk=False)
        if syl_score.ratio() >= 0.72:
            return True
        matched_syl = sum(block.size for block in syl_score.get_matching_blocks())
        if len(syl_o) >= 3 and matched_syl >= len(syl_o) * 0.75 and len(syl_c) <= len(syl_o) + 3:
            return True
    return False


KINSHIP_NUM_RE = re.compile(r"(?:大|二|三|四|五)(?:叔|伯|哥|姐|弟|妹|爷|娘|婶|狗子)|老(?:大|二|三|四|五)")


def _is_subseq(sub, seq):
    it = iter(seq)
    return all(item in it for item in sub)


def protected_conflict(a, b):
    # Keep existing spoken numbers and negation if the two tracks genuinely disagree.
    # Normalize Chinese numerals <-> Arabic digits first so "一共9株" matches "一共九株",
    # and strip kinship/nickname numerals (e.g. 二叔, 二狗子) before comparing quantities.
    na = normalize_numbers(KINSHIP_NUM_RE.sub("", a))
    nb = normalize_numbers(KINSHIP_NUM_RE.sub("", b))
    nums_a, nums_b = re.findall(r"\d+", na), re.findall(r"\d+", nb)
    if nums_b and not _is_subseq(nums_b, nums_a):
        return True
    neg = r"[不没无未非]"
    heard_neg = re.findall(neg, nb)
    return bool(heard_neg and re.findall(neg, na) != heard_neg)


def transfer_punctuation(caption, asr_texts):
    """Project pause commas and sentence-ending punctuation from ASR onto unpunctuated OCR text."""
    if not caption or not asr_texts or any(ch in PUNCT_CHARS for ch in caption):
        return caption
    # Build punctuated ASR string inserting a comma between consecutive ASR segments.
    pieces = []
    for raw in asr_texts:
        piece = (raw or "").strip()
        if not piece:
            continue
        if pieces and pieces[-1][-1] not in PUNCT_CHARS:
            pieces.append("，")
        pieces.append(piece)
    asr_joined = "".join(pieces)
    if not asr_joined:
        return caption

    # Map each core character in ASR to any immediately following punctuation.
    asr_chars = []
    punct_after = {}
    for ch in asr_joined:
        if ch in PUNCT_CHARS:
            if asr_chars:
                # Keep strongest punctuation if multiple occur
                existing = punct_after.get(len(asr_chars) - 1, "")
                if ch in "？！!?" or not existing:
                    punct_after[len(asr_chars) - 1] = ch
        elif units(ch):
            asr_chars.append(ch)
    if not asr_chars or not punct_after:
        return caption

    cap_syl = _syllables(caption)
    asr_syl = _syllables("".join(asr_chars))
    if len(cap_syl) != len(caption) or len(asr_syl) != len(asr_chars):
        matcher = SequenceMatcher(None, caption, "".join(asr_chars), autojunk=False)
    else:
        matcher = SequenceMatcher(None, cap_syl, asr_syl, autojunk=False)

    cap_punct = {}
    aligned = {}
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                a_idx = j1 + offset
                c_idx = i1 + offset
                aligned[c_idx] = a_idx
                if a_idx in punct_after:
                    cap_punct[c_idx] = punct_after[a_idx]
        elif tag == "replace" and (i2 - i1) == (j2 - j1):
            for offset in range(i2 - i1):
                a_idx = j1 + offset
                c_idx = i1 + offset
                if a_idx in punct_after:
                    cap_punct[c_idx] = punct_after[a_idx]

    if not cap_punct:
        return caption
    out = []
    trailing_terminal = None
    for idx, ch in enumerate(caption):
        out.append(ch)
        p = cap_punct.get(idx)
        if p:
            if (p in "，," and idx == 0 and len(caption) >= 4
                    and ch not in "爹娘爸妈哥姐弟妹爷奶巫喂哎啊欸嗯哦呸嘿哈呵哼哟好是对行不得"):
                # A leading one-character fragment may be half of a misheard compound.
                # Keep normal clause pauses and common one-character calls or interjections.
                left = aligned.get(idx)
                if left is None or aligned.get(idx + 1) != left + 1:
                    continue
            # Never split inside an Arabic numeral run (e.g. 2800 -> 28，00).
            if caption[idx].isdigit() and idx + 1 < len(caption) and caption[idx + 1].isdigit():
                continue
            # Avoid trailing comma, 1-char tail split (e.g. 全部处，斩), or splitting common 2-char Chinese particles/pronouns
            if idx == len(caption) - 1 and p in "，,、；;：:":
                continue
            if p in "，," and idx == len(caption) - 2 and len(caption) >= 4:
                continue
            if p in "，," and idx + 1 < len(caption) and caption[idx:idx + 2] in ("这么", "那么", "什么", "怎么", "这个", "那个", "不是", "可以", "因为", "所以", "如果"):
                continue
            # Do not drop terminal punctuation before a single trailing character (e.g. 饿死。了 -> 饿死了。),
            # and never inject an internal period '。' mid-card (e.g. 扬。言); allow mid-card '！'/'？' only between clauses.
            if p in "。！？!?" and idx < len(caption) - 1:
                if idx == len(caption) - 2:
                    trailing_terminal = p
                elif p in "！？!?" and idx >= 1 and len(caption) - 1 - idx >= 2:
                    out.append(p)
                continue
            out.append(p)
    if trailing_terminal and not (out and out[-1] in "。！？!?"):
        out.append(trailing_terminal)
    return "".join(out)


def _duplicates(row, nearby):
    words = compact(row["zh"])
    row_dur = max(1, row["end_ms"] - row["start_ms"])
    substantial = [
        cue for cue in nearby
        if min(row["end_ms"], cue["end_ms"]) - max(row["start_ms"], cue["start_ms"])
        >= max(140, min(row_dur, max(1, cue["end_ms"] - cue["start_ms"])) * 0.45)
    ]
    if not substantial or not words:
        return False
    text = "".join(compact(cue["zh"]) for cue in substantial)
    if len(words) > len(text) + 2:
        return False
    match = SequenceMatcher(None, _fuzzy_syllables(words), _fuzzy_syllables(text), autojunk=False)
    matched_size = sum(block.size for block in match.get_matching_blocks())
    if ((len(words) == 2 and (words in text or matched_size == 2))
            or (len(words) == 3 and matched_size == 3)):
        return any(min(row["end_ms"], cue["end_ms"]) - max(row["start_ms"], cue["start_ms"])
                   >= row_dur * 0.55 for cue in substantial)
    return match.ratio() >= 0.58 or (len(words) >= 4 and matched_size >= len(words) * 0.70)


def _mostly_inside(line, start, end):
    return min(end, line["end_ms"]) - max(start, line["start_ms"]) >= max(1, line["end_ms"] - line["start_ms"]) * 0.75


def _same_words(heard, shown):
    a, b = compact(heard), compact(shown)
    return (3 <= len(a) <= len(b) + 1
            and SequenceMatcher(None, _fuzzy_syllables(a), _fuzzy_syllables(b), autojunk=False).ratio() >= 0.8)


def _resembles(heard, shown):
    """True when at least half of the shorter text's sounds appear, in order, in the other."""
    a, b = _fuzzy_syllables(compact(heard)), _fuzzy_syllables(compact(shown))
    blocks = SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    return bool(a and b) and 2 * sum(block.size for block in blocks) >= min(len(a), len(b))


def _may_be_heard_as(line, card, start, end):
    """Whether a heard line can be the card's own audio: it sounds alike, or is a mishearing of about the same
    length that begins and ends with the card. Anything else spoken meanwhile is a different sentence."""
    return _resembles(line["zh"], card) or (
        abs(line["start_ms"] - start) <= 700 and abs(line["end_ms"] - end) <= 700
        and abs(len(compact(line["zh"])) - len(compact(card))) <= 2)


def _script_backing(text, start, end, lines, starts, others):
    """How the speech stands behind a dialogue-track card: "heard" (its words, or a mishearing of them, are
    there), "unheard" (nothing was recognized under it, so its audio must still hold speech) or None (other
    speech runs under it, which the card would wrongly replace). `others` are the neighbouring cards' words."""
    near = range(bisect_left(starts, start - 7400), bisect_right(starts, end + 4000))
    if any(abs(lines[i]["start_ms"] - start) <= 4000 and _same_words(lines[i]["zh"], text) for i in near):
        return "heard"
    under = [lines[i] for i in near
             if min(end, lines[i]["end_ms"]) - max(start, lines[i]["start_ms"])
             >= 0.5 * max(1, min(end - start, lines[i]["end_ms"] - lines[i]["start_ms"]))]
    own, foreign = [], []
    for line in under:
        if _may_be_heard_as(line, text, start, end):
            own.append(line)
        elif not any(_resembles(line["zh"], other) for other in others):   # not another card's sentence
            foreign.append(line)
    if foreign:
        # One short mishearing that lies inside the card (火龙 for 葫芦); more than that is other speech.
        line = foreign[0]
        if (len(under) > 1 or not _mostly_inside(line, start, end)
                or abs(len(compact(line["zh"])) - len(text)) > 2):
            return None
        return "heard"
    return "heard" if own else "unheard"


def _covered_by(line, cards):
    """True when the cards on screen around a heard line already hold its words, split over several cards.

    Single misheard characters are fine; two unmatched in a row may be words no card has, so the line stays."""
    words = compact(line["zh"])
    shown = "".join(compact(card["zh"]) for card in cards
                    if min(line["end_ms"], card["end_ms"]) - max(line["start_ms"], card["start_ms"]) >= -300)
    sounds = _fuzzy_syllables(words)
    if len(words) < 4 or not shown or len(sounds) != len(words):
        return False
    found = set()
    for block in SequenceMatcher(None, sounds, _fuzzy_syllables(shown), autojunk=False).get_matching_blocks():
        found.update(range(block.a, block.a + block.size))
    return len(found) >= len(words) * 0.7 and not any(
        k not in found and k + 1 not in found for k in range(len(words) - 1))


def _without_card_words(line, cards):
    """A heard line that begins or ends with a card's whole sentence keeps only the words no card shows.

    你这儿有没有什么书 next to the card 有没有什么书 leaves 你这儿 before it; the card's words are not said twice.
    Returns the line unchanged, its shortened copy, or None when nothing but the card is left."""
    for card in cards:
        words = compact(line["zh"])
        shown = _fuzzy_syllables(compact(card["zh"]))
        sounds = _fuzzy_syllables(words)
        size = len(shown)
        # Only a line spoken while the card showed: the same words said again later are a new sentence.
        shared = min(line["end_ms"], card["end_ms"]) - max(line["start_ms"], card["start_ms"])
        if (size < 4 or len(sounds) != len(words) or len(words) <= size
                or shared < (card["end_ms"] - card["start_ms"]) * 0.5):
            continue
        allowed = 1 if size >= 5 else 0
        if sum(a != b for a, b in zip(sounds[-size:], shown)) <= allowed:
            rest, start = words[:-size], line["start_ms"]
            end = min(line["end_ms"], card["start_ms"]) if card["start_ms"] > start + 200 else line["end_ms"]
        elif sum(a != b for a, b in zip(sounds[:size], shown)) <= allowed:
            rest, start = words[size:], max(line["start_ms"], card["end_ms"])
            end = max(line["end_ms"], start + 120 * len(words[size:]))
        else:
            continue
        if len(rest) < 2:
            return None
        line = {**line, "zh": rest, "start_ms": start, "end_ms": end}
    return line


def _card_row(cue, start, end, asr_snippets, kind="ocr"):
    row = {"start_ms": start, "end_ms": end, "zh": cue["text"], "subtitle_primary": kind,
           "subtitle_asr": asr_snippets}
    punctuated = transfer_punctuation(cue["text"], asr_snippets)
    if punctuated != cue["text"]:
        row["zh_punctuated"] = punctuated
    return row


def _is_dialogue_track(cues, lines):
    """True when this video's steady OCR cards mostly say what is heard: they are the script of the film.

    Then a card the recognizer misheard or missed is still a spoken line. On-screen text that is not
    dialogue (signs, captions of its own) agrees with the speech only by chance and stays unverified."""
    steady = [cue for cue in cues
              if cue["samples"] >= 3 and cue["confidence"] >= 0.98 and len(compact(cue["text"])) >= 4]
    if len(steady) < TRACK_MIN_CARDS:
        return False
    starts = [row["start_ms"] for row in lines]
    agree = 0
    for cue in steady:
        near = [compact(lines[i]["zh"])
                for i in range(bisect_left(starts, cue["start_ms"] - 9000), bisect_right(starts, cue["end_ms"] + 1500))
                if lines[i]["end_ms"] > cue["start_ms"] - 1500]
        text = compact(cue["text"])
        agree += any(near_match(text, heard) for heard in near) or near_match(text, "".join(near))
    return agree >= len(steady) * TRACK_AGREEMENT


def _drop_transition_overlaps(proposals):
    """Drop short OCR transition cues that concatenate the previous and next OCR cues during a fade/cut."""
    if len(proposals) < 3:
        return proposals
    kept = []
    for k, proposal in enumerate(proposals):
        if 0 < k < len(proposals) - 1:
            prev_row, mid_row, next_row = proposals[k - 1][0], proposal[0], proposals[k + 1][0]
            if (prev_row.get("subtitle_primary") == "ocr"
                    and mid_row.get("subtitle_primary") == "ocr"
                    and next_row.get("subtitle_primary") == "ocr"
                    and mid_row["end_ms"] - mid_row["start_ms"] <= 500
                    and mid_row["start_ms"] - prev_row["end_ms"] <= 200
                    and next_row["start_ms"] - mid_row["end_ms"] <= 200):
                a, m, b = compact(prev_row["zh"]), compact(mid_row["zh"]), compact(next_row["zh"])
                if len(a) >= 3 and len(b) >= 3 and len(m) >= len(a) + len(b) - 2 and m.startswith(a) and m.endswith(b):
                    continue
        kept.append(proposal)
    return kept


def collapse_unvoiced_ocr_echoes(rows):
    """Join a flickering long OCR card when its repeats have no words confirmed by speech."""
    def weak(row):
        retry = compact(row.get("subtitle_retry") or "")
        return (row.get("subtitle_primary") == "ocr" and not row.get("subtitle_asr")
                and 0 < len(retry) <= 2)

    def abuts(left, right):
        return 0 <= right["start_ms"] - left["end_ms"] <= 200

    kept = []
    i = 0
    while i < len(rows):
        row = rows[i]
        words = compact(row["zh"])
        if len(words) >= 8 and weak(row):
            j = i + 1
            if j + 1 < len(rows) and weak(rows[j]) and abuts(row, rows[j]):
                fragment = compact(rows[j]["zh"])
                if 3 <= len(fragment) < len(words) and words.endswith(fragment) and abuts(rows[j], rows[j + 1]):
                    j += 1
            if j < len(rows) and weak(rows[j]) and abuts(rows[j - 1], rows[j]) and words == compact(rows[j]["zh"]):
                kept.append({**row, "end_ms": rows[j]["end_ms"]})
                i = j + 1
                continue
        kept.append(row)
        i += 1
    return kept


def drop_unspoken_caption_flashes(rows):
    """Discard dense runs of flash captions when audio-only retries heard only filler."""
    def candidate(row):
        retry = compact(row.get("subtitle_retry") or "")
        return (row.get("subtitle_primary") == "ocr" and not row.get("subtitle_asr")
                and 0 < len(retry) <= 2 and set(retry) <= FILLER_CHAR
                and 0 < row["end_ms"] - row["start_ms"] <= 750 and len(compact(row["zh"])) >= 8)

    kept = []
    run = []
    discarded = set()

    def flush():
        if not run:
            return
        duration_ms = run[-1]["end_ms"] - run[0]["start_ms"]
        distinct = {compact(row["zh"]) for row in run}
        dense = sum(len(text) for text in distinct) * 1000 >= 20 * duration_ms
        if len(run) < 3 or len(distinct) != len(run) or duration_ms > 2000 or not dense:
            kept.extend(run)
        else:
            discarded.update(distinct)
        run.clear()

    for row in rows:
        if not candidate(row):
            flush()
            kept.append(row)
        else:
            if run and row["start_ms"] - run[-1]["end_ms"] > 100:
                flush()
            run.append(row)
    flush()
    return [row for row in kept if not (candidate(row) and compact(row["zh"]) in discarded)]


def merge_shared_speech_caption_suffixes(rows):
    """Keep one cue when a short OCR suffix and its expansion cite the same utterance."""
    kept = []
    for row in rows:
        previous = kept[-1] if kept else None
        if (previous and previous.get("subtitle_primary") == row.get("subtitle_primary") == "ocr"
                and 0 <= row["start_ms"] - previous["end_ms"] <= 50
                and 0 < previous["end_ms"] - previous["start_ms"] <= 400
                and 0 < row["end_ms"] - previous["start_ms"] <= 1200):
            speech = previous.get("subtitle_asr") or ()
            if len(speech) == 1 and speech == row.get("subtitle_asr"):
                spoken = normalize_numbers(compact(speech[0]))
                first = normalize_numbers(compact(previous["zh"]))
                second = normalize_numbers(compact(row["zh"]))
                if (len(first) >= 7 and spoken == first and second.endswith(first)
                        and 1 <= len(second) - len(first) <= 4):
                    kept[-1] = {**previous, "end_ms": row["end_ms"]}
                    continue
        kept.append(row)
    return kept


def drop_ocr_preview_echoes(rows, retry):
    """Drop an unvoiced preview of the next two spoken subtitle cards."""
    def backed(row):
        words = compact(row["zh"])
        for fragment in (*(row.get("subtitle_asr") or ()), row.get("subtitle_retry") or ""):
            spoken = compact(fragment)
            if len(spoken) >= 2 and words.startswith(spoken) and set(words[len(spoken):]) <= FILLER_CHAR:
                return True
        return False

    pending = []
    for index, (preview, first, second) in enumerate(zip(rows, rows[1:], rows[2:])):
        if (preview.get("subtitle_primary") != "ocr" or preview.get("subtitle_asr") or preview.get("subtitle_retry")
                or not 0 < preview["end_ms"] - preview["start_ms"] <= 750
                or not 0 <= first["start_ms"] - preview["end_ms"] <= 1000
                or not 0 <= second["start_ms"] - first["end_ms"] <= 750):
            continue
        words = compact(preview["zh"])
        if len(words) >= 8 and words == compact(first["zh"]) + compact(second["zh"]) and backed(first) and backed(second):
            pending.append((index, words))
    if not pending:
        return rows
    heard = retry([rows[index] for index, _ in pending])
    dropped = set()
    for (index, words), observation in zip(pending, heard, strict=True):
        if observation is None:
            continue
        observed = compact(observation)
        if observed and not any(words[offset:offset + 2] in observed for offset in range(len(words) - 1)):
            dropped.add(index)
    return [row for index, row in enumerate(rows) if index not in dropped]


def fuse(lines, evidence, audio_ms, retry):
    """Prefer verified cues and preserve ASR in the gaps. Retry is an audio-only decoder."""
    kind = evidence.get("kind")
    if kind not in {"text", "ocr"}:
        return lines
    starts = [row["start_ms"] for row in lines]
    pending = []
    proposals = []
    cues = sorted(evidence["cues"], key=lambda row: row["start_ms"])
    # Two-character words that stable OCR cues show again and again (a recurring name or form of address).
    recurring = Counter(
        word for text in {compact(cue["text"]) for cue in cues if cue["samples"] >= 3 and cue["confidence"] >= 0.92}
        for word in {text[k:k + 2] for k in range(len(text) - 1)}
    )
    def _cues_cover_span(span_start, span_end, asr_len):
        return sum(
            len(compact(other["text"])) for other in cues
            if (kind != "ocr" or other["confidence"] >= 0.92)
            and min(other["end_ms"], span_end) - max(other["start_ms"], span_start) >= 80
        ) >= asr_len - 2

    dialogue_track = kind == "ocr" and _is_dialogue_track(cues, lines)
    needs_speech = set()   # script cards nothing was recognized under: kept only if their audio holds speech
    cue_starts = [cue["start_ms"] for cue in cues]

    for cue in cues:
        single_frame = kind == "ocr" and cue["samples"] == 1
        if kind == "ocr" and cue["confidence"] < 0.92:
            continue
        start, end = cue["start_ms"], min(audio_ms, cue["end_ms"])
        text = compact(cue["text"])
        if end - start < 250 or is_sound_effect(text):
            continue
        # On a dialogue track a clear card needs no matching words, only speech that is not something else.
        # A card that is mostly digits (a counter, a stat panel 道行+30) or stays far longer than it takes to
        # say (a sign, a watermark) is not taken on the track's word.
        digits = sum(ch.isdigit() for ch in text)
        backing = None
        if (dialogue_track and (not digits or sum(not ch.isdigit() for ch in text) >= 3)
                and end - start <= 2000 + 350 * len(text)
                and cue["confidence"] >= (0.99 if single_frame else 0.98 if len(text) == 1 else 0.95)):
            others = [words for other in cues[bisect_left(cue_starts, start - 4000):bisect_right(cue_starts, end + 4000)]
                      if (words := compact(other["text"])) != text]
            backing = _script_backing(text, start, end, lines, starts, others)
        scripted = backing is not None
        if len(text) == 1 and scripted and not single_frame:
            heard_here = [i for i in range(bisect_left(starts, start - 1000), bisect_right(starts, end))
                          if _mostly_inside(lines[i], start, end) and len(compact(lines[i]["zh"])) <= 2]
            row = _card_row(cue, start, end, [lines[i]["zh"] for i in heard_here])
            if backing == "heard":
                proposals.append((row, set(heard_here)))
            else:
                needs_speech.add(id(row))
                pending.append((row, set(heard_here)))
            continue
        if len(text) == 1:
            if kind != "ocr" or cue["samples"] < 2 or cue["confidence"] < 0.98:
                continue
        elif len(text) < 2:
            continue
        if len(text) == 2 and kind == "ocr" and cue["confidence"] < 0.94:
            continue
        indices = range(bisect_left(starts, start - 7400), bisect_right(starts, end + 2600))
        overlapping = [i for i in indices
                       if min(end, lines[i]["end_ms"]) - max(start, lines[i]["start_ms"]) >=
                       max(80, min(end - start, lines[i]["end_ms"] - lines[i]["start_ms"]) * 0.45)]
        spoken = "".join(compact(lines[i]["zh"]) for i in overlapping)
        if len(text) == 1:
            if len(spoken) != 1 or _syllables(text) != _syllables(spoken):
                continue
            proposals.append((_card_row(cue, start, end, [lines[i]["zh"] for i in overlapping], kind),
                              set(overlapping)))
            continue
        in_long_spoken = _part_of_long_asr(text, spoken)
        if kind == "ocr" and cue["samples"] < 3 and cue["confidence"] < 0.94 and not (single_frame and in_long_spoken):
            continue
        weak_single = single_frame and (
            len(spoken) < 2
            or (not in_long_spoken and (len(text) > len(spoken) + 2
                                        or (spoken not in text and not near_match(text, spoken)))))
        if weak_single and not scripted:
            continue
        # For lower-confidence (<0.94) OCR cues with a 1-char conflict, defer to downstream
        # phonetic gate unless corroborated. High-confidence (>=0.94) full-frame OCR wins
        # on homophones (e.g. 金蟾/清心草/泉心石/锄头生粮) while preserving subtitle_asr.
        # A 1-char conflict is still OCR's when the OCR word around it recurs in other stable cues.
        diff = [k for k, (a, b) in enumerate(zip(spoken, text)) if a != b] if len(spoken) == len(text) else []
        corroborated = len(diff) == 1 and any(
            recurring[text[k:k + 2]] >= 2 for k in (diff[0] - 1, diff[0]) if 0 <= k and k + 2 <= len(text))
        if (kind == "ocr" and cue["confidence"] < 0.94 and len(spoken) == len(text)
                and len(diff) == 1 and not corroborated):
            continue
        split_covered = any(
            _part_of_long_asr(text, compact(lines[i]["zh"]))
            and _cues_cover_span(lines[i]["start_ms"], lines[i]["end_ms"], len(compact(lines[i]["zh"])))
            for i in overlapping
        ) or (
            len(overlapping) >= 2
            and in_long_spoken
            and _cues_cover_span(
                min(lines[i]["start_ms"] for i in overlapping),
                max(lines[i]["end_ms"] for i in overlapping),
                len(spoken),
            )
        )
        single_digit_map = str.maketrans("零〇一二两三四五六七八九", "001223456789")
        single_char_ocr_override = (
            kind == "ocr"
            and cue["samples"] >= 3
            and cue["confidence"] >= 0.98
            and len(spoken) == len(text)
            and sum(a != b for a, b in zip(spoken.translate(single_digit_map), text.translate(single_digit_map))) <= 1
        )
        homophone_num_override = _homophone_numeral_asr_override(cue, kind, text, spoken)
        # On a dialogue track, a number or negation heard in a different sentence does not speak against the card.
        card_stands = scripted and ((cue["samples"] >= 3 and cue["confidence"] >= 0.98)
                                    or not near_match(text, spoken))
        if (protected_conflict(text, spoken) and not single_char_ocr_override and not homophone_num_override
                and not split_covered and not card_stands):
            if dialogue_track and not digits and cue["samples"] >= 3 and cue["confidence"] >= 0.98 and 2 <= len(text) <= 12:
                # A longer ASR utterance can contain competing audio (for instance lyrics). Ask for just
                # this card's audio and require a lexical match; unrelated sound does not confirm dialogue.
                row = _card_row(cue, start, end, [lines[i]["zh"] for i in overlapping], kind)
                pending.append((row, set()))
            continue
        if any(len(compact(lines[i]["zh"])) >= len(text) + 4
               and normalize_numbers(text) in normalize_numbers(compact(lines[i]["zh"]))
               for i in overlapping) and not split_covered:
            continue
        aligned = [i for i in indices if near_match(text, compact(lines[i]["zh"]))
                   and start - 700 <= lines[i]["start_ms"] <= end + 2600]
        asr_snippets = [lines[i]["zh"] for i in overlapping]
        # A look-alike misread (吃永 for 吃水) that forms no word where the heard character does is repaired.
        shown, repairs = (ocr_repair.repair(
            cue["text"], spoken, _same_syllable,
            protect_measures=cue["samples"] >= 3 and cue["confidence"] >= 0.98,
        ) if kind == "ocr" else (cue["text"], []))
        row = {
            "start_ms": start,
            "end_ms": end,
            "zh": shown,
            "subtitle_primary": kind,
            "subtitle_asr": asr_snippets,
        }
        if repairs:
            row["ocr_repairs"] = repairs
        punctuated = transfer_punctuation(shown, asr_snippets)
        if punctuated != shown:
            row["zh_punctuated"] = punctuated
        safe = {i for i in aligned if len(compact(lines[i]["zh"])) <= len(text) + 1}
        for i in overlapping:
            comp_i = compact(lines[i]["zh"])
            if (normalize_numbers(comp_i) in normalize_numbers(text)
                    or _syllables(comp_i) == _syllables(text)
                    or (len(comp_i) <= len(text)
                        and sum(b.size for b in SequenceMatcher(None, _syllables(comp_i), _syllables(text), autojunk=False).get_matching_blocks()) >= max(2, len(comp_i) * 0.75))):
                safe.add(i)
        proposal = (row, safe)
        if corroborated or single_char_ocr_override or homophone_num_override:
            safe.update(overlapping)
        if scripted:
            # What was heard while the card showed, and is no longer than it, is a mishearing of the card.
            safe.update(i for i in overlapping if _mostly_inside(lines[i], start, end)
                        and len(compact(lines[i]["zh"])) <= len(text) + 1)
        if backing == "heard" or (single_frame and not weak_single) or corroborated or single_char_ocr_override or homophone_num_override or split_covered or near_match(text, spoken) or (
            aligned and any(len(compact(lines[i]["zh"])) >= (2 if len(text) == 2 else 3) for i in aligned)
        ):
            proposals.append(proposal)
        else:
            if backing == "unheard":
                needs_speech.add(id(row))
            pending.append(proposal)

    for (row, matched), decoded in zip(pending, retry([row for row, _ in pending]), strict=True):
        expected, heard = compact(row["zh"]), compact(decoded)
        min_heard = 2 if len(expected) == 2 else 3
        # A silent title card or system panel decodes to nothing; a script card only needs some speech.
        if (id(row) in needs_speech and heard) or (
                len(heard) >= min_heard and near_match(expected, heard) and not protected_conflict(expected, heard)):
            row["subtitle_retry"] = decoded
            if "zh_punctuated" not in row:
                punctuated = transfer_punctuation(row["zh"], [decoded])
                if punctuated != row["zh"]:
                    row["zh_punctuated"] = punctuated
            # Consume same-length/short overlapping ASR mishearings when audio retry confirmed the OCR shout
            # (e.g. OCR 走起 confirmed by retry while chunk ASR misheard 都听。 over the same span).
            row_dur = max(1, row["end_ms"] - row["start_ms"])
            for i in range(bisect_left(starts, row["start_ms"] - 1000), bisect_right(starts, row["end_ms"])):
                overlap = min(row["end_ms"], lines[i]["end_ms"]) - max(row["start_ms"], lines[i]["start_ms"])
                if overlap >= row_dur * 0.75 and len(compact(lines[i]["zh"])) <= len(expected) + 1:
                    matched.add(i)
            proposals.append((row, matched))

    # A heard line belongs to the card it overlaps most. A card may also match the same words said again a
    # moment later (石像怎么会说话 / 石像不会说话, a shout repeated); that must not drop the second card.
    proposals.sort(key=lambda proposal: proposal[0]["start_ms"])
    proposals = _drop_transition_overlaps(proposals)
    owner = {}
    for number, (row, indices) in enumerate(proposals):
        for i in indices:
            share = min(row["end_ms"], lines[i]["end_ms"]) - max(row["start_ms"], lines[i]["start_ms"])
            if i not in owner or share > owner[i][0]:
                owner[i] = (share, number)
    accepted = []
    consumed = set()
    consumer = {}
    for number, (row, indices) in enumerate(proposals):
        if accepted and row["start_ms"] < accepted[-1]["end_ms"]:
            continue
        taken = consumed.intersection(indices)
        own = any(owner[i][1] == number and owner[i][0] > 0 for i in indices)
        # Without speech of its own, a card that reads like the one holding its words is that card read twice.
        if taken and not own and any(near_match(compact(row["zh"]), consumer[i]) or compact(row["zh"]) in consumer[i]
                                     for i in taken):
            continue
        accepted.append(row)
        for i in indices:
            consumer.setdefault(i, compact(row["zh"]))
        consumed.update(indices)
    anchor_starts = [row["start_ms"] for row in accepted]
    if not anchor_starts:
        return lines
    # Cards whose words were found among the lines they replace. The aligner can place a sentence seconds
    # early or late; a heard line that repeats a card still without its words is that card's own audio.
    voiced = {id(row) for row, indices in proposals
              if any(near_match(compact(row["zh"]), compact(lines[i]["zh"])) for i in indices)}
    # Unmatched ASR stays available unless it is a short repeated word between verified cues.
    remainder = []
    for index, row in enumerate(lines):
        if index in consumed:
            continue
        if is_sound_effect(row["zh"]):
            continue
        pos = bisect_right(anchor_starts, row["start_ms"])
        # Drop stray ASR sub-fragments whose span is >=80% contained inside an accepted subtitle cue.
        row_dur = max(1, row["end_ms"] - row["start_ms"])
        if any(
            min(row["end_ms"], cue["end_ms"]) - max(row["start_ms"], cue["start_ms"]) >= row_dur * 0.80
            for cue in accepted[max(0, pos - 2):pos + 2]
        ):
            continue
        if _duplicates(row, accepted[max(0, pos - 4):pos + 5]):
            continue
        if dialogue_track:
            drifted = next((card for card in accepted[max(0, pos - 4):pos + 5]
                            if id(card) not in voiced and abs(card["start_ms"] - row["start_ms"]) <= 4000
                            and _same_words(row["zh"], card["zh"])), None)
            if drifted is not None:
                voiced.add(id(drifted))
                continue
            if _covered_by(row, accepted[max(0, pos - 4):pos + 5]):
                continue
            # Mostly under a card at least as long: the card's audio heard wrong (上当 for 上道).
            if any(min(row["end_ms"], card["end_ms"]) - max(row["start_ms"], card["start_ms"]) >= row_dur * 0.5
                   and len(compact(row["zh"])) <= len(compact(card["zh"])) + 1
                   and _may_be_heard_as(row, card["zh"], card["start_ms"], card["end_ms"])
                   for card in accepted[max(0, pos - 2):pos + 2]):
                continue
        fragment = compact(row["zh"]).replace("哪儿", "哪")
        left = accepted[pos - 1] if pos > 0 else None
        right = accepted[pos] if pos < len(accepted) else None
        left_txt = compact(left["zh"]).replace("哪儿", "哪") if left else ""
        right_txt = compact(right["zh"]).replace("哪儿", "哪") if right else ""
        # Drop abutting early-audio prefix or late-audio suffix duplicates
        # (e.g. ASR '跪过当今龙兴圣皇帝' ending right as OCR card '跪过当今龙兴圣皇帝你配吗' begins).
        if len(fragment) >= 3:
            if (right and len(fragment) < len(right_txt)
                    and row["start_ms"] <= right["start_ms"] + 250
                    and row["end_ms"] <= right["end_ms"] + 250
                    and right["start_ms"] - row["end_ms"] <= 400
                    and right_txt.startswith(fragment)):
                continue
            if (left and len(fragment) < len(left_txt)
                    and row["start_ms"] >= left["start_ms"] - 250
                    and row["end_ms"] >= left["end_ms"] - 250
                    and row["start_ms"] - left["end_ms"] <= 400
                    and left_txt.endswith(fragment)):
                continue
        # Drop phantom ASR boundary head/tail leaks (e.g. 什 before 什么时候, 喂 before 喂头猪, 吃多少 after 偷吃了多少)
        # and inter-cue bridge echoes spanning tail(left)+head(right) (e.g. 女子话二狗子 between 女子说话了 and 二狗子从今以后).
        if 0 < len(fragment) <= 8:
            if len(fragment) <= 3:
                if (left and left["end_ms"] - 250 <= row["start_ms"] <= left["end_ms"] + 600
                        and _is_subseq(fragment, left_txt[-(len(fragment) + 3):])):
                    continue
                if (right and right["start_ms"] - 600 <= row["end_ms"] <= right["start_ms"] + 250
                        and (right_txt.startswith(fragment) or (len(fragment) == 1 and fragment in right_txt[:2]))):
                    continue
            if len(fragment) >= 2 and any(
                0 <= k < len(accepted) - 1
                and accepted[k]["start_ms"] - 250 <= row["start_ms"]
                and row["end_ms"] <= accepted[k + 1]["end_ms"] + 250
                and accepted[k + 1]["start_ms"] - accepted[k]["end_ms"] <= 3500
                and _is_subseq(
                    fragment,
                    compact(accepted[k]["zh"]).replace("哪儿", "哪")[-6:]
                    + compact(accepted[k + 1]["zh"]).replace("哪儿", "哪")[:6],
                )
                for k in (pos - 1, pos)
            ):
                continue
        if pos and pos < len(accepted) and 0 < len(fragment) <= 3:
            left, right = accepted[pos - 1], accepted[pos]
            prior = accepted[pos - 2] if pos >= 2 else left
            nearby = compact(prior["zh"] + left["zh"] + right["zh"]).replace("哪儿", "哪")
            if (left["end_ms"] <= row["start_ms"] < right["start_ms"]
                    and right["start_ms"] - left["end_ms"] <= 5600
                    and all(char in nearby for char in fragment)
                    and (fragment in nearby or prior["end_ms"] >= left["start_ms"] - 500)):
                continue
        if dialogue_track:
            row = _without_card_words(row, accepted[max(0, pos - 2):pos + 3])
            if row is None:
                continue
        remainder.append(row)

    merged = sorted(accepted + remainder, key=lambda row: row["start_ms"])
    # Guarantee strictly non-overlapping timestamps without letting ASR-only lines chop verified OCR cues.
    cleaned = []
    for row in merged:
        if cleaned and cleaned[-1]["end_ms"] > row["start_ms"]:
            prev = cleaned[-1]
            if prev.get("subtitle_primary") and not row.get("subtitle_primary"):
                if row["end_ms"] - prev["end_ms"] >= 200:
                    row = {**row, "start_ms": prev["end_ms"]}
                else:
                    continue
            elif not prev.get("subtitle_primary") and row.get("subtitle_primary"):
                if row["start_ms"] - prev["start_ms"] >= 200:
                    cleaned[-1] = {**prev, "end_ms": row["start_ms"]}
                elif not _duplicates(prev, [row]) and prev["end_ms"] - row["end_ms"] >= 200:
                    cleaned[-1] = row
                    cleaned.append({**prev, "start_ms": row["end_ms"]})
                    continue
                else:
                    cleaned[-1] = row
                    continue
            else:
                trimmed = row["start_ms"]
                if trimmed - prev["start_ms"] >= 150:
                    cleaned[-1] = {**prev, "end_ms": trimmed}
                elif row["end_ms"] - prev["end_ms"] >= 150:
                    row = {**row, "start_ms": prev["end_ms"]}
                else:
                    continue
        cleaned.append(row)
    if kind != "ocr":
        return cleaned
    cleaned = drop_unspoken_caption_flashes(collapse_unvoiced_ocr_echoes(cleaned))
    cleaned = merge_shared_speech_caption_suffixes(cleaned)
    return ocr_repair.reconcile_variants(drop_ocr_preview_echoes(cleaned, retry), _same_syllable)
