"""Mandarin Chinese ASR using Qwen3-ASR-1.7B + Qwen3-ForcedAligner-0.6B on CUDA."""

import math
import os
from pathlib import Path
import re
from agy_timing import event, model_device, span
from subtitle_evidence import load_evidence
from subtitle_timeline import FILLER_CHAR, compact, fuse, is_sound_effect

from common import (
    ALIGNER_FILES, ALIGNER_MODEL, ALIGNER_REVISION, ASR_FILES, ASR_MODEL, ASR_REVISION,
    bounded_env_int, progress, require_cuda, snapshot, write_json,
)
from gender import classify_lines
from pcm import PcmAudio


SAMPLE_RATE = 16000
DEFAULT_BATCH_SIZE = 16
SORT_WINDOW_BATCHES = 4
MAX_VAD_CHUNK_S = 24.0
MERGE_GAP_S = 0.75
HAN = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF]")
PUNCTUATION = re.compile(r"[\s，。！？,.!?、：；“”\"'（）()]")
END_PUNCT = set("。！？!?")
CLAUSE_PUNCT = set("，,、；;：:")

VAD_WINDOW = 60 * SAMPLE_RATE
VAD_OVERLAP = 3 * SAMPLE_RATE


def speech_chunks(audio, duration_ms):
    """Restart VAD periodically and reconcile detections in overlapping windows."""
    from faster_whisper.vad import get_speech_timestamps

    spans = []
    for offset in range(0, len(audio), VAD_WINDOW):
        left = max(0, offset - VAD_OVERLAP)
        right = min(len(audio), offset + VAD_WINDOW + VAD_OVERLAP)
        for span in get_speech_timestamps(
            audio[left:right], sampling_rate=SAMPLE_RATE, threshold=0.22,
            min_speech_duration_ms=100, min_silence_duration_ms=350,
            max_speech_duration_s=MAX_VAD_CHUNK_S, speech_pad_ms=250,
        ):
            start, end = left + int(span["start"]), left + int(span["end"])
            center = (start + end) // 2
            if offset <= center < min(len(audio), offset + VAD_WINDOW) and start < end:
                spans.append((start, end))

    merged = []
    for start, end in sorted(spans):
        if (merged and (start - merged[-1][1]) / SAMPLE_RATE <= MERGE_GAP_S
                and (end - merged[-1][0]) / SAMPLE_RATE <= MAX_VAD_CHUNK_S):
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((max(start, merged[-1][1]) if merged else start, end))
    return [(start, end) for start, end in merged if start < end]


def split_aligned_utterances(text, time_stamps, chunk_offset_ms, duration_ms):
    """Split a chunk's punctuated text into timed dialogue lines using ForcedAligner timestamps."""
    text = (text or "").strip()
    if not text or not HAN.search(text):
        return []
    items = list(time_stamps or [])
    if not items:
        return []

    # Map each ForcedAlignItem sequentially onto the punctuated text so punctuation stays attached.
    units = []
    cursor = 0
    for item in items:
        token = str(item.text).strip()
        if not token:
            continue
        pos = text.find(token, cursor)
        if pos == -1:
            # Skip unaligned punctuation or minor mismatch safely
            pos = cursor
            end_pos = cursor
        else:
            end_pos = pos + len(token)
        # Attach any immediately following punctuation to this aligned token
        punct_after = ""
        scan = end_pos
        while scan < len(text) and text[scan] in (END_PUNCT | CLAUSE_PUNCT | set("…—")):
            punct_after += text[scan]
            scan += 1
        cursor = scan
        s_ms = max(chunk_offset_ms, round(float(item.start_time) * 1000) + chunk_offset_ms)
        e_ms = min(duration_ms, round(float(item.end_time) * 1000) + chunk_offset_ms)
        if e_ms <= s_ms:
            continue
        units.append((s_ms, e_ms, token, punct_after))

    if not units:
        return []

    lines = []
    buf = []

    def flush():
        if not buf:
            return
        start_ms = buf[0][0]
        end_ms = buf[-1][1]
        raw_text = "".join(u[2] + u[3] for u in buf).strip()
        # Strip trailing weak comma, keep sentence-ending punctuation (? ! 。)
        raw_text = raw_text.rstrip("，,、；;：:").strip()
        if raw_text and HAN.search(raw_text) and end_ms > start_ms:
            lines.append({"start_ms": start_ms, "end_ms": end_ms, "zh": raw_text})
        buf.clear()

    for unit in units:
        s_ms, e_ms, token, punct = unit
        if buf:
            gap_ms = s_ms - buf[-1][1]
            span_ms = e_ms - buf[0][0]
            if gap_ms > 350 or span_ms > 7000:
                flush()
        buf.append(unit)
        char_len = sum(len(u[2]) for u in buf)
        span_ms = buf[-1][1] - buf[0][0]
        if any(ch in END_PUNCT for ch in punct):
            flush()
        elif any(ch in CLAUSE_PUNCT for ch in punct) and (char_len >= 3 or span_ms >= 2000):
            flush()
        elif char_len >= 32:
            flush()
    flush()
    return lines


