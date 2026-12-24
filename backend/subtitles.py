"""Extract optional subtitle evidence without changing the source media.

Five-stage CPU OCR pipeline:
1. Frame sampling (3 fps) & subtitle-band change detection (keyframe selection).
2. Full-frame OCR inference (no crop before detection, use_cls=False), cropping
   detected boxes from native full resolution for recognition, with PP-OCRv5
   server det+rec verification on uncertain frames.
3. Spatial & confidence filtering (cy/H band, score >= 0.65, reading-order sort).
4. Text normalization (strip whitespace, OpenCC t2s, I/l -> 1 digit repair).
5. Temporal merging of consecutive frames & JSON export.
"""

import collections
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from functools import lru_cache
from html import unescape
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
from agy_timing import span
import time

from common import (
    OCR_DET_SERVER_MODEL, OCR_DET_SERVER_REVISION, OCR_FILES,
    OCR_REC_FAST_MODEL, OCR_REC_FAST_REVISION,
    OCR_REC_SERVER_MODEL, OCR_REC_SERVER_REVISION,
    ROOT, bounded_env_int, snapshot, write_json,
)
import ocr_repair


HANDLE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
WORDS = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff0-9]")
TIMESTAMP = re.compile(r"(\d+):(\d\d):(\d\d)[,.](\d{3})")
DIGIT_IL = re.compile(r"(?<=\d)[Il]|[Il](?=\d|[,，]\d{3})")
NUMBER_LINE = re.compile(r"\d[\d,，.]*")
DEFAULT_FPS = 3
FRAME_MS = 500  # Preserved for direct unit-test callers of add_frame
TEXT_CODECS = {"mov_text", "subrip", "ass", "ssa", "webvtt", "text"}
LANGUAGES = {"zho", "chi", "cmn", "zh"}
SCORE_THRESHOLD = 0.65
VERIFY_THRESHOLD = 0.96
SURE_THRESHOLD = 0.99  # a one-character or digits-only reading has no context to confirm it
FLICKER_GAP_MS = 700
SURER_MARGIN = 0.05
STYLE_SAMPLES = 20     # confident centred lines needed before the film's subtitle style is trusted
STYLE_MIN_FILL = 0.12  # share of outlined white pixels below which this film's subtitles are not white
STYLE_FILL_SHARE = 0.35
STYLE_HEIGHT_SHARE = 0.45


@lru_cache(maxsize=1)
def _opencc_t2s():
    try:
        from opencc import OpenCC
        return OpenCC("t2s")
    except ImportError:
        return None


def normalize_ocr_text(text):
    """Stage 4: Strip whitespace, convert Traditional -> Simplified, fix I/l near digits."""
    cleaned = re.sub(r"\s+", "", text or "")
    converter = _opencc_t2s()
    if converter is not None and cleaned:
        cleaned = converter.convert(cleaned)
    cleaned = DIGIT_IL.sub("1", cleaned)
    return cleaned


def command(exe, *args, **kwargs):
    return subprocess.run(
        [exe, *map(str, args)], check=True, capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), **kwargs,
    ).stdout


def ms(groups):
    hours, minutes, seconds, fraction = map(int, groups)
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + fraction


def text_cues(data):
    rows = []
    for block in re.split(r"\r?\n\s*\r?\n", data):
        lines = block.strip().splitlines()
        for index, line in enumerate(lines):
            times = TIMESTAMP.findall(line)
            if "-->" not in line or len(times) != 2:
                continue
            text = unescape(re.sub(r"<[^>]*>", "", "".join(lines[index + 1:])))
            start, end = map(ms, times)
            if end > start and HANDLE.search(text):
                rows.append({"start_ms": start, "end_ms": end, "text": text, "samples": 1, "confidence": 1.0})
            break
    return rows


def select_track(streams, source, ffmpeg):
    preferred, unknown = [], []
    for stream in streams:
        if stream.get("codec_name") not in TEXT_CODECS:
            continue
        tags = stream.get("tags", {})
        lang = tags.get("language", "und").lower()
        if lang in LANGUAGES or lang.startswith("zh-"):
            preferred.append(stream["index"])
        elif lang in {"", "und"}:
            unknown.append(stream["index"])
    for index in preferred + unknown:
        try:
            data = command(ffmpeg, "-nostdin", "-v", "error", "-i", source,
                           "-map", f"0:{index}", "-c:s", "srt", "-f", "srt", "-",
                           timeout=60).decode("utf-8-sig")
        except (OSError, subprocess.SubprocessError, ValueError):
            continue
        cues = text_cues(data)
        if cues and (index in preferred or len(cues) >= 3):
            return sorted(cues, key=lambda row: row["start_ms"])
    return []


