"""Build a subtitle-led dialogue timeline before classifying the voices."""

from bisect import bisect_left, bisect_right
from difflib import SequenceMatcher
from functools import lru_cache
import re

from subtitle_evidence import units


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


def normalize_numbers(text):
    """Normalize Chinese numerals to Arabic digits for cross-track equivalence checks."""
    return CN_NUM_RUN.sub(lambda m: _cn_to_int(m.group(0)), text)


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
            # Avoid trailing comma or splitting common 2-char Chinese particles/pronouns (这么/那么/什么/怎么)
            if idx == len(caption) - 1 and p in "，,、；;：:":
                continue
            if p in "，," and idx + 1 < len(caption) and caption[idx:idx + 2] in ("这么", "那么", "什么", "怎么", "这个", "那个", "不是", "可以", "因为", "所以", "如果"):
                continue
            # Do not drop terminal punctuation before a single trailing character (e.g. 饿死。了 -> 饿死了。).
            if idx == len(caption) - 2 and p in "。！？!?":
                trailing_terminal = p
                continue
            out.append(p)
    if trailing_terminal and not (out and out[-1] in "。！？!?"):
        out.append(trailing_terminal)
    return "".join(out)


def _duplicates(row, nearby):
    words = compact(row["zh"])
    substantial = [
        cue for cue in nearby
        if min(row["end_ms"], cue["end_ms"]) - max(row["start_ms"], cue["start_ms"])
        >= max(140, (row["end_ms"] - row["start_ms"]) * 0.35)
    ]
    if not substantial or not words:
        return False
    text = "".join(compact(cue["zh"]) for cue in substantial)
    if len(words) > len(text) + 2:
        return False
    match = SequenceMatcher(None, _syllables(words), _syllables(text), autojunk=False)
    matched_size = sum(block.size for block in match.get_matching_blocks())
    if ((len(words) == 2 and (words in text or matched_size == 2))
            or (len(words) == 3 and matched_size == 3)):
        return any(min(row["end_ms"], cue["end_ms"]) - max(row["start_ms"], cue["start_ms"])
                   >= (row["end_ms"] - row["start_ms"]) * 0.55 for cue in substantial)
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
    aunt_contexts = {compact(cue["text"]) for cue in cues
                     if cue["samples"] >= 3 and cue["confidence"] >= 0.92 and "婶娘" in cue["text"]}
    for cue in cues:
        single_frame = kind == "ocr" and cue["samples"] == 1
        if kind == "ocr" and cue["confidence"] < (0.92 if cue["samples"] >= 3 else 0.94):
            continue
        start, end = cue["start_ms"], min(audio_ms, cue["end_ms"])
        text = compact(cue["text"])
        if len(text) < 2 or end - start < 250 or is_sound_effect(text):
            continue
        if len(text) == 2 and kind == "ocr" and cue["confidence"] < 0.94:
            continue
        indices = range(bisect_left(starts, start - 7400), bisect_right(starts, end + 2600))
        overlapping = [i for i in indices
                       if min(end, lines[i]["end_ms"]) - max(start, lines[i]["start_ms"]) >=
                       max(80, min(end - start, lines[i]["end_ms"] - lines[i]["start_ms"]) * 0.45)]
        spoken = "".join(compact(lines[i]["zh"]) for i in overlapping)
        if single_frame and (len(spoken) < 2 or len(text) > len(spoken) + 2
                             or (spoken not in text and not near_match(text, spoken))):
            continue
        # For lower-confidence (<0.94) OCR cues with a 1-char conflict, defer to downstream
        # phonetic gate unless corroborated. High-confidence (>=0.94) full-frame OCR wins
        # on homophones (e.g. 金蟾/清心草/泉心石/锄头生粮) while preserving subtitle_asr.
        aunt_corroborated = (len(aunt_contexts) >= 2 and text in aunt_contexts
                             and any(spoken.replace(alias, "婶娘", 1) == text
                                     for alias in ("师娘", "神娘", "沈娘")))
        if (kind == "ocr" and cue["confidence"] < 0.94 and len(spoken) == len(text)
                and sum(a != b for a, b in zip(spoken, text)) == 1 and not aunt_corroborated):
            continue
        if protected_conflict(text, spoken):
            continue
        if any(len(compact(lines[i]["zh"])) >= len(text) + 4
               and normalize_numbers(text) in normalize_numbers(compact(lines[i]["zh"]))
               for i in overlapping):
            continue
        aligned = [i for i in indices if near_match(text, compact(lines[i]["zh"]))
                   and start - 700 <= lines[i]["start_ms"] <= end + 2600]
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
        safe = {i for i in aligned if len(compact(lines[i]["zh"])) <= len(text) + 1}
        for i in overlapping:
            comp_i = compact(lines[i]["zh"])
            if (normalize_numbers(comp_i) in normalize_numbers(text)
                    or _syllables(comp_i) == _syllables(text)
                    or (len(comp_i) <= len(text)
                        and sum(b.size for b in SequenceMatcher(None, _syllables(comp_i), _syllables(text), autojunk=False).get_matching_blocks()) >= max(2, len(comp_i) * 0.75))):
                safe.add(i)
        proposal = (row, safe)
        if aunt_corroborated:
            safe.update(overlapping)
        if single_frame or aunt_corroborated or near_match(text, spoken) or (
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
        if _duplicates(row, accepted[max(0, pos - 3):pos + 3]):
            continue
        fragment = compact(row["zh"]).replace("哪儿", "哪")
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
    # Prevent slight timestamp overlaps between adjacent turns (e.g. ASR tail overlapping next OCR cue).
    cleaned = []
    for row in merged:
        if cleaned and cleaned[-1]["end_ms"] > row["start_ms"]:
            trimmed = row["start_ms"]
            if trimmed - cleaned[-1]["start_ms"] >= 100:
                cleaned[-1] = {**cleaned[-1], "end_ms": trimmed}
        cleaned.append(row)
    return cleaned
