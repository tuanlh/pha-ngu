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
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                a_idx = j1 + offset
                c_idx = i1 + offset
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

    for cue in cues:
        single_frame = kind == "ocr" and cue["samples"] == 1
        if kind == "ocr" and cue["confidence"] < 0.92:
            continue
        start, end = cue["start_ms"], min(audio_ms, cue["end_ms"])
        text = compact(cue["text"])
        if end - start < 250 or is_sound_effect(text):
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
            asr_snippets = [lines[i]["zh"] for i in overlapping]
            row = {
                "start_ms": start,
                "end_ms": end,
                "zh": cue["text"],
                "subtitle_primary": kind,
                "subtitle_asr": asr_snippets,
            }
            punctuated = transfer_punctuation(cue["text"], asr_snippets)
            if punctuated != cue["text"]:
                row["zh_punctuated"] = punctuated
            proposals.append((row, set(overlapping)))
            continue
        in_long_spoken = _part_of_long_asr(text, spoken)
        if kind == "ocr" and cue["samples"] < 3 and cue["confidence"] < 0.94 and not (single_frame and in_long_spoken):
            continue
        if single_frame and (
            len(spoken) < 2
            or (not in_long_spoken and (len(text) > len(spoken) + 2
                                        or (spoken not in text and not near_match(text, spoken))))
        ):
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
        if protected_conflict(text, spoken) and not single_char_ocr_override and not homophone_num_override and not split_covered:
            continue
        if any(len(compact(lines[i]["zh"])) >= len(text) + 4
               and normalize_numbers(text) in normalize_numbers(compact(lines[i]["zh"]))
               for i in overlapping) and not split_covered:
            continue
        aligned = [i for i in indices if near_match(text, compact(lines[i]["zh"]))
                   and start - 700 <= lines[i]["start_ms"] <= end + 2600]
        asr_snippets = [lines[i]["zh"] for i in overlapping]
        # A look-alike misread (吃永 for 吃水) that forms no word where the heard character does is repaired.
        shown, repairs = (ocr_repair.repair(cue["text"], spoken, _same_syllable) if kind == "ocr"
                          else (cue["text"], []))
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
        if single_frame or corroborated or single_char_ocr_override or homophone_num_override or split_covered or near_match(text, spoken) or (
            aligned and any(len(compact(lines[i]["zh"])) >= (2 if len(text) == 2 else 3) for i in aligned)
        ):
            proposals.append(proposal)
        else:
            pending.append(proposal)

    for (row, matched), decoded in zip(pending, retry([row for row, _ in pending]), strict=True):
        expected, heard = compact(row["zh"]), compact(decoded)
        min_heard = 2 if len(expected) == 2 else 3
        if len(heard) >= min_heard and near_match(expected, heard) and not protected_conflict(expected, heard):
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

    accepted = []
    consumed = set()
    for row, indices in sorted(proposals, key=lambda proposal: proposal[0]["start_ms"]):
        if (accepted and row["start_ms"] < accepted[-1]["end_ms"]) or consumed.intersection(indices):
            continue
        accepted.append(row)
        consumed.update(indices)
    anchor_starts = [row["start_ms"] for row in accepted]
    if not anchor_starts:
        return lines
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
    return cleaned
