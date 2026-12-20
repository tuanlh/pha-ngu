"""Local replay of a translated episode. No model, API key or video required."""
from pathlib import Path
import uuid

from common import read_json, write_json
import project_bible


def queue(job, original, bible, episode_id, title, policy, seen, lines):
    # Retain only the context needed to replay a merge and locate existing frames.
    record = {
        "state": "pending", "sync_id": uuid.uuid4().hex, "episode_id": episode_id,
        "original": {"project_id": original["project_id"], "revision": original["revision"],
                     "story_memory": {"rolling_summary": original["story_memory"]["rolling_summary"]}},
        "episode_title": title, "policy": policy, "bible": bible,
        "seen": seen or {}, "lines": [{"start_ms": r["start_ms"], "end_ms": r["end_ms"]}
                                     for r in lines] if seen else [],
    }
    write_json(job / "project-sync.json", record)


def retry(job, project_dir, project_id, episode_id, frames_dir=None):
    path = Path(job) / "project-sync.json"
    record = read_json(path)
    original = record["original"]
    if (original["project_id"] != project_id or record["episode_id"] != episode_id
            or not episode_id or any(c in episode_id for c in "/\\:")):
        raise ValueError("Yêu cầu đồng bộ không khớp Project hoặc tập phim.")
    if record["state"] == "synced":
        return
    if record["state"] != "pending" or not record["sync_id"]:
        raise ValueError("Trạng thái đồng bộ không hợp lệ.")
    project_bible.commit_episode(
        project_dir, original, record["bible"], sync_id=record["sync_id"],
        episode_id=episode_id, episode_title=record["episode_title"], policy=record["policy"],
        seen_labels={int(k): v for k, v in record["seen"].items()},
        frames_dir=frames_dir or Path(job) / "vision-frames", lines=record["lines"])
    write_json(path, {**record, "state": "synced"})
