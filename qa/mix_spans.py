"""Per-span table: narration, bed, raw music and original voice loudness for a verify-export folder."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import mix_report as m

job, folder = Path(sys.argv[1]), Path(sys.argv[2])
gain = float(json.load(open(folder / "mix-report.json"))["master_gain_db"])
lines = json.load(open(job / "voice" / "manifest.json", encoding="utf-8"))
vo, bed = m.load_stereo(folder / "vo.wav"), m.load_stereo(folder / "bed.wav")
me, ov = m.load_stereo(job / "backing.wav"), m.load_stereo(job / "vocals.wav")
n = min(len(vo), len(bed), len(me), len(ov))
spans = m.merged_spans(lines, 500, n)
loud = lambda x: m.span_loudness(m.k_weight(x[:n], 48000), spans)  # noqa: E731
lv, lb, lm, lo = loud(vo), loud(bed), loud(me), loud(ov)
for i, (s, e) in enumerate(spans):
    flag = "  <-- under 10 LU" if lv[i] - lb[i] < 10 else ""
    print(f"{i:3d} {s/48000:7.1f}-{e/48000:7.1f}  vo {lv[i]:6.1f}  bed {lb[i]:6.1f}  dbr {lv[i]-lb[i]:5.1f} | music raw {lm[i]+gain:6.1f}  orig raw {lo[i]+gain:6.1f}{flag}")
