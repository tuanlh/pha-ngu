"""Use time-aligned subtitle evidence for tightly constrained ASR spelling corrections."""

from collections import defaultdict
from pathlib import Path
import re
import sys
import unicodedata

from common import read_json
from refine import is_valid_homophone_edit

CORE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff0-9]")
MIN_ANCHOR = 5
MAX_SKEW_MS = 350
QUANTITIES = frozenset("0123456789零〇一二三四五六七八九十百千万亿两半")


def units(text):
    return list(CORE.finditer(unicodedata.normalize("NFKC", text)))


def candidates(source, caption, corroborated=None):
    spans = list(CORE.finditer(source))
    before = "".join(match[0] for match in spans)
    reference = "".join(match[0] for match in units(caption))
    size = len(before)
    if size < MIN_ANCHOR:
        return
    for offset in range(len(reference) - size + 1):
        revised = reference[offset:offset + size]
        if revised == before:
            yield source
            continue
        differences = [index for index, (a, b) in enumerate(zip(before, revised, strict=True)) if a != b]
        # Require one substitution and literal agreement across the rest of the span.
        if len(differences) != 1:
            continue
        index = differences[0]
        # Avoid changing a measure word even when OCR reads an exact homophone.
        if index and before[index - 1] in QUANTITIES:
            continue
        if corroborated is not None and not any(
            pair in corroborated
            for pair in (revised[index - 1:index + 1], revised[index:index + 2])
        ):
            continue
        place = spans[index].start()
        updated = source[:place] + revised[index] + source[place + 1:]
        if is_valid_homophone_edit(source, updated):
            yield updated


def apply_evidence(lines, evidence):
    kind = evidence.get("kind")
    if kind not in {"text", "ocr"}:
        return lines
    cues = sorted(
        (cue for cue in evidence.get("cues", [])
         if kind == "text" or cue["samples"] >= 3 and cue["confidence"] >= 0.92),
        key=lambda cue: cue["start_ms"],
    )

    corroborated = None
    if kind == "ocr":
        by_pair = defaultdict(set)
        for cue in cues:
            text = "".join(match[0] for match in units(cue["text"]))
            for index in range(len(text) - 1):
                by_pair[text[index:index + 2]].add(text)
        # A repeated per-frame OCR error can score highly. Require the proposed
        # spelling to occur in two different stable captions before editing.
        corroborated = {pair for pair, contexts in by_pair.items() if len(contexts) >= 2}
    result = []
    active = []
    cursor = 0
    for row in lines:
        start, end = row["start_ms"], row["end_ms"]
        # Query by onset; retain overlapping candidates even when ASR row ends vary.
        while cursor < len(cues) and cues[cursor]["start_ms"] <= end + MAX_SKEW_MS:
            active.append(cues[cursor])
            cursor += 1
        active = [cue for cue in active if cue["end_ms"] >= start - MAX_SKEW_MS]
        source = row.get("zh_corrected", row["zh"])
        matches = {}
        for cue in active:
            overlap = min(end, cue["end_ms"]) - max(start, cue["start_ms"])
            if overlap < min(end - start, cue["end_ms"] - cue["start_ms"]) * 0.5:
                continue
            for candidate in candidates(source, cue["text"], corroborated):
                matches[candidate] = cue
        if len(matches) == 1 and source not in matches:
            updated, cue = next(iter(matches.items()))
            row = {**row, "zh_corrected": updated, "subtitle_evidence": {
                "kind": kind, "start_ms": cue["start_ms"], "end_ms": cue["end_ms"],
                "text": cue["text"], "before": source,
            }}
        result.append(row)
    return result


def load_evidence(path):
    if not path:
        return {}
    try:
        data = read_json(Path(path))
        if not isinstance(data, dict) or not isinstance(data.get("cues"), list):
            raise ValueError("invalid subtitle evidence")
        for row in data["cues"]:
            if (not isinstance(row["text"], str)
                    or not 0 <= row["start_ms"] < row["end_ms"]
                    or not 0 <= row["confidence"] <= 1
                    or row["samples"] < 1):
                raise ValueError("invalid subtitle cue")
        return data
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"Bỏ qua dữ liệu phụ đề hỗ trợ: {exc}", file=sys.stderr)
        return {}
