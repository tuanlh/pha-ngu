"""Create isolated job fixtures for screenshots."""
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
            "INSERT OR REPLACE INTO jobs(id,source,output,voice,status,checkpoint_at,elapsed_ms,snapshot) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (job["id"], job["source"], job["output"], job["voice"], status, job["checkpoint_at"],
             job["elapsed_ms"], json.dumps(job, ensure_ascii=False)),
        )
    db.commit()



def demo(folder):
    from pathlib import Path
    root = Path(folder)
    for idx, status in enumerate(("Paused", "Complete"), 1):
        job_dir = root / f"300-{idx}"
        job_dir.mkdir(parents=True)
        title = ("Gặp lại cố nhân", "Linh Hồ Tiên Duyên · 灵狐仙缘")[idx - 1]
        job = dict(id=job_dir.name, source=str(root / f"{title}.mp4"),
                   output=str(root / f"{title} - Thuyết minh.mp4"), full_source=True,
                   source_length=1, source_modified=1, voice="hai-dang",
                   stage="Translate" if idx == 1 else "Export", status=status,
                   progress=0.4 if idx == 1 else 1.0, message="", elapsed_ms=348000,
                   checkpoint_at=int(time.time()) - (3 - idx) * 3600)
        (job_dir / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf8")


if __name__ == "__main__":
    {"demo": demo, "cloud": copy_cloud, "clear-cloud": clear_cloud, "history": seed_history}[sys.argv[1]](*sys.argv[2:])
