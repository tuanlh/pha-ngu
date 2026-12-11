"""Cheap text clean-up before TTS: pauses, question marks and stray symbols.

The Vietnamese is already written (the translator wrote it for the screen), but VieNeu turns some of it into
the wrong prosody. What the engine does with punctuation, checked against its own normaliser:

* `...` and `…` become a full stop, so a hesitation in the middle of a line turns into a hard sentence break;
* a trailing comma becomes a full stop;
* quotes, brackets and dashes become commas, so a quoted title `phim "Tam Quốc" hay` is read with two pauses;
* a line without a final mark gets a full stop, so a question written without `?` falls instead of rising.

`prepare_text` fixes those and adds one comma to a long run-on line at a clause boundary. It is general
Vietnamese punctuation: no film names, no one-off patches. It changes no word of the dialogue (it drops only
punctuation, invisible characters and `[...]` tags that are not one of the cues VieNeu reads), and it never adds a
pause that would not fit the slot the export gives the line.
"""

import re
import unicodedata


# Seconds VieNeu needs for a line (fitted on real lines, see cloud_translate.TTS_BASE_SECONDS) and for one comma.
BASE_SECONDS = 0.27
SECONDS_PER_SYLLABLE = 0.20
COMMA_SECONDS = 0.15
# The export speeds a line up to fit its slot; do not add a pause when the line is already past this.
MAX_SPEEDUP = 1.25
# A line shorter than this reads fine without help.
MIN_SYLLABLES_FOR_COMMA = 9
# Words that open a new clause: a comma before them is where a speaker breathes.
# Left out on purpose: `nên`, `mà`, `còn`, `rồi`, `vì` (they also work as particles or inside a clause).
CLAUSE_STARTS = (
    "nhưng mà", "nhưng", "bởi vì", "cho nên", "tuy nhiên", "tuy", "nếu", "dù", "song", "vậy mà", "thế mà",
)
# A line without a final mark that ends on one of these is a question.
QUESTION_ENDINGS = (
    "phải không", "đúng không", "được không", "có không", "nhỉ", "hả", "hử", "chăng", "à", "ư",
)
# Cues VieNeu reads as non-verbal sounds; every other `[...]` tag is dropped.
KEEP_CUES = {"cười", "thở dài", "hắng giọng", "chuckle", "sigh", "clear throat"}

INVISIBLE = re.compile("[​‌‍⁠﻿]")
BRACKET = re.compile(r"\[([^\]]*)\]")
QUOTES = re.compile("[“”„‟«»「」『』《》\"]")
LEADING_MARKS = re.compile(r"^[\s\-–—•·,;:]+")
INNER_DASH = re.compile(r"\s+[\-–—]+\s+|\s*—\s*")
ELLIPSIS = re.compile(r"\s*(?:\.(?:\s*\.)+|…)[\s.…]*")
MARK_RUN = re.compile(r"[?!]{2,}")
SPACE_BEFORE = re.compile(r"\s+([,.;:!?])")
NO_SPACE_AFTER = re.compile(r"([,;:!?])(?=[^\W\d_])")
SENTENCE_END = ".!?"
TRAILING_COMMA = re.compile(r"[,;:]+$")


def _cue_or_drop(match):
    inner = match.group(1).strip().lower()
    return f"[{inner}]" if inner in KEEP_CUES else " "


def _tidy(text):
    text = SPACE_BEFORE.sub(r"\1", text)
    text = NO_SPACE_AFTER.sub(r"\1 ", text)
    text = re.sub(r"([,;:])(?:\s*[,;:])+", r"\1", text)
    text = re.sub(r"[,;:]+\s*([.!?])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def _ellipsis(text):
    text = ELLIPSIS.sub("…", text)
    text = re.sub(r"…\s*(?=[?!])", "", text)  # "Thật sao…?" keeps only the question mark
    text = re.sub(r"…\s*(?=\w)", ", ", text)  # a pause inside the line is a comma, not a sentence end
    text = text.replace("…", ".")
    return text


def _find_clause_start(words):
    """Index of the first word (not too close to either edge) that opens a clause, or None."""
    lowered = [word.lower().strip(",;:.!?") for word in words]
    for index in range(3, len(words) - 2):
        for start in CLAUSE_STARTS:
            parts = start.split()
            if lowered[index:index + len(parts)] != parts:
                continue
            after = lowered[index + len(parts)] if index + len(parts) < len(lowered) else ""
            if index + len(parts) > len(words) - 2 or after in ("sao", "thế", "vậy"):
                continue
            return index
    return None


def _with_clause_comma(text, slot_ms):
    body = text.rstrip(SENTENCE_END + " ")
    if re.search(r"[,;:.!?\[]", body):
        return text
    words = body.split()
    if len(words) < MIN_SYLLABLES_FOR_COMMA:
        return text
    if slot_ms is not None:
        read = BASE_SECONDS + SECONDS_PER_SYLLABLE * len(words) + COMMA_SECONDS
        if read > slot_ms / 1000 * MAX_SPEEDUP:
            return text
    index = _find_clause_start(words)
    if index is None:
        return text
    return " ".join(words[:index]) + ", " + " ".join(words[index:]) + text[len(body):]


def _with_question_mark(text):
    if not text or text[-1] in SENTENCE_END:
        return text
    lowered = text.lower()
    for ending in QUESTION_ENDINGS:
        if lowered == ending or lowered.endswith(" " + ending):
            return text + "?"
    return text


def prepare_text(vi, slot_ms=None):
    """The line as it is handed to VieNeu. `slot_ms` is the time the export gives the line (None: unknown)."""
    text = unicodedata.normalize("NFC", vi or "")
    text = INVISIBLE.sub("", text)
    text = BRACKET.sub(_cue_or_drop, text)
    text = QUOTES.sub("", text)
    text = INNER_DASH.sub(", ", text)
    text = LEADING_MARKS.sub("", text)
    text = _ellipsis(text)
    text = MARK_RUN.sub(lambda run: "?" if "?" in run.group(0) else "!", text)
    text = _tidy(text)
    text = LEADING_MARKS.sub("", text)
    text = TRAILING_COMMA.sub(".", text)
    text = _with_clause_comma(text, slot_ms)
    text = _with_question_mark(text)
    return text or (vi or "").strip()
