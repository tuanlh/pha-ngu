"""Offline preparation and optional single AGY run for a pinned QA clip. PYTHONPATH=backend;qa."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import threading
import time
from unittest.mock import patch

import agy_autonomous
import cloud_translate
import telemetry
import vision_speakers
from autonomous_translate import packet

MODEL = "gemini-helium-high"
TEMPLATES = Path(__file__).with_name("grid4")


def load(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open("x", encoding="utf8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def dialogue(lines):
    return "ID\tstart_ms\tend_ms\tOCR_zh\tASR\tgiọng\n" + packet(
        (i, x["start_ms"], x["end_ms"], cloud_translate.mandarin(x),
         cloud_translate.heard(x), cloud_translate.voice(x))
        for i, x in enumerate(lines, 1))


def parse(text, lines):
    rows = []
    for i, (raw, x) in enumerate(zip(text.splitlines(), lines, strict=True), 1):
        idx, vi = raw.split("\t")
        require(idx == str(i) and vi.strip(), f"Invalid translation at {i}")
        rows.append(dict(id=i, start_ms=x["start_ms"], end_ms=x["end_ms"], zh=x["zh"], vi=vi))
    return rows


def sheets(folder, target, count):
    # Number before tiling so that partial last sheets keep the original IDs.
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-n", "-start_number", "1",
        "-i", str(folder / "%03d.jpg"), "-vf",
        "drawtext=font=Arial:text='%{frame_num}':start_number=1:fontsize=50:"
        "fontcolor=white:box=1:boxcolor=black:boxborderw=6:x=10:y=10,tile=4x4:color=black",
        "-q:v", "2", str(folder.parent / "%05d.jpg")
    ], check=True)
    target.mkdir()
    for k, start in enumerate(range(1, count + 1, 16), 1):
        name = f"{start:03d}-{min(start + 15, count):03d}.jpg"
        shutil.copyfile(folder.parent / f"{k:05d}.jpg", target / name)
    return {p.name: digest(p) for p in target.iterdir()}


def prepare(args, workspace):
    manifest = load(args.manifest)
    work = Path("work")
    project = work / "projects" / args.project
    db = sqlite3.connect((work / "pha-ngu.sqlite3").resolve().as_uri() + "?mode=ro", uri=True)
    try:
        (episode, clip, status), = db.execute(
            "SELECT id,source,status FROM jobs WHERE project_id=? AND episode_order=?",
            (args.project, args.episode))
    finally:
        db.close()
    job = work / episode
    require(status == "Paused" and manifest["project"] == args.project
            == load(project / "bible.json")["project_id"] == load(job / "job.json")["project_id"]
            and manifest["episode"] == episode and digest(Path(clip)) == manifest["clip"],
            "Project or clip mismatch")
    inputs = load(args.locked / "inputs.json")
    source = args.locked / "lines.json"
    require(inputs["asr"] == manifest["lines"] == digest(source) == digest(job / "asr.json")
            and inputs["ocr"] == digest(job / "subtitles.json")
            and inputs["offset_ms"] == manifest["offset_ms"], "Source mismatch")
    lines = load(source)
    require(lines and not any(x.get("confirmed_dialogue") for x in lines),
            "Expected a nonempty QA clip without manual dialogue overrides")
    inputs_dir = args.output / "inputs"
    inputs_dir.mkdir()
    for i, line in enumerate(lines, 1):
        name = vision_speakers.frame_name(line)
        dst = inputs_dir / f"{i:03d}.jpg"
        shutil.copyfile(args.frames / name, dst)
        require(digest(dst) == manifest["frames"][name], f"Frame mismatch at {i}")
    save(args.output / "manifest.json", manifest)
    (workspace / "out").mkdir(parents=True)
    (workspace / "thoại.tsv").write_text(dialogue(lines), encoding="utf8")
    save(args.output / "grid.json", sheets(inputs_dir, workspace / "frames", len(lines)))
    return lines


def observe(workspace, folder, stop):
    start = time.monotonic()
    previous = None
    while True:
        try:
            raw = (workspace / "out/final.tsv").read_bytes()
        except (FileNotFoundError, PermissionError):
            raw = None
        if raw and raw != previous:
            (folder / f"{time.monotonic()-start:010.3f}.tsv").write_bytes(raw)
            previous = raw
        if stop.wait(0.05):
            return


def run(output, workspace, lines):
    rules = (TEMPLATES / "rules.txt").read_text(encoding="utf8")
    goal = (TEMPLATES / "task.txt").read_text(encoding="utf8").format(count=len(lines))
    snapshots = output / "snapshots"
    snapshots.mkdir()
    stop = threading.Event()
    watcher = threading.Thread(target=observe, args=(workspace, snapshots, stop))
    watcher.start()
    try:
        # Standalone QA process only. Do not inject the app's Bible and role instructions.
        def install(ws):
            (ws / "AGENTS.md").write_text(rules, encoding="utf8")

        with patch.object(agy_autonomous, "install_dialogue_rules", install), patch.dict(
                os.environ, DUB_AGY_MODEL=MODEL, DUB_TRANSLATION_MODE="autonomous",
                DUB_AGY_TIMING=str(output / "timing.jsonl"), DUB_CLOUD_LOG=str(output / "agy.jsonl")):
            client = cloud_translate.Client()
            require(client.model == MODEL, "Wrong AGY model")
            result = client.run_autonomous_task(workspace.parent, workspace, goal,
                                                stop_root=output, agent_led=True)
    finally:
        stop.set()
        watcher.join()
    save(output / "usage.json", result.get("usage"))
    final = workspace / "out/final.tsv"
    require(load(output / "grid.json") == {p.name: digest(p) for p in (workspace / "frames").iterdir()}
            and (workspace / "thoại.tsv").read_text(encoding="utf8") == dialogue(lines),
            "Inputs changed during translation")
    save(output / "translation.json", parse(final.read_text(encoding="utf-8-sig"), lines))
    files = [output / name for name in ("manifest.json", "grid.json", "translation.json", "usage.json")]
    files.extend([final, workspace / "TASK.md", workspace / "AGENTS.md", workspace / "thoại.tsv"])
    save(output / "frozen.json", {str(p.relative_to(output)): digest(p) for p in files})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("locked", "manifest", "frames", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--project", required=True)
    parser.add_argument("--episode", required=True, type=int)
    parser.add_argument("--run", action="store_true", help="Start an authorized full-permission AGY session")
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    workspace = args.output / "autonomous/01/workspace"
    profiles = args.output / "profiles"
    with telemetry.measured(profiles, "total", MODEL):
        with telemetry.measured(profiles, "inputs", "grid4"):
            lines = prepare(args, workspace)
        if args.run:
            with telemetry.measured(profiles, "translation", MODEL):
                run(args.output, workspace, lines)


if __name__ == "__main__":
    main()
