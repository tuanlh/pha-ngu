"""Check a standalone job using only synthetic input and a fake CLI."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

from locked_check import ROOT, catalog, fake_command, imports, inventory, read, require, schema, sha
from telemetry import Run


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf8")


def prepare(base, model):
    exe = ROOT / "target/debug/qa.exe"
    require(exe.is_file(), "Run cargo build --locked --bin qa")
    require(not (ROOT / "local-runtime.json").exists(), "Use a clean checkout without local-runtime.json")
    catalog(ROOT)
    imports(ROOT)
    import vision_speakers
    work = base / "qa-locked-work"
    work.mkdir()
    fake = base / "offline.cmd"
    fake.write_bytes(fake_command())
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DUB_", "PYTHON"))}
    env.update(DUB_ROOT=str(ROOT), DUB_PYTHON=sys.executable, DUB_WORK_DIR=str(work),
               DUB_AGY_BIN=str(fake), DUB_QA_MODEL=model,
               PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")

    def command(*args):
        return subprocess.check_output([exe, *args], env=env, cwd=ROOT, encoding="utf8", timeout=60).strip()

    source = base / "tập 02.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
                    "color=black:s=160x90:d=2", "-c:v", "mpeg4", source], check=True, timeout=15)
    command("voice")
    (work / ".qa-copy").write_text("standalone", encoding="utf8")
    dbfile = work / "pha-ngu.sqlite3"
    with closing(sqlite3.connect(dbfile)) as db, db:
        schema(db)
        db.execute("insert into settings values('cloud_api',?)", (json.dumps(
            dict(model=model, autonomous=True, format="agy", max_concurrent=2)),))
    job = command("prepare-locked", source)
    folder = work / job
    snapshot = read(folder / "job.json")
    require(snapshot["stage"] == "Preview" and snapshot.get("project_id") is None and
            snapshot["translation_settings"]["model"] == model, "Unexpected new job")
    snapshot["stage"] = "Translate"
    dump(folder / "job.json", snapshot)
    with closing(sqlite3.connect(dbfile)) as db, db:
        db.execute("update jobs set snapshot=? where id=?", (json.dumps(snapshot), job))
    line = dict(start_ms=100, end_ms=1000, zh="你好", gender="male")
    dump(folder / "asr.json", [line])
    dump(folder / "subtitles.json", {"lines": [line]})
    frame = folder / "vision-frames" / vision_speakers.frame_name(line)
    frame.parent.mkdir()
    from PIL import Image
    Image.new("RGB", (160, 90)).save(frame, format="JPEG")
    manifest = folder / "qa-input.json"
    dump(manifest, dict(job=job, model=model, source=str(source),
                        source_sha=sha(source), exe=sha(exe), cli=sha(fake), files=inventory(ROOT),
                        offline=True, payload=sha(ROOT / "qa/fake_autonomous_cli.py"),
                        asr=sha(folder / "asr.json"), ocr=sha(folder / "subtitles.json"),
                        frames=[sha(frame)], count=1, rows=[[1, 100, 1000, "你好", "", "M"]]))
    env["DUB_QA_SHA256"] = sha(manifest)
    (base / "manifest.sha256").write_text(env["DUB_QA_SHA256"], encoding="ascii")
    return folder, env


def run(base, model):
    profile = Run(base / "profiles", model)
    status = "failed"
    try:
        profile.start("prepare", None)
        folder, env = prepare(base, model)
        require(profile.end(time.perf_counter() - profile.begin, True) == "ok", "Preparation failed")
        from test_locked_check import negative_cases
        profile.start("reject-invalid", None)
        negative_cases(folder, env)
        require(profile.end(time.perf_counter() - profile.begin, True) == "ok", "Negative tests failed")
        profile.start("translate", None)
        subprocess.run([ROOT / "target/debug/qa.exe", "translate-locked", folder.name],
                       env=env, cwd=ROOT, check=True, timeout=60)
        job = read(folder / "job.json")
        require(job["stage"] == "Voice" and job["status"] == "Paused", "Wrong stop stage")
        require(read(folder / "translation.json")[0]["vi"] == "Xin chào.", "Wrong fake result")
        evidence, = (folder / "autonomous").glob("grid4-*/usage.json")
        require(read(evidence)["total_tokens"] == 30, "Wrong single-session usage")
        require(not evidence.with_name("editor.json").exists(), "Unexpected editor receipt")
        require(not (evidence.parent / "workspace/draft.tsv").exists(), "Unexpected draft")
        require(not (folder / "project-sync.json").exists(), "Unexpected sync record")
        require(profile.end(time.perf_counter() - profile.begin, True) == "ok", "Translate failed")
        status = "ok"
    finally:
        profile.close(status)
        require(not profile.error, profile.error)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gemini-helium-high")
    args = parser.parse_args()
    run(ROOT / "work" / f"offline-{time.time_ns()}", args.model)
