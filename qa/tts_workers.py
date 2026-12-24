"""QA-only experiment: split one translated timeline across CUDA TTS processes."""

from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def run(source, output, worker_count):
    root = Path(__file__).resolve().parent.parent
    lines = json.loads(source.read_text(encoding="utf-8"))
    if not 2 <= worker_count <= min(3, len(lines)):
        raise ValueError("Choose two or three workers and provide at least that many lines")
    output.mkdir()
    artifacts = output / "voice"
    artifacts.mkdir()
    processes = []
    parts = []
    with ExitStack() as stack:
        try:
            for index in range(worker_count):
                begin = index * len(lines) // worker_count
                end = (index + 1) * len(lines) // worker_count
                part = output / f"worker-{index + 1}"
                part.mkdir()
                part_input = part / "input.json"
                write_json(part_input, lines[begin:end])
                log = stack.enter_context((part / "worker.log").open("wb"))
                process = subprocess.Popen(
                    [sys.executable, "-u", "backend/worker.py", "tts",
                     "--input", str(part_input), "--output", str(part / "voice")],
                    cwd=root, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW,
                )
                processes.append(process)
                parts.append((begin, end, part))
            for process, (_, _, part) in zip(processes, parts, strict=True):
                if process.wait():
                    raise RuntimeError(f"Worker failed: {part / 'worker.log'}")
            result = []
            for begin, end, part in parts:
                voice = part / "voice"
                manifest = json.loads((voice / "manifest.json").read_text(encoding="utf-8"))
                for index, (source_line, entry) in enumerate(zip(lines[begin:end], manifest, strict=True), begin + 1):
                    if any(entry.get(key) != value for key, value in source_line.items()):
                        raise RuntimeError("Worker changed dialogue data")
                    filename = f"{index:06}.wav"
                    (voice / entry["audio"]).rename(artifacts / filename)
                    result.append({**entry, "audio": filename})
            write_json(artifacts / "manifest.json", result)
        finally:
            for process in processes:
                if process.poll() is None:
                    process.terminate()
                    process.wait()


if __name__ == "__main__":
    from telemetry import measured
    with measured(Path(sys.argv[2]).parent / "profiles", "voice", "voice-workers"):
        run(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))
