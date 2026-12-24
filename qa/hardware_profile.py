"""Run a selected Project sample or resume an existing QA job with AGY usage logs.

qa.exe owns synchronous stage timing and hardware sampling under WORK/profiles/.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "backend"))
import agy_client  # noqa: E402

QA_EXE = REPO / "target" / "release" / "qa.exe"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=Path(os.environ.get("DUB_WORK_DIR", REPO / "work")))
    parser.add_argument("--video", type=Path)
    parser.add_argument("--project")
    parser.add_argument("--resume", default=os.environ.get("DUB_RESUME_JOB"))
    args = parser.parse_args()
    work = args.work.resolve()
    if args.resume and not (args.project or args.video):
        cmd = [str(QA_EXE), "resume", args.resume]
    elif not args.resume and args.project and args.video and args.video.is_file():
        cmd = [str(QA_EXE), "project-run", args.project, str(args.video.resolve())]
    else:
        parser.error("provide --project ID --video SAMPLE or --resume JOB")
    output = work / "profiles" / ("agy-" + uuid4().hex)
    output.mkdir(parents=True)
    agy_log = output / "agy-requests.jsonl"
    env = dict(os.environ, PYTHONUTF8="1", DUB_WORK_DIR=str(work),
               DUB_SETTINGS_DB=str(work / "pha-ngu.sqlite3"), DUB_CLOUD_LOG=str(agy_log))
    usage_before = agy_client.get_usage()
    (output / "agy-usage-before.json").write_text(json.dumps(usage_before), encoding="utf8")
    with (output / "qa-stdout.log").open("w", encoding="utf8") as log:
        with subprocess.Popen(cmd, cwd=REPO, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, encoding="utf8", errors="replace") as proc:
            for line in proc.stdout:
                print(line, end="", flush=True)
                print(line, end="", file=log, flush=True)
            rc = proc.wait()
    usage_after = agy_client.get_usage()
    (output / "agy-usage-after.json").write_text(json.dumps(usage_after), encoding="utf8")
    summary = {"rc": rc}
    # Summarize agy requests
    agy_summary = {"requests": 0, "errors": 0, "input_tokens": 0, "cached_tokens": 0, "output_tokens": 0, "thinking_tokens": 0, "total_tokens": 0, "by_kind": {}}
    if agy_log.is_file():
        for line in agy_log.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            ev = json.loads(line)
            if ev.get("ok"):
                agy_summary["requests"] += 1
                for k in ("input_tokens", "cached_tokens", "output_tokens", "thinking_tokens", "total_tokens"):
                    agy_summary[k] += int(ev.get(k) or 0)
                kind = (ev.get("tag") or {}).get("kind") or ev.get("pool") or "other"
                bk = agy_summary["by_kind"].setdefault(kind, {"requests": 0, "ms": 0, "input_tokens": 0, "cached_tokens": 0, "output_tokens": 0, "thinking_tokens": 0})
                bk["requests"] += 1
                bk["ms"] += int(ev.get("ms") or 0)
                for k in ("input_tokens", "cached_tokens", "output_tokens", "thinking_tokens"):
                    bk[k] += int(ev.get(k) or 0)
            else:
                agy_summary["errors"] += 1
    summary["agy"] = agy_summary
    summary["usage_before"] = usage_before
    summary["usage_after"] = usage_after

    (output / "agy-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
