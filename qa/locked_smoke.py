"""Generate a fresh two-episode QA project. No production inputs or inference."""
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


def prepare(base, model, *, accumulation=False):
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
               DUB_SERIES_DIR=str(work / "series"), DUB_AGY_BIN=str(fake), DUB_QA_MODEL=model,
               PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")

    def command(*args):
        return subprocess.check_output([exe, *args], env=env, cwd=ROOT, encoding="utf8", timeout=60).strip()

    source = base / "tập 02.mp4"
    previous = base / "01.mp4"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
                    "color=black:s=160x90:r=1:d=905" if accumulation else "color=black:s=160x90:d=2", "-c:v", "mpeg4", source], check=True, timeout=15)
    previous.write_bytes(source.read_bytes())
    pid = command("project-create", "Synthetic QA").split("project_id=")[1]
    (work / ".qa-copy").write_text(pid, encoding="utf8")
    dbfile = work / "pha-ngu.sqlite3"
    with closing(sqlite3.connect(dbfile)) as db, db:
        schema(db)
        db.execute("insert into settings values('cloud_api',?)", (json.dumps(
            dict(model=model, autonomous=True, format="agy", max_concurrent=2)),))
    job = command("prepare-locked", source, previous)
    folder = work / job
    snapshot = read(folder / "job.json")
    require(snapshot["stage"] == "Preview" and snapshot["episode_order"] == 2 and
            snapshot["translation_settings"]["model"] == model, "Unexpected new job")
    snapshot["stage"] = "Translate"
    dump(folder / "job.json", snapshot)
    with closing(sqlite3.connect(dbfile)) as db, db:
        db.execute("update jobs set snapshot=? where id=?", (json.dumps(snapshot), job))
        prior, = db.execute("select id from jobs where project_id=? and episode_order=1", (pid,)).fetchone()
    if accumulation:
        return work, pid, [work / prior, folder], env
    line = dict(start_ms=100, end_ms=1000, zh="你好", gender="male")
    dump(folder / "asr.json", [line])
    dump(folder / "subtitles.json", {"lines": [line]})
    dump(folder / "shared-bible.json", {"summary": "Offline", "characters": [], "relationships": []})
    (folder / "previous.tsv").write_text("TRUOC-1\t1\t80\t甲\t?\tChào.\n", encoding="utf8")
    frame = folder / "vision-frames" / vision_speakers.frame_name(line)
    frame.parent.mkdir()
    frame.write_bytes(b"synthetic image placeholder")
    manifest = folder / "qa-input.json"
    dump(manifest, dict(project=pid, job=job, previous_job=prior, model=model, source=str(source),
                        source_sha=sha(source), exe=sha(exe), cli=sha(fake), files=inventory(ROOT),
                        offline=True, payload=sha(ROOT / "qa/fake_autonomous_cli.py"),
                        project_bible=sha(work / "projects" / pid / "bible.json"),
                        context=sha(folder / "previous.tsv"), bible=sha(folder / "shared-bible.json"),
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
        require(read(folder / "project-sync.json")["state"] == "synced", "Project sync failed")
        require(profile.end(time.perf_counter() - profile.begin, True) == "ok", "Translate failed")
        status = "ok"
    finally:
        profile.close(status)
        require(not profile.error, profile.error)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gemini-helium-medium")
    args = parser.parse_args()
    run(ROOT / "work" / f"offline-{time.time_ns()}", args.model)
