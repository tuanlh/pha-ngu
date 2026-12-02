"""Mandarin speech recognition with CUDA Faster-Whisper large-v3."""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from math import gcd
import os
from pathlib import Path
import re
from threading import Lock

from common import ASR_MODEL, ASR_REVISION, bounded_env_int, progress, snapshot, write_json


SAMPLE_RATE = 16000
WINDOW = 15 * SAMPLE_RATE
WINDOW_PADDING = 2 * SAMPLE_RATE
VAD_LOCK = Lock()
HAN = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF]")
CREDIT_PATTERN = re.compile(r"点赞.*订阅.*转发|明镜与点点栏目|字幕.*Amara", re.IGNORECASE)
PUNCTUATION = re.compile(r"[\s，。！？,.!?]")


def speech_clips(chunks):
    """Keep timestamps on the source clock while adding nearby speech context."""
    clips = []
    for chunk in chunks:
        start = chunk["start"] / SAMPLE_RATE
        end = chunk["end"] / SAMPLE_RATE
        if clips and start - clips[-1] <= 0.85 and end - clips[-2] <= 23.0:
            clips[-1] = end
        else:
            clips.extend([start, end])
    return clips


def dialogue_lines(segment, duration_ms, offset_ms=0):
    words = []
    candidates = []
    timestamped = segment.words or []
    for index, word in enumerate(timestamped):
        text = word.word.strip()
        if not text:
            continue
        start, end = word.start, word.end
        plausible = max(0.8, len(text) * 0.45)
        if end - start > plausible:
            if getattr(word, "probability", 1.0) < 0.2:
                continue
            previous_gap = start - timestamped[index - 1].end if index else float("inf")
            next_gap = timestamped[index + 1].start - end if index + 1 < len(timestamped) else float("inf")
            if previous_gap < next_gap:
                end = start + plausible
            else:
                start = end - plausible
        if words and (start - words[-1][1] > 0.65 or end - words[0][0] > 7.0):
            candidates.append((words[0][0], words[-1][1], "".join(item[2] for item in words).strip()))
            words = []
        words.append((start, end, word.word))
        length = sum(len(item[2].strip()) for item in words)
        if (length >= 8 and text.endswith(("。", "！", "？", "!", "?", "."))) or length >= 38:
            candidates.append((words[0][0], end, "".join(item[2] for item in words).strip()))
            words = []
    if words:
        candidates.append((words[0][0], words[-1][1], "".join(item[2] for item in words).strip()))
    if not timestamped and segment.end - segment.start <= 7.0:
        candidates.append((segment.start, segment.end, " ".join(segment.text.split())))

    for start, end, text in candidates:
        start_ms = max(0, round(1000 * start) + offset_ms)
        end_ms = min(duration_ms, round(1000 * end) + offset_ms)
        if text and end_ms > start_ms:
            yield {"start_ms": start_ms, "end_ms": end_ms, "zh": text}


def decode_piece(model, audio, duration_ms, offset_ms, clips="0"):
    segments, _ = model.transcribe(
        audio, language="zh", task="transcribe", beam_size=5, word_timestamps=True,
        vad_filter=False, clip_timestamps=clips, condition_on_previous_text=False,
    )
    return [line for segment in segments for line in dialogue_lines(segment, duration_ms, offset_ms)]


def deduplicate(lines):
    unique = []
    for line in sorted(lines, key=lambda row: (row["start_ms"], row["end_ms"])):
        text = PUNCTUATION.sub("", line["zh"])
        matching = any(old["end_ms"] > line["start_ms"] and PUNCTUATION.sub("", old["zh"]) == text
                       for old in unique[-6:])
        if not matching:
            unique.append(line)
    return unique


