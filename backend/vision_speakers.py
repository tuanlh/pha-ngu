"""Who speaks each line, read from video frames (T093, research.md section 10; on by default when a video is present, DUB_CLOUD_VISION=0 turns it off; default reasoning='none').

Text and audio alone often leave the speaker open, and a wrong speaker turns a pair's xưng hô upside down (the most
severe translation error). A viewer settles it by looking. Before the translation, every translation block goes to
the cloud model once more with one still frame per line (taken at the middle of the line) and the Film Bible's
characters; the model answers `number|speaker>listener|h/m/l` per line. Labels it is sure of (h, m) are shown to the
translation as a `[seen 甲>乙]` tag on the row: advice, not an order (one still frame cannot show who moves their lips).

Frames are cut once per film with ffmpeg (DUB_SUBTITLE_FFMPEG or ffmpeg on PATH) into DUB_CLOUD_VISION_FRAMES
(default: a `vision-frames` folder beside the output) and reused. The video is DUB_CLOUD_VISION_VIDEO or the `source`
of the job.json beside the output. Answers are cached in <output>.cloud-vision.json.
"""

from concurrent.futures import ThreadPoolExecutor
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import threading

from cloud import CloudError, strip_verbatim_prefix
from common import read_json, write_json

VISION_VERSION = "vision-speakers-v3"
FRAME_WIDTH = 768  # about 230 tokens a frame (measured on 22496: 4,961 vs 609 input tokens for 19 lines)
CONTEXT_LINES = 6  # lines before a block that go with their frames, so the model knows who is on screen already
# T093 first run: 27 of 50 requests of whole 80-line blocks were cut off while thinking (finish_reason=length) and 23
# returned no label at all. A request now holds at most this many lines, and a cut-off one is split in two.
CHUNK_LINES = 24
SPLIT_MIN = 6
SURE = ("h", "m")
REASONING_EFFORTS = ("none", "low", "medium", "high")
LABEL = r"[㐀-鿿?？()（）·]{1,12}"
ANSWER_RE = re.compile(rf"^\s*(\d+)\s*[|｜]\s*({LABEL})\s*[>＞]\s*({LABEL})\s*[|｜]\s*([hmlHML])\b", re.M)
SEEN_TAG_RE = re.compile(r"[\[(（［【]\s*seen\s+[^\]）)］】]*[\])）］】]", re.I)

SYSTEM = """You watch a Chinese film (often animated) to tell who speaks each subtitle line and to whom. For each numbered line you get its Chinese text, its time and one still frame taken in the middle of that line.
How to decide:
- Learn what each character looks like from lines that settle it: a line that calls someone by name or title is said TO that person, so the other person on screen is the speaker; a caption naming a character on screen (name text near a person) names that person.
- In a frame the speaker is usually the one in close-up or in focus, facing the listener, gesturing or acting out what the line says. Over-the-shoulder shots usually show the listener's back and the speaker's face. A still frame cannot show moving lips: never give that as a reason.
- Lines in a row with no cut and the same framing are often the same speaker; a shot change often means a new speaker. A new scene (other place, other people) resets who is present.
- A voice-over, a narrator or someone off screen is possible: then say who you think it is or ?.
- Never use the same person on both sides. Put ? for an unidentified participant, including an unknown listener or a monologue. The list may omit people in this scene, so do not assign an existing name just to fill a slot.
- Use the characters' Chinese names from the list; for someone not on the list use a short Chinese role (守卫, 老者, 少女) or ?.
Answer only with one line per numbered line to label, formatted `number|speaker>listener|confidence`, confidence h (the frames and text settle it), m (likely) or l (a guess). Nothing else."""


def enabled():
    return (os.environ.get("DUB_CLOUD_VISION") or "1").strip().lower() not in {"0", "false", "no", "off"}


def explicitly_enabled():
    return (os.environ.get("DUB_CLOUD_VISION") or "").strip().lower() in {"1", "true", "yes", "on"}


