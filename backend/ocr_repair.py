"""Catch and repair OCR misreads of look-alike characters (永/水, 晴/睛, 己/已, 末/未).

A subtitle character is treated as misread only when three independent signals agree:
1. the character the ASR heard at the same position differs and is not a homophone of it;
2. the on-screen character makes no dictionary word with its neighbours, while the heard one does;
3. the two characters look alike when drawn (rendered glyph similarity), which is how OCR fails.

Without a CJK font the glyph test is unavailable and nothing is repaired.
"""
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from functools import lru_cache
import os
from pathlib import Path
import re

import vietphrase

HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
GLYPH_SIMILAR = 0.85
# A spelling the film's own subtitles show in at least this many lines, and that the audio supports, wins over a rarer one.
MIN_RECURRENCE = 3
MIN_CONFUSIONS = 2
# An on-screen character already inside this many dictionary words with its neighbours (司马家: 司马, 马家, 司马家)
# is a real word, not a misread; a name's odd character (玄 in 玄心石) forms at most one.
MAX_SEEN_WORDS = 1
FONT_CANDIDATES = (
    "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simsun.ttc", "C:/Windows/Fonts/simhei.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
)


@lru_cache(maxsize=1)
def _font():
    try:
        from PIL import ImageFont
    except ImportError:
        return None
    for path in (os.environ.get("DUB_GLYPH_FONT"), *FONT_CANDIDATES):
        if path and Path(path).is_file():
            try:
                return ImageFont.truetype(path, 64)
            except OSError:
                continue
    return None


@lru_cache(maxsize=4096)
def _glyph(char):
    from PIL import Image, ImageDraw, ImageFilter
    import numpy as np
    image = Image.new("L", (80, 80), 0)
    ImageDraw.Draw(image).text((8, -4), char, fill=255, font=_font())
    image = image.filter(ImageFilter.GaussianBlur(3)).resize((20, 20), Image.BILINEAR)
    array = np.asarray(image, dtype=float)
    array -= array.mean()
    return array / (np.linalg.norm(array) + 1e-9)


def glyph_similarity(a, b):
    """Cosine similarity of two blurred rendered glyphs in [−1, 1]; 0.0 when no CJK font is available."""
    if a == b:
        return 1.0
    if not (_font() and HAN.fullmatch(a or "") and HAN.fullmatch(b or "")):
        return 0.0
    return float((_glyph(a) * _glyph(b)).sum())


def dictionary_hits(text, pos):
    """How many 2-3 character dictionary words of `text` cover position `pos`."""
    hits = 0
    for size in (2, 3):
        for start in range(max(0, pos - size + 1), min(pos, len(text) - size) + 1):
            if vietphrase.lookup(text[start:start + size]):
                hits += 1
    return hits


def word_doubts(ocr, asr, homophone=None):
    """Positions where the on-screen character forms no word but the heard one does.
    Each item is (position, seen, heard, glyph similarity). Only same-length Han strings are compared."""
    if not ocr or len(ocr) != len(asr):
        return []
    doubts = []
    for pos, (seen, heard) in enumerate(zip(ocr, asr)):
        if seen == heard or (homophone and homophone(seen, heard)):
            continue
        if dictionary_hits(ocr, pos) == 0 and dictionary_hits(ocr[:pos] + heard + ocr[pos + 1:], pos) > 0:
            doubts.append((pos, seen, heard, round(glyph_similarity(seen, heard), 2)))
    return doubts


def misreads(ocr, asr, homophone=None):
    """The word doubts whose two characters also look alike: OCR misreads to repair."""
    return [d for d in word_doubts(ocr, asr, homophone) if d[3] >= GLYPH_SIMILAR]


def repair(text, heard, homophone=None, *, protect_measures=False):
    """Return (repaired text, [(seen, heard)]): look-alike misreads replaced by the heard character.
    Punctuation in `text` is kept; `heard` is compared on Han characters only."""
    if re.search(r"[0-9０-９]", text + (heard or "")):
        return text, []  # Arabic numerals are not Han characters: the positions would not line up.
    han_positions = [k for k, ch in enumerate(text) if HAN.fullmatch(ch)]
    ocr = "".join(text[k] for k in han_positions)
    asr = "".join(HAN.findall(heard or ""))
    found = misreads(ocr, asr, homophone)
    if not found:
        return text, []
    chars = list(text)
    repairs = []
    for pos, seen, new, _ in found:
        # A rare measure word in a stable subtitle need not appear in the dictionary.
        # Glyph similarity alone cannot distinguish it from an ASR mistake after a numeral.
        if protect_measures and pos and ocr[pos - 1] in "零〇一二两三四五六七八九十百千万亿半":
            continue
        chars[han_positions[pos]] = new
        repairs.append((seen, new))
    return "".join(chars), repairs


