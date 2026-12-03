"""Disk and progress contracts used by the local model workers."""

import hashlib
import json
import os
from pathlib import Path
import sys
import time


ASR_MODEL = "Qwen/Qwen3-ASR-1.7B"
ASR_REVISION = "7278e1e70fe206f11671096ffdd38061171dd6e5"
ASR_FILES = ["*.json", "*.txt", "*.safetensors"]
ALIGNER_MODEL = "Qwen/Qwen3-ForcedAligner-0.6B"
ALIGNER_REVISION = "c7cbfc2048c462b0d63a45797104fc9db3ad62b7"
ALIGNER_FILES = ["*.json", "*.txt", "*.safetensors"]
GENDER_MODEL = "prithivMLmods/Common-Voice-Geneder-Detection"
GENDER_REVISION = "ebbf41293c8dbea45c5bb0de6e3ef77bf89cc2ee"
GENDER_FILES = ["config.json", "model.safetensors", "preprocessor_config.json"]
MT_MODEL = "tencent/Hy-MT2-7B-GGUF"
MT_REVISION = "ab8472660ac61fac25f1af43fac2599d52a8a775"
MT_FILE = "HY-MT2-7B-Q8_0.gguf"
REFINE_MODEL = "bartowski/Qwen2.5-14B-Instruct-GGUF"
REFINE_REVISION = "05244aa5d871c661c80082a15d3bce44714d068d"
REFINE_FILE = "Qwen2.5-14B-Instruct-Q4_K_M.gguf"
TTS_MODEL = "pnnbao-ump/VieNeu-TTS-v3-Turbo"
TTS_REVISION = "61b85e3d937fbbacb387714180e8182823512523"
TTS_FILES = ["config.json", "speaker_encoder.onnx", "denoiser.onnx", "update/*"]
OCR_REC_FAST_MODEL = "PaddlePaddle/PP-OCRv6_small_rec_onnx"
OCR_REC_FAST_REVISION = "b8f84f0b80c529de40b4fbb3544b84fa7233a513"
OCR_DET_SERVER_MODEL = "PaddlePaddle/PP-OCRv5_server_det_onnx"
OCR_DET_SERVER_REVISION = "dcf248c4dcc064c6d030db241255f9e8fbc6733a"
OCR_REC_SERVER_MODEL = "PaddlePaddle/PP-OCRv5_server_rec_onnx"
OCR_REC_SERVER_REVISION = "b70df217f4fd99d14f970bad092cebe7d74cc4d1"
OCR_FILES = ["inference.onnx", "inference.yml"]
CODEC_MODEL = "OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano"
CODEC_REVISION = "6aa02b01e445cc585582cf0ba480bc3ea6c8dd68"
CODEC_FILES = ["config.json", "*.py", "*.safetensors", "*.safetensors.index.json"]
SEPARATOR_MODEL = "model_bs_roformer_ep_317_sdr_12.9755.ckpt"
SEPARATOR_SHA256 = {
    SEPARATOR_MODEL: "5b84f37e8d444c8cb30c79d77f613a41c05868ff9c9ac6c7049c00aefae115aa",
    Path(SEPARATOR_MODEL).with_suffix(".yaml").name:
        "2bfdd16c656bd9519aba757cc4f8834b7ede675eb1e00ec4772d74ae1c41af7f",
}
ROOT = Path(__file__).resolve().parent.parent
PROTOCOL = sys.stdout
REPLACE_RETRY_WINERRORS = {5, 32, 33}
REPLACE_RETRY_DELAYS = (0.02, 0.04, 0.08, 0.16, 0.32, 0.64)


def progress(value, message):
    print(json.dumps({"progress": value, "message": message}, ensure_ascii=False),
          file=PROTOCOL, flush=True)


def bounded_env_int(name, default, maximum):
    value = os.environ.get(name)
    if value is None:
        return default
    try:
        number = int(value)
    except ValueError:
        number = 0
    if not 1 <= number <= maximum:
        raise ValueError(f"{name} phải là số nguyên từ 1 đến {maximum}.")
    return number


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_replace(temporary, target):
    """Publish an adjacent temp file, retrying brief Windows file contention."""
    if temporary.parent != target.parent:
        raise ValueError("Temporary file must be in the target directory.")

    delays = iter(REPLACE_RETRY_DELAYS)
    while True:
        try:
            temporary.replace(target)
            return
        except OSError as error:
            delay = next(delays, None)
            # Windows can report a blocked rename as access denied (5), a sharing
            # violation (32), or a byte-range lock violation (33).
            if getattr(error, "winerror", None) not in REPLACE_RETRY_WINERRORS or delay is None:
                raise
            time.sleep(delay)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    atomic_replace(temporary, path)


def snapshot(repo, revision, patterns):
    from huggingface_hub import snapshot_download

    return snapshot_download(repo, revision=revision, allow_patterns=patterns, local_files_only=True)


def require_cuda():
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA không khả dụng. Kiểm tra trình điều khiển NVIDIA và chạy backend/bootstrap.ps1.")
    return torch


def separator_models():
    return Path(os.environ.get("DUB_SEPARATOR_MODELS", ROOT / ".runtime" / "separator")).resolve()


def verify_separator_files(directory):
    for name, expected in SEPARATOR_SHA256.items():
        with (directory / name).open("rb") as data:
            digest = hashlib.file_digest(data, "sha256").hexdigest()
        if digest != expected:
            raise RuntimeError(f"SHA-256 không khớp cho {directory / name}.")


class Journal:
    """Resume a valid prefix of finished work for exactly this input and engine."""

    def __init__(self, path, source, engine):
        self.path = path
        self.key = hashlib.sha256(source.read_bytes() + engine.encode("utf-8")).hexdigest()
        self.entries = []
        try:
            record = read_json(path)
            if record["key"] == self.key and isinstance(record["entries"], list):
                self.entries = record["entries"]
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def save(self):
        write_json(self.path, {"key": self.key, "entries": self.entries})

    def validate_prefix(self, lines, is_valid):
        prefix = []
        for index, (entry, line) in enumerate(zip(self.entries, lines)):
            if not isinstance(entry, dict) or any(entry.get(key) != value for key, value in line.items()):
                break
            if not is_valid(index, entry):
                break
            prefix.append(entry)
        self.entries = prefix