def has_video(output):
    if (os.environ.get("DUB_CLOUD_VISION_VIDEO") or "").strip():
        return True
    job = Path(output).with_name("job.json")
    try:
        return bool(read_json(job).get("source"))
    except (OSError, ValueError, AttributeError):
        return False


def active(output):
    """True when vision should run for `output`: on by default when a video exists, or forced by DUB_CLOUD_VISION=1."""
    return enabled() and (explicitly_enabled() or has_video(output))


def reasoning_effort():
    """Thinking effort for vision requests (DUB_CLOUD_VISION_REASONING, default 'none')."""
    value = (os.environ.get("DUB_CLOUD_VISION_REASONING") or "none").strip().lower()
    if value not in REASONING_EFFORTS:
        raise CloudError(f"DUB_CLOUD_VISION_REASONING không hợp lệ: {value!r} (chọn none, low, medium hoặc high).")
    return value


def video_path(output):
    """The film to cut frames from: DUB_CLOUD_VISION_VIDEO, else the job's source beside the output."""
    explicit = (os.environ.get("DUB_CLOUD_VISION_VIDEO") or "").strip()
    if explicit:
        return strip_verbatim_prefix(explicit)
    job = Path(output).with_name("job.json")
    try:
        source = read_json(job).get("source")
    except (OSError, ValueError, AttributeError):
        source = None
    if not source:
        raise CloudError("DUB_CLOUD_VISION bật nhưng không biết video nguồn (đặt DUB_CLOUD_VISION_VIDEO).")
    return strip_verbatim_prefix(source)


def frames_dir(output):
    explicit = (os.environ.get("DUB_CLOUD_VISION_FRAMES") or "").strip()
    return Path(explicit) if explicit else Path(output).with_name("vision-frames")


def frame_name(line):
    """One file per line, named by its middle time so a frame stays right when lines are added or merged."""
    return f"{(line['start_ms'] + line['end_ms']) // 2:09d}.jpg"


def cut_frames(video, lines, folder, workers=4):
    """Cut the missing frames (one per line, at the middle of the line). Returns how many were cut."""
    folder.mkdir(parents=True, exist_ok=True)
    ffmpeg = os.environ.get("DUB_SUBTITLE_FFMPEG") or "ffmpeg"
    missing = [line for line in lines if not (folder / frame_name(line)).is_file()]

    def cut(line):
        middle = (line["start_ms"] + line["end_ms"]) / 2000
        target = folder / frame_name(line)
        part = target.with_suffix(".part.jpg")
        subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-y", "-ss", f"{middle:.3f}", "-i", str(video),
                        "-frames:v", "1", "-vf", f"scale={FRAME_WIDTH}:-2", "-q:v", "4", str(part)],
                       check=True, capture_output=True)
        part.replace(target)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(cut, missing))
    return len(missing)


def cast(bible):
    """The Film Bible's characters as prompt rows: name, Vietnamese name, gender, role, other names.

    Also includes characters referenced in `relationships` that are missing from `characters`
    (for example a monarch pruned or only entered under `relationships`), and hides names superseded
    by `homophone_fixes` when the canonical character is already listed.
    """
    rows = []
    known = set()
    chars = [item for item in (bible.get("characters") or []) if item.get("zh")]
    present = {str(item["zh"]).strip() for item in chars}
    superseded = {
        str(fix.get("wrong", "")).strip()
        for fix in (bible.get("homophone_fixes") or [])
        if str(fix.get("wrong", "")).strip() and str(fix.get("right", "")).strip() in present
        and str(fix.get("wrong", "")).strip() != str(fix.get("right", "")).strip()
    }
    for item in chars:
        zh = str(item["zh"]).strip()
        if zh in superseded:
            continue
        aliases = [str(a).strip() for a in item.get("aliases") or [] if str(a).strip()]
        vis = str(item.get("visual_description") or "").strip()
        rows.append(f"- {zh} ({item.get('vi', '')}; {item.get('gender', '?')}; {item.get('role', '')})"
                    + (f"; also called {', '.join(aliases)}" if aliases else "")
                    + (f"; appearance: {vis}" if vis else ""))
        known.add(zh)
        known.update(aliases)
    for rel in bible.get("relationships") or []:
        pair = str(rel.get("pair") or "")
        left, _, right = pair.partition("→")
        for raw in (left, right):
            name = raw.strip()
            if not name or name in known or name in superseded or name in {"?", "？"}:
                continue
            rows.append(f"- {name} (; ?; referenced in address pairs)")
            known.add(name)
    return "\n".join(rows) or "(none listed)"