def _han_chars(text):
    return "".join(HAN.findall(text or ""))


def _replace_han(text, index, new):
    """Replace the `index`-th Han character of `text`, keeping everything else."""
    count = -1
    for k, ch in enumerate(text):
        if HAN.fullmatch(ch):
            count += 1
            if count == index:
                return text[:k] + new + text[k + 1:]
    return text


def _single_disagreements(shown, heard):
    """[(index, neighbour before, neighbour after, shown char, heard char)] for each place where the two
    Han strings differ by exactly one character and agree on at least one side of it."""
    codes = SequenceMatcher(None, shown, heard, autojunk=False).get_opcodes()
    found = []
    for number, (tag, i1, i2, j1, j2) in enumerate(codes):
        if tag != "replace" or i2 - i1 != 1 or j2 - j1 != 1:
            continue
        before = shown[i1 - 1] if number and codes[number - 1][0] == "equal" else ""
        after = shown[i2] if number + 1 < len(codes) and codes[number + 1][0] == "equal" else ""
        if before or after:
            found.append((i1, before, after, shown[i1], heard[j1]))
    return found


def reconcile_variants(rows, homophone):
    """Make one on-screen spelling of a name or term consistent with what the audio supports.

    A single character the OCR read differently from the speech (玄珠 on screen while the speaker said 全珠)
    stays unrepaired when the two share no syllable. If another spelling of the same neighbouring characters
    (泉珠) is shown in at least MIN_RECURRENCE of the film's subtitle lines, is more frequent than the one
    on screen, and sounds like what was heard (but is not the heard character itself: that would let the
    ASR overrule the subtitle), the line gets that spelling. Two more checks keep it from rewriting real
    words: a spelling the speech confirms in any other line is never replaced (司马家 on screen, 司马懿 heard,
    while the film also shows 司马义 and says 司马家 elsewhere), and the ASR must be known to hear the new
    character as that sound in this film, in at least MIN_CONFUSIONS other lines (泉 shown, 全 heard). The
    on-screen character must also not sit inside more than MAX_SEEN_WORDS dictionary words (司马家).
    The evidence is the film itself, so no name or line is hard-coded. Returns new rows; each repaired row
    records the pair in `ocr_variant_repairs` and in `ocr_repairs`.
    """
    left, right = defaultdict(Counter), defaultdict(Counter)   # neighbour -> {character: lines it appears in}
    spoken = Counter()                                         # two-character pair -> lines where the speech says it too
    confused = Counter()                                       # (shown, heard) single-character disagreements
    for row in rows:
        if row.get("subtitle_primary") != "ocr":
            continue
        text = _han_chars(row["zh"])
        said = _han_chars(" ".join(row.get("subtitle_asr") or []))
        for a, b in {(text[k], text[k + 1]) for k in range(len(text) - 1)}:
            left[a][b] += 1
            right[b][a] += 1
            spoken[a + b] += (a + b) in said
        for _, _, _, shown, sounded in _single_disagreements(text, said):
            confused[shown, sounded] += 1

    def support(char, before, after):
        """Lines showing `char` beside the given neighbour(s): the better of the two sides."""
        return max(left[before][char] if before else 0, right[after][char] if after else 0)

    result = []
    for row in rows:
        shown, heard = _han_chars(row["zh"]), _han_chars(" ".join(row.get("subtitle_asr") or []))
        if row.get("subtitle_primary") != "ocr" or not shown or not heard:
            result.append(row)
            continue
        fixes = []
        for i1, before, after, seen, sounded in _single_disagreements(shown, heard):
            if homophone(seen, sounded):
                continue
            if spoken[before + seen] or spoken[seen + after]:
                continue   # the speech says this spelling elsewhere: it is a real word of the film
            if dictionary_hits(shown, i1) > MAX_SEEN_WORDS:
                continue
            own = support(seen, before, after)
            options = {}
            for char in {*(left[before] if before else ()), *(right[after] if after else ())}:
                if (char not in (seen, sounded) and homophone(char, sounded)
                        and confused[char, sounded] >= MIN_CONFUSIONS):
                    options[char] = support(char, before, after)
            if not options:
                continue
            best = max(options.values())
            winners = [char for char, count in options.items() if count == best]
            if len(winners) == 1 and best >= MIN_RECURRENCE and best > own:
                fixes.append((i1, seen, winners[0]))
        if not fixes:
            result.append(row)
            continue
        updated = {**row}
        for key in ("zh", "zh_punctuated"):
            if key in updated and _han_chars(updated[key]) == shown:
                for index, _, new in fixes:
                    updated[key] = _replace_han(updated[key], index, new)
        pairs = [[seen, new] for _, seen, new in fixes]
        updated["ocr_variant_repairs"] = pairs
        updated["ocr_repairs"] = [*(row.get("ocr_repairs") or []), *pairs]
        result.append(updated)
    return result
