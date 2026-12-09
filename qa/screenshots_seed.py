"""Seeds made-up history rows into the demo work database used by qa/screenshots.ps1.

Usage:
  python -I qa/screenshots_seed.py cloud <real pha-ngu.sqlite3> <demo pha-ngu.sqlite3>
  python -I qa/screenshots_seed.py history <demo pha-ngu.sqlite3>

`cloud` copies only the saved translation API settings into the demo database, because the app refuses to
start a job without them (the real run needs the API). Nothing is printed, and qa/screenshots.ps1 deletes the
demo directory afterwards. The settings tab is never captured.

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
    # (name, status, hours ago, minutes of processing, male voice, female voice, description)
    ("Phim mau - Tap 2.mp4", "Complete", 3, 9, "thien-minh", "mai-anh",
     "Tập này, nhân vật chính rời làng lên huyện bán lương thực, giữa đường gặp một thương nhân bí ẩn "
     "và nhận được lời đề nghị khiến cả nhà phải tính toán lại kế sinh nhai."),
    ("Phim mau - Tap 3.mp4", "Complete", 27, 11, "quang-son", "thuy-dung",
     "Mùa đông đến sớm, cả thôn thiếu củi và lương thực. Nhân vật chính nghĩ ra cách tận dụng "
     "những thứ bỏ đi để dựng lò sưởi cho cả xóm, được dân làng nể phục."),
    ("Phim mau - Tap 4.mp4", "Paused", 52, 4, "hai-dang", "truc-ly", None),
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


def seed_history(path: str) -> None:
    db = sqlite3.connect(path, timeout=10)
    db.execute("PRAGMA busy_timeout=10000")
    row = db.execute("SELECT snapshot FROM jobs WHERE status='Complete' ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        raise SystemExit("Chưa có lần thuyết minh nào hoàn tất để làm mẫu.")
    template = json.loads(row[0])
    now = int(time.time())
    for index, (name, status, hours, minutes, male, female, description) in enumerate(ENTRIES, start=1):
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
        job["male_voice"], job["female_voice"], job["voice"] = male, female, male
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


if __name__ == "__main__":
    {"cloud": lambda: copy_cloud(sys.argv[2], sys.argv[3]), "history": lambda: seed_history(sys.argv[2])}[sys.argv[1]]()
