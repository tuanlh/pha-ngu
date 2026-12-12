"""Write the voice-change hints DUB_CLOUD_VOICE_HINTS reads: lines whose CAM++ voice differs from the line before.

    python make_hints.py 22496 [threshold]      (from work/e5-diarization, after embed_lines.py)
"""
import json, os, sys

import numpy as np

from jobs import load_lines

job = sys.argv[1]
threshold = float(sys.argv[2]) if len(sys.argv) > 2 else 0.40
lines, _ = load_lines(job)
z = np.load(f'out/{job}.campplus-lines.npz')
E, ok = z['embs'], z['ok']
E = E / np.maximum(np.linalg.norm(E, axis=1, keepdims=True), 1e-9)
starts = [lines[i]['start_ms'] for i in range(1, len(lines))
          if ok[i] and ok[i - 1] and lines[i]['start_ms'] - lines[i - 1]['end_ms'] <= 3000 and float(E[i] @ E[i - 1]) <= threshold]
os.makedirs('hints', exist_ok=True)
with open(f'hints/{job}.json', 'w', encoding='utf-8') as f:
    json.dump({'job': job, 'threshold': threshold, 'voice_change': starts}, f)
print(job, 'threshold', threshold, 'hinted lines', len(starts), 'of', len(lines))
