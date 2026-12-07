"""Catch and repair OCR misreads of look-alike characters (永/水, 晴/睛, 己/已, 末/未).

A subtitle character is treated as misread only when three independent signals agree:
1. the character the ASR heard at the same position differs and is not a homophone of it;
2. the on-screen character makes no dictionary word with its neighbours, while the heard one does;
3. the two characters look alike when drawn (rendered glyph similarity), which is how OCR fails.

Without a CJK font the glyph test is unavailable and nothing is repaired.
"""
from functools import lru_cache
import os
from pathlib import Path
import re

import vietphrase

HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
GLYPH_SIMILAR = 0.85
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


def repair(text, heard, homophone=None):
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
    for pos, seen, new, _ in found:
        chars[han_positions[pos]] = new
    return "".join(chars), [(seen, new) for _, seen, new, _ in found]
