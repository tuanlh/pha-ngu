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


def seed_workspace_demo(folder, project_id):
    import subprocess
    from pathlib import Path

    root = Path(folder)
    proj_dir = root / "projects" / project_id
    portraits_dir = proj_dir / "portraits"
    portraits_dir.mkdir(parents=True, exist_ok=True)

    # Generate clean gradient portrait placeholders (no personal/real-film data).
    portrait_specs = [
        ("luc-thanh-van.jpg", "0x1d4e89", "0x0f2544"),
        ("to-man-nghi.jpg", "0x6d3b7d", "0x241734"),
        ("huyen-minh.jpg", "0x8a5a19", "0x2f1e0a"),
        ("thach-nha.jpg", "0x2b6e5f", "0x102a25"),
    ]
    for filename, c1, c2 in portrait_specs:
        out_path = portraits_dir / filename
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i",
                f"color=c={c1}:s=640x360:d=1,drawbox=x=0:y=200:w=640:h=160:color={c2}@0.85:t=fill,"
                f"drawbox=x=245:y=70:w=150:h=150:color=white@0.12:t=fill",
                "-frames:v", "1", "-c:v", "mjpeg", "-q:v", "3", str(out_path),
            ],
            check=True,
        )

    bible_path = proj_dir / "bible.json"
    bible = json.loads(bible_path.read_text(encoding="utf-8"))
    bible["characters"] = [
        {
            "id": "char-luc-thanh-van",
            "zh": "陆青云",
            "vi": "Lục Thanh Vân",
            "aliases": ["Thanh Vân", "Lục sư huynh"],
            "gender": "male",
            "faction": "Thanh Vân Tông",
            "tier": "Trúc Cơ kỳ",
            "role": "Đệ tử nội môn, người giữ ngọc giản cổ",
            "visual_description": "Thanh niên áo xanh lam, tóc buộc cao, mang kiếm gỗ đào bên hông.",
            "portraits": [{"path": "portraits/luc-thanh-van.jpg", "episode_id": "Tập 01", "timestamp_ms": 42000, "source": "vision"}],
            "first_episode": "Tập 01",
            "last_episode": "Tập 02",
            "locked": True,
            "notes": "Luôn xưng vãn bối trước trưởng lão, xưng huynh với Thạch Nha.",
        },
        {
            "id": "char-to-man-nghi",
            "zh": "苏曼仪",
            "vi": "Tô Mạn Nghi",
            "aliases": ["Tô cô nương"],
            "gender": "female",
            "faction": "Linh Hồ Cốc",
            "tier": "Trúc Cơ hậu kỳ",
            "role": "Truyền nhân Linh Hồ Cốc",
            "visual_description": "Nữ tử áo tím nhạt, trâm ngọc hồ ly.",
            "portraits": [{"path": "portraits/to-man-nghi.jpg", "episode_id": "Tập 01", "timestamp_ms": 115000, "source": "vision"}],
            "first_episode": "Tập 01",
            "last_episode": "Tập 02",
            "locked": True,
            "notes": "Giữ thái độ dè chừng khi nhắc tới bí cảnh phía bắc.",
        },
        {
            "id": "char-huyen-minh",
            "zh": "玄冥长老",
            "vi": "Huyền Minh Trưởng Lão",
            "aliases": ["Huyền Minh", "Trưởng lão"],
            "gender": "male",
            "faction": "Thanh Vân Tông",
            "tier": "Kim Đan kỳ",
            "role": "Trưởng lão chấp pháp",
            "visual_description": "Lão giả râu bạc, trường bào xám viền vàng.",
            "portraits": [{"path": "portraits/huyen-minh.jpg", "episode_id": "Tập 01", "timestamp_ms": 180000, "source": "vision"}],
            "first_episode": "Tập 01",
            "last_episode": "Tập 02",
            "locked": False,
            "notes": "Trên bậc với toàn bộ đệ tử nội môn.",
        },
        {
            "id": "char-thach-nha",
            "zh": "石牙",
            "vi": "Thạch Nha",
            "aliases": ["Tiểu Thạch"],
            "gender": "male",
            "faction": "Sơn Bộ",
            "tier": "Luyện Khí kỳ",
            "role": "Thợ săn dẫn đường",
            "visual_description": "Chàng trai vóc đậm, khoác áo da thú nâu.",
            "portraits": [{"path": "portraits/thach-nha.jpg", "episode_id": "Tập 02", "timestamp_ms": 64000, "source": "vision"}],
            "first_episode": "Tập 02",
            "last_episode": "Tập 02",
            "locked": False,
            "notes": "Thông thạo địa hình vùng đầm lầy cổ.",
        },
    ]
    bible["relationships"] = [
        {
            "id": "rel-1",
            "char_a_id": "char-luc-thanh-van",
            "char_b_id": "char-huyen-minh",
            "relation_type": "Sư đồ / Trưởng lão",
            "hierarchy": "b_above_a",
            "a_to_b": {"self_vi": "vãn bối", "other_vi": "trưởng lão"},
            "b_to_a": {"self_vi": "ta", "other_vi": "ngươi"},
            "locked": True,
            "evidence_episodes": ["Tập 01", "Tập 02"],
        },
        {
            "id": "rel-2",
            "char_a_id": "char-luc-thanh-van",
            "char_b_id": "char-to-man-nghi",
            "relation_type": "Đồng đạo kết giao",
            "hierarchy": "equal",
            "a_to_b": {"self_vi": "tại hạ", "other_vi": "Tô cô nương"},
            "b_to_a": {"self_vi": "tiểu nữ", "other_vi": "Lục công tử"},
            "locked": False,
            "evidence_episodes": ["Tập 01"],
        },
        {
            "id": "rel-3",
            "char_a_id": "char-luc-thanh-van",
            "char_b_id": "char-thach-nha",
            "relation_type": "Huynh đệ đồng hành",
            "hierarchy": "a_above_b",
            "a_to_b": {"self_vi": "ta", "other_vi": "Thạch Nha"},
            "b_to_a": {"self_vi": "ta", "other_vi": "Lục huynh"},
            "locked": False,
            "evidence_episodes": ["Tập 02"],
        },
    ]
    bible["glossary"] = [
        {"zh": "青云宗", "vi": "Thanh Vân Tông", "proper": True, "meaning": "Tông môn chính của Lục Thanh Vân", "locked": True},
        {"zh": "灵狐谷", "vi": "Linh Hồ Cốc", "proper": True, "meaning": "Nơi ẩn cư của gia tộc Tô Mạn Nghi", "locked": True},
        {"zh": "筑基丹", "vi": "Trúc Cơ Đan", "proper": False, "meaning": "Đan dược hỗ trợ đột phá cảnh giới", "locked": False},
        {"zh": "巫医", "vi": "Vu y", "proper": False, "meaning": "Người chữa bệnh bằng thuật cổ trong bộ lạc", "locked": True},
    ]
    bible["homophone_fixes"] = [
        {"wrong": "清云宗", "right": "青云宗", "count": 6, "locked": True, "evidence_episodes": ["Tập 01", "Tập 02"]},
        {"wrong": "屋师", "right": "巫师", "count": 4, "locked": False, "evidence_episodes": ["Tập 02"]},
    ]
    bible["story_memory"] = {
        "rolling_summary": (
            "Sau biến cố ở ngoại môn Thanh Vân Tông, Lục Thanh Vân mang theo ngọc giản cổ "
            "xuống núi điều tra dấu vết bí cảnh phía bắc. Tại đây, chàng gặp Tô Mạn Nghi "
            "của Linh Hồ Cốc và nhờ thợ săn Thạch Nha dẫn đường qua vùng đầm lầy."
        ),
        "episode_summaries": [
            {
                "episode_id": "ep-01",
                "title": "Tập 01 — Rời Thanh Vân Tông",
                "summary": "Huyền Minh Trưởng Lão giao mật lệnh cho Lục Thanh Vân đi tìm mảnh ngọc còn thiếu.",
            },
            {
                "episode_id": "ep-02",
                "title": "Tập 02 — Gặp lại ở đầm lầy cổ",
                "summary": "Lục Thanh Vân và Tô Mạn Nghi liên thủ cùng Thạch Nha vượt qua vòng vây thú yêu.",
            },
        ],
    }
    bible_path.write_text(json.dumps(bible, ensure_ascii=False, indent=2), encoding="utf-8")

    db = sqlite3.connect(root / "pha-ngu.sqlite3")
    for index, status in enumerate(("Complete", "Paused"), 1):
        job_dir = root / f"300-{index}"
        job_dir.mkdir(exist_ok=True)
        job = dict(
            id=job_dir.name, project_id=project_id, episode_order=index,
            source=str(root / f"Tập 0{index}.mp4"),
            output=str(root / f"Tập 0{index}_thuyetminh.mp4"),
            status=status, stage="Export" if index == 1 else "Translate",
            progress=1 if index == 1 else 0.55, checkpoint_at=int(time.time()),
            source_length=1, source_modified=1, full_source=True, voice="hai-dang",
            message="Video thuyết minh đã sẵn sàng" if index == 1 else "Đã lưu điểm tạm dừng",
        )
        (job_dir / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        db.execute(
            "INSERT OR REPLACE INTO jobs(id,source,output,voice,status,checkpoint_at,elapsed_ms,snapshot,project_id,episode_order) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (job["id"], job["source"], job["output"], job["voice"], status, job["checkpoint_at"], 180000, json.dumps(job, ensure_ascii=False), project_id, index),
        )
    db.commit()


if __name__ == "__main__":
    {"workspace-demo": lambda: seed_workspace_demo(*sys.argv[2:]), "project-regression": lambda: seed_project_regression(*sys.argv[2:]), "check-project-regression": lambda: check_project_regression(*sys.argv[2:]), "clear-cloud": lambda: clear_cloud(sys.argv[2]), "library": lambda: seed_library(*sys.argv[2:]), "check-project": lambda: check_project(*sys.argv[2:]), "sync": lambda: seed_sync(sys.argv[2], sys.argv[3]), "cloud": lambda: copy_cloud(sys.argv[2], sys.argv[3]), "history": lambda: seed_history(sys.argv[2])}[sys.argv[1]]()
