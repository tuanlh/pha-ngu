"""Deterministic Sino-Vietnamese (Hán-Việt) readings for Chinese characters.

Readings come from backend/data/hanviet.json (built by qa/build_hanviet.py from the MIT
hanviet-pinyin-wordlist). Each character maps Mandarin pinyin with tone digits to its readings, so the
contextual pinyin of a word picks the right reading for polyphones such as 长 (trường / trưởng).
"""
from functools import lru_cache
from itertools import permutations
import json
from pathlib import Path
import re
import unicodedata

DATA_PATH = Path(__file__).resolve().parent / "data" / "hanviet.json"
HAN = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
# Readings preferred inside personal names and titles when a pinyin has several Sino-Vietnamese forms.
NAME_PREFERENCES = {"司": "tư", "仓": "thương", "曾": "tăng"}
# Widely used alternative readings missing from the word list (accepted when validating, never generated).
ALT_READINGS = {"时": ("thì",), "時": ("thì",), "栓": ("thuyên",), "丫": ("a",), "华": ("hoa",), "也": ("dã",)}


@lru_cache(maxsize=1)
def table():
    try:
        return json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


TONE_MARKS = "̣̀́̃̉"
OLD_STYLE_TONE = re.compile(rf"([oOuU])([aAeEyY])([{TONE_MARKS}])$")


def modern_tone(syllable):
    """Move the tone of open oa/oe/uy syllables onto the first vowel (hoả → hỏa, thuỷ → thủy)."""
    decomposed = unicodedata.normalize("NFD", syllable or "")
    if re.search(r"^[qQ]", decomposed):
        return unicodedata.normalize("NFC", decomposed)
    return unicodedata.normalize("NFC", OLD_STYLE_TONE.sub(r"\1\3\2", decomposed))


def _nfc(text):
    # Word by word: the qu- exemption in modern_tone only looks at the start of its input (A Quý, not A Qúy).
    return re.sub(r"\S+", lambda match: modern_tone(match.group()), unicodedata.normalize("NFC", text or ""))


def readings(char):
    """All attested readings of one character, most common pinyin first."""
    found = [_nfc(value) for value in ALT_READINGS.get(char, ())]
    for values in (table().get(char) or {}).values():
        for value in values:
            value = _nfc(value)
            if value not in found:
                found.append(value)
    return found


@lru_cache(maxsize=4096)
def _context_pinyin(text):
    try:
        from pypinyin import Style, lazy_pinyin
    except ImportError:
        return tuple("" for _ in text)
    result = lazy_pinyin(text, style=Style.TONE3, neutral_tone_with_five=True, errors=lambda chars: [""] * len(chars))
    return tuple(result) if len(result) == len(text) else tuple("" for _ in text)


def reading(char, pinyin="", name=False):
    """The best single reading for a character; empty when the character is unknown."""
    entry = table().get(char) or {}
    if not entry:
        return ""
    candidates = entry.get(pinyin) or entry.get("*") or next(iter(entry.values()))
    # Inside names a preferred reading wins even when context pinyin picked another one (曾 as surname: tăng).
    if name and NAME_PREFERENCES.get(char) in readings(char):
        return NAME_PREFERENCES[char]
    return _nfc(candidates[0])


def transliterate(text, name=True, capitalize=True):
    """Syllable-by-syllable Hán-Việt for a Han string; returns "" if any character is unknown."""
    if not text or not all(HAN.fullmatch(ch) for ch in text):
        return ""
    syllables = []
    for char, pinyin in zip(text, _context_pinyin(text)):
        value = reading(char, pinyin, name=name)
        if not value:
            return ""
        syllables.append(value[:1].upper() + value[1:] if capitalize else value)
    return " ".join(syllables)


def is_valid_reading(char, syllable):
    syllable = _nfc(syllable).lower()
    return any(_nfc(value).lower() == syllable for value in readings(char))


def name_mismatches(zh, vi):
    """Positions where a 1-to-1 Vietnamese rendering of a Han name uses a non-Sino-Vietnamese syllable.

    Returns [] when the rendering matches, or when it is not syllable-aligned with the Chinese (a
    translated title or a descriptive rendering cannot be checked character by character).
    """
    han = [ch for ch in zh if HAN.fullmatch(ch)]
    words = _nfc(vi).split()
    if not han or len(han) != len(zh) or len(words) != len(han):
        return []
    words = [word.strip(".,!?;:\"'") for word in words]
    mismatches = [
        {"zh": char, "vi": word, "expected": readings(char)}
        for char, word in zip(han, words)
        if readings(char) and not is_valid_reading(char, word)
    ]
    # Vietnamese may reorder a title before the name (陈将军 → Tướng quân Trần): accept any order.
    if mismatches and len(han) <= 6 and any(
            all(not readings(c) or is_valid_reading(c, w) for c, w in zip(han, order))
            for order in permutations(words)):
        return []
    return mismatches
