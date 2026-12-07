"""Full OCR post-check: Claude reads every on-screen subtitle, then `score` compares with the app's OCR.

  python qa/ocr_claude.py scan     # pixel scan of the subtitle band at 10 fps (no OCR, no model)
  python qa/ocr_claude.py sheets   # native-resolution strips, 6 per sheet, labelled by number only
  # Claude reads sheets into work/qa-ocr-claude/truth/<clip>.txt: "<sheet>|text|text|..." per line
  #   "-" = no text, "#text" = text that is not dialogue subtitle, "?" = unreadable
  python qa/ocr_claude.py score    # score.json + the list of disagreements
  python qa/ocr_claude.py reread   # one enlarged strip + full frame per disagreement, for a second read
  # second read goes to truth/<clip>.reread.txt: "<item>|text"; run `score` again afterwards
  python qa/ocr_claude.py compare <dir> # score another OCR run (<dir>/<clip>/subtitles.json) against the
                                        # same readings, by picture time, next to the original run

`scan` also tracks how long each cue's pixels stay on screen (timing) and finds stable bright-outlined
pixels that no cue explains (possible missed subtitles). Both are only candidates until read.
"""
import json
from multiprocessing import Pool
from pathlib import Path
import subprocess
import sys
import unicodedata

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
JOBS = ROOT / "work" / "qa-profiles-30min"
OUT = ROOT / "work" / "qa-ocr-claude"
# subtitle band per clip: x, y, width, height in source pixels (coc wraps long lines onto two rows)
BANDS = {"coc": (120, 1170, 840, 216), "luu": (360, 880, 1200, 110), "p1t1": (220, 960, 1480, 118),
         "p1t2": (220, 968, 1480, 110), "p2t1": (220, 968, 1480, 110), "van": (220, 884, 1480, 110)}
FPS = 10
APP_STEP_MS = 333      # the app samples at 3 fps
TEXT_PIXELS = 150      # fewer outlined bright pixels than this = no subtitle in the band
SAME = 0.6             # share of reference pixels that must still be lit to count as the same text
MIN_RUN = 4            # frames (0.4 s) an unexplained run must last to be worth reading
PER_SHEET = 6
# sheet scale: keeps glyphs at about 50 px (luu's native size); disagreements are re-read at 2x native
SCALE = {"coc": 0.6, "luu": 1.0, "p1t1": 0.7, "p1t2": 0.7, "p2t1": 0.7, "van": 0.7}
BITS = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def dump(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def cues_of(clip):
    return load(JOBS / clip / "subtitles.json")["cues"]


def frames(clip, pix):
    """Yield band frames at FPS; frame i is the picture at i / FPS seconds."""
    x, y, w, h = BANDS[clip]
    channels = 1 if pix == "gray" else 3
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(JOBS / clip / f"{clip}.mp4"), "-vf",
                             f"fps={FPS},crop={w}:{h}:{x}:{y}", "-f", "rawvideo", "-pix_fmt", pix, "-"],
                            stdout=subprocess.PIPE)
    size = w * h * channels
    while len(chunk := proc.stdout.read(size)) == size:
        yield np.frombuffer(chunk, np.uint8).reshape((h, w) if channels == 1 else (h, w, 3))
    if proc.wait():
        raise RuntimeError(f"ffmpeg failed for {clip}")


def text_mask(gray):
    """Bright pixels within 3 px of a dark one: white subtitle glyphs with a black outline."""
    near = gray < 80
    for _ in range(3):
        grown = near.copy()
        grown[1:] |= near[:-1]
        grown[:-1] |= near[1:]
        grown[:, 1:] |= near[:, :-1]
        grown[:, :-1] |= near[:, 1:]
        near = grown
    return np.packbits((gray > 200) & near)


def count(mask):
    return int(BITS[mask].sum())


def holds(ref, mask):
    total = count(ref)
    return total > 0 and count(ref & mask) >= SAME * total


