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

from concurrent.futures import ThreadPoolExecutor, as_completed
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
from translate import SCENE_GAP_MS, SURNAME_MAP

VISION_VERSION = "vision-speakers-v12"
FRAME_WIDTH = 768  # about 230 tokens a frame (measured on 22496: 4,961 vs 609 input tokens for 19 lines)
CONTEXT_LINES = 6  # lines before a block that go with their frames, so the model knows who is on screen already
IDENTITY_LOOKBACK_MS = 90_000
IDENTITY_MATCH_MS = 135_000
MAX_IDENTITY_ANCHORS = 2
SELF_INTRO_RE = re.compile(r"(?:我(?:是|叫|名叫)|在下(?:是|叫)?)\s*([\u3400-\u9fff]{2,12})[。！？!?…\s]*")
FIRST_PERSON_REPLY_RE = re.compile(r"(?:^|[，,。！？!?；;])\s*我(?!们|等)")
ARRIVAL_RE = re.compile(r"\s*([\u3400-\u9fff]{2,12}?)(?:刚|已经|终于)?(?:来了|到了|回来了)[。！!\s]*")
ARRIVAL_TITLE_RE = re.compile(r"(?:大人|将军|先生|前辈|师父)$")
ARRIVAL_ACCOUNT_RE = re.compile(r"\s*我(?:在|从|听说|听闻|奉命|奉旨)")
ARRIVAL_CONTINUATION_RE = re.compile(r"\s*(?:便|就|于是|所以|因此|这才|我)")
DISPUTED_IDENTITY_RE = re.compile(r"冒充|假冒|冒牌|(?:两个|两位).{0,12}(?:一模一样|长得一样)")
LOOKALIKE_RE = re.compile(r"(?:两个|两位).{0,12}(?:一模一样|长得一样)")
IDENTITY_REVEAL_RE = re.compile(r"才是|原来是|真身|原形|真假|尸[体首]|被.{0,6}(?:杀|斩|害)(?:死|了)")
IDENTITY_DISPUTE_MS = 100_000
CORPSE_GUARD_RE = re.compile(r"(?:守(?:住|好|着)|看(?:住|好|着|管)|照看)(?:好|这|那|具|些|两具)*尸(?:体|首|身)")
DEATH_CLAIM_RE = re.compile(r"伏诛|毙命|(?:已经|已然|已)(?:被)?(?:死|杀|斩)")
NAMED_DEATH_RE = re.compile(r"^([\u3400-\u9fff]{2,12}?)被(?:他|她|此人|那人|其)(?:所)?(?:杀|斩|害)(?:死|了|害)[。！!\s]*$")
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
- In an unquoted first-person introduction (我是X or 我叫X), X is the speaker, even if the frame cuts away. A preceding first-person reply can show the same speaker's face while the introduction itself cuts to an object or a reaction shot. Match the face from the whole exchange. An introduction frame is not a confirmed portrait. Keep the speaker who introduces themself distinct from the people asking about them or discussing bringing them along. If the Film Bible's role contradicts the visible exchange or explicit source words, trust the exchange and leave an unconfirmed name open.
- In a frame the speaker is usually the one in close-up or in focus, facing the listener, gesturing or acting out what the line says. Over-the-shoulder shots usually show the listener's back and the speaker's face. A still frame cannot show moving lips: never give that as a reason.
- Lines in a row with no cut and the same framing are often the same speaker; a shot change often means a new speaker. A new scene (other place, other people) resets who is present.
- A voice-over, a narrator or someone off screen is possible: then say who you think it is or ?.
- Never use the same person on both sides. Put ? for an unidentified participant, including an unknown listener or a monologue. The list may omit people in this scene. Use a short visual or local role for a participant whose personal name is not grounded in this exchange or a confirmed portrait. A character whose words are reported by another speaker is not the person doing the reporting.
- Use the characters' Chinese names from the list; for someone not on the list use a short Chinese role (守卫, 老者, 少女) or ?.
Answer only with one line per numbered line to label, formatted `number|speaker>listener|confidence`, confidence h (the frames and text settle it), m (likely) or l (a guess). Nothing else."""

VISUAL_ROLE_SYSTEM = SYSTEM + """
For this request, identify people by short, distinct Chinese visual roles, not by personal names or story titles. Give the same visible person the same description, based on appearance, across the reference frames and the dialogue. Example roles: 黑衣男子, 戴帽女子. Even if the subtitle says a name, keep using visual roles for both participants. Distinguish multiple people wearing similar outfits. Use ? if you cannot distinguish or see someone. The app will map roles to any established names afterwards."""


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


def cut_frames(video, lines, folder, workers=4, cancelled=None):
    """Cut the missing frames (one per line, at the middle of the line). Returns how many were cut."""
    folder.mkdir(parents=True, exist_ok=True)
    ffmpeg = os.environ.get("DUB_SUBTITLE_FFMPEG") or "ffmpeg"
    missing = [line for line in lines if not (folder / frame_name(line)).is_file()]

    def cut(line):
        if cancelled is not None and cancelled.is_set():
            return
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


def introduced_name(source, characters):
    """The canonical name claimed in a standalone first-person introduction, if it is in the cast."""
    intro = SELF_INTRO_RE.fullmatch(source.strip())
    return (characters.get(intro[1], {}).get("zh") or "") if intro else ""


def announced_arrival(source, characters):
    """Resolve an unquoted third-person arrival announcement, allowing an unambiguous surname plus title."""
    match = ARRIVAL_RE.fullmatch(source)
    if not match:
        return ""
    name = match[1]
    if name in characters:
        return characters[name]["zh"]
    surname = ARRIVAL_TITLE_RE.sub("", name)
    if surname == name or not surname:
        return ""
    matches = {item["zh"] for item in characters.values()
               if (item["zh"][:2] if item["zh"][:2] in SURNAME_MAP else item["zh"][:1]) == surname}
    return next(iter(matches)) if len(matches) == 1 else ""


def _identity_search_start(lines, start):
    first = start
    while (first > 0 and lines[start]["start_ms"] - lines[first - 1]["start_ms"] <= IDENTITY_LOOKBACK_MS
           and lines[first]["start_ms"] - lines[first - 1]["end_ms"] <= SCENE_GAP_MS):
        first -= 1
    return first


def _reference_search_start(lines, start):
    first = start
    while first > 0 and lines[start]["start_ms"] - lines[first - 1]["start_ms"] <= IDENTITY_LOOKBACK_MS:
        first -= 1
    return first


def _intro_reply(lines, index, mandarin):
    """A nearby preceding reply can show the face when the introduction cuts away."""
    if not index:
        return None
    row, prior = lines[index], lines[index - 1]
    if row["start_ms"] - prior["end_ms"] > SCENE_GAP_MS:
        return None
    source = mandarin(prior).strip()
    prior_gender, current_gender = prior.get("gender"), row.get("gender")
    if (prior_gender and current_gender and prior_gender != current_gender) or SELF_INTRO_RE.fullmatch(source):
        return None
    if FIRST_PERSON_REPLY_RE.search(source) and not any(q in source for q in "“”「」『』\""):
        return index - 1
    return None


def cast_characters(bible):
    characters = {item["zh"]: item for item in bible.get("characters") or [] if item.get("zh")}
    for item in tuple(characters.values()):
        for alias in item.get("aliases") or []:
            characters.setdefault(alias, item)
    return characters


def _arrival_search_end(lines, end):
    last = end
    while (last < len(lines) and lines[last]["start_ms"] - lines[end - 1]["start_ms"] <= IDENTITY_LOOKBACK_MS
           and lines[last]["start_ms"] - lines[last - 1]["end_ms"] <= SCENE_GAP_MS):
        last += 1
    return last


def _identity_dispute_range(lines, start, end):
    lo, hi = start, end
    while lo and lines[start]["start_ms"] - lines[lo - 1]["end_ms"] <= IDENTITY_DISPUTE_MS:
        lo -= 1
    while hi < len(lines) and lines[hi]["start_ms"] - lines[end - 1]["end_ms"] <= IDENTITY_DISPUTE_MS:
        hi += 1
    return lo, hi


def identity_dispute_context(lines, start, end, mandarin):
    """Short transcript evidence for appearances or claims that can refer to two different people."""
    lo, hi = _identity_dispute_range(lines, start, end)
    disputes = [i for i in range(lo, end) if DISPUTED_IDENTITY_RE.search(mandarin(lines[i]))]
    if not disputes:
        return []
    reveals = [i for i in range(end, hi) if IDENTITY_REVEAL_RE.search(mandarin(lines[i]))]
    return [*disputes[-3:], *reveals[:6]]


def identity_claim_disputed(lines, index, name, mandarin):
    """Do not turn a contested first-person claim into verified identity."""
    for i in identity_dispute_context(lines, index, index + 1, mandarin):
        source = mandarin(lines[i])
        if name in source or (LOOKALIKE_RE.search(source)
                              and abs(lines[index]["start_ms"] - lines[i]["start_ms"]) <= 30_000):
            return True
    return False


def contested_death_roles(lines, characters, mandarin):
    """A person later identified as this body's victim cannot be the living speaker or addressee."""
    blocked = {}
    for i in range(1, len(lines) - 1):
        if (not CORPSE_GUARD_RE.search(mandarin(lines[i]))
                or not DEATH_CLAIM_RE.search(mandarin(lines[i - 1]))
                or not FIRST_PERSON_REPLY_RE.search(mandarin(lines[i + 1]))
                or lines[i + 1]["start_ms"] - lines[i - 1]["end_ms"] > 8000
                or not identity_dispute_context(lines, i, i + 1, mandarin)):
            continue
        _, stop = _identity_dispute_range(lines, i, i + 1)
        names = set()
        for j in range(i + 2, stop):
            match = NAMED_DEATH_RE.fullmatch(mandarin(lines[j]))
            if match and match[1] in characters:
                names.add(characters[match[1]]["zh"])
        if len(names) != 1:
            continue
        victim = names.pop()
        for j in range(i - 1, i + 2):
            blocked[j] = (victim, "")
        if (i + 3 < len(lines) and lines[i + 3]["start_ms"] - lines[i + 1]["end_ms"] <= 4500
                and "放心" in mandarin(lines[i + 2])
                and mandarin(lines[i + 3]).startswith(("我们", "我等", "咱们", "属下们"))):
            blocked[i + 2] = ("", victim)
            blocked[i + 3] = ("", victim)
    return blocked


