"""VieNeu v3 Turbo CUDA synthesis using the selected Vietnamese preset."""

from common import (
    CODEC_FILES, CODEC_MODEL, CODEC_REVISION, Journal, TTS_FILES, TTS_MODEL, TTS_REVISION,
    atomic_replace, bounded_env_int, progress, read_json, require_cuda, snapshot, write_json,
)
from voices import DEFAULT_VOICE_ID, selected_voice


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


def journal_engine(preset, batch_size):
    # Existing Hải Đăng checkpoints used this canonical preset name as their identity.
    identity = preset["name"] if preset["id"] == DEFAULT_VOICE_ID else f"voice={preset['id']}"
    profile = f":batch={batch_size}" if batch_size != DEFAULT_BATCH_SIZE else ""
    return f"{TTS_REVISION}:{CODEC_REVISION}:{identity}:v1{profile}"


def valid_audio(soundfile, path):
    try:
        info = soundfile.info(path)
        return info.samplerate == 48000 and info.channels == 1 and info.frames > 0
    except (OSError, RuntimeError):
        return False


def run(source, output):
    preset = selected_voice()
    batch_size = bounded_env_int("DUB_TTS_BATCH", DEFAULT_BATCH_SIZE, maximum=32)
    import soundfile

    lines = read_json(source)
    output.mkdir(parents=True, exist_ok=True)
    journal = Journal(output / "checkpoint.json", source, journal_engine(preset, batch_size))
    def valid_entry(index, entry):
        expected_file = f"{index + 1:06}.wav"
        return entry.get("audio") == expected_file and valid_audio(soundfile, output / expected_file)

    journal.validate_prefix(lines, valid_entry)

    if len(journal.entries) < len(lines):
        progress(0.0, "Đang nạp VieNeu v3 Turbo trên GPU.")
        torch = require_cuda()
        import numpy as np
        model = load_model(batch_size)
        voice = model.get_preset_voice(preset["name"])
        progress(0.03, f"VieNeu v3 Turbo CUDA đang tạo giọng {preset['name']} (batch {batch_size}).")
        for start in range(len(journal.entries), len(lines), batch_size):
            batch = lines[start:start + batch_size]
            torch.manual_seed(2026 + start)
            waveforms = model.infer_batch([line["vi"] for line in batch], voice=voice, batch_size=batch_size)
            for index, (line, wave) in enumerate(zip(batch, waveforms, strict=True), start=start + 1):
                if wave.size == 0 or not np.isfinite(wave).all() or np.max(np.abs(wave)) < 0.001:
                    raise RuntimeError(f"VieNeu không tạo được sóng âm cho đoạn {index}.")
                filename = f"{index:06}.wav"
                temporary = output / (filename + ".tmp")
                soundfile.write(temporary, wave, 48000, subtype="PCM_16", format="WAV")
                atomic_replace(temporary, output / filename)
                journal.entries.append({**line, "audio": filename, "audio_ms": round(wave.size / 48)})
                journal.save()
                progress(min(0.99, max(0.03, index / len(lines))), f"Đã tạo giọng {index}/{len(lines)} đoạn.")

    write_json(output / "manifest.json", [{**entry, "voice_id": preset["id"]} for entry in journal.entries])
    progress(1.0, f"Đã lưu {len(journal.entries)} đoạn thuyết minh.")