def deduplicate(lines):
    unique = []
    for line in sorted(lines, key=lambda row: (row["start_ms"], row["end_ms"])):
        text = PUNCTUATION.sub("", line["zh"])
        matching = any(old["end_ms"] > line["start_ms"] and PUNCTUATION.sub("", old["zh"]) == text
                       for old in unique[-6:])
        if not matching:
            unique.append(line)
    # Guarantee strictly non-decreasing start_ms and valid end_ms > start_ms
    cleaned = []
    prior_start = 0
    for line in unique:
        s = max(prior_start, line["start_ms"])
        e = line["end_ms"]
        # A subtitle card can be digits alone (650): it was said aloud even without a Han character.
        spoken = HAN.search(line["zh"]) or (line.get("subtitle_primary") and any(c.isdigit() for c in line["zh"]))
        if e > s and spoken:
            cleaned.append({**line, "start_ms": s, "end_ms": e})
            prior_start = s
    return cleaned


def filter_non_speech_and_singing(lines, vocals_16k, backing_path=None):
    """Drop non-lexical sound effects, ultra-short filler pops, and quiet background singing."""
    if not lines:
        return []
    import numpy as np

    kept = []
    for row in lines:
        core = compact(row["zh"])
        if not core or is_sound_effect(core):
            continue
        dur_ms = row["end_ms"] - row["start_ms"]
        if not row.get("subtitle_primary") and len(core) <= 1:
            if dur_ms <= 200 or (core in FILLER_CHAR and dur_ms <= 260):
                continue
        kept.append(row)

    if not kept or backing_path is None or not Path(backing_path).is_file():
        return kept

    import soundfile

    with soundfile.SoundFile(backing_path) as backing_file:
        backing_sr = backing_file.samplerate
        backing_frames = backing_file.frames

        def segment_rms_db(buf, sr, start_ms, end_ms):
            a = max(0, int(start_ms * sr / 1000))
            b = min(len(buf), max(a + 1, int(end_ms * sr / 1000)))
            chunk = buf[a:b]
            return 10.0 * math.log10(float(np.mean(chunk * chunk)) + 1e-12)

        def backing_rms_db(start_ms, end_ms):
            a = max(0, min(backing_frames - 1, int(start_ms * backing_sr / 1000)))
            b = min(backing_frames, max(a + 1, int(end_ms * backing_sr / 1000)))
            backing_file.seek(a)
            chunk = backing_file.read(b - a, dtype="float32", always_2d=True).mean(axis=1)
            return 10.0 * math.log10(float(np.mean(chunk * chunk)) + 1e-12)

        vocal_dbs = [segment_rms_db(vocals_16k, SAMPLE_RATE, row["start_ms"], row["end_ms"]) for row in kept]
        anchor_dbs = [db for row, db in zip(kept, vocal_dbs, strict=True) if row.get("subtitle_primary")]
        if not anchor_dbs:
            anchor_dbs = vocal_dbs
        median_vocal_db = float(np.median(anchor_dbs))

        dropped = set()
        weak_run = []

        def finish_weak_run():
            # Lyrics can briefly be louder than neighbouring syllables. Only extend the filter across a
            # sustained unsubtitled run when most of its rows are quiet and the backing clearly dominates.
            music_rows = sum(dominant for _, dominant in weak_run)
            enough_rows = len(weak_run) >= 4
            if len(weak_run) == 3:
                first, last = (kept[weak_run[k][0]] for k in (0, -1))
                enough_rows = last["end_ms"] - first["start_ms"] >= 8000
            if enough_rows and music_rows * 3 >= len(weak_run) * 2:
                dropped.update(i for i, _ in weak_run)
            weak_run.clear()

        for i, (row, v_db) in enumerate(zip(kept, vocal_dbs, strict=True)):
            if row.get("subtitle_primary"):
                finish_weak_run()
                continue
            gap = row["start_ms"] - kept[i - 1]["end_ms"] if i else 0
            if gap > 3000:
                finish_weak_run()
            ratio = backing_rms_db(row["start_ms"], row["end_ms"]) - v_db
            quiet = v_db <= median_vocal_db - 7.5
            if ratio >= -5.5 and quiet:
                dropped.add(i)
            if len(anchor_dbs) >= 5 and ratio >= -2.5 and v_db <= median_vocal_db - 4:
                weak_run.append((i, v_db <= median_vocal_db - 6 and ratio >= 3))
            else:
                finish_weak_run()
        finish_weak_run()
        return [row for i, row in enumerate(kept) if i not in dropped]


