"""Synthesize A/B cloned-voice audio previews from a reference WAV without rendering MP4."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
ROOT = PROJECT_DIR.parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from tts import load_model  # noqa: E402

SAMPLE_RATE = 48000
PREVIEW_TEXTS = [
    "Mê cày phim Trung Quốc, mà gặp bản thuyết minh ây ai dở ẹc... nghe chỉ muốn tắt máy ngay?",
    "Đệ tử gọi sư phụ là ngươi! Tên nhân vật thì đổi liên tục, nhạc phim lại cứ giật cục. Với Phá Ngữ, mọi thứ khác hẳn: phần mềm tự hiểu ai đang nói với ai, giữ đúng vai vế và tên gọi suốt cả bộ phim.",
]

VARIANTS = [
    {
        "name": "C-t030",
        "filename": "preview-tai-xai-tech-C-t030.wav",
        "denoise": False,
        "temperature": 0.30,
        "top_k": 10,
        "top_p": 0.80,
    },
    {
        "name": "D-t045",
        "filename": "preview-tai-xai-tech-D-t045.wav",
        "denoise": False,
        "temperature": 0.45,
        "top_k": 12,
        "top_p": 0.82,
    },
]


def trim_silence(wave: np.ndarray, threshold: float = 0.012, pad_ms: int = 80) -> np.ndarray:
    indices = np.where(np.abs(wave) > threshold)[0]
    if indices.size == 0:
        return wave
    pad = int(SAMPLE_RATE * pad_ms / 1000)
    return wave[max(0, int(indices[0]) - pad) : min(wave.size, int(indices[-1]) + pad)]


def main() -> None:
    ref_wav = PROJECT_DIR / "public" / "audio" / "ref-tai-xai-tech.wav"
    out_dir = PROJECT_DIR / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    import torch
    model = load_model(batch_size=4)
    pause = np.zeros(int(SAMPLE_RATE * 0.35), dtype=np.float32)

    for var in VARIANTS:
        torch.manual_seed(2026)
        waves = model.infer_batch(
            PREVIEW_TEXTS,
            ref_audio=str(ref_wav),
            batch_size=4,
            denoise=var["denoise"],
            use_ref_codes=True,
            temperature=var["temperature"],
            top_k=var["top_k"],
            top_p=var["top_p"],
        )
        raw_out = out_dir / f"{var['name']}.raw.wav"
        final_out = out_dir / var["filename"]
        combined = np.concatenate([trim_silence(waves[0]), pause, trim_silence(waves[1])])
        sf.write(raw_out, combined, SAMPLE_RATE, subtype="PCM_16", format="WAV")
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(raw_out),
                "-af", "loudnorm=I=-16:TP=-1.5:LRA=9",
                "-ar", str(SAMPLE_RATE), "-ac", "1",
                str(final_out),
            ],
            check=True,
        )
        raw_out.unlink(missing_ok=True)
        print(f"Saved {var['name']}: {final_out}")


if __name__ == "__main__":
    main()
