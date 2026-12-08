"""Translate the gold Chinese transcripts with the cloud model. No GPU and no video needed.

  python qa/translate_gold.py <out dir> [clip ...]

Each clip gets <out dir>/<clip>/translation.json, trace.jsonl and run.log; read them with
qa/cloud_review.py. The API comes from DUB_CLOUD_BASE_URL, DUB_CLOUD_API_KEY and DUB_CLOUD_MODEL (or the
app's saved settings). Clips run one after another; the client itself keeps within the request limit.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "qa" / "gold"


def main(out, clips):
    titles = json.loads((GOLD / "clips.json").read_text(encoding="utf-8"))
    failed = []
    for clip in clips or list(titles):
        folder = Path(out) / clip
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "trace.jsonl").unlink(missing_ok=True)
        env = dict(os.environ, PYTHONUTF8="1", DUB_SERIES_DIR=str(Path(out).resolve() / "series"),
                   DUB_CLOUD_TRACE=str((folder / "trace.jsonl").resolve()), DUB_SOURCE_TITLE=titles[clip],
                   DUB_SUBTITLE_EVIDENCE=str(GOLD / clip / "subtitles.json"))
        start = time.time()
        with open(folder / "run.log", "w", encoding="utf-8") as log, \
                open(folder / "errors.log", "w", encoding="utf-8") as errors:
            code = subprocess.run([sys.executable, "-u", str(ROOT / "backend" / "worker.py"), "translate",
                                   "--input", str(GOLD / clip / "asr.json"),
                                   "--output", str((folder / "translation.json").resolve())],
                                  env=env, stdout=log, stderr=errors).returncode
        print(f"{clip} exit={code} seconds={time.time() - start:.0f}", flush=True)
        if code:
            failed.append(clip)
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(sys.argv[1], sys.argv[2:]))
