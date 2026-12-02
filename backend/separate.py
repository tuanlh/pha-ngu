"""BS-RoFormer CUDA dialogue/backing separation with overlapping windows."""

import logging
from math import gcd
import os

from common import (
    SEPARATOR_MODEL, atomic_replace, bounded_env_int, progress, require_cuda, separator_models,
    verify_separator_files,
)


MODEL_RATE = 44100


def load_model():
    from audio_separator.separator import Separator

    class OfflineSeparator(Separator):
        def download_file_if_not_exists(self, url, output_path, verify_checksum=False):
            if not os.path.isfile(output_path):
                raise RuntimeError(f"Thiếu {output_path}. Chạy backend/bootstrap.ps1 để tải mô hình tách âm.")

    directory = separator_models()
    if not (directory / SEPARATOR_MODEL).is_file():
        raise RuntimeError(f"Thiếu {SEPARATOR_MODEL} trong {directory}.")
    verify_separator_files(directory)
    separator = OfflineSeparator(model_file_dir=str(directory), log_level=logging.WARNING)
    separator.load_model(SEPARATOR_MODEL)
    model = separator.model_instance.model_run
    if next(model.parameters()).device.type != "cuda":
        raise RuntimeError("BS-RoFormer chưa nạp được lên CUDA.")
    config = separator.model_instance.model_data_cfgdict
    hop = getattr(config.model, "stft_hop_length", None) or config.audio.hop_length
    samples = int(hop) * (int(config.inference.dim_t) - 1)
    return model, samples


def resample(audio, old_rate, new_rate):
    if old_rate == new_rate:
        return audio
    from scipy.signal import resample_poly

    factor = gcd(old_rate, new_rate)
    return resample_poly(audio, new_rate // factor, old_rate // factor, axis=0)


def extract_vocals(torch, audio, model, window, batch_size):
    import numpy as np

    frames = len(audio)
    if frames < window:
        audio = np.pad(audio, ((0, window - frames), (0, 0)))
    last = len(audio) - window
    stride = window // 2
    starts = list(range(0, last, stride)) + [last]
    weight = np.hamming(window).astype(np.float32)
    result = np.zeros_like(audio)
    weights = np.zeros(len(audio), dtype=np.float32)
    # The bounded batch leaves VRAM for hybrid Windows graphics and avoids pinning
    # the whole timeline on the GPU. Each group yields an observable checkpoint.
    for offset in range(0, len(starts), batch_size):
        group = starts[offset:offset + batch_size]
        inputs = np.stack([audio[start:start + window].T for start in group])
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
            voices = model(torch.from_numpy(inputs).to("cuda"))
        if voices.ndim == 4 and voices.shape[1] == 1:
            voices = voices[:, 0]
        outputs = voices.float().cpu().numpy()
        if outputs.ndim != 3 or outputs.shape[1] != 2 or not np.isfinite(outputs).all():
            raise RuntimeError("BS-RoFormer xuất dạng sóng không hợp lệ.")
        for start, prediction in zip(group, outputs, strict=True):
            length = min(window, prediction.shape[-1])
            result[start:start + length] += prediction[:, :length].T * weight[:length, None]
            weights[start:start + length] += weight[:length]
        count = offset + len(group)
        progress(0.04 + 0.92 * count / len(starts), f"Đã tách thoại {count}/{len(starts)} cửa sổ trên CUDA.")
    if np.any(weights[:frames] < 1e-8):
        raise RuntimeError("Mô hình tách âm không phủ đủ thời lượng đầu vào.")
    return result[:frames] / weights[:frames, None]


def write_wav(soundfile, path, audio, rate):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    soundfile.write(temporary, audio, rate, format="WAV", subtype="PCM_16")
    atomic_replace(temporary, path)


def run(source, output, vocals_output):
    batch_size = bounded_env_int("DUB_SEPARATOR_BATCH", default=2, maximum=8)
    progress(0.0, "Đang nạp BS-RoFormer trên GPU.")
    torch = require_cuda()
    import numpy as np
    import soundfile

    audio, rate = soundfile.read(source, dtype="float32", always_2d=True)
    if audio.shape[1] != 2 or not len(audio):
        raise ValueError("Đầu vào tách thoại phải là WAV stereo có dữ liệu.")
    model, window = load_model()
    progress(0.04, f"BS-RoFormer CUDA đang tách thoại (batch {batch_size}).")
    vocals = extract_vocals(torch, resample(audio, rate, MODEL_RATE), model, window, batch_size)
    vocals = resample(vocals, MODEL_RATE, rate)[:len(audio)]
    if len(vocals) < len(audio):
        vocals = np.pad(vocals, ((0, len(audio) - len(vocals)), (0, 0)))
    write_wav(soundfile, output, np.clip(audio - vocals, -1.0, 1.0), rate)
    if vocals_output is not None:
        write_wav(soundfile, vocals_output, np.clip(vocals, -1.0, 1.0), rate)
    progress(1.0, "Đã lưu âm nền và hoàn thành tách thoại trên CUDA.")
