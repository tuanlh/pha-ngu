"""Seeds made-up history rows into the demo work database used by qa/screenshots.ps1.

Usage:
  python -I qa/screenshots_seed.py cloud <real pha-ngu.sqlite3> <demo pha-ngu.sqlite3>
  python -I qa/screenshots_seed.py history <demo pha-ngu.sqlite3>

`cloud` copies only the saved translation API settings into the demo database, because the app refuses to
start a job without them (the real run needs the API). The script clears the copied API settings after
the run and retains the isolated QA footage, jobs and logs.

It clones the one real finished job the screenshot run just produced and rewrites its names, voices,
times and description, so the history page shows a realistic list without any personal data. The cloned
rows point to files that do not exist; the screenshots never press their buttons.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time

ENTRIES = [
    # (name, status, hours ago, minutes of processing, voice, description)
    ("Phim mau - Tap 2.mp4", "Complete", 3, 9, "thien-tam-duc",
     "Tập này, nhân vật chính rời làng lên huyện bán lương thực, giữa đường gặp một thương nhân bí ẩn "
     "và nhận được lời đề nghị khiến cả nhà phải tính toán lại kế sinh nhai."),
    ("Phim mau - Tap 3.mp4", "Complete", 27, 11, "duc-tri",
     "Mùa đông đến sớm, cả thôn thiếu củi và lương thực. Nhân vật chính nghĩ ra cách tận dụng "
     "những thứ bỏ đi để dựng lò sưởi cho cả xóm, được dân làng nể phục."),
    ("Phim mau - Tap 4.mp4", "Paused", 52, 4, "quang-son", None),
]


def copy_cloud(source: str, target: str) -> None:
    row = sqlite3.connect(f"file:{source}?mode=ro", uri=True).execute(
        "SELECT value FROM settings WHERE name='cloud_api'").fetchone()
    if row is None:
        raise SystemExit("Máy này chưa lưu cấu hình dịch cloud; hãy nhập trong Cài đặt nâng cao trước.")
    db = sqlite3.connect(target)
    db.execute("CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.execute("INSERT OR REPLACE INTO settings(name,value) VALUES ('cloud_api', ?)", (row[0],))
    db.commit()


def clear_cloud(path: str) -> None:
    with sqlite3.connect(path, timeout=10) as db:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("DELETE FROM settings WHERE name='cloud_api'")
        db.commit()
        db.execute("VACUUM")
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()


def seed_history(path: str) -> None:
    db = sqlite3.connect(path, timeout=10)
    db.execute("PRAGMA busy_timeout=10000")
    row = db.execute("SELECT snapshot FROM jobs WHERE status='Complete' ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        raise SystemExit("Chưa có lần thuyết minh nào hoàn tất để làm mẫu.")
    template = json.loads(row[0])
    now = int(time.time())
    for index, (name, status, hours, minutes, voice, description) in enumerate(ENTRIES, start=1):
        job = dict(template)
        stamp, _, suffix = template["id"].partition("-")
        # Ids sort newest first, so the made-up rows get smaller timestamps than the real one.
        job["id"] = f"{int(stamp) - index * 10**14:0{len(stamp)}d}-{suffix or index}"
        base = template["source"].rsplit("\\", 1)[0]
        job["source"] = f"{base}\\{name}"
        job["output"] = f"{base}\\{name[:-4]}_thuyetminh.mp4"
        job["status"] = status
        job["checkpoint_at"] = now - hours * 3600
        job["elapsed_ms"] = minutes * 60_000 + 17_000
        job["elapsed_estimated"] = False
        job["voice"] = voice
        job.pop("male_voice", None)
        job.pop("female_voice", None)
        job["description"] = description
        if status != "Complete":
            job["stage"], job["progress"], job["message"] = "Translate", 0.4, ""
        db.execute(
            "INSERT OR REPLACE INTO jobs(id,source,output,voice,status,checkpoint_at,elapsed_ms,snapshot,project_id) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (job["id"], job["source"], job["output"], job["voice"], status, job["checkpoint_at"],
             job["elapsed_ms"], json.dumps(job, ensure_ascii=False), job.get("project_id")),
        )
    db.commit()


def seed_sync(folder, project_id):
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    import project_bible
    import project_sync
    root = Path(folder)
    job = root / "115-1"
    job.mkdir()
    original = project_bible.load(root / "projects" / project_id, project_id)
    data = dict(id=job.name, source="Tập 01 - Gặp lại cố nhân.mp4", output="Tập 01 - Thuyết minh.mp4",
                status="Complete", stage="Export", progress=1, checkpoint_at=1, project_sync_pending=True,
                message="Đã xuất video, chưa đồng bộ hồ sơ phim", full_source=True, project_id=project_id,
                episode_order=1, source_length=1, source_modified=1)
    (job / "job.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    project_sync.queue(job, original, dict(summary="Hai người bạn gặp lại nhau."), job.name,
                       "Tập 01", "auto_merge_safe", None, [])


def seed_library(folder, source, *projects):
    import subprocess
    from pathlib import Path

    root = Path(folder)
    db = sqlite3.connect(root / "pha-ngu.sqlite3")
    for index, project in enumerate(projects[:3]):
        jpeg = subprocess.run([
            "ffmpeg", "-v", "error", "-ss", str(index * 17 + 4), "-i", source,
            "-frames:v", "1", "-vf",
            "scale=640:360:force_original_aspect_ratio=increase,crop=640:360",
            "-threads", "1", "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1",
        ], check=True, capture_output=True).stdout
        if not jpeg:
            raise SystemExit("Không đọc được ảnh mẫu")
        db.execute("UPDATE projects SET cover=? WHERE id=?", (jpeg, project))
        if index == 0:
            (root.parent / "anh-bia.jpg").write_bytes(jpeg)

    for index, (project, status) in enumerate(zip(projects, ("Complete", "Complete", "Paused", "Complete")), 1):
        output = str(Path(source).with_name(f"Tap {index:02d} - Thuyet minh.mp4"))
        job_id = f"17{index:018d}-1"
        job = dict(id=job_id, source=source, output=output, status=status, stage="Export", progress=1,
                   checkpoint_at=int(time.time()), full_source=True, project_id=project, episode_order=1,
                   source_length=1, source_modified=1, voice="hai-dang", elapsed_ms=198000,
                   message="Video thuyết minh đã sẵn sàng" if status == "Complete" else "Đã lưu điểm tạm dừng")
        fixture_job = root / job_id
        fixture_job.mkdir()
        (fixture_job / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        db.execute("""INSERT INTO jobs(id,source,output,voice,status,checkpoint_at,elapsed_ms,snapshot,project_id,episode_order)
                      VALUES (?,?,?,?,?,?,?,?,?,?)""",
                   (job_id, source, output, job["voice"], status, job["checkpoint_at"], job["elapsed_ms"],
                    json.dumps(job, ensure_ascii=False), project, 1))
    db.commit()


def check_project(folder, project_id, expected_name, expected_cover, archived):
    from pathlib import Path

    root = Path(folder)
    with sqlite3.connect(root / "pha-ngu.sqlite3") as db:
        name, cover, hidden = db.execute(
            "SELECT name,cover,archived FROM projects WHERE id=?", (project_id,),
        ).fetchone()
        jobs = db.execute("SELECT COUNT(*) FROM jobs WHERE project_id=?", (project_id,)).fetchone()[0]
    assert name == expected_name, (name, expected_name)
    assert bool(cover) == bool(int(expected_cover))
    assert hidden == int(archived)
    assert jobs == 1 and (root / "projects" / project_id / "bible.json").is_file()


def seed_project_regression(folder, project_id):
    from pathlib import Path

    root = Path(folder)
    for index, status in enumerate(("Complete", "Paused"), 1):
        job_dir = root / f"200-{index}"
        job_dir.mkdir()
        job = dict(
            id=job_dir.name, project_id=project_id, episode_order=index,
            source=str(root / f"Tập 0{index}.mp4"),
            output=str(root / f"Tập 0{index} - Thuyết minh.mp4"),
            status=status, stage="Export" if index == 1 else "Translate",
            progress=1 if index == 1 else 0.5, checkpoint_at=int(time.time()),
            source_length=1, source_modified=1, full_source=True,
            message="Video thuyết minh đã sẵn sàng" if index == 1 else "Đã lưu điểm tạm dừng",
        )
        (job_dir / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf8")


def check_project_regression(folder, project_id, expected_name):
    from pathlib import Path

    root = Path(folder)
    with sqlite3.connect(root / "pha-ngu.sqlite3") as db:
        project = db.execute(
            "SELECT name,archived,use_subtitles FROM projects WHERE id=?", (project_id,)
        ).fetchone()
        jobs = db.execute(
            "SELECT status FROM jobs WHERE project_id=? ORDER BY episode_order", (project_id,)
        ).fetchall()
    assert project == (expected_name, 1, 1), project
    assert jobs == [("Complete",), ("Paused",)], jobs
    assert (root / "200-2" / "job.json").is_file()
    assert (root / "projects" / project_id / "bible.json").is_file()


if __name__ == "__main__":
    {"project-regression": lambda: seed_project_regression(*sys.argv[2:]), "check-project-regression": lambda: check_project_regression(*sys.argv[2:]), "clear-cloud": lambda: clear_cloud(sys.argv[2]), "library": lambda: seed_library(*sys.argv[2:]), "check-project": lambda: check_project(*sys.argv[2:]), "sync": lambda: seed_sync(sys.argv[2], sys.argv[3]), "cloud": lambda: copy_cloud(sys.argv[2], sys.argv[3]), "history": lambda: seed_history(sys.argv[2])}[sys.argv[1]]()
