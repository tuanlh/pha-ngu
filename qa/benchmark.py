"""Measure an isolated Windows QA run with board-wide NVIDIA and host CPU telemetry."""

import argparse
import csv
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import re
from statistics import mean, median
import subprocess
import sys
import threading
import time


STAGES = ("Preview", "Separate", "Asr", "Translate", "Voice", "Export")
COLUMNS = ("gpu", "memory_bus", "vram_mib", "nvenc", "nvdec", "power_w")
QUERY = "utilization.gpu,utilization.memory,memory.used,utilization.encoder,utilization.decoder,power.draw"
STATE = re.compile(r"^Running (\w+)")
CREATE_HIDDEN = subprocess.CREATE_NO_WINDOW


def cpu_times():
    idle, kernel, user = (wintypes.FILETIME() for _ in range(3))
    if not ctypes.windll.kernel32.GetSystemTimes(
        ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
    ):
        raise ctypes.WinError()
    return tuple((value.dwHighDateTime << 32) | value.dwLowDateTime for value in (idle, kernel, user))


def cpu_percent(before, after):
    idle, kernel, user = (end - start for start, end in zip(before, after))
    return round(100 * (1 - idle / (kernel + user)), 2) if kernel + user else 0.0


def numeric(row):
    values = []
    for string in row.strip().split(","):
        try:
            values.append(float(string))
        except ValueError:
            values.append(None)
    return values


def summarize(rows):
    result = {}
    for stage in STAGES + ("Startup",):
        group = [row for row in rows if row["stage"] == stage]
        if not group:
            continue
        result[stage] = {"samples": len(group)}
        for key in (*COLUMNS, "host_cpu"):
            values = [row[key] for row in group if row[key] is not None]
            if values:
                result[stage][key] = {
                    "mean": round(mean(values), 2), "median": round(median(values), 2), "peak": max(values),
                }
    return result


def run(args):
    root = Path(__file__).resolve().parent.parent
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    fixture = "Voice" if args.mode == "voice-workers" else args.stage or "Startup"
    state = {"stage": fixture}
    rows = []
    started = time.perf_counter()
    monitor = subprocess.Popen(
        ["nvidia-smi", "--id=0", f"--query-gpu={QUERY}", "--format=csv,noheader,nounits", "--loop-ms=400"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=CREATE_HIDDEN,
    )

    def collect():
        before = None
        for line in monitor.stdout:
            values = numeric(line)
            if len(values) != len(COLUMNS):
                continue
            after = cpu_times()
            rows.append({
                "elapsed": round(time.perf_counter() - started, 3), "stage": state["stage"],
                "host_cpu": cpu_percent(before, after) if before is not None else None,
                **dict(zip(COLUMNS, values)),
            })
            before = after

    telemetry = threading.Thread(target=collect)
    telemetry.start()
    command = [str(root / "target/release/qa.exe"), args.mode, args.input]
    if args.mode == "stage":
        command.append(str(STAGES.index(args.stage)))
    elif args.mode == "voice-workers":
        work = root / os.environ.get("DUB_WORK_DIR", "work")
        command = [sys.executable, str(root / "qa/tts_workers.py"), str(work / args.input / "translation.json"),
                   str(output / "experiment"), str(args.workers)]
        state["artifact"] = str(output / "experiment")
    try:
        begin = time.perf_counter()
        with (output / "runner.log").open("w", encoding="utf-8") as log:
            with subprocess.Popen(
                command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                encoding="utf-8", errors="replace", env=os.environ, creationflags=CREATE_HIDDEN,
            ) as app:
                for line in app.stdout:
                    log.write(line)
                    log.flush()
                    if line.startswith("QA profile "):
                        state["profile"] = line.removeprefix("QA profile ").strip()
                    if line.startswith("job="):
                        state["job"] = line[4:].strip()
                    match = STATE.match(line)
                    if match:
                        state["stage"] = match[1]
                    if args.mode == "stage" and line.strip().endswith(tuple("0123456789")) and "\\verify-" in line:
                        state["artifact"] = line.strip()
                code = app.wait()
        seconds = time.perf_counter() - begin
    finally:
        monitor.terminate()
        monitor.wait()
        telemetry.join()
    with (output / "telemetry.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["elapsed", "stage", "host_cpu", *COLUMNS])
        writer.writeheader()
        writer.writerows(rows)
    report = {
        "seconds": round(seconds, 3), "exit": code, "job": state.get("job"), "artifact": state.get("artifact"),
        "voice_processes": args.workers,
        "hardware_profile": state.get("profile"),
        "settings": {key: value for key, value in sorted(os.environ.items()) if value and key in
                     {"DUB_ASR_WORKERS", "DUB_TTS_BATCH", "DUB_SEPARATOR_BATCH"}},
        "telemetry": summarize(rows),
    }
    if state.get("job"):
        work = root / os.environ.get("DUB_WORK_DIR", "work")
        health = work / state["job"] / "health.log"
        if health.is_file():
            report["stages_seconds"] = {stage: float(seconds) for stage, seconds in
                                        re.findall(r"finished (\w+) ([\d.]+)s", health.read_text(encoding="utf-8"))}
    (output / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return code or (0 if rows else 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preview", "stage", "voice-workers"))
    parser.add_argument("input", help="MP4 path in preview mode, job ID in stage mode")
    parser.add_argument("output", help="New directory for telemetry and logs")
    parser.add_argument("--stage", choices=STAGES)
    parser.add_argument("--workers", type=int, choices=(2, 3))
    arguments = parser.parse_args()
    if (arguments.mode == "stage") != bool(arguments.stage):
        parser.error("--stage is required in stage mode only")
    if (arguments.mode == "voice-workers") != bool(arguments.workers):
        parser.error("--workers is required in voice-workers mode only")
    raise SystemExit(run(arguments))
