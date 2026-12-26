"""Synchronous QA stage gate. stdout is reserved for the Rust protocol."""
from datetime import datetime, timezone
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from uuid import uuid4

import psutil

GPU = "utilization.gpu,utilization.memory,memory.used,memory.total,utilization.encoder,utilization.decoder,power.draw"
KEYS = ["gpu_pct", "bus_pct", "vram_mib", "vram_total_mib", "encoder_pct", "decoder_pct", "power_w"]
DEFAULT = Path(__file__).with_name("t129-baseline.json")


def snapshot():
    out = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=" + GPU, "--format=csv,noheader,nounits", "-i", "0"],
        text=True, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    disk = psutil.disk_io_counters()
    ram = psutil.virtual_memory()
    fields = out.strip().split(",")
    if fields[-1].strip() in {"[N/A]", "N/A", "[Not Supported]"}:
        fields.pop()
        keys = KEYS[:-1]
    else:
        keys = KEYS
    cores = [cpu_counters(cpu) for cpu in psutil.cpu_times(percpu=True)]
    cpu = {key: sum(core[key] for core in cores) for key in ("cpu_busy", "cpu_idle")}
    return dict(cpu_cores=cores, **cpu, ram_gib=(ram.total - ram.available) / 2**30,
                ram_total_gib=ram.total / 2**30, read_bytes=disk.read_bytes,
                write_bytes=disk.write_bytes, **dict(zip(keys, map(float, fields), strict=True)))


def cpu_counters(cpu):
    return dict(cpu_busy=cpu.user + cpu.system, cpu_idle=cpu.idle)


def slow(reference, seconds):
    return seconds > max(reference + 5, reference * 1.25)


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def artifact_digest(path):
    if path.name == "subtitles.json":
        # Wall time is telemetry, not part of the subtitle contract.
        data = json.loads(path.read_text(encoding="utf8"))
        data.pop("elapsed_ms", None)
        payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(payload).hexdigest()
    return digest(path)


def cpu_percent(first, last):
    busy = max(0, last["cpu_busy"] - first["cpu_busy"])
    idle = max(0, last["cpu_idle"] - first["cpu_idle"])
    return 100 * busy / (busy + idle) if busy + idle else None


def aggregate(rows):
    stats = {"samples": len(rows)}
    if not rows:
        return stats
    for key in sorted(set.intersection(*(set(row) for row in rows))):
        if key in ("cpu_busy", "cpu_idle"):
            continue
        values = [r[key] for r in rows]
        if key == "cpu_pct" and "cpu_busy" in rows[0]:
            intervals = [v for v in values[1:] if v is not None]
            stats[key] = dict(avg=cpu_percent(rows[0], rows[-1]), peak=max(intervals, default=None))
        elif key == "cpu_cores":
            stats["cpu_core_pct"] = [
                dict(index=index, avg=cpu_percent(cores[0], cores[-1]),
                     peak=max((pct for first, last in zip(cores, cores[1:])
                               if (pct := cpu_percent(first, last)) is not None), default=None))
                for index, cores in enumerate(zip(*values, strict=True))
            ]
        elif key.endswith("_bytes"):
            stats[key] = values[-1] - values[0]
        else:
            stats[key] = dict(avg=sum(values[1:]) / (len(values)-1) if len(values)>1 else None,
                              peak=max(values))
    return stats


