"""Offline Windows integration gate. Run from a clean checkout with the CI venv."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

from locked_check import ROOT, read, require
from telemetry import Run


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf8").strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gemini-4-neon-medium")
    parser.add_argument("--release", action="store_true")
    parser.add_argument("--baseline", type=Path, help="Prior summary.json with matching cache and load")
    args = parser.parse_args()
    os.chdir(ROOT)
    require(not git("status", "--porcelain", "-uall"), "Use a clean detached Git worktree")
    require(not any(k.startswith("DUB_") for k in os.environ), "Clear DUB_* overrides for this shell")
    require(Path(sys.executable).samefile(ROOT / ".venv/Scripts/python.exe"), "Run with .venv/Scripts/python.exe")
    require(not (ROOT / "local-runtime.json").exists(), "Remove local overrides from the QA checkout")
    head = git("rev-parse", "HEAD")
    py = [sys.executable, "-B", "-X", "utf8"]
    phases = [
        ("build", ["cargo", "build", "--locked", "--bin", "qa", "--bin", "pha-ngu"]),
        ("rust", ["cargo", "test", "--locked", "--all-targets"]),
        ("backend", py + ["-m", "unittest", "discover", "-s", "backend"]),
        ("qa", py + ["-m", "unittest", "discover", "-s", "qa"]),
        ("bible", py + ["qa/bible_smoke.py"]),
        ("default", py + ["qa/locked_smoke.py"]),
        ("alternate", py + ["qa/locked_smoke.py", "--model", args.model]),
    ]
    if args.release:
        phases.extend([
            ("release", ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "release/build.ps1"]),
            ("package", py + ["-I", "qa/locked_check.py", "package", "target/stage"]),
        ])
    baseline = read(args.baseline) if args.baseline else None
    cache = {name: (ROOT / "target" / name).exists() for name in ("debug", "release")}
    if baseline:
        require(baseline["status"] == "ok" and baseline["cache"] == cache and baseline["model"] == args.model
                and set(baseline["stages"]) == {name for name, _ in phases}, "Baseline scope or cache differs")
    profile = Run(ROOT / "work/checkout", "offline")
    profile.summary.update(commit=head, model=args.model, cache=cache, python=sys.version)
    status = "failed"
    try:
        for name, cmd in phases:
            require(git("rev-parse", "HEAD") == head and not git("status", "--porcelain", "-uall"),
                    "Source changed during QA")
            profile.start(name, baseline["stages"][name]["seconds"] if baseline else None)
            log = profile.folder / (name + ".log")
            with log.open("xb") as out:
                result = subprocess.run(cmd, stdout=out, stderr=subprocess.STDOUT,
                                        env=dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1"))
            seconds = time.perf_counter() - profile.begin
            state = profile.end(seconds, result.returncode == 0)
            print(name, state, round(seconds, 2), flush=True)
            require(state == "ok", f"Stopped at {name}, see {log}")
        require(git("rev-parse", "HEAD") == head and not git("status", "--porcelain", "-uall"),
                "Source changed during QA")
        status = "ok"
    finally:
        profile.close(status)
        require(not profile.error, profile.error)


if __name__ == "__main__":
    main()