def _image(path, fmt):
    data = base64.b64encode(Path(path).read_bytes()).decode()
    if fmt == "anthropic":
        return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + data}}


def _row(index, line, mandarin):
    return f"{index + 1}|{line['start_ms'] / 1000:.1f}s {mandarin(line)}"


def block_content(lines, start, end, folder, bible, fmt, mandarin, ref_sheet=None, confirmed_portraits=()):
    """The user message for lines[start:end]: optional character reference sheet, cast, context lines, lines to label."""
    content = [{"type": "text", "text": "Film context: " + (bible.get("summary") or "(none)")
                + "\nCharacters:\n" + cast(bible)}]
    for name, path in confirmed_portraits:
        content.append({"type": "text", "text": f"User-confirmed portrait of {name}. If this person is speaking in a "
                        "dialogue frame, use this exact name in the speaker column."})
        content.append(_image(path, fmt))
    if ref_sheet and Path(ref_sheet).is_file():
        content.append({"type": "text", "text": "Character reference portraits from earlier episodes (match faces/outfits to names):"})
        content.append(_image(ref_sheet, fmt))
    first = max(0, start - CONTEXT_LINES)
    if first < start:
        content.append({"type": "text", "text": "Lines just before (context, do not label):"})
        for i in range(first, start):
            content += [{"type": "text", "text": _row(i, lines[i], mandarin)}, _image(folder / frame_name(lines[i]), fmt)]
    content.append({"type": "text", "text": "Label these lines:"})
    for i in range(start, end):
        content += [{"type": "text", "text": _row(i, lines[i], mandarin)}, _image(folder / frame_name(lines[i]), fmt)]
    content.append({"type": "text", "text": f"Answer lines {start + 1} to {end}, one per line: number|speaker>listener|h/m/l"})
    return content


def parse(text, start, end):
    """{index: (speaker>listener, confidence)} for the lines of the block found in the answer."""
    found = {}
    for number, speaker, listener, sure in ANSWER_RE.findall(text or ""):
        index = int(number) - 1
        if start <= index < end and index not in found and not same_person_label(f"{speaker}>{listener}"):
            found[index] = (f"{speaker.replace('？', '?')}>{listener.replace('？', '?')}", sure.lower())
    return found


