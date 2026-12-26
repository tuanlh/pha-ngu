"""Optional one-pass Full Vision image extraction for verified constant-rate QA clips."""
from collections import defaultdict
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import time

import vision_speakers


def frame_targets(lines, rate):
    targets = defaultdict(set)
    for line in lines:
        seconds = Fraction(f"{(line['start_ms'] + line['end_ms']) / 2000:.3f}")
        targets[math.ceil(seconds * rate)].add(vision_speakers.frame_name(line))
    return dict(sorted(targets.items()))


def prepare_frames(video, lines, folder):
    ffmpeg = os.environ.get("DUB_SUBTITLE_FFMPEG") or "ffmpeg"
    video_info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=r_frame_rate,avg_frame_rate,nb_frames,duration,start_time", "-of", "json", str(video),
    ], encoding="utf8"))["streams"][0]
    rate = Fraction(video_info["r_frame_rate"])
    frames = int(video_info["nb_frames"])
    if (not rate or rate != Fraction(video_info["avg_frame_rate"]) or float(video_info["start_time"]) != 0
            or abs(float(video_info["duration"]) * rate - frames) > 0.05):
        raise ValueError("One-pass frame selection requires a constant-rate clip starting at zero")
    targets = frame_targets(lines, rate)
    indices = list(targets)
    if not indices or indices[0] < 0 or indices[-1] >= frames:
        raise ValueError("Full Vision frame targets are outside the clip")
    # The expression evaluator limits nesting depth. Group short sums before joining them.
    expression = "+".join("(" + "+".join(f"eq(n,{n})" for n in indices[i:i + 24]) + ")"
                          for i in range(0, len(indices), 24))
    if len(expression) > 24000:
        raise ValueError("Too many frame targets for a single Windows FFmpeg command")
    batch = Path(folder) / "one-pass"
    batch.mkdir(parents=True)
    started = time.perf_counter()
    with (batch / "frames.log").open("wb") as log:
        completed = subprocess.run([
            ffmpeg, "-nostdin", "-v", "error", "-n", "-i", str(video), "-an", "-filter_threads", "2",
            "-vf", f"select='{expression}',scale={vision_speakers.FRAME_WIDTH}:-2",
            "-fps_mode", "passthrough", "-q:v", "4", "-start_number", "0", str(batch / "f-%06d.jpg"),
        ], stderr=log)
    if completed.returncode:
        raise RuntimeError(f"FFmpeg frame selection exited {completed.returncode}. See {batch / 'frames.log'}")
    selected = sorted(batch.glob("f-*.jpg"))
    if len(selected) != len(indices):
        raise ValueError("One-pass frame selection returned an unexpected frame count")
    for frame, n in zip(selected, indices, strict=True):
        for name in targets[n]:
            shutil.copyfile(frame, Path(folder) / name)
    return {"frames": len(indices), "seconds": time.perf_counter() - started, "rate": str(rate)}
