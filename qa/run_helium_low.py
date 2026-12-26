"""Run `worker.py translate` with `gemini-helium-low` on the exact same 12-min clip inputs."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "backend"))
import agy_client  # noqa: E402

SRC_JOB = REPO / "work" / "qa-agy-poc-20261223" / "full-run" / "00000000000001798036294353651700-27728"
OUT_DIR = REPO / "work" / "qa-agy-poc-20261223" / "helium-low"
VIDEO = REPO / "work" / "qa-vision-overlap-20261220" / "p2t1-12min.mp4"


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("asr.json", "subtitles.json"):
        shutil.copy2(SRC_JOB / name, OUT_DIR / name)

    usage_before = agy_client.get_usage()
    (OUT_DIR / "agy-usage-before.json").write_text(
        json.dumps(usage_before, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("AGY usage BEFORE:", json.dumps(usage_before, ensure_ascii=False), flush=True)

    env = dict(os.environ)
    env.update({
        "PYTHONUTF8": "1",
        "DUB_TRANSLATE_BACKEND": "agy",
        "DUB_AGY_MODEL": "gemini-helium-low",
        "DUB_AGY_MAX_CONCURRENT": "2",
        "DUB_CLOUD_VISION": "1",
        "DUB_CLOUD_VISION_VIDEO": str(VIDEO),
        "DUB_CLOUD_VISION_FRAMES": str(OUT_DIR / "vision-frames"),
        "DUB_SUBTITLE_EVIDENCE": str(OUT_DIR / "subtitles.json"),
        "DUB_SUBTITLE_FFMPEG": "ffmpeg",
        "DUB_CLOUD_LOG": str(OUT_DIR / "agy-requests.jsonl"),
        "DUB_VIDEO_END_MS": "720033",
        "DUB_JOB_METRICS": str(OUT_DIR),
    })

    cmd = [
        sys.executable, "-u", str(REPO / "backend" / "worker.py"),
        "translate",
        "--input", str(OUT_DIR / "asr.json"),
        "--output", str(OUT_DIR / "translation.json"),
    ]
    t0 = time.monotonic()
    from telemetry import measured
    with measured(OUT_DIR / "profiles", "translate", "helium-low"):
        rc = subprocess.run(cmd, cwd=str(REPO), env=env, check=True).returncode
    elapsed = time.monotonic() - t0

    usage_after = agy_client.get_usage()
    (OUT_DIR / "agy-usage-after.json").write_text(
        json.dumps(usage_after, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUT_DIR / "run-meta.json").write_text(
        json.dumps({"rc": rc, "elapsed_s": round(elapsed, 2), "model": "gemini-helium-low"}, indent=2),
        encoding="utf-8",
    )
    print(f"\nDONE rc={rc} elapsed_s={elapsed:.1f}", flush=True)
    print("AGY usage AFTER:", json.dumps(usage_after, ensure_ascii=False), flush=True)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