def without_dead_participant(label, blocked, characters):
    if not label or not blocked:
        return label
    speaker, separator, listener = label.partition(">")
    if not separator:
        return label
    blocked_speaker, blocked_listener = blocked
    if blocked_speaker and characters.get(speaker, {}).get("zh") == blocked_speaker:
        speaker = "?"
    if blocked_listener and characters.get(listener, {}).get("zh") == blocked_listener:
        listener = "?"
    return f"{speaker}>{listener}"


def block_content(lines, start, end, folder, bible, fmt, mandarin, ref_sheet=None, confirmed_portraits=(), references=None):
    """Build a dialogue request with traditional cast evidence or anonymous visual references."""
    references = references or {}
    if references:
        content = [{"type": "text", "text": "Use consistent visual roles for the speakers and listeners. "
                    "Start with the reference replies below so their roles can also be found in the dialogue."}]
    else:
        content = [{"type": "text", "text": "Film context: " + (bible.get("summary") or "(none)")
                    + "\nCharacters:\n" + cast(bible)}]
    for name, path in confirmed_portraits:
        content.append({"type": "text", "text": f"User-confirmed portrait of {name}. If this person is speaking in a "
                        "dialogue frame, use this exact name in the speaker column."})
        content.append(_image(path, fmt))
    if ref_sheet and not references and Path(ref_sheet).is_file():
        content.append({"type": "text", "text": "Character reference portraits from earlier episodes (match faces/outfits to names):"})
        content.append(_image(ref_sheet, fmt))
    for reply in references:
        content.append({"type": "text", "text": "Reference reply. Identify the foreground person giving the "
                        "first-person reply, not the listener.\n" + _row(reply, lines[reply], mandarin)})
        content.append(_image(folder / frame_name(lines[reply]), fmt))
    first = max(0, start - CONTEXT_LINES)

    def frame(i):
        text = _row(i, lines[i], mandarin)
        return [{"type": "text", "text": text}, _image(folder / frame_name(lines[i]), fmt)]

    dispute = identity_dispute_context(lines, start, end, mandarin)
    if dispute:
        content.append({"type": "text", "text":
                        "Identity dispute context (do not label). A claimed name, rank or shared face does not "
                        "establish who the speaker really is. Distinguish lookalikes by outfit details, actions "
                        "and which person stays alive and speaking. A living person can claim that the dead "
                        "lookalike was the impostor; check later revelations and the visible positions before "
                        "using that claim. Use a distinct visual role or ? if the real identity is unresolved.\n"
                        + "\n".join(_row(i, lines[i], mandarin) for i in dispute)})
    if first < start:
        content.append({"type": "text", "text": "Lines just before (context, do not label):"})
        for i in range(first, start):
            content.extend(frame(i))
    content.append({"type": "text", "text": "Label these lines:"})
    for i in range(start, end):
        content.extend(frame(i))
    extras = [str(i + 1) for i in references if not start <= i < end]
    targets = ("reference lines " + ", ".join(extras) + " and ") if extras else ""
    content.append({"type": "text", "text": f"Answer {targets}lines {start + 1} to {end}, one per line: number|speaker>listener|h/m/l"})
    return content