class Run:
    def __init__(self, root, mode):
        self.started = time.perf_counter()
        self.folder = root / f"{time.time_ns()}-{uuid4().hex[:12]}"
        self.folder.mkdir(parents=True)
        print("QA profile", self.folder, file=sys.stderr, flush=True)
        self.summary = dict(mode=mode, stages={}, started=datetime.now(timezone.utc).isoformat())
        self.rows = []
        self.stage = None
        self.lock = threading.Lock()
        self.all_rows = []
        self.stop = threading.Event()
        self.error = None
        self.save("running")
        try:
            self.sample()
        except Exception as exc:
            self.summary["error"] = str(exc)
            self.save("sensor_error")
            raise
        self.thread = threading.Thread(target=self.poll, daemon=True)
        self.thread.start()

    def save(self, status):
        self.summary.update(total_s=time.perf_counter() - self.started, status=status)
        temp = self.folder / "summary.tmp"
        temp.write_text(json.dumps(self.summary, indent=2), encoding="utf8")
        for delay in (0.01, 0.025, 0.05, 0.1, None):
            try:
                temp.replace(self.folder / "summary.json")
                break
            except PermissionError:
                if delay is None:
                    raise
                time.sleep(delay)

    def poll(self):
        while not self.stop.wait(.9):
            try:
                with self.lock:
                    self.sample()
                    if self.stage:
                        self.summary["stages"][self.stage]["seconds"] = time.perf_counter() - self.begin
                    if self.summary["status"] == "running":
                        self.save("running")
            except Exception as exc:
                self.error = str(exc)
                return

    def sample(self):
        if self.error:
            raise RuntimeError(self.error)
        row = snapshot()
        if "cpu_busy" in row:
            row["cpu_pct"] = cpu_percent(self.all_rows[-1], row) if self.all_rows else None
        self.rows.append(row)
        self.all_rows.append(row)
        with (self.folder / "samples.jsonl").open("a", encoding="utf8") as f:
            print(json.dumps(dict(elapsed_s=time.perf_counter()-self.started,
                                  stage=self.stage or "overhead", **row)), file=f)

    def start(self, stage, reference):
        with self.lock:
            self.rows = []
            self.stage = stage
            try:
                self.sample()
            except Exception as exc:
                self.error = str(exc)
                self.stage = None
                raise
            self.begin = time.perf_counter()
            self.summary["stages"][stage] = dict(status="running", reference_s=reference,
                                                start_s=self.begin-self.started)
            self.save("running")

    def end(self, seconds, ok, mismatch=False):
        with self.lock:
            item = self.summary["stages"][self.stage]
            ref = item["reference_s"]
            status = "ok" if ok else "error"
            if ok and ref and slow(ref, seconds):
                status = "slow"
            if mismatch:
                status = "quality"
            item.update(seconds=seconds, status=status)
            try:
                self.sample()
            except Exception as exc:
                self.error = str(exc)
                item.update(status="sensor_error", error=str(exc))
                raise
            finally:
                item.update(aggregate(self.rows))
                self.stage = None
                self.save(item["status"] if item["status"] != "ok" else "running")
            return status

    def close(self, status):
        self.stop.set()
        self.thread.join()
        try:
            if self.stage:
                self.end(time.perf_counter()-self.begin, False)
        finally:
            if self.error:
                self.summary["error"] = self.error
                status = "sensor_error"
            self.summary["hardware"] = aggregate(self.all_rows)
            self.save(status)


def baseline(run, event):
    explicit = os.getenv("DUB_QA_BASELINE")
    summary = run.summary.copy()
    summary.update({k: v for k, v in event.items() if k not in ("event", "stage")})
    summary["settings"] = {key: value for key, value in os.environ.items()
                           if key in ("DUB_SEPARATOR_BATCH", "DUB_ASR_BATCH", "DUB_OCR_WORKERS",
                                      "DUB_CLOUD_VISION", "DUB_TTS_BATCH", "DUB_CLOUD_REVIEW",
                                      "DUB_PREFER_PERFORMANCE_CORES")}
    summary["source_sha256"] = digest(event["source"])
    run.summary.update(summary)
    if not explicit and not DEFAULT.is_file():
        return {}
    config = json.loads(Path(explicit or DEFAULT).read_text(encoding="utf-8-sig"))
    if not explicit and (summary["mode"] not in ("run", "run-subtitles", "project-run", "stage", "resume", "pause-run") or
                         not event["full"] or not event["subs"] or event["burn"]):
        return {}
    if explicit and "stages" in config:
        if config["status"] != "ok" or any(item["status"] != "ok" for item in config["stages"].values()):
            raise ValueError("Only completed QA profiles can be used as a reference")
        config["seconds"] = {name: item["seconds"] for name, item in config["stages"].items()}
        config["cache"] = {name: item["cache"] for name, item in config["stages"].items()}
        config["sha256"] = {
            name: [filename, config["stages"][name]["sha256"]]
            for name, filename in (("separate", "subtitles.json"), ("asr", "asr.json"))
            if config["stages"].get(name, {}).get("sha256")
        }
        config["reference"] = str(explicit)
    if explicit:
        for key in ("mode", "full", "subs", "burn", "profile", "project", "voice", "cloud", "settings"):
            if key not in config or config[key] != summary[key]:
                raise ValueError(f"Baseline {key} mismatch")
    if config["source_sha256"] != summary["source_sha256"]:
        if explicit:
            raise ValueError("Baseline source mismatch")
        return {}
    if not explicit:
        if event["project"] or event["cloud"]["max_concurrent"] != 2 or event["profile"] != "auto":
            run.summary["translation_comparison"] = "T129 screening only, different Project, profile or concurrency"
        if event["cloud"]["model"] != "gemini-helium-medium" or os.getenv("DUB_CLOUD_VISION", "1") != "1":
            config["seconds"].pop("translate")
        if event["voice"] != "hai-dang":
            config["seconds"].pop("voice")
        for name, stage in (("DUB_ASR_BATCH", "asr"), ("DUB_TTS_BATCH", "voice"),
                            ("DUB_SEPARATOR_BATCH", "separate"), ("DUB_OCR_WORKERS", "separate"),
                            ("DUB_CLOUD_REVIEW", "translate")):
            if name in summary["settings"]:
                config["seconds"].pop(stage, None)
    run.summary["reference"] = config["reference"]
    return config


