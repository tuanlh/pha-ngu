"""VieNeu v3 Turbo CUDA synthesis with one narrator voice for every line."""

from concurrent.futures import ThreadPoolExecutor
import os

from agy_timing import model_device, span
from common import (
    CODEC_FILES, CODEC_MODEL, CODEC_REVISION, Journal, TTS_FILES, TTS_MODEL, TTS_REVISION,
    UNCLEAR_DIALOGUE, atomic_replace, bounded_env_int, progress, read_json, require_cuda, snapshot, write_json,
)
from tts_text import prepare_text
from voices import selected_voice


DEFAULT_BATCH_SIZE = 16
SUPER_BATCH_FACTOR = 4
# The export lets a line run this long past its end (when the next line allows), see media.rs.
SLOT_TAIL_MS = 650
# Bump when the text handed to the engine changes, so finished voice folders are made again.
TEXT_VERSION = "t2"


@span("voice_model_load")
def load_model(batch_size):
    from vieneu import Vieneu

    model_path = snapshot(TTS_MODEL, TTS_REVISION, TTS_FILES)
    codec_path = snapshot(CODEC_MODEL, CODEC_REVISION, CODEC_FILES)
    model = Vieneu(mode="v3turbo", backbone_repo=model_path, moss_tokenizer=codec_path,
                   device="cuda", backend="pytorch", max_batch_size=batch_size)
    if model.backend != "pytorch" or next(model.engine.model.parameters()).device.type != "cuda":
        raise RuntimeError("VieNeu đã không nạp được mô hình PyTorch lên CUDA.")
    if os.getenv("DUB_AGY_TIMING"):
        model_device("voice_model_device", model.engine.model, model.backend)
        model_device("voice_codec_device", model.engine.audio_tokenizer, model.backend)
    return model


def text_preparation_enabled():
    """On by default; DUB_TTS_PREPARE=0 hands the translation to the engine unchanged."""
    return os.environ.get("DUB_TTS_PREPARE") != "0"


def journal_engine(voice, batch_size):
    profile = f":batch={batch_size}" if batch_size != DEFAULT_BATCH_SIZE else ""
    text = f":{TEXT_VERSION}" if text_preparation_enabled() else ":raw"
    return f"{TTS_REVISION}:{CODEC_REVISION}:voice={voice['id']}:v3{text}{profile}"


def speech_texts(lines):
    """The text the engine reads for each line, in order."""
    texts = []
    for index, line in enumerate(lines):
        if line["vi"] == UNCLEAR_DIALOGUE:
            texts.append("")
            continue
        if not text_preparation_enabled():
            texts.append(line["vi"])
            continue
        following = lines[index + 1]["start_ms"] if index + 1 < len(lines) else None
        end = line["end_ms"] + SLOT_TAIL_MS
        end = min(end, following) if following is not None else end
        texts.append(prepare_text(line["vi"], max(0, end - line["start_ms"])))
    return texts


def batches(lines, start_index, batch_size):
    """Yield (start_index, batch) runs of consecutive lines in strict source order."""
    for index in range(start_index, len(lines), batch_size):
        yield index, lines[index:index + batch_size]


def valid_audio(soundfile, path):
    try:
        info = soundfile.info(path)
        return info.samplerate == 48000 and info.channels == 1 and info.frames > 0
    except (OSError, RuntimeError):
        return False


def run(source, output):
    voice = selected_voice()
    batch_size = bounded_env_int("DUB_TTS_BATCH", DEFAULT_BATCH_SIZE, maximum=32)
    import soundfile

    lines = read_json(source)
    texts = speech_texts(lines)
    output.mkdir(parents=True, exist_ok=True)
    journal = Journal(output / "checkpoint.json", source, journal_engine(voice, batch_size))

    def valid_entry(index, entry):
        expected_file = f"{index + 1:06}.wav"
        return (
            entry.get("audio") == expected_file
            and entry.get("voice_id") == voice["id"]
            and entry.get("speech") == texts[index]
            and valid_audio(soundfile, output / expected_file)
        )

    journal.validate_prefix(lines, valid_entry)

    if len(journal.entries) < len(lines):
        progress(0.0, "Đang nạp VieNeu v3 Turbo trên GPU.")
        with span("voice_torch_init"):
            torch = require_cuda()
        import numpy as np
        model = load_model(batch_size)
        preset = model.get_preset_voice(voice["name"])
        super_batch = batch_size * SUPER_BATCH_FACTOR
        progress(
            0.03,
            f"VieNeu v3 Turbo CUDA đang tạo giọng {voice['name']} cho mọi đoạn (batch {batch_size}).",
        )

        @span("voice_write_batch")
        def _flush_chunk(chunk_start, chunk_lines, chunk_waves):
            for offset, (line, wave) in enumerate(zip(chunk_lines, chunk_waves, strict=True)):
                index = chunk_start + offset + 1
                filename = f"{index:06}.wav"
                temporary = output / (filename + ".tmp")
                soundfile.write(temporary, wave, 48000, subtype="PCM_16", format="WAV")
                atomic_replace(temporary, output / filename)
                journal.entries.append({
                    **line,
                    "voice_id": voice["id"],
                    "speech": texts[index - 1],
                    "audio": filename,
                    "audio_ms": round(wave.size / 48),
                })
            journal.save()

        pending_io = None
        with ThreadPoolExecutor(max_workers=1) as io_pool:
            for start, batch in batches(lines, len(journal.entries), super_batch):
                torch.manual_seed(2026 + start)
                chunk_texts = texts[start:start + len(batch)]
                speak = [t for t in chunk_texts if t]
                with span("voice_infer_batch", lines=len(speak)):
                    rendered = iter(model.infer_batch(speak, voice=preset, batch_size=batch_size)) if speak else iter(())
                    waveforms = [next(rendered) if t else np.zeros(480, dtype=np.float32) for t in chunk_texts]
                for offset, wave in enumerate(waveforms):
                    if (wave.size == 0 or not np.isfinite(wave).all()
                            or (chunk_texts[offset] and np.max(np.abs(wave)) < 0.001)):
                        raise RuntimeError(f"VieNeu không tạo được sóng âm cho đoạn {start + offset + 1}.")
                if pending_io is not None:
                    pending_io.result()
                pending_io = io_pool.submit(_flush_chunk, start, list(batch), list(waveforms))
                done = start + len(batch)
                progress(min(0.99, max(0.03, done / len(lines))), f"Đã tạo giọng {done}/{len(lines)} đoạn.")
            if pending_io is not None:
                pending_io.result()

    write_json(output / "manifest.json", journal.entries)
    progress(1.0, f"Đã lưu {len(journal.entries)} đoạn thuyết minh.")