def transcribe_chunks(model, audio, chunks, duration_ms, batch_size):
    """Batch nearby chunks of similar length and restore the input order before fusion."""
    lines = []
    window_size = SORT_WINDOW_BATCHES * batch_size
    for start in range(0, len(chunks), window_size):
        window = chunks[start:start + window_size]
        order = list(range(len(window)))
        if len(window) > batch_size:
            order.sort(key=lambda i: window[i][1] - window[i][0])
        segmented = [[] for _ in window]
        for batch_start in range(0, len(order), batch_size):
            indices = order[batch_start:batch_start + batch_size]
            clips = [(audio[window[i][0]:window[i][1]], SAMPLE_RATE) for i in indices]
            results = model.transcribe(clips, context="", language="Chinese", return_time_stamps=True)
            for i, item in zip(indices, results, strict=True):
                first, last = window[i]
                offset_ms = round(first * 1000 / SAMPLE_RATE)
                chunk_end_ms = min(duration_ms, round(last * 1000 / SAMPLE_RATE))
                segmented[i] = split_aligned_utterances(item.text, item.time_stamps, offset_ms, chunk_end_ms)
            done = start + batch_start + len(indices)
            fraction = 0.12 + 0.70 * done / len(chunks)
            progress(fraction, f"Qwen3-ASR + ForcedAligner đã xử lý {done}/{len(chunks)} đoạn.")
        for chunk_lines in segmented:
            lines.extend(chunk_lines)
    return lines