def track(masks, mid):
    """First and last frame around `mid` that still show the pixels stable at `mid`."""
    ref = masks[mid].copy()
    for near in (mid - 1, mid + 1):
        if 0 <= near < len(masks) and holds(masks[mid], masks[near]):
            ref &= masks[near]
    if count(ref) < TEXT_PIXELS:
        return None
    first = last = mid
    while first > 0 and holds(ref, masks[first - 1]):
        first -= 1
    while last + 1 < len(masks) and holds(ref, masks[last + 1]):
        last += 1
    return first, last


def unexplained_runs(masks, scores, explained):
    runs, i = [], 0
    while i < len(masks):
        if explained[i] or scores[i] < TEXT_PIXELS:
            i += 1
            continue
        j = i + 1
        while j < len(masks) and not explained[j] and scores[j] >= TEXT_PIXELS and holds(masks[i], masks[j]):
            j += 1
        if j - i >= MIN_RUN:
            runs.append((i, j - 1))
            i = j
        else:
            i += 1
    return runs


def middle_ms(cue):
    """Middle of the samples the app saw: end_ms is the last sample plus one sampling step."""
    return max(cue["start_ms"], (cue["start_ms"] + cue["end_ms"] - APP_STEP_MS) / 2)


def scan_clip(clip):
    masks = [text_mask(f) for f in frames(clip, "gray")]
    scores = [count(m) for m in masks]
    explained = np.zeros(len(masks), bool)
    cues = []
    for index, cue in enumerate(cues_of(clip)):
        mid = min(len(masks) - 1, round(middle_ms(cue) * FPS / 1000))
        span = track(masks, mid)
        if span:
            explained[span[0]:span[1] + 1] = True
        cues.append({"cue": index, "frame": mid, "score": scores[mid], "span": span})
    gaps = [{"first": a, "last": b, "frame": (a + b) // 2} for a, b in unexplained_runs(masks, scores, explained)]
    dump(OUT / "scan" / f"{clip}.json", {"frames": len(masks), "cues": cues, "gaps": gaps,
                                          "blank": [i for i, s in enumerate(scores) if s < TEXT_PIXELS]})
    low = sorted(c["score"] for c in cues)[:5]
    return f"{clip}: {len(masks)} frames, {len(cues)} cues, {len(gaps)} unexplained runs, " \
           f"{sum(c['span'] is None for c in cues)} untracked cues, lowest cue scores {low}"


def chosen():
    """Clips named after the command, or all of them."""
    return sys.argv[2:] or list(BANDS)


def scan():
    with Pool(len(chosen())) as pool:
        for line in pool.imap_unordered(scan_clip, chosen()):
            print(line, flush=True)


def label(strip, text):
    font = ImageFont.truetype("arialbd.ttf", 24)
    row = Image.new("RGB", (56 + strip.width, strip.height), "white")
    row.paste(strip, (56, 0))
    ImageDraw.Draw(row).text((3, strip.height // 2 - 14), text, fill="black", font=font)
    return row


def sheets_clip(clip):
    data = load(OUT / "scan" / f"{clip}.json")
    items = [{"kind": "cue", "cue": c["cue"], "frame": c["frame"]} for c in data["cues"]]
    items += [{"kind": "gap", "first": g["first"], "last": g["last"], "frame": g["frame"]} for g in data["gaps"]]
    items.sort(key=lambda it: (it["frame"], it["kind"]))
    wanted = {it["frame"] for it in items}
    strips = {i: Image.fromarray(f.copy()) for i, f in enumerate(frames(clip, "rgb24")) if i in wanted}
    (OUT / "strips" / clip).mkdir(parents=True, exist_ok=True)
    for n, item in enumerate(items):
        item["n"] = n
        item["sheet"] = n // PER_SHEET
        strips[item["frame"]].save(OUT / "strips" / clip / f"{n:04d}.png")
    dump(OUT / "items" / f"{clip}.json", items)
    return compose(clip)


def compose(clip):
    """Stack the saved strips into labelled sheets."""
    items = load(OUT / "items" / f"{clip}.json")
    (OUT / "sheets" / clip).mkdir(parents=True, exist_ok=True)
    for s in range(0, len(items), PER_SHEET):
        rows = []
        for k, it in enumerate(items[s:s + PER_SHEET]):
            strip = Image.open(OUT / "strips" / clip / f"{it['n']:04d}.png")
            size = (round(strip.width * SCALE[clip]), round(strip.height * SCALE[clip]))
            rows.append(label(strip.resize(size, Image.LANCZOS), f"{k + 1}"))
        sheet = Image.new("RGB", (rows[0].width, sum(r.height + 5 for r in rows)), (255, 0, 0))
        top = 0
        for row in rows:
            sheet.paste(row, (0, top))
            top += row.height + 5
        sheet.save(OUT / "sheets" / clip / f"{s // PER_SHEET:03d}.jpg", quality=95)
    return f"{clip}: {len(items)} strips on {(len(items) + PER_SHEET - 1) // PER_SHEET} sheets"


def sheets():
    with Pool(3) as pool:
        for line in pool.imap_unordered(sheets_clip, chosen()):
            print(line, flush=True)


def norm(text):
    """Letters and digits only; punctuation and spacing differences are not OCR errors."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", text or "")
                   if unicodedata.category(ch)[0] in "LN")


def edit_distance(a, b):
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1]


def parse_truth(clip, items):
    """item number -> text read; the second read overrides the first."""
    truth, by_sheet = {}, {}
    for item in items:
        by_sheet.setdefault(item["sheet"], []).append(item["n"])
    folder = OUT / "truth"
    first = folder / f"{clip}.txt"
    for line in first.read_text(encoding="utf-8").splitlines() if first.exists() else []:
        if not line.strip():
            continue
        sheet, *texts = line.split("|")
        numbers = by_sheet[int(sheet)]
        while len(texts) > len(numbers) and texts[-1].strip() in ("-", "∅", ""):
            texts.pop()  # a reader padded the last, shorter sheet with blank markers
        if len(texts) != len(numbers):
            raise ValueError(f"{clip} sheet {sheet}: {len(texts)} texts for {len(numbers)} strips")
        truth.update(zip(numbers, texts))
    again = folder / f"{clip}.reread.txt"
    for line in again.read_text(encoding="utf-8").splitlines() if again.exists() else []:
        if line.strip():
            number, text = line.split("|", 1)
            truth[int(number)] = text
    # Readers have marked a blank strip as "-", "∅" or an empty field.
    return {n: "-" if text.strip() in ("-", "∅", "") else text for n, text in truth.items()}


def judge_cue(read, app):
    """(kind, truth, app, distance) for a strip taken in the middle of an app cue."""
    if read.startswith("?"):
        return "unread", read, norm(app), 0
    want = "" if read == "-" or read.startswith("#") else norm(read)
    got = norm(app)
    if not want:
        kind = "ok" if not got else "non_dialogue" if read.startswith("#") else "phantom"
        return kind, want, got, len(got)
    distance = edit_distance(want, got)
    return ("ok" if distance == 0 else "wrong"), want, got, distance


def judge_gap(read, cues, first_ms, last_ms):
    """What a stable run that no cue's pixels explain turned out to be."""
    if read.startswith("?"):
        return "unread", None
    if read == "-":
        return "no_text", None
    if read.startswith("#"):
        return "non_dialogue_skipped", None
    want = norm(read)
    near = [(i, c) for i, c in enumerate(cues) if c["start_ms"] - 700 <= last_ms and c["end_ms"] + 700 >= first_ms]
    if not near:
        return "missed", None
    index, cue = min(near, key=lambda p: edit_distance(want, norm(p[1]["text"])))
    distance = edit_distance(want, norm(cue["text"]))
    if distance > max(1, len(want) // 3):
        return "missed", None
    covered = min(cue["end_ms"], last_ms) - max(cue["start_ms"], first_ms)
    if covered < (last_ms - first_ms) / 2:
        return "timing", index
    return ("covered" if distance == 0 else "covered_variant"), index


def score_clip(clip):
    cues = cues_of(clip)
    items = load(OUT / "items" / f"{clip}.json")
    spans = {c["cue"]: c["span"] for c in load(OUT / "scan" / f"{clip}.json")["cues"]}
    truth = parse_truth(clip, items)
    rows = []
    for item in items:
        if item["n"] not in truth:
            continue
        read = truth[item["n"]]
        row = {"clip": clip, "n": item["n"], "pool": item["kind"], "ms": item["frame"] * 1000 // FPS, "read": read}
        if item["kind"] == "cue":
            cue = cues[item["cue"]]
            kind, want, got, distance = judge_cue(read, cue["text"])
            row.update(kind=kind, truth=want, app=got, distance=distance, cue=item["cue"],
                       start_ms=cue["start_ms"], end_ms=cue["end_ms"])
            if spans[item["cue"]] and kind in ("ok", "wrong"):
                first, last = spans[item["cue"]]
                row.update(start_error=cue["start_ms"] - first * 1000 // FPS,
                           end_error=cue["end_ms"] - (last + 1) * 1000 // FPS)
        else:
            first_ms, last_ms = item["first"] * 1000 // FPS, (item["last"] + 1) * 1000 // FPS
            kind, index = judge_gap(read, cues, first_ms, last_ms)
            row.update(kind=kind, cue=index, start_ms=first_ms, end_ms=last_ms,
                       truth="" if read == "-" or read.startswith("#") else norm(read),
                       app="" if index is None else norm(cues[index]["text"]))
        rows.append(row)
    return rows, len(items)


def summarise(rows):
    cue_rows = [r for r in rows if r["pool"] == "cue" and r["kind"] != "unread"]
    chars = sum(len(r["truth"]) for r in cue_rows)
    errors = sum(r["distance"] for r in cue_rows)
    kinds = {}
    for r in rows:
        key = f"{r['pool']}:{r['kind']}"
        kinds[key] = kinds.get(key, 0) + 1
    return {"cues_read": len(cue_rows), "cues_exact": sum(r["kind"] == "ok" for r in cue_rows),
            "truth_chars": chars, "char_errors": errors, "cer": round(errors / chars, 5) if chars else 0.0,
            "kinds": kinds}


def needs_second_read(row):
    return row["kind"] in ("wrong", "phantom", "non_dialogue", "missed", "timing", "covered_variant", "unread")


def score():
    every, clips = [], {}
    for clip in BANDS:
        if not (OUT / "items" / f"{clip}.json").exists():
            continue
        rows, total = score_clip(clip)
        clips[clip] = {**summarise(rows), "strips": total, "strips_read": len(rows)}
        every += rows
        print(clip, json.dumps(clips[clip], ensure_ascii=False))
    summary = summarise(every)
    dump(OUT / "score.json", {"summary": summary, "clips": clips, "rows": every})
    print("ALL", json.dumps(summary, ensure_ascii=False))


def at_time(cues, ms):
    """The cue on screen at `ms`, allowing for the 3 fps sampling at either edge."""
    near = [(max(c["start_ms"] - ms, ms - c["end_ms"], 0), i) for i, c in enumerate(cues)
            if c["start_ms"] - 200 <= ms <= c["end_ms"] + 100]
    return cues[min(near)[1]] if near else None


def judge_run(clip, cues):
    """Every read picture against the cue a run shows at that moment."""
    items = load(OUT / "items" / f"{clip}.json")
    truth = parse_truth(clip, items)
    rows = []
    for item in items:
        read = truth.get(item["n"], "?")
        if read.startswith("?"):
            continue
        want = "" if read == "-" or read.startswith("#") else norm(read)
        ms = item["frame"] * 1000 // FPS
        if item["kind"] == "gap":
            first, last = item["first"] * 1000 // FPS, (item["last"] + 1) * 1000 // FPS
            if not want:
                continue
            inside = [c for c in cues if c["start_ms"] < last + 200 and c["end_ms"] > first - 200]
            cue = min(inside, key=lambda c: edit_distance(want, norm(c["text"]))) if inside else None
            if cue and edit_distance(want, norm(cue["text"])) > max(1, len(want) // 3):
                cue = None
        else:
            cue = at_time(cues, ms)
        got = norm(cue["text"]) if cue else ""
        kind = "ok" if got == want else "missed" if not got else "phantom" if not want else "wrong"
        rows.append({"clip": clip, "n": item["n"], "ms": ms, "pool": item["kind"], "kind": kind,
                     "truth": want, "app": got, "distance": edit_distance(want, got)})
    return rows


def unread_cues(clip, cues):
    """Cues of a run at moments no picture was read: possible new false subtitles, to be checked by eye."""
    times = [item["frame"] * 1000 // FPS for item in load(OUT / "items" / f"{clip}.json")]
    return [c for c in cues if not any(c["start_ms"] - 200 <= t <= c["end_ms"] + 100 for t in times)]


def compare():
    other = Path(sys.argv[2])
    report = {}
    for name, folder in (("before", JOBS), ("after", other)):
        rows, extra, splits = [], [], []
        for clip in BANDS:
            cues = load(folder / clip / "subtitles.json")["cues"]
            rows += judge_run(clip, cues)
            extra += [{"clip": clip, **c} for c in unread_cues(clip, cues)]
            splits += [{"clip": clip, "ms": b["start_ms"], "text": b["text"]} for a, b in zip(cues, cues[1:])
                       if norm(a["text"]) == norm(b["text"]) and b["start_ms"] - a["end_ms"] <= 700]
        kinds = {kind: sum(r["kind"] == kind for r in rows) for kind in ("ok", "wrong", "phantom", "missed")}
        chars = sum(len(r["truth"]) for r in rows if r["kind"] != "missed")
        errors = sum(r["distance"] for r in rows if r["kind"] != "missed")
        report[name] = {"kinds": kinds, "char_errors": errors, "cer": round(errors / chars, 5),
                        "repeated_neighbours": len(splits), "rows": rows, "unread_cues": extra, "splits": splits}
        print(name, kinds, f"cer={errors}/{chars}={errors / chars:.5f}", f"repeated={len(splits)}",
              f"unread_cues={len(extra)}")
    dump(other / "compare.json", report)


def reread():
    """Second-read images for disagreements. File names carry no app text."""
    rows = load(OUT / "score.json")["rows"]
    todo = [r for r in rows if needs_second_read(r)]
    for r in todo:
        folder = OUT / "reread" / r["clip"]
        folder.mkdir(parents=True, exist_ok=True)
        strip = Image.open(OUT / "strips" / r["clip"] / f"{r['n']:04d}.png")
        strip.resize((strip.width * 2, strip.height * 2), Image.LANCZOS).save(folder / f"{r['n']:04d}.png")
        full = folder / f"{r['n']:04d}-full.jpg"
        if not full.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{r['ms'] / 1000:.3f}", "-i",
                            str(JOBS / r["clip"] / f"{r['clip']}.mp4"), "-frames:v", "1", "-q:v", "3", str(full)],
                           check=True, timeout=60)
    dump(OUT / "reread.json", [[r["clip"], r["n"]] for r in todo])
    print(f"{len(todo)} items to read again")


if __name__ == "__main__":
    {"scan": scan, "sheets": sheets, "score": score, "reread": reread, "compare": compare}[sys.argv[1]]()