def parse(text, start, end, extra=(), *, visual_roles=False):
    """{index: (speaker>listener, confidence)} for the lines of the block found in the answer."""
    found = {}
    for number, speaker, listener, sure in ANSWER_RE.findall(text or ""):
        index = int(number) - 1
        if ((start <= index < end or index in extra) and index not in found
                and (visual_roles or not same_person_label(f"{speaker}>{listener}"))):
            found[index] = (f"{speaker.replace('？', '?')}>{listener.replace('？', '?')}", sure.lower())
    return found


def visual_references(lines, start, end, bible, mandarin):
    """Use a first-person reply to establish an identity before or after an explicit name cue."""
    names = cast_characters(bible)
    first = _reference_search_start(lines, start)
    last = _arrival_search_end(lines, end)
    latest = {}
    for i in range(first, last):
        source = mandarin(lines[i])
        if (i < end and (name := introduced_name(source, names))
                and not identity_claim_disputed(lines, i, name, mandarin)):
            reply = _intro_reply(lines, i, mandarin)
            if reply is not None:
                latest[name] = (reply, None)
        if i + 2 >= last or not (name := announced_arrival(source, names)):
            continue
        if (not ARRIVAL_ACCOUNT_RE.match(mandarin(lines[i + 1]))
                or not ARRIVAL_CONTINUATION_RE.match(mandarin(lines[i + 2]))
                or any(lines[k]["start_ms"] - lines[k - 1]["end_ms"] > SCENE_GAP_MS for k in (i + 1, i + 2))):
            continue
        latest[name] = (i + 1, i + 1)
    return dict(sorted((reply, (name, first_named)) for name, (reply, first_named) in latest.items())[-MAX_IDENTITY_ANCHORS:])