def repeated_generation_tail(tokens):
    """Identify sustained repetition of a short token pattern."""
    if len(tokens) < 64:
        return False
    return any(
        tokens[-(64 // period * period):] == tokens[-period:] * (64 // period)
        for period in range(1, 9)
    )


def guard_repeated_generation(model, torch):
    """Opt-in QA guard for a decoder row that repeats while other rows finish."""
    from transformers import StoppingCriteria, StoppingCriteriaList
    from time import perf_counter

    original = model.generate
    generation_config = model.generation_config or model.thinker.generation_config
    eos = generation_config.eos_token_id
    special = set(eos if isinstance(eos, (tuple, list)) else (eos,))
    special.add(generation_config.pad_token_id)

    class StopRepeating(StoppingCriteria):
        def __init__(self, prefix_length):
            self.prefix_length = prefix_length
            self.stopped = set()

        def __call__(self, input_ids, scores, **kwargs):
            steps = input_ids.shape[1] - self.prefix_length
            if steps < 128 or steps % 8:
                return False
            started = perf_counter()
            flags = [not special.intersection(tokens) and repeated_generation_tail(tokens)
                     for tokens in input_ids[:, -64:].tolist()]
            new = {i for i, flag in enumerate(flags) if flag} - self.stopped
            if new:
                event("asr_generation_repetition_stop", started, steps=steps, rows=len(new))
                self.stopped.update(new)
            return torch.tensor(flags, dtype=torch.bool, device=input_ids.device)

    def generate(*args, **kwargs):
        prefix = kwargs["input_ids"].shape[1]
        criteria = StoppingCriteriaList(kwargs.pop("stopping_criteria", None) or [])
        criteria.append(StopRepeating(prefix))
        return original(*args, stopping_criteria=criteria, **kwargs)

    model.generate = generate


def run(source, output):
    batch_size = bounded_env_int("DUB_ASR_BATCH", default=DEFAULT_BATCH_SIZE, maximum=32)
    progress(0.0, "Đang phân đoạn lời thoại bằng VAD và nạp Qwen3-ASR 1.7B trên GPU.")
    torch = require_cuda()
    import soundfile
    from qwen_asr import Qwen3ASRModel

    with soundfile.SoundFile(source) as pcm:
        duration_ms = round(pcm.frames * 1000 / pcm.samplerate)
        audio = PcmAudio(pcm, SAMPLE_RATE, mono=True)
        audio_full = audio[0:len(audio)]

    with span("asr_vad"):
        chunks = speech_chunks(audio_full, duration_ms)
    raw_output = output.with_suffix(".raw.json")
    if not chunks:
        write_json(raw_output, [])
        write_json(output, [])
        progress(1.0, "Không phát hiện lời thoại tiếng Trung.")
        return

    asr_dir = snapshot(ASR_MODEL, ASR_REVISION, ASR_FILES)
    aligner_dir = snapshot(ALIGNER_MODEL, ALIGNER_REVISION, ALIGNER_FILES)

    progress(0.05, f"Đang nạp Qwen3-ASR 1.7B + ForcedAligner 0.6B trên CUDA ({len(chunks)} đoạn thoại).")
    with span("asr_model_load"):
        model = Qwen3ASRModel.from_pretrained(
            asr_dir,
            dtype=torch.bfloat16,
            device_map="cuda:0",
            forced_aligner=aligner_dir,
            forced_aligner_kwargs={"dtype": torch.bfloat16, "device_map": "cuda:0"},
            max_inference_batch_size=batch_size,
            max_new_tokens=512,
        )

    try:
        if os.getenv("DUB_ASR_REPEAT_GUARD") == "1":
            guard_repeated_generation(model.model, torch)
        if os.getenv("DUB_AGY_TIMING"):
            model_device("asr_model_device", model.model, model.backend)
            model_device("asr_aligner_device", model.forced_aligner.model)
        # A list of generated phrases can be emitted verbatim as speech.
        # Keep ASR audio-conditioned and use the film glossary downstream.
        with span("asr_transcribe"):
            result = transcribe_chunks(model, audio_full, chunks, duration_ms, batch_size)
        # Preserve aligned speech before OCR fusion, retries, filtering and gender annotation.
        write_json(raw_output, result)
        evidence = load_evidence(os.environ.get("DUB_SUBTITLE_EVIDENCE"))
        if evidence:
            def retry(rows):
                decoded = []
                for start in range(0, len(rows), batch_size):
                    clips_to_check = [
                        (audio_full[max(0, row["start_ms"] - 180) * 16:min(len(audio_full), (row["end_ms"] + 180) * 16)], SAMPLE_RATE)
                        for row in rows[start:start + batch_size]
                    ]
                    decoded.extend(item.text for item in model.transcribe(
                        clips_to_check, context="", language="Chinese", return_time_stamps=False
                    ))
                    progress(0.83, f"Đã kiểm tra âm thanh cho {len(decoded)}/{len(rows)} câu phụ đề.")
                return decoded
            with span("asr_fuse_ocr"):
                result = fuse(deduplicate(result), evidence, duration_ms, retry)
    finally:
        del model
        torch.cuda.empty_cache()

    result = deduplicate(result)
    backing_env = os.environ.get("DUB_BACKING_WAV")
    backing_path = Path(backing_env) if backing_env else Path(source).with_name("backing.wav")
    result = filter_non_speech_and_singing(result, audio_full, backing_path)
    if result:
        with span("asr_gender"):
            result = classify_lines(result, audio_full, progress_start=0.84, progress_end=0.99)
    write_json(output, result)
    progress(1.0, f"Đã nhận dạng {len(result)} đoạn thoại tiếng Trung bằng Qwen3-ASR 1.7B + ForcedAligner và phân biệt Nam/Nữ.")
