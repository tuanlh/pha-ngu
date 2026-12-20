"""Refine hard-subtitle mask boundaries using native frame timestamps and saved OCR boxes."""

import json
import math
import time
from pathlib import Path

import cv2
import numpy as np

from common import progress, write_json


WINDOW_MS = 450
GLYPH_THRESHOLD = 0.61
KERNEL = np.ones((7, 7), np.uint8)


def glyphs(frame):
    """White glyph fills next to an outline, reducing false matches from bright backgrounds."""
    return (frame >= 208) & (cv2.erode(frame, KERNEL) <= 88)


def refine_edge(samples, edge, other_edge, opening):
    """Match a stable interior glyph pattern and walk to the first changed frame."""
    if not samples:
        return None
    inner_ms = min(145, abs(other_edge - edge) / 2)
    inside = [i for i, (at, _) in enumerate(samples) if min(edge, other_edge) <= at < max(edge, other_edge)]
    if not inside:
        return None
    targets = sorted(inside, key=lambda i: abs(samples[i][0] - (edge + inner_ms if opening else edge - inner_ms)))
    refs = []
    for i in targets[:7]:
        ref = samples[i][1]
        count = np.count_nonzero(ref)
        if count < 18:
            continue
        scores = [np.count_nonzero(other & ref) / count for _, other in samples]
        stable = sum(scores[j] >= 0.72 for j in targets[:7])
        if stable >= min(3, len(inside)):
            refs.append((stable, count, i, scores))
    if not refs:
        return None
    _, _, index, scores = max(refs, key=lambda ref: (ref[0], ref[1]))
    direction = -1 if opening else 1
    while 0 <= index + direction < len(samples) and scores[index + direction] >= GLYPH_THRESHOLD:
        index += direction
    if opening:
        return samples[index][0]
    return samples[index + 1][0] if index + 1 < len(samples) else None


class CueWindows:
    def __init__(self, cue):
        self.cue = cue
        self.start = cue["start_ms"]
        self.end = cue["end_ms"]
        self.rect = cue["rect"]
        self.edges = ([], [])

    def add(self, at, gray):
        edges = [samples for edge, samples in zip((self.start, self.end), self.edges)
                 if abs(at - edge) <= WINDOW_MS]
        if not edges:
            return
        h, w = gray.shape
        x1, y1, x2, y2 = self.rect
        patch = gray[round(y1 * h):round(y2 * h), round(x1 * w):round(x2 * w)]
        if not patch.size:
            return
        marks = glyphs(patch)
        for samples in edges:
            samples.append((at, marks))

    def result(self, frame_ms, duration):
        start = refine_edge(self.edges[0], self.start, self.end, True)
        end = refine_edge(self.edges[1], self.end, self.start, False)
        # Prefer a small safety margin for unsupported styles or a cue clipped at EOF.
        fallback = min(170, WINDOW_MS / 2)
        lo = max(0, self.start - fallback) if start is None else start
        hi = self.end + fallback if end is None else end
        if hi <= lo:
            lo, hi = max(0, self.start - fallback), self.end + fallback
            start = end = None
        return {
            "start_ms": self.start,
            "end_ms": self.end,
            "mask_start_ms": math.floor(lo + 0.01),
            "mask_end_ms": math.floor(min(hi, duration + frame_ms) + 0.01),
            "matched_start": start is not None,
            "matched_end": end is not None,
        }


def valid_cue(cue):
    rect = cue.get("rect")
    return (isinstance(rect, list) and len(rect) == 4
            and all(isinstance(n, (int, float)) and 0 <= n <= 1 for n in rect)
            and rect[0] < rect[2] and rect[1] < rect[3]
            and cue["start_ms"] < cue["end_ms"])


def run(source, output, evidence):
    started = time.monotonic()
    data = json.loads(Path(evidence).read_text(encoding="utf-8"))
    cues = sorted((CueWindows(cue) for cue in data.get("burn_cues", data.get("cues", []))
                   if valid_cue(cue)), key=lambda window: window.start)
    if not cues:
        write_json(output, {"cues": [], "elapsed_ms": 0})
        return

    cv2.setNumThreads(2)
    cap = cv2.VideoCapture(str(source), cv2.CAP_FFMPEG)
    if not cap.isOpened():
        raise ValueError("Không mở được video để rà khung phụ đề Trung")
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not math.isfinite(fps) or fps <= 0:
        cap.release()
        raise ValueError("Không đọc được tốc độ khung hình để rà phụ đề Trung")
    frame_ms = 1000 / fps
    total_ms = max(window.end for window in cues) + WINDOW_MS
    next_cue = 0
    active = []
    completed = []
    last_pts = -1
    last_report = -1000
    try:
        while cap.grab():
            at = cap.get(cv2.CAP_PROP_POS_MSEC)
            if not math.isfinite(at) or at <= last_pts:
                raise ValueError("Mốc khung hình nguồn không tăng khi rà phụ đề Trung")
            last_pts = at
            while next_cue < len(cues) and cues[next_cue].start - WINDOW_MS <= at:
                active.append(cues[next_cue])
                next_cue += 1
            pending = []
            needed = []
            for cue in active:
                if at > cue.end + WINDOW_MS:
                    completed.append(cue.result(frame_ms, at))
                    cue.edges = ([], [])
                else:
                    pending.append(cue)
                    if abs(at - cue.start) <= WINDOW_MS or abs(at - cue.end) <= WINDOW_MS:
                        needed.append(cue)
            active = pending
            if needed:
                ok, frame = cap.retrieve()
                if not ok:
                    raise ValueError("Không đọc được khung để rà biên phụ đề Trung")
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                for cue in needed:
                    cue.add(at, gray)
            if at - last_report >= 1000:
                progress(min(0.01, 0.01 * at / total_ms), "")
                last_report = at
            if not active and next_cue == len(cues):
                break
        if last_pts < 0:
            raise ValueError("Video không có khung hình để rà phụ đề Trung")
        for cue in active + cues[next_cue:]:
            completed.append(cue.result(frame_ms, last_pts))
    finally:
        cap.release()
    completed.sort(key=lambda cue: (cue["start_ms"], cue["end_ms"]))
    write_json(output, {"cues": completed, "elapsed_ms": round((time.monotonic() - started) * 1000)})