def decode_window(model, audio, duration_ms, start):
    from faster_whisper.vad import get_speech_timestamps

    end = min(len(audio), start + WINDOW)
    cut = max(0, start - WINDOW_PADDING)
    local_audio = audio[cut:min(len(audio), end + WINDOW_PADDING)]
    begin_ms = round(start * 1000 / SAMPLE_RATE)
    end_ms = round(end * 1000 / SAMPLE_RATE)
    offset_ms = round(cut * 1000 / SAMPLE_RATE)
    lines = decode_piece(model, local_audio, duration_ms, offset_ms)
    combined = "".join(PUNCTUATION.sub("", line["zh"]) for line in lines)
    if CREDIT_PATTERN.search(combined):
        with VAD_LOCK:
            spans = get_speech_timestamps(local_audio, sampling_rate=SAMPLE_RATE, threshold=0.4,
                                          min_speech_duration_ms=150, min_silence_duration_ms=420,
                                          max_speech_duration_s=22.0, speech_pad_ms=250)
        if spans:
            retry = decode_piece(model, local_audio, duration_ms, offset_ms, speech_clips(spans))
            alternative = "".join(PUNCTUATION.sub("", line["zh"]) for line in retry)
            if HAN.search(alternative) and not CREDIT_PATTERN.search(alternative):
                lines = retry
    return [line for line in lines
            if begin_ms <= (line["start_ms"] + line["end_ms"]) / 2 < end_ms and HAN.search(line["zh"])]


def decode_windows(model, audio, duration_ms, workers=1):
    starts = iter(range(0, len(audio), WINDOW))
    if workers == 1:
        for start in starts:
            yield from decode_window(model, audio, duration_ms, start)
        return

    # CTranslate2 runs concurrent calls on shared weights and separate CUDA streams.
    # Keep one outstanding timeline window per worker and publish in source order.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = deque(pool.submit(decode_window, model, audio, duration_ms, start)
                        for start in islice(starts, workers))
        while pending:
            lines = pending.popleft().result()
            next_start = next(starts, None)
            if next_start is not None:
                pending.append(pool.submit(decode_window, model, audio, duration_ms, next_start))
            yield from lines


def run(source, output):
    workers = bounded_env_int("DUB_ASR_WORKERS", default=1, maximum=4)
    progress(0.0, "Đang nạp Whisper large-v3 trên GPU.")
    import torch

    # CTranslate2's Windows plugin loads cuDNN at inference time.
    cuda_dlls = str(Path(torch.__file__).parent / "lib")
    os.environ["PATH"] = cuda_dlls + os.pathsep + os.environ.get("PATH", "")
    with os.add_dll_directory(cuda_dlls):
        import ctranslate2
        import soundfile
        from faster_whisper import WhisperModel
        from scipy.signal import resample_poly

        if "int8_float16" not in ctranslate2.get_supported_compute_types("cuda"):
            raise RuntimeError("CUDA CTranslate2 không hỗ trợ int8_float16.")
        directory = snapshot(ASR_MODEL, ASR_REVISION, ["*.json", "model.bin"])
        model = WhisperModel(directory, device="cuda", compute_type="int8_float16",
                             num_workers=workers, local_files_only=True)
        channels, sample_rate = soundfile.read(source, dtype="float32", always_2d=True)
        duration_ms = round(len(channels) * 1000 / sample_rate)
        audio = channels.mean(axis=1)
        if sample_rate != SAMPLE_RATE:
            divisor = gcd(sample_rate, SAMPLE_RATE)
            audio = resample_poly(audio, SAMPLE_RATE // divisor, sample_rate // divisor)
        progress(0.03, f"Đang nhận dạng tiếng Trung bằng CUDA int8_float16 ({workers} luồng).")
        result = []
        for line in decode_windows(model, audio, duration_ms, workers):
            result.append(line)
            fraction = min(0.99, max(0.03, line["end_ms"] / duration_ms))
            progress(fraction, f"Đã nhận dạng {len(result)} đoạn thoại.")

    result = deduplicate(result)
    write_json(output, result)
    progress(1.0, f"Đã nhận dạng {len(result)} đoạn thoại qua CUDA int8_float16.")