@contextmanager
def measured(root, stage, label):
    """Single-stage QA experiments that run outside qa.exe."""
    run = Run(root, label)
    status = "failed"
    try:
        run.start(stage, None)
        yield
        run.end(time.perf_counter() - run.begin, True)
        status = "ok"
    finally:
        run.close(status)
        if run.error:
            raise RuntimeError(run.error)


def cache_state(event):
    base = Path(event["base"])
    out = Path(event["dir"])
    translated = base / "translation.json"
    return {
        "lines": len(json.loads(translated.read_text(encoding="utf8"))) if
                 event["stage"] in ("voice", "export") and translated.is_file() else None,
        "original": (base / "original.wav").is_file(),
        "stems": any(all((folder / name).is_file() for name in ("vocals.wav", "backing.wav"))
                     for folder in (base, Path(event["stems"]))),
        "translation": sorted(f.name for f in out.glob("translation.json*")),
        "voice_files": sum(1 for f in (out / event["voice_folder"]).glob("*.wav")),
    }


def main():
    run = Run(Path(sys.argv[1]), sys.argv[2])
    status = "interrupted"
    config = None
    try:
        for line in sys.stdin:
            event = json.loads(line)
            kind = event["event"]
            if status in ("quality", "slow") and kind != "finish":
                print(status)
                continue
            if kind == "start":
                if config is None:
                    config = baseline(run, event)
                stage = event["stage"]
                output = Path(event["dir"])
                cache = cache_state(event)
                expected = config.get("cache", {}).get(stage)
                reference = config.get("seconds", {}).get(stage)
                if os.getenv("DUB_QA_BASELINE") and (expected is None or not reference):
                    raise ValueError(f"{stage} missing cache or time baseline")
                reason = None
                if expected is not None and any(cache[k] != v for k, v in expected.items()):
                    reason = f"{stage} cache mismatch: {cache} vs {expected}"
                    if os.getenv("DUB_QA_BASELINE") or run.summary["mode"] not in ("stage", "resume"):
                        raise ValueError(reason)
                    reference = None
                if stage == "translate" and reference and not reason:
                    reason = run.summary.get("translation_comparison")
                run.start(stage, reference)
                run.summary["stages"][stage].update(cache=cache, comparison=reason or (
                    "matched" if reference else "no matching baseline"))
            elif kind == "end":
                check = config.get("sha256", {}).get(stage)
                mismatch = False
                if event["ok"] and (check or stage in ("asr", "separate")):
                    artifact = output / (check[0] if check else
                                         "asr.json" if stage == "asr" else "subtitles.json")
                    actual = artifact_digest(artifact) if artifact.is_file() else None
                    run.summary["stages"][stage]["sha256"] = actual
                    mismatch = bool(check and actual != check[1])
                result = run.end(event["seconds"], event["ok"], mismatch)
                if result in ("slow", "quality"):
                    status = result
                    print(f"{stage} {result}, see {run.folder}")
                    continue
            elif kind == "paused":
                status = "paused"
            elif kind == "finish":
                if status == "interrupted":
                    status = "ok" if event["ok"] else "failed"
                    if event["ok"] and run.summary["mode"] in ("pause-test", "pause-run") and any(
                        x["status"] == "error" for x in run.summary["stages"].values()
                    ):
                        status = "paused"
                break
            print("ok")
    except Exception as exc:
        run.summary["error"] = str(exc)
        status = "failed"
        raise
    finally:
        run.close(status)
    print(run.summary["status"] if status in ("slow", "quality") or run.error else "ok")


if __name__ == "__main__":
    main()
