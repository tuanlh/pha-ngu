"""Portrait selection, storage and Vision reference sheets."""

from pathlib import Path
from project_bible_store import load, save

MAX_PORTRAITS_PER_CHAR = 2


def _score_portrait_candidate(idx, speaker, seen_labels, lines, src_frame):
    """Score a candidate h-confidence frame to favor clear, sustained solo-speaker shots."""
    score = -idx * 0.0001

    def _speaker_at(i):
        item = seen_labels.get(i)
        if not item:
            return ""
        who = item[0]
        return who.split(">", 1)[0].strip() if ">" in who else ""

    run_left = 0
    for i in range(idx - 1, max(-1, idx - 4), -1):
        if _speaker_at(i) == speaker:
            run_left += 1
        else:
            break
    run_right = 0
    for i in range(idx + 1, min(len(lines), idx + 4)):
        if _speaker_at(i) == speaker:
            run_right += 1
        else:
            break

    score += min((run_left + run_right) * 3.0, 9.0)
    if run_left >= 1 and run_right >= 1:
        score += 2.0

    text = str(lines[idx].get("zh") or lines[idx].get("text") or "").strip()
    if len(text) <= 4:
        score -= 4.0
    elif len(text) >= 8:
        score += 2.0

    try:
        from PIL import Image, ImageStat

        with Image.open(src_frame) as im:
            gray = im.convert("L")
            w, h = gray.size
            if w >= 16 and h >= 16:
                crop = gray.crop((int(w * 0.15), int(h * 0.05), int(w * 0.85), int(h * 0.78)))
                stat = ImageStat.Stat(crop)
                mean = stat.mean[0]
                stddev = stat.stddev[0]
                if mean < 45.0:
                    score -= 6.0
                if stddev < 26.0:
                    score -= 5.0
                if 65.0 <= mean <= 205.0 and stddev >= 38.0:
                    score += 3.5
    except (ImportError, OSError):
        pass

    return score


def _extract_portraits(project_dir, project_bible, seen_labels, frames_dir, lines, episode_id):
    if not frames_dir or not Path(frames_dir).is_dir() or not seen_labels or not lines:
        return 0
    import vision_speakers

    pdir = Path(project_dir) / "portraits"
    pdir.mkdir(parents=True, exist_ok=True)
    by_zh = {str(c.get("zh") or "").strip(): c for c in project_bible.get("characters") or []}
    candidates_by_speaker = {}
    for idx, (who, sure) in sorted(seen_labels.items()):
        if (sure != "h" or ">" not in who or idx >= len(lines)
                or vision_speakers.same_person_label(who)):
            continue
        speaker = who.split(">", 1)[0].strip()
        if speaker not in by_zh:
            continue
        src_frame = Path(frames_dir) / vision_speakers.frame_name(lines[idx])
        if not src_frame.is_file():
            continue
        candidates_by_speaker.setdefault(speaker, []).append((idx, src_frame))

    added = 0
    for speaker, candidates in candidates_by_speaker.items():
        ch = by_zh[speaker]
        portraits = list(ch.get("portraits") or [])
        if len(portraits) >= MAX_PORTRAITS_PER_CHAR:
            continue
        if any(p.get("episode_id") == episode_id for p in portraits):
            continue
        best_idx, best_frame = max(
            candidates,
            key=lambda pair: _score_portrait_candidate(pair[0], speaker, seen_labels, lines, pair[1]),
        )
        slot = len(portraits) + 1
        rel_path = f"portraits/{ch['id']}_{slot}.jpg"
        dst = Path(project_dir) / rel_path
        try:
            dst.write_bytes(best_frame.read_bytes())
        except OSError:
            continue
        mid_ms = (int(lines[best_idx]["start_ms"]) + int(lines[best_idx]["end_ms"])) // 2
        portraits.append({
            "path": rel_path,
            "episode_id": episode_id,
            "timestamp_ms": mid_ms,
            "source": "vision-auto",
        })
        ch["portraits"] = portraits
        added += 1
    return added


def reference_portraits(project_dir, project_bible, max_chars=9):
    """Select one available portrait per character, with manual references ahead of automatic ones."""
    if not project_dir or not project_bible:
        return []
    pdir = Path(project_dir)
    manual_entries, auto_entries = [], []
    for ch in project_bible.get("characters") or []:
        portraits = sorted(ch.get("portraits") or [], key=lambda photo: photo.get("source") != "manual")
        for photo in portraits:
            img_path = pdir / photo.get("path", "")
            if img_path.is_file():
                manual = photo.get("source") == "manual"
                entries = manual_entries if manual else auto_entries
                entries.append((ch, img_path, manual))
                break
    return (manual_entries + auto_entries)[:max_chars]