def _resolve_visual_roles(lines, labels, references, cast_names, start, end):
    role_names = {}
    for i, (name, first_named) in references.items():
        who, sure = labels.get(i, ("?>?", "l"))
        role, _, _ = who.partition(">")
        if role != "?" and sure in SURE and not same_person_label(who):
            role_names.setdefault(role, []).append((i, name, sure, first_named))
    resolved = {}
    for i, (who, sure) in labels.items():
        if not start <= i < end:
            continue
        speaker, _, listener = who.partition(">")
        if speaker == listener and speaker != "?":
            if speaker in role_names or speaker in cast_names or sure not in SURE:
                continue
            # Two people can share a visual description. Keep only the speaker's anonymous role.
            resolved[i] = (f"{speaker}>?", "m")
            continue
        def name_for(role):
            names = set()
            for j, name, reference_sure, first_named in role_names.get(role, []):
                if first_named is not None and i < first_named:
                    continue
                if (min(j, i) >= _identity_search_start(lines, max(j, i))
                        or (sure == reference_sure == "h"
                            and abs(lines[i]["start_ms"] - lines[j]["start_ms"]) <= IDENTITY_MATCH_MS)):
                    names.add(name)
            if len(names) == 1:
                return next(iter(names))
            return "?" if role in cast_names else role
        pair = f"{name_for(speaker)}>{name_for(listener)}"
        if not same_person_label(pair):
            resolved[i] = (pair, sure)
    return resolved


