"""Run T093 Vision reasoning='none' smoke probe or full 4-film replay experiment (reads MAIN_WORK, never mutates base/v2)."""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent.parent
MAIN_WORK = Path(os.environ.get("DUB_MAIN_WORK", "C:/Users/ad/Code/thuyetminh-video-trung-quoc/work"))
sys.path.insert(0, str(ROOT / "backend"))

# Exact 4 slices matching base-{1,2} and v2-{1,2} in work/qa-vision/runs/
JOBS = [
    ("22496", "00000000000001796953328436292500-22496", 1, 483),
    ("17992", "00000000000001796954467018072100-17992", 1, 505),
    ("21052", "00000000000001796967371693342700-21052", 2950, 3300),
    ("4588", "00000000000001796955409011287100-4588", 1, 600),
]


def _setup_env(out_dir, log_label):
    os.environ.setdefault("DUB_SETTINGS_DB", str(MAIN_WORK / "pha-ngu.sqlite3"))
    os.environ["DUB_CLOUD_LOCK_DIR"] = str(out_dir / "slots")
    os.environ["DUB_CLOUD_LOG"] = str(MAIN_WORK / "cloud-requests.jsonl")
    os.environ["DUB_CLOUD_LOG_LABEL"] = log_label
    os.environ["DUB_CLOUD_VISION"] = "1"
    os.environ["DUB_CLOUD_VISION_REASONING"] = "none"


def smoke():
    """Send one 24-line vision chunk on 21052 (slice lines 1..24 of 2950..3300) with reasoning='none'."""
    out = MAIN_WORK / "qa-vision" / "eval-v2" / "smoke-none"
    out.mkdir(parents=True, exist_ok=True)
    _setup_env(out, "vision-none-smoke")
    job_dir = MAIN_WORK / "00000000000001796967371693342700-21052"
    frames = MAIN_WORK / "qa-vision" / job_dir.name / "frames"
    os.environ["DUB_CLOUD_VISION_FRAMES"] = str(frames)
    os.environ["DUB_CLOUD_VISION_VIDEO"] = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))["source"]

    from cloud import Client, check
    import cloud_translate as ct
    import vision_speakers as vs

    check(out / "cloud-check.json")
    chk = json.loads((out / "cloud-check.json").read_text(encoding="utf-8"))
    if not chk.get("ok"):
        raise SystemExit(f"cloud-check failed: {chk.get('message')}")
    client = Client()
    asr = json.loads((job_dir / "asr.json").read_text(encoding="utf-8"))[2949:3300]
    bible = json.loads((job_dir / "translation.json.final-bible.json").read_text(encoding="utf-8"))["bible"]
    content = vs.block_content(asr, 0, 24, frames, bible, client.config["format"], ct.mandarin)
    text, truncated = client.chat(
        vs.SYSTEM, content, max_tokens=800 + 60 * 24, temperature=0.2, reasoning="none",
        tag={"kind": "vision", "block": "1-24", "lines": 24},
    )
    parsed = vs.parse(text, 0, 24)
    (out / "response.txt").write_text(text or "", encoding="utf-8")

    # Read last matching log entry
    last = {}
    log_path = MAIN_WORK / "cloud-requests.jsonl"
    if log_path.is_file():
        for line in reversed(log_path.read_text(encoding="utf-8").splitlines()):
            d = json.loads(line)
            if d.get("run") == "vision-none-smoke" and d.get("kind") == "vision":
                last = d
                break

    summary = {
        "parsed_lines": len(parsed),
        "total_lines": 24,
        "truncated": truncated,
        "input_tokens": last.get("input_tokens"),
        "output_tokens": last.get("output_tokens"),
        "reasoning_tokens": last.get("reasoning_tokens"),
        "ms": last.get("ms"),
    }
    (out / "smoke-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def full():
    """Run vision-none replay (none-1 and none-2) across all 4 benchmark slices."""
    replay = str(ROOT / "qa" / "vision_replay.py")
    for rep in ("none-1", "none-2"):
        for short, job_name, first, last in JOBS:
            out = MAIN_WORK / "qa-vision" / "runs" / short / rep
            if (out / "translation.json").is_file() and (out / "run-stats.json").is_file():
                print(f"[skip] {short}/{rep} already completed", flush=True)
                continue
            job_dir = MAIN_WORK / job_name
            env = dict(os.environ)
            env["DUB_MAIN_WORK"] = str(MAIN_WORK)
            env["DUB_SETTINGS_DB"] = os.environ.get("DUB_SETTINGS_DB") or str(MAIN_WORK / "pha-ngu.sqlite3")
            env["DUB_CLOUD_LOG"] = str(MAIN_WORK / "cloud-requests.jsonl")
            cmd = [sys.executable, replay, str(job_dir), str(out), "vision-none", str(first), str(last)]
            print(f"[run] {short}/{rep} ...", flush=True)
            subprocess.run(cmd, env=env, check=True)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "smoke"
    if mode == "smoke":
        smoke()
    elif mode == "full":
        full()
    else:
        raise SystemExit(f"Unknown mode {mode!r}; use 'smoke' or 'full'")


if __name__ == "__main__":
    main()
