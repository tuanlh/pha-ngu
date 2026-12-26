"""Local replay of a translated episode. No model, API key or video required."""
from pathlib import Path
import uuid

from common import read_json, write_json
import project_bible
from cloud_checkpoint import _hash


def queue(job, original, bible, episode_id, title, policy, seen, lines, *, translated=None):
    # Retain only the context needed to replay a merge and locate existing frames.
    record = {
        "state": "pending", "sync_id": uuid.uuid4().hex, "episode_id": episode_id,
        "original": {"project_id": original["project_id"], "revision": original["revision"],
                     "story_memory": {"rolling_summary": original["story_memory"]["rolling_summary"]}},
        "episode_title": title, "policy": policy, "bible": bible,
        "seen": seen or {}, "lines": [{"start_ms": r["start_ms"], "end_ms": r["end_ms"]}
                                     for r in lines] if seen else [],
    }
    if translated is not None:
        record["prior_hash"] = _hash(original)
        record["translation_hash"] = _hash(translated)
        record["sync_id"] = _hash([original["project_id"], episode_id, bible])
        # A preassigned revision makes a lost acknowledgement distinguishable
        # from any later manual edit, even before the local journal is synced.
        record["commit_token"] = uuid.uuid4().hex
        record["digest"] = _hash(record)
    path = job / "project-sync.json"
    if translated is not None and path.is_file():
        old = read_json(path)
        if (old.get("state") in ("pending", "synced") and old.get("sync_id") == record["sync_id"]
                and old.get("policy") == policy
                and old.get("prior_hash") == record["prior_hash"]
                and old.get("translation_hash") == record["translation_hash"]):
            return
    write_json(path, record)


def retry(job, project_dir, project_id, episode_id, frames_dir=None, *, current_policy=None):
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
    options = {}
    if "e_sections" in record["bible"] or "translation_hash" in record:
        from autonomous_bible import require, validate
        from autonomous_translate import sections
        from agy_autonomous import check_stop
        check_stop(Path(job) / "autonomous")
        require(Path(project_dir).resolve().name == project_id and Path(job).resolve().name == episode_id)
        require(record.get("digest") == _hash({k: v for k, v in record.items() if k != "digest"}))
        if current_policy is not None and current_policy != record["policy"]:
            record["policy"] = "strict_lock"
        options["commit_token"] = record["commit_token"]
        rows = read_json(Path(job) / "translation.json")
        require(_hash(rows) == record["translation_hash"])
        updates = record["bible"]["e_sections"]
        legacy = not any(x.get("agent_led") for x in updates)
        for (start, part), section in zip(sections(rows, legacy=legacy), updates, strict=True):
            require(section["start"] == start)
            held = validate(section["delta"], part, section["summary"], translated=None if legacy else part,
                            vision=not legacy and bool(section.get("unverified")))
            require(held == section.get("unverified", {}))
    project_bible.commit_episode(
        project_dir, original, record["bible"], sync_id=record["sync_id"],
        episode_id=episode_id, episode_title=record["episode_title"], policy=record["policy"],
        seen_labels={int(k): v for k, v in record["seen"].items()},
        frames_dir=frames_dir or Path(job) / "vision-frames", lines=record["lines"], **options)
    write_json(path, {**record, "state": "synced"})


def prior_on_resume(job, project_dir, current):
    """A completed job may restart Translate after its own commit. Never rewind later edits."""
    path = job / "project-sync.json"
    if not path.is_file():
        return current
    record = read_json(path)
    if (record.get("state") not in ("pending", "synced") or record.get("commit_token") != current["revision"]
            or record.get("episode_id") != job.name or record.get("sync_id") not in current.get("sync_receipts", [])
            or record["original"]["project_id"] != current["project_id"]):
        return current
    snapshot = Path(project_dir) / "snapshots" / (job.name + ".json")
    if not snapshot.is_file():
        return current
    old = read_json(snapshot)
    if (_hash(old) != record.get("prior_hash") or old["revision"] != record["original"]["revision"]
            or old["project_id"] != current["project_id"]):
        return current
    return old
