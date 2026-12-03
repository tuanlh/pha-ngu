"""VieNeu v3 Turbo CUDA synthesis using selected male/female Vietnamese presets."""

from common import (
    CODEC_FILES, CODEC_MODEL, CODEC_REVISION, Journal, TTS_FILES, TTS_MODEL, TTS_REVISION,
    atomic_replace, bounded_env_int, progress, read_json, require_cuda, snapshot, write_json,
)
from voices import selected_voices


DEFAULT_BATCH_SIZE = 8


def load_model(batch_size):
    from vieneu import Vieneu

    model_path = snapshot(TTS_MODEL, TTS_REVISION, TTS_FILES)
    codec_path = snapshot(CODEC_MODEL, CODEC_REVISION, CODEC_FILES)
    model = Vieneu(mode="v3turbo", backbone_repo=model_path, moss_tokenizer=codec_path,
                   device="cuda", backend="pytorch", max_batch_size=batch_size)
    if model.backend != "pytorch" or next(model.engine.model.parameters()).device.type != "cuda":
        raise RuntimeError("VieNeu đã không nạp được mô hình PyTorch lên CUDA.")
    return model


def journal_engine(presets, batch_size):
    profile = f":batch={batch_size}" if batch_size != DEFAULT_BATCH_SIZE else ""
    return (
        f"{TTS_REVISION}:{CODEC_REVISION}"
        f":male={presets['male']['id']}:female={presets['female']['id']}:v2{profile}"
    )


def line_gender(line):
    return "female" if line.get("gender") == "female" else "male"


def gender_batches(lines, start_index, batch_size):
    """Yield (start_index, gender, batch) runs of homogeneous gender in strict source order."""
    index = start_index
    total = len(lines)
    while index < total:
        gender = line_gender(lines[index])
        end = index + 1
        while end < total and end - index < batch_size and line_gender(lines[end]) == gender:
            end += 1
        yield index, gender, lines[index:end]
        index = end


def valid_audio(soundfile, path):
    try:
        info = soundfile.info(path)
        return info.samplerate == 48000 and info.channels == 1 and info.frames > 0
    except (OSError, RuntimeError):
        return False


def run(source, output):
    presets = selected_voices()
    batch_size = bounded_env_int("DUB_TTS_BATCH", DEFAULT_BATCH_SIZE, maximum=32)
    import soundfile

    lines = read_json(source)
    output.mkdir(parents=True, exist_ok=True)
    journal = Journal(output / "checkpoint.json", source, journal_engine(presets, batch_size))

    def valid_entry(index, entry):
        expected_file = f"{index + 1:06}.wav"
        expected_gender = line_gender(lines[index])
        expected_voice = presets[expected_gender]["id"]
        return (
            entry.get("audio") == expected_file
            and entry.get("gender") == expected_gender
            and entry.get("voice_id") == expected_voice
            and valid_audio(soundfile, output / expected_file)
        )

    journal.validate_prefix(lines, valid_entry)

    if len(journal.entries) < len(lines):
        progress(0.0, "Đang nạp VieNeu v3 Turbo trên GPU.")
        torch = require_cuda()
        import numpy as np
        model = load_model(batch_size)
        voices = {
            "male": model.get_preset_voice(presets["male"]["name"]),
            "female": model.get_preset_voice(presets["female"]["name"]),
        }
        progress(
            0.03,
            f"VieNeu v3 Turbo CUDA đang tạo giọng Nam ({presets['male']['name']}) / "
            f"Nữ ({presets['female']['name']}) (batch {batch_size}).",
        )
        for start, gender, batch in gender_batches(lines, len(journal.entries), batch_size):
            preset = presets[gender]
            torch.manual_seed(2026 + start)
            waveforms = model.infer_batch(
                [line["vi"] for line in batch],
                voice=voices[gender],
                batch_size=batch_size,
            )
            for index, (line, wave) in enumerate(zip(batch, waveforms, strict=True), start=start + 1):
                if wave.size == 0 or not np.isfinite(wave).all() or np.max(np.abs(wave)) < 0.001:
                    raise RuntimeError(f"VieNeu không tạo được sóng âm cho đoạn {index}.")
                filename = f"{index:06}.wav"
                temporary = output / (filename + ".tmp")
                soundfile.write(temporary, wave, 48000, subtype="PCM_16", format="WAV")
                atomic_replace(temporary, output / filename)
                journal.entries.append({
                    **line,
                    "gender": gender,
                    "voice_id": preset["id"],
                    "audio": filename,
                    "audio_ms": round(wave.size / 48),
                })
                journal.save()
                progress(min(0.99, max(0.03, index / len(lines))), f"Đã tạo giọng {index}/{len(lines)} đoạn.")

    write_json(output / "manifest.json", journal.entries)
    progress(1.0, f"Đã lưu {len(journal.entries)} đoạn thuyết minh.")
