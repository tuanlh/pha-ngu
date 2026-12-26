"""Extract local WeSpeaker embeddings using the diarization environment."""
import argparse
import json
from pathlib import Path
from time import perf_counter

STARTED = perf_counter()

import numpy as np
from pyannote.audio import Inference, Model
import soundfile as sf
import torch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lines", type=Path)
    parser.add_argument("audio", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    loaded = perf_counter()
    audio, rate = sf.read(args.audio, dtype="float32")
    if rate != 16000 or audio.ndim != 1:
        raise ValueError("Expected mono 16 kHz job vocal input")
    model = Inference(Model.from_pretrained("pyannote/wespeaker-voxceleb-resnet34-LM"),
                      window="whole", device=torch.device("cuda"))
    ready = perf_counter()
    lines = json.loads(args.lines.read_text(encoding="utf8"))
    ids, vectors = [], []
    for i, row in enumerate(lines):
        waveform = audio[row["start_ms"] * 16:row["end_ms"] * 16]
        if len(waveform) >= 12800:
            vector = np.asarray(model({"waveform": torch.from_numpy(waveform)[None], "sample_rate": rate})).ravel()
            if np.isfinite(vector).all() and np.linalg.norm(vector) > 0:
                ids.append(i)
                vectors.append(vector)
    np.savez(args.output, ids=ids, vectors=vectors)
    print(json.dumps({"imports_seconds": loaded - STARTED, "model_and_audio_seconds": ready - loaded,
                      "embeddings_seconds": perf_counter() - ready, "embeddings": len(ids)}), flush=True)


if __name__ == "__main__":
    main()