def _hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def label_lines(client, lines, batches, bible, output, mandarin, progress=None, ref_sheet=None, confirmed_portraits=(),
                on_block=None):
    """Label every Vision block. Optionally publish finalized blocks to the coordinator as they arrive."""
    effort = reasoning_effort()
    folder = frames_dir(output)
    import agy_timing
    with agy_timing.span("frames"):
        cut = cut_frames(video_path(output), lines, folder)
    if progress and cut:
        progress(f"Đã cắt {cut} khung hình để nhận người nói.")
    cache_path = Path(output).with_name(Path(output).name + ".cloud-vision.json")
    ref_sig = Path(ref_sheet).stat().st_mtime_ns if ref_sheet and Path(ref_sheet).is_file() else 0
    portrait_sigs = [(name, Path(path).stat().st_mtime_ns) for name, path in confirmed_portraits]
    key = _hash([VISION_VERSION, SYSTEM, VISUAL_ROLE_SYSTEM, client.model, cast(bible), bible.get("summary"), effort, ref_sig,
                 *([portrait_sigs] if portrait_sigs else [])])
    try:
        record = read_json(cache_path)
        saved = record["blocks"] if record.get("key") == key and isinstance(record.get("blocks"), dict) else {}
    except (OSError, ValueError, AttributeError, KeyError):
        saved = {}
    fmt = client.config["format"]
    stats = {"vision_requests": 0, "vision_missing": 0, "vision_cut": 0, "vision_reasoning": effort}
    lock = threading.Lock()
    cast_names = {name for item in bible.get("characters") or []
                  for name in (item.get("zh"), *(item.get("aliases") or [])) if name}

    def ask(start, end):
        references = {} if confirmed_portraits else visual_references(lines, start, end, bible, mandarin)
        content = block_content(lines, start, end, folder, bible, fmt, mandarin, ref_sheet=ref_sheet,
                                confirmed_portraits=confirmed_portraits, references=references)
        system = VISUAL_ROLE_SYSTEM if references else SYSTEM
        text, truncated = client.chat(system, content, max_tokens=800 + 60 * (end - start + len(references)), temperature=0.2,
                                      reasoning=effort,
                                      tag={"kind": "vision", "block": f"{start + 1}-{end}", "lines": end - start})
        found = parse(text, start, end, extra=references, visual_roles=bool(references))
        if references:
            found = _resolve_visual_roles(lines, found, references, cast_names, start, end)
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
        first = min(max(0, start - CONTEXT_LINES), max(0, _reference_search_start(lines, start) - 1))
        last = _arrival_search_end(lines, end)
        # Split requests and earlier name references can read dispute clues outside this block.
        first, last = _identity_dispute_range(lines, first, last)
        source = _hash([[line["start_ms"], line["end_ms"], mandarin(line)] for line in lines[first:last]])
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
    try:
        with ThreadPoolExecutor(max_workers=max(1, min(len(batches), client.max_concurrent))) as pool:
            pending = {pool.submit(block, span): span for span in batches}
            completed = as_completed(pending) if on_block else pending
            for future in completed:
                found = future.result()
                labels.update(found)
                if on_block:
                    on_block(pending[future], found)
    except BaseException:
        if on_block and saved:
            write_json(cache_path, {"key": key, "model": client.model, "blocks": saved})
        raise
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
