"""Write the file DUB_CLOUD_VOICE_IDS reads: one CAM++ voice embedding per line, keyed by the line's start time.

    python make_voice_ids.py 22496      (from work/e5-diarization, after embed_lines.py)
"""
import os, sys

import numpy as np

from jobs import load_lines

job = sys.argv[1]
lines, _ = load_lines(job)
z = np.load(f'out/{job}.campplus-lines.npz')
assert len(z['embs']) == len(lines), (len(z['embs']), len(lines))
os.makedirs('voice_ids', exist_ok=True)
np.savez(f'voice_ids/{job}.npz', start_ms=np.array([line['start_ms'] for line in lines], dtype=np.int64),
         embs=z['embs'], ok=z['ok'])
print(job, 'lines', len(lines), 'with a voice', int(z['ok'].sum()))