def add_confirmed_reference_cast(bible, references):
    """Let Vision name a confirmed face even when nobody says their name in the clip."""
    characters = list(bible.get("characters") or [])
    present = {item["zh"] for item in characters if item.get("zh")}
    for profile, _, manual in references:
        if manual and profile.get("zh") and profile["zh"] not in present:
            characters.append({k: profile[k] for k in ("zh", "vi", "gender", "role", "aliases", "visual_description")
                               if profile.get(k)})
            present.add(profile["zh"])
    return {**bible, "characters": characters}


def build_reference_sheet(project_dir, project_bible, max_chars=9, *, references=None):
    """Compose a compact labeled contact sheet of character portraits for vision_speakers.py."""
    entries = reference_portraits(project_dir, project_bible, max_chars) if references is None else references
    if not entries:
        return None
    pdir = Path(project_dir)
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return None

    cols = 3
    rows = (len(entries) + cols - 1) // cols
    cell_w, cell_h = 256, 170
    sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (18, 27, 35))
    draw = ImageDraw.Draw(sheet)

    def label_font(candidates):
        for candidate in candidates:
            try:
                return ImageFont.truetype(candidate, 14)
            except OSError:
                continue
        return None

    han_font = label_font(("msyh.ttc", "simsun.ttc", "NotoSansCJK-Regular.ttc"))
    vi_font = label_font(("segoeui.ttf", "DejaVuSans.ttf"))
    for idx, (profile, path, _) in enumerate(entries):
        zh, vi = profile.get("zh", ""), profile.get("vi", "")
        r, c = divmod(idx, cols)
        x0, y0 = c * cell_w, r * cell_h
        try:
            with Image.open(path) as im:
                im = im.convert("RGB")
                im.thumbnail((cell_w - 8, cell_h - 26))
                sheet.paste(im, (x0 + 4, y0 + 4))
        except OSError:
            continue
        draw.rectangle([x0, y0 + cell_h - 22, x0 + cell_w, y0 + cell_h], fill=(27, 41, 52))
        x, y = x0 + 8, y0 + cell_h - 19
        if han_font and zh:
            draw.text((x, y), zh, font=han_font, fill=(255, 242, 213))
            x += draw.textlength(zh, font=han_font) + 5
        if vi_font and vi and x + draw.textlength(vi, font=vi_font) <= x0 + cell_w - 6:
            draw.text((x, y), vi, font=vi_font, fill=(255, 242, 213))
    out_path = pdir / "portraits" / "_ref_sheet.jpg"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=85)
    return out_path


def refresh_project_portraits(project_dir, work_dir, job_ids):
    """Re-extract vision-auto portraits for an existing project from its job folders, keeping manual portraits."""
    import json

    pdir = Path(project_dir)
    wdir = Path(work_dir)
    pb = load(pdir)
    for ch in pb.get("characters") or []:
        ch["portraits"] = [p for p in (ch.get("portraits") or []) if p.get("source") == "manual"]

    total_added = 0
    for jid in job_ids:
        jdir = wdir / jid
        asr_path = jdir / "asr.json"
        labels_path = jdir / "translation.json.vision-labels.json"
        frames_dir = jdir / "vision-frames"
        if not asr_path.is_file() or not labels_path.is_file() or not frames_dir.is_dir():
            continue
        raw_asr = json.loads(asr_path.read_text("utf-8"))
        lines = raw_asr if isinstance(raw_asr, list) else (raw_asr.get("segments") or raw_asr.get("lines") or [])
        raw_labels = json.loads(labels_path.read_text("utf-8"))
        seen = {}
        if isinstance(raw_labels, dict):
            for k, v in raw_labels.items():
                if isinstance(v, dict):
                    seen[int(k)] = (str(v.get("seen") or ""), str(v.get("sure") or ""))
                elif isinstance(v, (list, tuple)) and len(v) >= 2:
                    seen[int(k)] = (str(v[0]), str(v[1]))
        total_added += _extract_portraits(pdir, pb, seen, frames_dir, lines, jid)

    save(pdir, pb)
    build_reference_sheet(pdir, pb)
    return total_added