def _hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def label_lines(client, lines, batches, bible, output, mandarin, progress=None, ref_sheet=None, confirmed_portraits=()):
    """{index: (speaker>listener, confidence)} for every line, one request per translation block (in parallel)."""
    effort = reasoning_effort()
    folder = frames_dir(output)
    cut = cut_frames(video_path(output), lines, folder)
    if progress and cut:
        progress(f"Đã cắt {cut} khung hình để nhận người nói.")
    cache_path = Path(output).with_name(Path(output).name + ".cloud-vision.json")
    ref_sig = Path(ref_sheet).stat().st_mtime_ns if ref_sheet and Path(ref_sheet).is_file() else 0
    portrait_sigs = [(name, Path(path).stat().st_mtime_ns) for name, path in confirmed_portraits]
    key = _hash([VISION_VERSION, SYSTEM, client.model, cast(bible), bible.get("summary"), effort, ref_sig,
                 *([portrait_sigs] if portrait_sigs else [])])
    try:
        record = read_json(cache_path)
        saved = record["blocks"] if record.get("key") == key and isinstance(record.get("blocks"), dict) else {}
    except (OSError, ValueError, AttributeError, KeyError):
        saved = {}
    fmt = client.config["format"]
    stats = {"vision_requests": 0, "vision_missing": 0, "vision_cut": 0, "vision_reasoning": effort}
    lock = threading.Lock()

    def ask(start, end):
        content = block_content(lines, start, end, folder, bible, fmt, mandarin, ref_sheet=ref_sheet,
                                confirmed_portraits=confirmed_portraits)
        text, truncated = client.chat(SYSTEM, content, max_tokens=800 + 60 * (end - start), temperature=0.2,
                                      reasoning=effort,
                                      tag={"kind": "vision", "block": f"{start + 1}-{end}", "lines": end - start})
        found = parse(text, start, end)
        with lock:
            stats["vision_requests"] += 1
            stats["vision_cut"] += bool(truncated)
        if truncated and end - start >= 2 * SPLIT_MIN and len(found) < end - start:
            middle = (start + end) // 2  # cut off while thinking: two smaller requests, keeping what did come back
            for a, b in ((start, middle), (middle, end)):
                found.update({i: v for i, v in ask(a, b).items() if i not in found})
        return found

    def block(span):
        start, end = span
        name = f"{start}-{end}"
        source = _hash([[line["start_ms"], line["end_ms"], mandarin(line)] for line in lines[max(0, start - CONTEXT_LINES):end]])
        entry = saved.get(name)
        if isinstance(entry, dict) and entry.get("hash") == source and isinstance(entry.get("labels"), dict):
            return {int(k): tuple(v) for k, v in entry["labels"].items()}
        found = {}
        chunks = [(a, min(end, a + CHUNK_LINES)) for a in range(start, end, CHUNK_LINES)]
        with ThreadPoolExecutor(max_workers=len(chunks)) as chunk_pool:
            for part in chunk_pool.map(lambda span: ask(*span), chunks):
                found.update(part)
        with lock:
            stats["vision_missing"] += (end - start) - len(found)
        saved[name] = {"hash": source, "labels": {str(k): list(v) for k, v in found.items()}}
        return found

    labels = {}
    with ThreadPoolExecutor(max_workers=max(1, min(len(batches), client.max_concurrent))) as pool:
        for found in pool.map(block, batches):
            labels.update(found)
    write_json(cache_path, {"key": key, "model": client.model, "blocks": saved})
    return labels, stats


RULE = ("\n- A row tagged [seen A>B] carries what a look at the video frames suggests: A is speaking to B. It is advisory, "
        "not an order (one still frame cannot show who moves their lips). Use it when the words do not settle who speaks, "
        "and take that pair's xưng hô; a name or title the line says still names the listener, and you MUST override [seen] "
        "whenever the line's content, rank/cultivation level, or a brief subordinate reply (是, 属下遵命 right after a "
        "superior's command) clearly shows a different speaker. Never write the tag in your answer.")


def same_person_label(label, characters=None):
    """Both participants resolve to the same known name, including aliases."""
    speaker, _, listener = label.partition(">")
    speaker, listener = speaker.strip(), listener.strip()
    if speaker in {"", "?", "？"} or listener in {"", "?", "？"}:
        return False
    known = characters or {}
    return (known.get(speaker, {}).get("zh") or speaker) == (known.get(listener, {}).get("zh") or listener)


def seen_tags(labels):
    """{index: "甲>乙"} for the labels sure enough to show (h or m), dropping ones that name nobody."""
    return {i: who for i, (who, sure) in labels.items() if sure in SURE and who.split(">")[0] not in {"?", ""} and not same_person_label(who)}
