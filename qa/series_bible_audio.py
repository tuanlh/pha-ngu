"""Recover speech only in Film Bible intervals where OCR lacks reliable captions."""

import argparse
from pathlib import Path
import subprocess
import sys
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from common import read_json, write_json  # noqa: E402
from series_bible_collect import gaps  # noqa: E402
from subtitle_timeline import compact, is_sound_effect  # noqa: E402


RATE = 16000
SAMPLES_PER_MS = RATE // 1000
PAUSE = b"\0" * (RATE * 2)


def candidate_gaps(cues, duration_ms):
    covered = [(row["start_ms"], row["end_ms"]) for row in cues
               if row["confidence"] >= 0.95 and row["samples"] >= 2 and len(compact(row["text"])) >= 2]
    return [(start, end) for start, end in gaps(covered, duration_ms) if end - start >= 3500]


def prepare(source, subtitles, folder):
    from faster_whisper.vad import get_speech_timestamps

    cue_file = read_json(subtitles)
    lo = cue_file.get("start_ms", 0)
    hi = cue_file.get("end_ms", source["duration_ms"])
    needed = [(max(lo, a), min(hi, b)) for a, b in candidate_gaps(cue_file["cues"], hi)
              if min(hi, b) - max(lo, a) >= 3500]
    if not needed:
        return []
    first, last = needed[0][0], needed[-1][1]
    command = ["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{first/1000:.3f}", "-i", source["media"],
               "-t", f"{(last-first)/1000:.3f}", "-map", "0:a:0", "-ac", "1", "-ar", str(RATE),
               "-f", "s16le", "-"]
    audio = np.frombuffer(subprocess.run(command, capture_output=True, check=True).stdout, dtype="<i2")
    folder.mkdir(parents=True, exist_ok=True)
    index = []
    flat = 0
    with wave.open(str(folder / "selected.wav"), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        for start, end in needed:
            for a in range(start, end, 60_000):
                offset = (a - first) * SAMPLES_PER_MS
                limit = (min(end, a + 60_000) - first) * SAMPLES_PER_MS
                signal = audio[offset:limit].astype(np.float32) / 32768
                speech = get_speech_timestamps(signal, sampling_rate=RATE, threshold=0.45,
                                                min_speech_duration_ms=450, max_speech_duration_s=24,
                                                min_silence_duration_ms=380, speech_pad_ms=150)
                for item in speech:
                    x, y = item["start"], item["end"]
                    clip = audio[offset+x:offset+y]
                    if not len(clip):
                        continue
                    length = round(len(clip) / SAMPLES_PER_MS)
                    wav.writeframes(clip.tobytes())
                    wav.writeframes(PAUSE)
                    index.append({"source_start_ms": a + round(x / SAMPLES_PER_MS),
                                  "clip_start_ms": flat, "clip_end_ms": flat + length})
                    flat += length + 1000
    write_json(folder / "selected.json", index)
    return index


def restore(folder):
    from translate import mandarin

    index = read_json(folder / "selected.json")
    rows = []
    for row in read_json(folder / "decoded.json"):
        words = compact(mandarin(row))
        if len(words) < 3 or is_sound_effect(words):
            continue
        midpoint = (row["start_ms"] + row["end_ms"]) // 2
        for clip in index:
            lo, hi = clip["clip_start_ms"], clip["clip_end_ms"]
            if lo <= midpoint < hi:
                offset = clip["source_start_ms"] - lo
                rows.append({**row, "start_ms": max(lo, row["start_ms"]) + offset,
                             "end_ms": min(hi, row["end_ms"]) + offset})
                break
    write_json(folder / "recovered.json", rows)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("id")
    parser.add_argument("subtitles", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--recognize", action="store_true")
    args = parser.parse_args()
    src = next(r for r in read_json(args.manifest)["sources"] if r["id"] == args.id)
    index_file = args.out / "selected.json"
    intervals = read_json(index_file) if index_file.exists() else prepare(src, args.subtitles, args.out)
    print(f"{args.id}: {len(intervals)} khoảng có tiếng nói cần đối chiếu.", flush=True)
    if intervals and args.recognize:
        from asr import run

        if not (args.out / "decoded.json").exists():
            run(args.out / "selected.wav", args.out / "decoded.json")
        print(f"{args.id}: {len(restore(args.out))} dòng ASR bổ sung.")
