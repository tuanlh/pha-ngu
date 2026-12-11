"""Re-run only the export stage of a checkpointed job with the current mix and measure it against the old one.

    python qa/mix_verify.py <job id> [--label A]

Needs the job's stems (backing.wav, vocals.wav, voice/) and source video. Runs `qa stage <id> export` with
DUB_MIX_DIAG=1 and DUB_CLEANUP_COMPLETED=0 (the app sweeps finished jobs at start-up, which would delete the very
stems this reuses), renders the old graph from the same stems for the "before" numbers, and prints both.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "qa"))
import mix_report as report  # noqa: E402


def measure(job: Path, diag: Path, mix: Path | None) -> dict:
    lines = json.load(open(job / "voice" / "manifest.json", encoding="utf-8"))
    out = {"tempo": report.tempo_stats(job, lines)}
    vo = report.load_stereo(diag / "vo.wav")
    bed = report.load_stereo(diag / "bed.wav")
    out["dbr"] = report.dbr_report(vo, bed, report.merged_spans(lines, 500, len(vo)))
    if mix:
        out["mix"] = report.ffmpeg_loudness(mix)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("job_id")
    ap.add_argument("--label", default="")
    ap.add_argument("--skip-run", type=Path, help="measure an existing verify-export folder instead of running")
    args = ap.parse_args()
    job = ROOT / "work" / args.job_id
    env = {**os.environ, "DUB_MIX_DIAG": "1", "DUB_CLEANUP_COMPLETED": "0"}
    if args.skip_run:
        folder = args.skip_run
    else:
        qa = ROOT / "target" / "debug" / "qa.exe"
        done = subprocess.run([str(qa), "stage", args.job_id, "export"], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode:
            sys.exit(done.stderr or done.stdout)
        folder = Path(done.stdout.strip().splitlines()[-1].removeprefix("\\\\?\\"))
    old = job / "qa-mix-old"
    if not (old / "old-mix.wav").exists():
        report.old_render(job, old)
    before = measure(job, old, old / "old-mix.wav")
    after = measure(job, folder, folder / "result.mp4")
    summary = {
        "job": args.job_id,
        "label": args.label,
        "folder": str(folder),
        "before": before,
        "after": after,
        "mix_report": json.load(open(folder / "mix-report.json", encoding="utf-8")),
    }
    json.dump(summary, sys.stdout, indent=2, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