def _look_alike(key, other):
    """Same length and one character apart, and those two characters look alike (铳/统)."""
    differ = [(a, b) for a, b in zip(key, other) if a != b]
    return (len(key) == len(other) and len(differ) == 1
            and ocr_repair.glyph_similarity(*differ[0]) >= ocr_repair.GLYPH_SIMILAR)


def _same_reading(key, previous):
    """Two samples of one subtitle: equal, nearly equal, or one look-alike character apart."""
    if key == previous:
        return True
    if len(key) < 4 or abs(len(key) - len(previous)) > 1:
        return False
    return SequenceMatcher(None, key, previous, autojunk=False).ratio() >= 0.80 or _look_alike(key, previous)


def _consensus(group):
    """(text, frames that read it, frames showing this subtitle) for one run of near-identical readings.

    Look-alike readings are one subtitle. The majority can be a repeated misread, so a clearly surer
    look-alike wins; on a tie of votes the surer one wins."""
    votes = Counter(k for _, k, _, _ in group)
    winner, count = votes.most_common(1)[0]
    if len(winner) < 4:  # shorter readings are only grouped when equal
        return winner, count, count

    def mean(key):
        scores = [score for _, k, score, _ in group if k == key]
        return sum(scores) / len(scores)

    alike = [key for key in votes if key == winner or _look_alike(key, winner)]
    best = max(alike, key=mean)
    if votes[best] < count and mean(best) <= mean(winner) + SURER_MARGIN:
        best = winner
    return best, votes[best], sum(votes[key] for key in alike)


def union_rects(boxes):
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


def add_frame(group, cues, at, text, confidence, frame_ms=FRAME_MS, rect=None):
    """Stage 5: Merge consecutive near-identical readings and retain consensus wording."""
    key = "".join(WORDS.findall(normalize_ocr_text(text)))
    if key and group:
        previous = group[-1][1]
        if at - group[-1][0] <= max(frame_ms, 500) + 15 and _same_reading(key, previous):
            group.append((at, key, confidence, rect))
            return
    if group:
        winner, count, shown = _consensus(group)
        scores = [score for _, k, score, _ in group if k == winner]
        mean_score = sum(scores) / len(scores)
        keep = shown >= 2 and shown / len(group) > 0.60
        if keep or (len(group) == 1 and mean_score >= (0.90 if len(winner) >= 2 else SURE_THRESHOLD)):
            cue = {
                "start_ms": group[0][0],
                "end_ms": group[-1][0] + frame_ms,
                "text": winner,
                "samples": count,
                "confidence": mean_score,
            }
            boxes = [box for _, _, _, box in group if box is not None]
            if boxes:
                cue["rect"] = union_rects(boxes)
            last = cues[-1] if cues else None
            # A stray bad sample splits one subtitle: a one-sample piece with the same words rejoins it.
            if (last and last["text"] == winner and min(last["samples"], count) == 1
                    and cue["start_ms"] - last["end_ms"] <= FLICKER_GAP_MS):
                last["confidence"] = ((last["confidence"] * last["samples"] + mean_score * count)
                                      / (last["samples"] + count))
                last["samples"] += count
                last["end_ms"] = cue["end_ms"]
                if "rect" in cue:
                    last["rect"] = union_rects([last.get("rect", cue["rect"]), cue["rect"]])
            else:
                cues.append(cue)
        group.clear()
    if key:
        group.append((at, key, confidence, rect))


def _ensure_keys_file(model_dir, cache_name):
    """Extract PaddleOCR inference.yml character_dict into a cached keys.txt file."""
    import yaml

    configured = os.environ.get("DUB_OCR_KEYS_DIR")
    cache_dir = Path(configured) if configured else ROOT / ".runtime" / "ocr-keys"
    cache_dir.mkdir(parents=True, exist_ok=True)
    keys_path = cache_dir / f"{cache_name}.txt"
    if keys_path.is_file() and keys_path.stat().st_size > 1024:
        return keys_path
    yml_path = Path(model_dir) / "inference.yml"
    vocab = yaml.safe_load(yml_path.read_text(encoding="utf-8"))["PostProcess"]["character_dict"]
    tmp = keys_path.with_suffix(".txt.tmp")
    tmp.write_text("\n".join(str(ch) for ch in vocab) + "\n", encoding="utf-8")
    tmp.replace(keys_path)
    return keys_path


