"""Replay the film-wide OCR variant reconciliation on saved transcripts and list every changed line.

    python qa/replay_ocr_variants.py work/qa-profiles-30min coc luu van p1t1 p1t2 p2t1

The pass runs last in subtitle_timeline.fuse, so applying it to a finished asr.json gives the same lines."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
import json

import ocr_repair
from subtitle_timeline import _same_syllable


def main(folder, clips):
    total = 0
    for clip in clips:
        rows = json.loads((Path(folder) / clip / "asr.json").read_text(encoding="utf-8"))
        # Idempotent on an already reconciled file: lines carrying the marker are not new changes.
        after = ocr_repair.reconcile_variants(rows, _same_syllable)
        changed = [(i, a, b) for i, (a, b) in enumerate(zip(rows, after), 1) if a["zh"] != b["zh"]]
        total += len(changed)
        print(f"{clip}: {len(rows)} lines, {len(changed)} changed")
        for i, a, b in changed:
            print(f"  {i}: {a['zh']} -> {b['zh']}   asr={a.get('subtitle_asr')}")
    print("total changed:", total)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
