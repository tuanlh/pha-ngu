"""BS-RoFormer CUDA dialogue/backing separation with overlapping windows."""

from contextlib import ExitStack, contextmanager
from itertools import chain, islice
import logging
import os

from agy_timing import model_device, span
from common import (
    SEPARATOR_MODEL, atomic_replace, bounded_env_int, progress, require_cuda, separator_models,
    verify_separator_files,
)
from pcm import PcmAudio, wav_format


MODEL_RATE = 44100


@span("separate_model_load")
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
    model_device("separate_model_device", model)
    config = separator.model_instance.model_data_cfgdict
    hop = getattr(config.model, "stft_hop_length", None) or config.audio.hop_length
    samples = int(hop) * (int(config.inference.dim_t) - 1)
    return model, samples


def overlap_vocals(audio, window, batch_size, predict):
    """Yield finalized blocks, preserving full-timeline window starts and weighting."""
    import numpy as np

    frames = len(audio)
    last = max(0, frames - window)
    stride = window // 2
    regular_starts = range(0, last, stride)
    starts = chain(regular_starts, [last])
    total = len(regular_starts) + 1
    weight = np.hamming(window).astype(np.float32)
    weighted = np.zeros((window, 2), dtype=np.float32)
    weights = np.zeros(window, dtype=np.float32)
    count = 0
    while group := list(islice(starts, batch_size)):
        inputs = np.zeros((len(group), window, 2), dtype=np.float32).transpose(0, 2, 1)
        for index, start in enumerate(group):
            samples = audio[start:start + window]
            inputs[index, :, :len(samples)] = samples.T
        outputs = predict(inputs)
        for start, prediction in zip(group, outputs, strict=True):
            length = min(window, prediction.shape[-1])
            weighted[:length] += prediction[:, :length].T * weight[:length, None]
            weights[:length] += weight[:length]
            next_start = frames if start == last else min(start + stride, last)
            ready = next_start - start
            if np.any(weights[:ready] < 1e-8):
                raise RuntimeError("Mô hình tách âm không phủ đủ thời lượng đầu vào.")
            yield start, weighted[:ready] / weights[:ready, None]
            tail = window - ready
            weighted[:tail] = weighted[ready:]
            weights[:tail] = weights[ready:]
            weighted[tail:] = 0
            weights[tail:] = 0
        count += len(group)
        progress(0.04 + 0.92 * count / total, f"Đã tách thoại {count}/{total} cửa sổ trên CUDA.")


def predict_vocals(torch, model, inputs):
    import numpy as np

    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        voices = model(torch.from_numpy(inputs).to("cuda"))
    if voices.ndim == 4 and voices.shape[1] == 1:
        voices = voices[:, 0]
    outputs = voices.float().cpu().numpy()
    if outputs.ndim != 3 or outputs.shape[1] != 2 or not np.isfinite(outputs).all():
        raise RuntimeError("BS-RoFormer xuất dạng sóng không hợp lệ.")
    return outputs


@contextmanager
def vocals_at_source_rate(soundfile, blocks, source, model_frames, output):
    if source.samplerate == MODEL_RATE:
        yield blocks
        return

    # Model-rate blocks remain unquantized for exact source-rate reconstruction.
    # Use a fixed scratch name so retries replace it instead of accumulating files.
    scratch = output.with_name(output.name + ".model-vocals.tmp")
    try:
        with soundfile.SoundFile(scratch, "w", MODEL_RATE, 2, subtype="FLOAT",
                                 format=wav_format(model_frames, 2, 4)) as writer:
            for _, samples in blocks:
                writer.write(samples)
        with soundfile.SoundFile(scratch) as reader:
            vocals = PcmAudio(reader, source.samplerate)
            block = source.samplerate * 4
            yield ((start, vocals[start:min(source.frames, start + block)])
                   for start in range(0, source.frames, block))
    finally:
        scratch.unlink(missing_ok=True)


def write_stems(soundfile, blocks, source, output, vocals_output):
    import numpy as np

    mix = PcmAudio(source, source.samplerate)
    backing_tmp = output.with_name(output.name + ".tmp")
    vocals_tmp = vocals_output.with_name(vocals_output.name + ".tmp") if vocals_output is not None else None
    options = {"samplerate": source.samplerate, "channels": 2, "subtype": "PCM_16",
               "format": wav_format(source.frames, 2, 2)}
    with ExitStack() as files:
        backing = files.enter_context(soundfile.SoundFile(backing_tmp, "w", **options))
        clean = files.enter_context(soundfile.SoundFile(vocals_tmp, "w", **options)) if vocals_tmp else None
        total_written = 0
        for start, vocals in blocks:
            if start != total_written:
                raise RuntimeError("Các khối âm thanh tách thoại không liên tục.")
            total_written += len(vocals)
            backing.write(np.clip(mix[start:total_written] - vocals, -1.0, 1.0))
            if clean is not None:
                clean.write(np.clip(vocals, -1.0, 1.0))
        if total_written != source.frames:
            raise RuntimeError("Thời lượng âm thanh tách thoại không khớp đầu vào.")
    atomic_replace(backing_tmp, output)
    if vocals_tmp is not None:
        atomic_replace(vocals_tmp, vocals_output)


def _default_batch_size(torch):
    """Scale BS-RoFormer batch size to available CUDA VRAM so 16 GB GPUs stay saturated."""
    try:
        total_gib = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
        if total_gib >= 14.0:
            return 4
        if total_gib >= 8.0:
            return 3
    except Exception:  # noqa: BLE001
        pass
    return 2


def run(source, output, vocals_output):
    progress(0.0, "Đang nạp BS-RoFormer trên GPU.")
    torch = require_cuda()
    batch_size = bounded_env_int("DUB_SEPARATOR_BATCH", default=_default_batch_size(torch), maximum=8)
    import soundfile

    output.parent.mkdir(parents=True, exist_ok=True)
    if vocals_output is not None:
        vocals_output.parent.mkdir(parents=True, exist_ok=True)
    with soundfile.SoundFile(source) as pcm:
        if pcm.channels != 2 or not pcm.frames:
            raise ValueError("Đầu vào tách thoại phải là WAV stereo có dữ liệu.")
        model, window = load_model()
        progress(0.04, f"BS-RoFormer CUDA đang tách thoại (batch {batch_size}).")
        audio = PcmAudio(pcm, MODEL_RATE)
        blocks = overlap_vocals(audio, window, batch_size, lambda batch: predict_vocals(torch, model, batch))
        with vocals_at_source_rate(soundfile, blocks, pcm, len(audio), output) as aligned:
            write_stems(soundfile, aligned, pcm, output, vocals_output)
    progress(1.0, "Đã lưu âm nền và hoàn thành tách thoại trên CUDA.")
