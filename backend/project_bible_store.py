"""Schema, locking and versioned persistence for Project Bible."""

import os
from pathlib import Path
import uuid
from contextlib import contextmanager

from common import read_json, write_json


SCHEMA_VERSION = 2


def empty(project_id=""):
    return {
        "schema_version": SCHEMA_VERSION,
        "revision": "",
        "project_id": project_id,
        "characters": [],
        "relationships": [],
        "glossary": [],
        "homophone_fixes": [],
        "story_memory": {"rolling_summary": "", "episode_summaries": []},
        "pending_conflicts": [],
    }


def _validate(data, project_id):
    def require(ok):
        if not ok:
            raise ValueError("Project Bible không hợp lệ hoặc sai Project. Dừng để bảo vệ dữ liệu.")

    require(isinstance(data, dict) and type(data.get("schema_version")) is int
            and data["schema_version"] == SCHEMA_VERSION)
    require(isinstance(data.get("project_id"), str) and (not project_id or data["project_id"] == project_id))
    require(isinstance(data.get("revision", ""), str))
    require(isinstance(data.get("e_history", []), list) and isinstance(data.get("e_summary", ""), str))
    receipts = data.get("sync_receipts", [])
    require(isinstance(receipts, list) and all(isinstance(r, str) for r in receipts))
    memory = data.get("story_memory")
    require(isinstance(memory, dict) and isinstance(memory.get("rolling_summary"), str))
    for section, fields in (
        ("characters", "id zh"), ("relationships", "id char_a_id char_b_id"),
        ("glossary", "zh"), ("homophone_fixes", "wrong right"),
        ("pending_conflicts", "id kind target_label old_value new_value"),
        ("episode_summaries", "episode_id title summary"),
    ):
        rows = (memory if section == "episode_summaries" else data).get(section)
        require(isinstance(rows, list))
        for row in rows:
            require(isinstance(row, dict) and all(isinstance(row.get(k), str) for k in fields.split()))
            require(isinstance(row.get("locked", False), bool))
            for k in ("vi", "gender", "role", "notes", "meaning", "episode_id", "visual_description",
                      "tier", "faction", "first_episode", "last_episode", "relation_type"):
                require(isinstance(row.get(k, ""), str))
            for k in ("aliases", "titles", "evidence_episodes"):
                require(isinstance(row.get(k, []), list) and all(isinstance(x, str) for x in row.get(k, [])))
    for ch in data["characters"]:
        portraits = ch.get("portraits", [])
        require(isinstance(portraits, list) and all(isinstance(p, dict) and isinstance(p.get("path"), str)
                                                   for p in portraits))
        for portrait in portraits:
            require(type(portrait.get("timestamp_ms", 0)) is int and portrait.get("timestamp_ms", 0) >= 0)
            require(all(isinstance(portrait.get(k, ""), str) for k in ("episode_id", "source")))
    for rel in data["relationships"]:
        require(rel.get("hierarchy", "equal") in ("a_above_b", "equal", "b_above_a"))
        for direction in ("a_to_b", "b_to_a"):
            terms = rel.get(direction, {})
            require(isinstance(terms, dict) and all(isinstance(terms.get(k, ""), str)
                                                   for k in ("self_vi", "other_vi")))
    for term in data["glossary"]:
        require(isinstance(term.get("proper", False), bool))
    for fix in data["homophone_fixes"] + data["pending_conflicts"]:
        require(type(fix.get("count", 0)) is int and fix.get("count", 0) >= 0)


def load(project_dir, project_id=""):
    try:
        data = read_json(Path(project_dir) / "bible.json")
    except FileNotFoundError:
        return empty(project_id)
    _validate(data, project_id)
    data["revision"] = data.get("revision") or "legacy"
    return data


@contextmanager
def _writer(project_dir):
    pdir = Path(project_dir)
    (pdir / "portraits").mkdir(parents=True, exist_ok=True)
    (pdir / "snapshots").mkdir(parents=True, exist_ok=True)
    with (pdir / "bible.lock").open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield pdir


def _commit(pdir, current, data, *, revision=None):
    _validate(data, current["project_id"])
    if current["revision"] != data.get("revision", ""):
        raise ValueError("Project Bible đã thay đổi. Hãy mở lại Project trước khi lưu.")
    if current["revision"]:
        write_json(pdir / "snapshots" / "previous.json", current)
    updated = dict(data, revision=revision or uuid.uuid4().hex)
    write_json(pdir / "bible.json", updated)
    data["revision"] = updated["revision"]


def save(project_dir, data):
    with _writer(project_dir) as pdir:
        current = load(pdir, data["project_id"])
        _commit(pdir, current, data)


def commit_episode(project_dir, original, episode_bible, sync_id=None, commit_token=None, **kwargs):
    from project_bible import merge_episode

    with _writer(project_dir) as pdir:
        current = load(pdir, original["project_id"])
        if sync_id and sync_id in current.get("sync_receipts", []):
            return
        if original["revision"] and not current["revision"]:
            raise ValueError("Project Bible đã mất phiên bản đang dùng.")
        if current["revision"] != original["revision"]:
            # Never automatically replace edits made while the cloud request ran.
            kwargs["policy"] = "ask_before_overwrite"
        save_snapshot(pdir, kwargs["episode_id"], current)
        if "e_sections" in episode_bible:
            from autonomous_bible import merge
            updated = merge(current, episode_bible["e_sections"], kwargs["episode_id"],
                            kwargs["episode_title"], kwargs["policy"])
            if current["revision"] != original["revision"]:
                updated["e_summary"] = current.get("e_summary", "")
        else:
            updated = merge_episode(current, episode_bible, project_dir=pdir, **kwargs)
        # A user can edit the overview while the worker is waiting on the API.
        # Keep that text, while still appending the episode to the timeline.
        overview = current["story_memory"]["rolling_summary"]
        if overview != original["story_memory"]["rolling_summary"]:
            updated["story_memory"]["rolling_summary"] = overview
        if sync_id:
            updated["sync_receipts"] = [*current.get("sync_receipts", []), sync_id]
        _commit(pdir, current, updated, revision=commit_token)


def save_snapshot(project_dir, episode_id, data):
    if not episode_id:
        return
    pdir = Path(project_dir) / "snapshots"
    pdir.mkdir(parents=True, exist_ok=True)
    write_json(pdir / f"{episode_id}.json", data)
