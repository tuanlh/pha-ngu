"""One wespeaker (voxceleb ResNet34-LM) voice embedding per line, the same way embed_lines.py does it with CAM++.

    HF_HUB_OFFLINE=1 python embed_lines_wespeaker.py 22496 17992   (from work/e5-diarization, with its venv)

The model ships with pyannote's diarization and is read from the local cache. Writes
voice_ids/<job>-wespeaker.npz (start_ms, embs, ok), the format DUB_CLOUD_VOICE_IDS reads. CPU only.
"""
import sys, time

import numpy as np
import soundfile as sf
import torch
from pyannote.audio import Inference, Model

from jobs import load_lines

model = Inference(Model.from_pretrained('pyannote/wespeaker-voxceleb-resnet34-LM'), window='whole')
for job in sys.argv[1:]:
    audio, rate = sf.read(f'audio/{job}.wav', dtype='float32')
    assert rate == 16000
    lines, _ = load_lines(job)
    embs, ok, started = None, np.zeros(len(lines), bool), time.time()
    for i, line in enumerate(lines):
        piece = audio[int(line['start_ms'] * 16):int(line['end_ms'] * 16)]
        if len(piece) < 16000 * 0.8:
            continue
        vector = np.asarray(model({'waveform': torch.from_numpy(piece).unsqueeze(0), 'sample_rate': rate}),
                            dtype=np.float32).reshape(-1)
        if embs is None:
            embs = np.zeros((len(lines), len(vector)), dtype=np.float32)
        embs[i], ok[i] = vector, np.isfinite(vector).all()
    np.savez(f'voice_ids/{job}-wespeaker.npz',
             start_ms=np.array([line['start_ms'] for line in lines], dtype=np.int64), embs=embs, ok=ok)
    print(job, 'lines', len(lines), 'with a voice', int(ok.sum()), 'dim', embs.shape[1],
          'sec', round(time.time() - started, 1), flush=True)
