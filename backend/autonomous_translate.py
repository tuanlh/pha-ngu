"""Input serialization and offline QA checks shared by grid4 and the QA fixtures."""
import hashlib
import os
from pathlib import Path
from common import read_json


def packet(rows):
    return "".join("\t".join(str(v).replace("\\", "\\\\").replace("\t", "\\t")
                              .replace("\r", "\\r").replace("\n", "\\n") for v in row) + "\n" for row in rows)


def locked_inputs(path, output, source, lines):
    """Check the copied job's inputs before allowing one measured QA section."""
    from cloud_translate import heard, mandarin, voice
    folder = output.parent.resolve()
    if hashlib.sha256(path.read_bytes()).hexdigest() != os.environ.get("DUB_QA_SHA256"):
        raise ValueError("Locked QA manifest changed, prepare a fresh run")
    data = read_json(path)
    if (data["model"] != os.environ.get("DUB_QA_MODEL") or path.resolve() != folder / "qa-input.json" or folder.parent.name != "qa-locked-work"
            or folder.name != data["job"]
            or len(lines) != data["count"]
            or any(r.get("confirmed_dialogue") for r in lines)):
        raise ValueError("Unexpected QA job, scope or confirmed dialogue")
    for p, name in [(Path(source), "asr"), (Path(os.environ["DUB_SUBTITLE_EVIDENCE"]), "ocr")]:
        if hashlib.sha256(p.read_bytes()).hexdigest() != data[name]:
            raise ValueError(f"QA input changed: {name}")
    rows = [[i, r["start_ms"], r["end_ms"], mandarin(r), heard(r), voice(r)] for i, r in enumerate(lines, 1)]
    if rows != data["rows"]:
        raise ValueError("QA timecodes or rendered dialogue changed")
    return data


def link_subtitles(lines, cues):
    """Keep original readings alongside each overlapping cue for final and replay validation."""
    ordered = sorted(cues, key=lambda c: c["start_ms"])
    active = []
    result = []
    cursor = 0
    for line in lines:
        start, end = line["start_ms"], line["end_ms"]
        while cursor < len(ordered) and ordered[cursor]["start_ms"] < end:
            active.append(ordered[cursor])
            cursor += 1
        active = [c for c in active if c["end_ms"] > start]
        readings = list(dict.fromkeys(c["text"] for c in active if c["start_ms"] < end))
        result.append({**line, "source_subtitles": readings} if readings else line)
    return result
