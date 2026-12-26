"""Run normal Rust resume twice, using synthetic Project data and a fake CLI."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time

from locked_check import ROOT, fake_command, read, require
from locked_smoke import dump, prepare
from telemetry import Run


def run():
    base = Path(tempfile.mkdtemp(prefix="offline-bible-", dir=ROOT / "work"))
    timer = Run(base / "profiles", "bible")
    status = "failed"
    try:
        timer.start("prepare", None)
        work, pid, jobs, env = prepare(base, "gemini-helium-medium", accumulation=True)
        env.update(DUB_QA_THROUGH_STAGE="3", DUB_CLOUD_VISION="0")
        bible = work / "projects" / pid / "bible.json"
        require(not read(bible)["characters"], "Expected empty synthetic Project")
        require(timer.end(time.perf_counter()-timer.begin, True) == "ok", "Preparation failed")
        for number, folder in enumerate(jobs):
            timer.start(f"job-{number+1}", None)
            job = read(folder / "job.json")
            job["grid4_translation"] = False  # Replay the original E contract.
            job["stage"] = "Translate"
            dump(folder / "job.json", job)
            with closing(sqlite3.connect(work / "pha-ngu.sqlite3")) as db, db:
                db.execute("update jobs set snapshot=? where id=?", (json.dumps(job), folder.name))
                db.execute("update projects set notes=? where id=?", ("Synthetic note", pid))
            lines = [dict(start_ms=100, end_ms=1000, zh="林河来了" if not number else "你好", gender="male")]
            if not number:
                lines.append(dict(start_ms=901000, end_ms=902000, zh="再见", gender="male"))
            dump(folder / "asr.json", lines)
            dump(folder / "subtitles.json", {"lines": lines})
            require(Path(env["DUB_AGY_BIN"]).read_bytes() == fake_command(), "Expected fake CLI")
            subprocess.run([ROOT / "target/debug/qa.exe", "resume", folder.name],
                           env=env, cwd=ROOT, check=True, timeout=60)
            saved = read(folder / "job.json")
            require(saved["stage"] == "Voice" and saved["status"] == "Paused", "Wrong stage")
            require(read(folder / "project-sync.json")["state"] == "synced", "Pending Project")
            books = sorted((folder / "autonomous").glob("*/workspace/Bible.json"))
            require(len(books) == 1, "Unexpected session count")
            cast = read(books[0])["characters"]
            require(cast[0]["vi"] == "Lâm Hà" if number else not cast, "Unexpected prior cast")
            require(read(books[0])["notes"] == "Synthetic note", "Project notes lost")
            require(len(read(bible)["characters"]) == 1 and len(read(bible)["e_history"]) == 1+number,
                    "Wrong persisted Project")
            require(timer.end(time.perf_counter()-timer.begin, True) == "ok", "Job failed")
        status = "ok"
    finally:
        timer.close(status)
        require(not timer.error, timer.error)


if __name__ == "__main__":
    run()
