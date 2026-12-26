"""Read-only checks run by qa.exe before opening the QA store."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = {
    "settings": "name value",
    "jobs": "id source output voice status checkpoint_at snapshot elapsed_ms stage_elapsed_ms project_id episode_order",
    "projects": "id name genre default_voice update_policy use_subtitles use_vision_refs notes created_at updated_at archived cover",
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def schema(db):
    require(db.execute("pragma user_version").fetchone() == (5,), "Expected SQLite user_version 5")
    for table, fields in COLUMNS.items():
        # Match v5 in src/store.rs, including keys needed by ON CONFLICT.
        integers = {"checkpoint_at", "elapsed_ms", "episode_order", "use_subtitles",
                    "use_vision_refs", "created_at", "updated_at", "archived"}
        nullable = {"elapsed_ms", "stage_elapsed_ms", "project_id", "episode_order", "cover"}
        expected = []
        for index, field in enumerate(fields.split()):
            kind = "INTEGER" if field in integers else "BLOB" if field == "cover" else "TEXT"
            expected.append((index, field, kind, int(index != 0 and field not in nullable),
                             "0" if field == "archived" else None, int(index == 0)))
        actual = db.execute(f"pragma table_info({table})").fetchall()
        require(actual == expected, f"Wrong SQLite schema for {table}")


def catalog(root):
    base = root / "assets/voices"
    voices = set()
    for row in read(base / "catalog.json"):
        sample = Path(row["sample"])
        require(sample.name == row["sample"] and sample.suffix.lower() == ".wav"
                and (base / sample).is_file(), f"Restore voice sample {sample}")
        require(row["id"] and row["id"] not in voices, "Invalid voice catalog ID")
        voices.add(row["id"])
    require("hai-dang" in voices, "Restore default narrator in catalog.json")
    return voices


def inventory(root):
    return {p.relative_to(root).as_posix(): sha(p)
            for name in ("backend", "assets") for p in (root / name).rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
            and not p.name.startswith("test_") and p.name != "bootstrap.ps1"}


def imports(root):
    if str(root / "backend") not in sys.path:
        sys.path.insert(0, str(root / "backend"))
    import autonomous_bible, agy_autonomous, autonomous_translate, cloud_translate, project_bible, vision_speakers
    for module in (autonomous_bible, agy_autonomous, autonomous_translate, cloud_translate, project_bible, vision_speakers):
        require(Path(module.__file__).resolve().parent == (root / "backend").resolve(),
                f"Unexpected import path for {module.__name__}")


def package(stage):
    files = subprocess.check_output(["git", "ls-files", "-z", "--", "backend", "assets"], cwd=ROOT)
    tracked = set(files.decode().split("\0"))
    expected = inventory(ROOT)
    require(set(expected) <= tracked, f"Untracked release inputs {set(expected) - tracked}")
    subprocess.run(["git", "diff", "--exit-code", "--quiet", "HEAD", "--", "backend", "assets"],
                   cwd=ROOT, check=True)
    actual = inventory(stage)
    require(expected == actual, "Rebuild stage from a clean checkout. Backend or assets differ")
    for name in ("pha-ngu.exe", "pha-ngu-setup.exe", "vcruntime140.dll",
                 "bin/uv.exe", "bin/ffmpeg.exe", "bin/ffprobe.exe"):
        require((stage / name).stat().st_size > 0, f"Missing package file {name}")
    catalog(stage)
    imports(stage)
    print(f"Verified {len(actual)} release inputs")


def batch_path(path):
    # Rust canonicalizes the script path before the second preflight.
    local = Path(str(path).removeprefix("\\\\?\\"))
    require(local.is_absolute() and len(local.drive) == 2 and local.samefile(path)
            and "%" not in str(local), "Use an ordinary local Windows drive path without %")
    return local


def fake_command():
    python = batch_path(Path(sys.executable))
    payload = batch_path(ROOT / "qa/fake_autonomous_cli.py")
    return f'@echo off\r\nchcp 65001 >nul\r\n"{python}" -I -B -X utf8 "{payload}" %*\r\n'.encode()


def verify(mode, value, exe):
    work = Path(os.environ["DUB_WORK_DIR"]).resolve(strict=True)
    model = os.environ["DUB_QA_MODEL"]
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", model), "Invalid model slug")
    require(work.name == "qa-locked-work" and not (work / ".started").exists(), "Expected unused QA copy")
    pid = (work / ".qa-copy").read_text(encoding="utf8")
    require(re.fullmatch(r"proj-[0-9-]+", pid), "Invalid Project ID")
    voices = catalog(ROOT)
    imports(ROOT)
    bible = work / "projects" / pid / "bible.json"
    require(read(bible)["project_id"] == pid, "Wrong Project Bible")
    with closing(sqlite3.connect((work / "pha-ngu.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        schema(db)
        require(db.execute("select default_voice from projects where id=? and archived=0 and use_subtitles=1",
                           (pid,)).fetchone() in [(v,) for v in voices], "Unknown Project or narrator")
        settings = json.loads(db.execute("select value from settings where name='cloud_api'").fetchone()[0])
        require(settings["model"] == model and settings["autonomous"] is True, "Wrong SQLite model or mode")
        if mode == "prepare-locked":
            require(Path(value).is_file() and Path(value).suffix.lower() == ".mp4", "Missing MP4")
            return
        require(re.fullmatch(r"[0-9-]+", value), "Invalid job ID")
        folder = work / value
        manifest = folder / "qa-input.json"
        require(sha(manifest) == os.environ["DUB_QA_SHA256"], "Manifest SHA-256 mismatch")
        q = read(manifest)
        job = read(folder / "job.json")
        row = db.execute("select source,snapshot from jobs where project_id=? and id=? and episode_order=2",
                         (pid, value)).fetchone()
        require(row and json.loads(row[1]) == job and job["project_id"] == q["project"] == pid
                and job["id"] == q["job"] == value and job["voice"] in voices, "Wrong SQLite job or Project")
        require(db.execute("select id from jobs where project_id=? and episode_order=1",
                           (pid,)).fetchall() == [(q["previous_job"],)], "Wrong preceding episode")
        source = Path(job["source"])
        require(source.is_absolute() and source.samefile(row[0]) and source.samefile(q["source"])
                and sha(source) == q["source_sha"], "Wrong source path or digest")
        require(job["translation_settings"]["model"] == q["model"] == model and
                job["translation_settings"]["autonomous"] is True, "Wrong job model")
        require(sha(exe) == q["exe"] and inventory(ROOT) == q["files"], "Rebuild QA code and assets")
        require(sha(Path(os.environ["DUB_AGY_BIN"])) == q["cli"], "Unexpected CLI")
        if q.get("offline"):
            fake = Path(os.environ["DUB_AGY_BIN"])
            require(fake.samefile(work.parent / "offline.cmd") and fake.read_bytes() == fake_command(),
                    "Unexpected offline wrapper")
            require(sha(ROOT / "qa/fake_autonomous_cli.py") == q["payload"], "Wrong fake CLI payload")
        else:
            require((folder / "preflight-ok").is_file(), "Missing live model preflight receipt")
        for key, path in (("project_bible", bible), ("context", folder / "previous.tsv"),
                          ("bible", folder / "shared-bible.json"), ("asr", folder / "asr.json"),
                          ("ocr", folder / "subtitles.json")):
            require(sha(path) == q[key], f"Wrong hash for {key}")
        require((folder / "previous.tsv").read_text(encoding="utf8").strip(), "Missing previous context")
        import cloud_translate as ct
        lines = read(folder / "asr.json")
        rows = [[i, line["start_ms"], line["end_ms"], ct.mandarin(line), ct.heard(line), ct.voice(line)]
                for i, line in enumerate(lines, 1)]
        require(rows == q["rows"] and len(rows) == q["count"] > 0 and
                all(0 <= r[1] < r[2] for r in rows), "Wrong IDs or timestamps")
        require([sha(folder / "vision-frames" / ct.vision_speakers.frame_name(line)) for line in lines]
                == q["frames"], "Wrong frame hashes")


if __name__ == "__main__":
    try:
        if sys.argv[1] == "package":
            package(Path(sys.argv[2]).resolve())
        else:
            verify(sys.argv[1], sys.argv[2], Path(sys.argv[3]))
    except Exception as exc:
        sys.exit(f"QA preflight: {exc}. Restore tracked inputs, install backend/requirements-ci.txt "
                 "and rerun qa/locked_smoke.py in a new workspace.")
