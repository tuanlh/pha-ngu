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

from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
from html import unescape
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from common import (
    OCR_DET_SERVER_MODEL, OCR_DET_SERVER_REVISION, OCR_FILES,
    OCR_REC_FAST_MODEL, OCR_REC_FAST_REVISION,
    OCR_REC_SERVER_MODEL, OCR_REC_SERVER_REVISION,
    ROOT, bounded_env_int, snapshot, write_json,
)


HANDLE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
WORDS = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff0-9]")
TIMESTAMP = re.compile(r"(\d+):(\d\d):(\d\d)[,.](\d{3})")
DIGIT_IL = re.compile(r"(?<=\d)[Il]|[Il](?=\d)")
DEFAULT_FPS = 3
FRAME_MS = 500  # Preserved for direct unit-test callers of add_frame
TEXT_CODECS = {"mov_text", "subrip", "ass", "ssa", "webvtt", "text"}
LANGUAGES = {"zho", "chi", "cmn", "zh"}
SCORE_THRESHOLD = 0.65
VERIFY_THRESHOLD = 0.96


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


def add_frame(group, cues, at, text, confidence, frame_ms=FRAME_MS):
    """Stage 5: Merge consecutive near-identical readings and retain consensus wording."""
    key = "".join(WORDS.findall(normalize_ocr_text(text)))
    if key and group:
        previous = group[-1][1]
        if at - group[-1][0] <= max(frame_ms, 500) + 15 and (
            key == previous
            or len(key) >= 4 and abs(len(key) - len(previous)) <= 1
            and SequenceMatcher(None, key, previous, autojunk=False).ratio() >= 0.80
        ):
            group.append((at, key, confidence))
            return
    if group:
        votes = Counter(k for _, k, _ in group)
        winner, count = votes.most_common(1)[0]
        scores = [score for _, k, score in group if k == winner]
        mean_score = sum(scores) / len(scores)
        keep = (
            (count >= 2 and count / len(group) > 0.60)
            or (len(group) == 1 and len(winner) >= 2 and mean_score >= 0.90)
        )
        if keep:
            cues.append({
                "start_ms": group[0][0],
                "end_ms": group[-1][0] + frame_ms,
                "text": winner,
                "samples": count,
                "confidence": mean_score,
            })
        group.clear()
    if key:
        group.append((at, key, confidence))


def _ensure_keys_file(model_dir, cache_name):
    """Extract PaddleOCR inference.yml character_dict into a cached keys.txt file."""
    import yaml

    cache_dir = ROOT / ".runtime" / "ocr-keys"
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


def _load_ocr_engines():
    """Load fast full-frame engine (PP-OCRv6 small rec) and PP-OCRv5 server verifier."""
    from rapidocr_onnxruntime import RapidOCR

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


def infer_full_frame(ocr, img, y_min, y_max, det_max_side, cv2, np, score_thresh=SCORE_THRESHOLD):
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

    # Stage 3a: Spatial filter before recognition (drops watermarks/headers)
    sub_boxes = []
    for box in dt_boxes:
        pts = np.array(box, dtype=np.float32) / scale
        cy = float(pts[:, 1].mean())
        cx = float(pts[:, 0].mean())
        bh = float(pts[:, 1].max() - pts[:, 1].min())
        if y_min <= cy / h <= y_max:
            sub_boxes.append((cy, cx, bh, pts))
    if not sub_boxes:
        return "", 0.0

    # Group boxes into horizontal lines top-to-bottom; within each line sort by cx ascending
    sub_boxes.sort(key=lambda item: item[0])
    lines = []
    for item in sub_boxes:
        cy, _, bh, _ = item
        if lines and abs(cy - lines[-1][0][0]) <= max(bh, lines[-1][0][2]) * 0.5:
            lines[-1].append(item)
        else:
            lines.append([item])
    ordered = []
    for line in lines:
        line.sort(key=lambda item: item[1])
        ordered.extend(line)

    # Crop from ORIGINAL full-resolution frame and run recognition (use_cls=False)
    crops = ocr.get_crop_img_list(img, [item[3] for item in ordered])
    rec_res, _ = ocr.text_rec(crops)
    kept = [
        (label, float(score))
        for label, score in rec_res or ()
        if float(score) >= score_thresh and HANDLE.search(label)
    ]
    if not kept:
        return "", 0.0
    text = normalize_ocr_text("".join(label for label, _ in kept))
    confidence = min(score for _, score in kept)
    return text, confidence


def scan_frames(source, video, ffmpeg, on_frames):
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

    fast_ocr, server_ocr, det_max = _load_ocr_engines()
    args = [
        ffmpeg, "-nostdin", "-v", "error", "-threads", "4", "-i", str(source),
        "-map", f"0:{video['index']}", "-an", "-filter_threads", "2",
        "-vf", f"fps={fps}", "-pix_fmt", "bgr24", "-f", "rawvideo", "-",
    ]

    group, cues = [], []
    prev_sig = None
    last_text, last_conf = "", 0.0
    outlined_seen = False
    kernel = np.ones((3, 3), np.uint8)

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
                        last_text, last_conf = "", 0.0
                    else:
                        last_text, last_conf = infer_full_frame(
                            fast_ocr, image, y_min, y_max, det_max, cv2, np
                        )
                        if server_ocr is not None and last_text and last_conf < VERIFY_THRESHOLD:
                            v_text, v_conf = infer_full_frame(
                                server_ocr, image, y_min, y_max, 640, cv2, np
                            )
                            if v_text and v_conf >= last_conf - 0.05:
                                last_text, last_conf = v_text, v_conf
                    prev_sig = sig
                at_ms = round(index * 1000 / fps)
                add_frame(group, cues, at_ms, last_text, last_conf, frame_ms=frame_ms)
                index += 1
                if index % 45 == 0:
                    on_frames(index)
            if process.wait():
                raise ValueError("FFmpeg could not decode frames for OCR")
            add_frame(group, cues, round(index * 1000 / fps), "", 0.0, frame_ms=frame_ms)
        finally:
            if process.poll() is None:
                process.kill()
    return cues


def run(source, output, on_frames=lambda _: None):
    started = time.monotonic()
    ffmpeg = os.environ.get("DUB_SUBTITLE_FFMPEG", "ffmpeg")
    ffprobe = os.environ.get("DUB_SUBTITLE_FFPROBE", "ffprobe")
    try:
        streams = json.loads(command(ffprobe, "-v", "error", "-show_streams", "-of", "json", source,
                                     timeout=30))["streams"]
        cues = select_track(streams, source, ffmpeg)
        kind = "text"
        if not cues:
            video = next(s for s in streams if s.get("codec_type") == "video"
                         and not s.get("disposition", {}).get("attached_pic"))
            cues = scan_frames(source, video, ffmpeg, on_frames)
            kind = "ocr" if cues else "none"
        write_json(output, {"kind": kind, "cues": cues,
                            "elapsed_ms": round((time.monotonic() - started) * 1000)})
    except (OSError, ValueError, ImportError, KeyError, StopIteration, subprocess.SubprocessError) as exc:
        # Keep audio processing usable when the optional reading fails. Do not cache the failure.
        print(f"Không đọc được phụ đề hỗ trợ: {exc}", file=sys.stderr)