def _ocr_workers():
    """Number of parallel CPU OCR worker threads (DUB_OCR_WORKERS, clamped [1, 12]; 1 = sequential)."""
    default = min(8, max(2, (os.cpu_count() or 4) // 2))
    return bounded_env_int("DUB_OCR_WORKERS", default=default, maximum=12)


def _load_ocr_engines(threads=None):
    """Load fast full-frame engine (PP-OCRv6 small rec) and PP-OCRv5 server verifier."""
    from rapidocr_onnxruntime import RapidOCR

    if threads is None:
        threads = min(6, max(2, (os.cpu_count() or 4) // 3))
    mode = os.environ.get("DUB_OCR_MODE", "hybrid").strip().lower()
    base = dict(
        det_limit_type="min",
        det_limit_side_len=32,
        use_angle_cls=False,
        intra_op_num_threads=threads,
        inter_op_num_threads=1,
    )

    server_ocr = None
    try:
        det_dir = Path(snapshot(OCR_DET_SERVER_MODEL, OCR_DET_SERVER_REVISION, OCR_FILES))
        rec_dir = Path(snapshot(OCR_REC_SERVER_MODEL, OCR_REC_SERVER_REVISION, OCR_FILES))
        rec_keys = _ensure_keys_file(rec_dir, f"v5-server-{OCR_REC_SERVER_REVISION[:8]}")
        server_ocr = RapidOCR(
            **base,
            det_model_path=str(det_dir / "inference.onnx"),
            rec_model_path=str(rec_dir / "inference.onnx"),
            rec_keys_path=str(rec_keys),
        )
    except Exception as exc:
        print(f"Không nạp được PP-OCRv5 server ({exc}); tiếp tục bằng mô hình dự phòng.", file=sys.stderr)

    if mode == "server" and server_ocr is not None:
        return server_ocr, None, 640

    try:
        fast_dir = Path(snapshot(OCR_REC_FAST_MODEL, OCR_REC_FAST_REVISION, OCR_FILES))
        fast_keys = _ensure_keys_file(fast_dir, f"v6-small-{OCR_REC_FAST_REVISION[:8]}")
        fast_ocr = RapidOCR(
            **base,
            rec_model_path=str(fast_dir / "inference.onnx"),
            rec_keys_path=str(fast_keys),
        )
        return fast_ocr, server_ocr, 960
    except Exception:
        if server_ocr is not None:
            return server_ocr, None, 640
        return RapidOCR(**base), None, 960


def _subtitle_band_mask(frame, y_min, y_max, cv2, np):
    """Stage 1 helper: extract outlined bright-text mask & high-contrast edge map."""
    h, w = frame.shape[:2]
    band = frame[int(h * y_min):int(h * y_max), int(w * 0.06):int(w * 0.94)]
    bw = 480
    bh = max(16, int(round(band.shape[0] * bw / band.shape[1])))
    small = cv2.resize(band, (bw, bh), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    bright = (hsv[:, :, 2] >= 220).astype(np.uint8)
    dark = (hsv[:, :, 2] <= 50).astype(np.uint8)
    dark_near = cv2.dilate(dark, np.ones((7, 7), np.uint8))
    outlined = bright & dark_near
    gray = hsv[:, :, 2]
    lap = np.abs(cv2.Laplacian(gray, cv2.CV_16S, ksize=3))
    edges = (lap >= 95).astype(np.uint8)
    return outlined, edges


def _band_changed(prev_sig, curr_sig, cv2, np, kernel, outlined_seen):
    """Decide whether subtitle pixels changed enough to warrant OCR inference."""
    if prev_sig is None:
        return True, True
    p_out, p_edge = prev_sig
    c_out, c_edge = curr_sig
    p_cnt, c_cnt = int(p_out.sum()), int(c_out.sum())

    if p_cnt >= 20 or c_cnt >= 20:
        if (p_cnt < 20) != (c_cnt < 20):
            return True, c_cnt >= 20
        raw_overlap = (2 * int(np.count_nonzero(p_out & c_out))) / max(1, p_cnt + c_cnt)
        if raw_overlap < 0.85:
            return True, True
        dil_overlap = (
            int(np.count_nonzero(p_out & cv2.dilate(c_out, kernel)))
            + int(np.count_nonzero(c_out & cv2.dilate(p_out, kernel)))
        ) / max(1, p_cnt + c_cnt)
        return (dil_overlap < 0.90), True

    # Fallback for videos whose burned-in subtitles have no dark outline.
    if not outlined_seen:
        p_e, c_e = int(p_edge.sum()), int(c_edge.sum())
        if max(p_e, c_e) >= 120:
            diff = int(np.count_nonzero(p_edge != c_edge))
            if diff / max(1, p_e, c_e) > 0.35:
                return True, True
    return False, False


def select_subtitle_boxes(raw_boxes, frame_w, frame_h):
    """Stage 3a: Keep only the primary centered horizontal subtitle cluster.

    Rejects vertical signboards/banners (bh > bw * 1.35), off-center edge props
    (e.g. ledger labels, map legends, corner objects with line_cx outside [0.22W, 0.78W]),
    and disjoint secondary vertical clusters far from the main subtitle block.
    """
    # Filter vertical-orientation strips (signboards, sidebars) while keeping single wrapped chars (bh/bw ~ 0.85).
    horiz = [
        item for item in raw_boxes
        if item[2] <= max(1.0, item[3]) * 1.35
        # a lone narrow glyph in the centre (the digit 2) is a one-character subtitle, not a signboard
        or (_centred(item, frame_w) and item[2] <= max(1.0, item[3]) * 1.6)
    ]
    if not horiz:
        return []

    # Group boxes into horizontal lines top-to-bottom; within each line sort left-to-right by cx.
    horiz.sort(key=lambda item: item[0])
    h_lines = []
    for item in horiz:
        cy, _, bh, _, _ = item
        if h_lines and abs(cy - h_lines[-1][0][0]) <= max(bh, h_lines[-1][0][2]) * 0.5:
            h_lines[-1].append(item)
        else:
            h_lines.append([item])

    line_metas = []
    for line in h_lines:
        line.sort(key=lambda item: item[1])
        # Split a row into horizontally cohesive runs so two unrelated edge props on opposite sides
        # of the frame (e.g. left prop at cx=0.12W and right prop at cx=0.85W) never merge into one fake wide line.
        runs = [[line[0]]]
        for item in line[1:]:
            prev = runs[-1][-1]
            prev_max_x = max(float(p[0]) for p in prev[4])
            curr_min_x = min(float(p[0]) for p in item[4])
            if curr_min_x - prev_max_x <= max(prev[2], item[2]) * 2.5:
                runs[-1].append(item)
            else:
                runs.append([item])
        for run in runs:
            xs = [float(p[0]) for item in run for p in item[4]]
            ys = [float(p[1]) for item in run for p in item[4]]
            line_cx = 0.5 * (min(xs) + max(xs))
            line_cy = 0.5 * (min(ys) + max(ys))
            line_bw = max(xs) - min(xs)
            ink_bw = sum(item[3] for item in run)
            line_bh = sum(item[2] for item in run) / len(run)
            # Drop far-edge scene props/stamps (e.g. ledger labels at cx=0.13W, corner props at cx=0.11W).
            if not (0.22 * frame_w <= line_cx <= 0.78 * frame_w):
                continue
            line_metas.append((line_cy, line_cx, line_bh, line_bw, ink_bw, run))
    if not line_metas:
        return []

    # Group lines into vertically contiguous clusters of consistent font size.
    clusters = [[line_metas[0]]]
    for meta in line_metas[1:]:
        prev = clusters[-1][-1]
        gap_y = meta[0] - prev[0]
        max_bh = max(prev[2], meta[2])
        min_bh = min(prev[2], meta[2])
        if gap_y <= max_bh * 2.2 and min_bh >= max_bh * 0.60:
            clusters[-1].append(meta)
        else:
            clusters.append([meta])

    if len(clusters) > 1:
        def _cluster_score(cluster):
            avg_cx = sum(m[1] for m in cluster) / len(cluster)
            center_dist = abs(avg_cx - 0.5 * frame_w) / max(1.0, frame_w)
            max_ink = max(m[4] for m in cluster) / max(1.0, frame_w)
            avg_bh = sum(m[2] for m in cluster) / len(cluster)
            # Real subtitles sit around 3%-6% of frame height; oversized foreground props (>8% H) get penalized.
            size_score = min(1.0, avg_bh / max(1.0, frame_h * 0.05)) - max(0.0, (avg_bh / max(1.0, frame_h) - 0.075) * 15.0)
            return (1.0 - min(1.0, center_dist * 3.0)) * 4.0 + max_ink * 2.5 + size_score
        best_cluster = max(clusters, key=_cluster_score)
    else:
        best_cluster = clusters[0]

    return [meta[5] for meta in best_cluster]


def dedupe_double_subtitle_lines(line_entries):
    """Drop double-burned duplicate subtitle lines within a single frame.

    Each entry is (text, score, bh). Handles videos where a secondary smaller/re-burned
    subtitle repeats the main subtitle directly underneath (e.g. '今日就找人补' + '今日就找人补',
    or '只要让铁钩够到玄心石就行' + '只要让铁钩够到泉心石就行').
    """
    if len(line_entries) < 2:
        return line_entries
    prefix_entries = line_entries[:-1]
    last_text, last_score, last_bh = line_entries[-1]
    prefix_text = "".join(t for t, _, _ in prefix_entries)
    if not prefix_text or not last_text:
        return line_entries
    ratio = SequenceMatcher(None, prefix_text, last_text, autojunk=False).ratio()
    if ratio >= 0.72:
        # Keep the larger-font primary subtitle (or higher confidence on equal font size).
        prefix_bh = sum(b for _, _, b in prefix_entries) / len(prefix_entries)
        prefix_score = min(s for _, s, _ in prefix_entries)
        if last_bh > prefix_bh * 1.12 or (abs(last_bh - prefix_bh) <= prefix_bh * 0.12 and last_score > prefix_score + 0.03):
            return [line_entries[-1]]
        return prefix_entries
    if len(last_text) >= 2 and last_text in prefix_text:
        return prefix_entries
    if len(prefix_text) >= 2 and prefix_text in last_text and last_bh <= sum(b for _, _, b in prefix_entries) / len(prefix_entries) * 1.12:
        return [line_entries[-1]]
    return line_entries


def outlined_fill(img, pts, cv2, np):
    """Share of a text box covered by white pixels next to dark ones: the usual outlined subtitle glyph."""
    x0, y0 = np.maximum(pts.min(axis=0), 0).astype(int)
    x1, y1 = pts.max(axis=0).astype(int)
    crop = img[y0:y1, x0:x1]
    if crop.size == 0:
        return 0.0
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    white = ((hsv[:, :, 2] >= 200) & (hsv[:, :, 1] <= 50)).astype(np.uint8)
    reach = max(3, int((y1 - y0) * 0.1)) | 1
    dark_near = cv2.dilate((hsv[:, :, 2] <= 60).astype(np.uint8), np.ones((reach, reach), np.uint8))
    return float((white & dark_near).mean())


class SubtitleStyle:
    """What this film's subtitle lines look like, learned from its own confident centred lines.

    Scene text (signs, ledgers, floating effect glyphs) shares the subtitle band but not the style."""

    def __init__(self):
        self.samples = []  # (fill, box height, centre y)
        self._lock = threading.Lock()

    def observe(self, fill, height, cy):
        with self._lock:
            self.samples.append((fill, height, cy))
            del self.samples[:-400]

    def typical(self):
        with self._lock:
            if len(self.samples) < STYLE_SAMPLES:
                return None
            middle = len(self.samples) // 2
            fill, height, cy = (sorted(sample[i] for sample in self.samples)[middle] for i in range(3))
            return (fill, height, cy) if fill >= STYLE_MIN_FILL else None

    def keep(self, boxes, fill_of, frame_w):
        """The boxes of one frame that can be subtitle text; a box is (cy, cx, height, width, points)."""
        typical = self.typical()
        if typical is None:
            return list(boxes)
        usual_fill, usual_height, usual_cy = typical
        tall = [box for box in boxes if box[2] >= usual_height * STYLE_HEIGHT_SHARE]

        def centred_caption(box):
            # Another colour or a faint outline still passes as a centred row on or next to the usual one,
            # also when the detector split that row into neighbouring boxes.
            if abs(box[0] - usual_cy) > usual_height * 1.5:
                return False
            row = sorted((other for other in tall if abs(other[0] - box[0]) <= usual_height * 0.5),
                         key=lambda other: other[1])
            edges = [(float(other[4][:, 0].min()), float(other[4][:, 0].max())) for other in row]
            if any(left - right > usual_height for (_, right), (left, _) in zip(edges, edges[1:])):
                return False
            middle = (edges[0][0] + max(right for _, right in edges)) / 2
            return abs(middle - 0.5 * frame_w) <= 0.04 * frame_w

        return [box for box in tall if fill_of(box) >= usual_fill * STYLE_FILL_SHARE or centred_caption(box)]


def restore_leading_one(ocr, img, line, label, np):
    """The detector often leaves a leading 一 (one thin stroke) outside the box. Subtitles are centred,
    so when a line sits right of centre, read it again with the left side mirrored from the right one.
    Accept only the exact same words with 一 in front."""
    frame_w = img.shape[1]
    left = min(float(item[4][:, 0].min()) for item in line)
    right = max(float(item[4][:, 0].max()) for item in line)
    height = line[0][2]
    shift = (left + right) / 2 - frame_w / 2
    if not height * 0.25 < shift <= height:  # one missing glyph moves the line by about half its size
        return label
    pts = line[0][4].copy()
    middle = pts[:, 0].mean()
    pts[pts[:, 0] < middle, 0] = max(0.0, frame_w - right)
    result, _ = ocr.text_rec(ocr.get_crop_img_list(img, [pts]))
    wider = normalize_ocr_text(result[0][0]) if result else ""
    if "".join(WORDS.findall(wider)) == "一" + "".join(WORDS.findall(label)):
        return "一" + label
    return label


def _centred(item, frame_w):
    return abs(item[1] - 0.5 * frame_w) <= item[2] * 0.6


def infer_full_frame(ocr, img, y_min, y_max, det_max_side, cv2, np, score_thresh=SCORE_THRESHOLD,
                     style=None, learn=False, geometry=None):
    """Stage 2 & 3: Full-frame detection (no pre-crop), spatial filter, full-res recognition."""
    h, w = img.shape[:2]
    scale = 1.0
    det_img = img
    if det_max_side and max(h, w) > det_max_side:
        scale = det_max_side / float(max(h, w))
        det_img = cv2.resize(img, (int(round(w * scale)), int(round(h * scale))), interpolation=cv2.INTER_AREA)

    dt_boxes, _ = ocr.text_det(det_img)
    if dt_boxes is None or len(dt_boxes) == 0:
        return "", 0.0

    # Stage 3a: Spatial filter before recognition (drops watermarks/headers/edge props/vertical signs)
    sub_boxes = []
    for box in dt_boxes:
        pts = np.array(box, dtype=np.float32) / scale
        cy = float(pts[:, 1].mean())
        cx = float(pts[:, 0].mean())
        bh = float(pts[:, 1].max() - pts[:, 1].min())
        bw = float(pts[:, 0].max() - pts[:, 0].min())
        if y_min <= cy / h <= y_max:
            sub_boxes.append((cy, cx, bh, bw, pts))
    if style is not None:
        sub_boxes = style.keep(sub_boxes, lambda item: outlined_fill(img, item[4], cv2, np), w)
    if not sub_boxes:
        return "", 0.0

    selected_lines = select_subtitle_boxes(sub_boxes, w, h)
    if not selected_lines:
        return "", 0.0

    ordered = [item for line in selected_lines for item in line]
    line_ids = [line_idx for line_idx, line in enumerate(selected_lines) for _ in line]

    # Crop from ORIGINAL full-resolution frame and run recognition (use_cls=False)
    crops = ocr.get_crop_img_list(img, [item[4] for item in ordered])
    rec_res, _ = ocr.text_rec(crops)
    per_line = {}
    for line_idx, item, pair in zip(line_ids, ordered, rec_res or ()):
        label, score = normalize_ocr_text(pair[0]), float(pair[1])
        # A subtitle that is only a number (650) has no Han character: it must be sure, alone and centred.
        number = (NUMBER_LINE.fullmatch(label) and score >= SURE_THRESHOLD
                  and len(selected_lines[line_idx]) == 1 and _centred(item, w))
        if score >= score_thresh and (HANDLE.search(label) or number):
            if item is selected_lines[line_idx][0]:
                label = restore_leading_one(ocr, img, selected_lines[line_idx], label, np)
            per_line.setdefault(line_idx, []).append((label, score, item[2], item))
    if not per_line:
        return "", 0.0

    line_entries = []
    for line_idx in sorted(per_line):
        parts = per_line[line_idx]
        l_text = "".join(part[0] for part in parts)
        l_min_score = min(part[1] for part in parts)
        l_bh = sum(part[2] for part in parts) / len(parts)
        line_entries.append((l_text, l_min_score, l_bh))

    line_entries = dedupe_double_subtitle_lines(line_entries)
    text = normalize_ocr_text("".join(t for t, _, _ in line_entries))
    words = "".join(WORDS.findall(text))
    if len(words) == 1 and not any(_centred(part[3], w) for parts in per_line.values() for part in parts):
        return "", 0.0  # a lone glyph away from the centre is scene text
    scores = [s for _, s, _ in line_entries]
    min_score = min(scores)
    if min_score >= 0.85 and len(line_entries) > 1:
        total_len = sum(max(1, len(t)) for t, _, _ in line_entries)
        confidence = sum(s * max(1, len(t)) for t, s, _ in line_entries) / total_len
    else:
        confidence = min_score
    if style is not None and learn and confidence >= 0.97 and len(per_line) == 1 and len(words) >= 4:
        boxes = [part[3] for part in next(iter(per_line.values()))]
        left = min(float(item[4][:, 0].min()) for item in boxes)
        right = max(float(item[4][:, 0].max()) for item in boxes)
        if abs((left + right) / 2 - w / 2) <= 0.03 * w:
            for item in boxes:
                style.observe(outlined_fill(img, item[4], cv2, np), item[2], item[0])
    if geometry is not None:
        points = np.concatenate([part[3][4] for parts in per_line.values() for part in parts])
        low, high = points.min(axis=0), points.max(axis=0)
        geometry[:] = [max(0.0, float(low[0]) / w), max(0.0, float(low[1]) / h),
                       min(1.0, float(high[0]) / w), min(1.0, float(high[1]) / h)]
    return text, confidence


def _infer_keyframe(engine_pool, image, y_min, y_max, style, cv2, np):
    """Run fast OCR + optional server verification on one changed frame using a pooled engine tuple."""
    fast_ocr, server_ocr, det_max = engine_pool.get()
    try:
        rect = []
        text, conf = infer_full_frame(
            fast_ocr, image, y_min, y_max, det_max, cv2, np, style=style, learn=True, geometry=rect
        )
        if server_ocr is not None and text and conf < VERIFY_THRESHOLD:
            verified_rect = []
            v_text, v_conf = infer_full_frame(
                server_ocr, image, y_min, y_max, 640, cv2, np, style=style, geometry=verified_rect
            )
            if v_text and v_conf >= conf - 0.05:
                text, conf, rect = v_text, v_conf, verified_rect
        return text, conf, rect or None
    finally:
        engine_pool.put((fast_ocr, server_ocr, det_max))


def scan_frames(source, video, ffmpeg, on_frames, start_ms=0, end_ms=None):
    import cv2
    import numpy as np

    cv2.setNumThreads(1)
    width, height = video["width"], video["height"]
    rotation = next((side["rotation"] for side in video.get("side_data_list", []) if "rotation" in side),
                    video.get("tags", {}).get("rotate", 0))
    if round(float(rotation)) % 180 == 90:
        width, height = height, width

    portrait = height > width
    y_min = 0.55 if portrait else 0.80
    y_max = 0.96 if portrait else 1.00
    diff_y_min = 0.55 if portrait else 0.85

    fps = bounded_env_int("DUB_OCR_FPS", default=DEFAULT_FPS, maximum=6)
    frame_ms = round(1000 / fps)
    frame_bytes = width * height * 3

    workers = _ocr_workers()
    args = [ffmpeg, "-nostdin", "-v", "error", "-threads", "4"]
    if start_ms:
        args += ["-ss", f"{start_ms / 1000:.3f}"]
    args += ["-i", str(source)]
    if end_ms is not None:
        args += ["-t", f"{(end_ms - start_ms) / 1000:.3f}"]
    args += [
        "-map", f"0:{video['index']}", "-an", "-filter_threads", "2",
        "-vf", f"fps={fps}", "-pix_fmt", "bgr24", "-f", "rawvideo", "-",
    ]

    group, cues = [], []
    style = SubtitleStyle()
    prev_sig = None
    last_text, last_conf, last_rect = "", 0.0, None
    outlined_seen = False
    kernel = np.ones((3, 3), np.uint8)

    if workers <= 1:
        engine_pool = queue.Queue()
        with span("separate_ocr_models", workers=workers):
            engine_pool.put(_load_ocr_engines())
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
            try:
                index = 0
                while data := process.stdout.read(frame_bytes):
                    if len(data) != frame_bytes:
                        raise ValueError("OCR video frame was truncated")
                    image = np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
                    sig = _subtitle_band_mask(image, diff_y_min, y_max, cv2, np)
                    if int(sig[0].sum()) >= 20:
                        outlined_seen = True
                    changed, has_signal = _band_changed(prev_sig, sig, cv2, np, kernel, outlined_seen)
                    if changed:
                        if not has_signal:
                            last_text, last_conf, last_rect = "", 0.0, None
                        else:
                            last_text, last_conf, last_rect = _infer_keyframe(
                                engine_pool, image, y_min, y_max, style, cv2, np
                            )
                        prev_sig = sig
                    at_ms = round(index * 1000 / fps)
                    add_frame(group, cues, at_ms, last_text, last_conf, frame_ms=frame_ms, rect=last_rect)
                    index += 1
                    on_frames(index)
                if process.wait():
                    raise ValueError("FFmpeg could not decode frames for OCR")
                add_frame(group, cues, round(index * 1000 / fps), "", 0.0, frame_ms=frame_ms)
            finally:
                if process.poll() is None:
                    process.kill()
        return cues

    per_worker_threads = max(1, min(3, (os.cpu_count() or 4) // max(1, workers)))
    engine_pool = queue.Queue()
    with span("separate_ocr_models", workers=workers, threads=per_worker_threads):
        for _ in range(workers):
            engine_pool.put(_load_ocr_engines(threads=per_worker_threads))

    pending = collections.deque()
    in_flight = 0
    max_in_flight = workers * 3

    def _drain(force_all=False):
        nonlocal last_text, last_conf, last_rect, in_flight
        while pending:
            item_idx, payload, is_future = pending[0]
            if not force_all and is_future and not payload.done() and in_flight < max_in_flight:
                break
            pending.popleft()
            if is_future:
                last_text, last_conf, last_rect = payload.result()
                in_flight -= 1
            elif payload is not None:
                last_text, last_conf, last_rect = payload
            at_ms = round(item_idx * 1000 / fps)
            add_frame(group, cues, at_ms, last_text, last_conf, frame_ms=frame_ms, rect=last_rect)
            on_frames(item_idx + 1)

    with ThreadPoolExecutor(max_workers=workers) as executor, subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        try:
            index = 0
            while data := process.stdout.read(frame_bytes):
                if len(data) != frame_bytes:
                    raise ValueError("OCR video frame was truncated")
                image = np.frombuffer(data, dtype=np.uint8).reshape(height, width, 3)
                sig = _subtitle_band_mask(image, diff_y_min, y_max, cv2, np)
                if int(sig[0].sum()) >= 20:
                    outlined_seen = True
                changed, has_signal = _band_changed(prev_sig, sig, cv2, np, kernel, outlined_seen)
                if changed:
                    prev_sig = sig
                    if not has_signal:
                        pending.append((index, ("", 0.0, None), False))
                    else:
                        future = executor.submit(
                            _infer_keyframe, engine_pool, image.copy(), y_min, y_max, style, cv2, np
                        )
                        pending.append((index, future, True))
                        in_flight += 1
                else:
                    pending.append((index, None, False))
                index += 1
                _drain(force_all=False)
            _drain(force_all=True)
            if process.wait():
                raise ValueError("FFmpeg could not decode frames for OCR")
            add_frame(group, cues, round(index * 1000 / fps), "", 0.0, frame_ms=frame_ms)
        finally:
            if process.poll() is None:
                process.kill()
    return cues


def crop_cues(cues, start_ms, end_ms=None, offset_ms=0):
    """Keep cue timestamps on the source video's timeline after a bounded scan."""
    moved = []
    for cue in cues:
        lo = max(start_ms, cue["start_ms"] + offset_ms)
        hi = cue["end_ms"] + offset_ms
        if end_ms is not None:
            hi = min(end_ms, hi)
        if lo < hi:
            moved.append({**cue, "start_ms": lo, "end_ms": hi})
    return moved


@span("separate_ocr_total")
def run(source, output, on_frames=lambda _: None, *, start_ms=0, end_ms=None):
    started = time.monotonic()
    ffmpeg = os.environ.get("DUB_SUBTITLE_FFMPEG", "ffmpeg")
    ffprobe = os.environ.get("DUB_SUBTITLE_FFPROBE", "ffprobe")
    try:
        if start_ms < 0 or (end_ms is not None and end_ms <= start_ms):
            raise ValueError("Khoảng thời gian OCR không hợp lệ")
        streams = json.loads(command(ffprobe, "-v", "error", "-show_streams", "-of", "json", source,
                                     timeout=30))["streams"]
        cues = select_track(streams, source, ffmpeg)
        kind = "text"
        burn_cues = None
        if not cues or os.environ.get("DUB_BURN_SUBTITLES") == "1":
            video = next(s for s in streams if s.get("codec_type") == "video"
                         and not s.get("disposition", {}).get("attached_pic"))
            scanned = scan_frames(source, video, ffmpeg, on_frames, start_ms, end_ms)
            if start_ms or end_ms is not None:
                scanned = crop_cues(scanned, start_ms, end_ms, offset_ms=start_ms)
            if cues:
                burn_cues = scanned
            else:
                cues = scanned
                kind = "ocr" if cues else "none"
        if kind == "text" and (start_ms or end_ms is not None):
            cues = crop_cues(cues, start_ms, end_ms)
        result = {"kind": kind, "cues": cues, "elapsed_ms": round((time.monotonic() - started) * 1000)}
        if burn_cues is not None:
            result["burn_cues"] = burn_cues
        write_json(output, result)
    except (OSError, ValueError, ImportError, KeyError, StopIteration, subprocess.SubprocessError) as exc:
        # Keep audio processing usable when the optional reading fails. Do not cache the failure.
        print(f"Không đọc được phụ đề hỗ trợ: {exc}", file=sys.stderr)
