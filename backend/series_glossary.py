"""Names and terms shared by every episode of one series.

A name settled in one episode (by the Hán-Việt table, a user edit or an earlier episode) is reused in
later episodes so the same character keeps one Vietnamese name across the series. Priority when the
layers disagree: user override > series > this film's bible > genre profile.
"""
import hashlib
import os
from pathlib import Path
import re
import time
import unicodedata

from common import ROOT, read_json, write_json

EPISODE_TAGS = re.compile(
    r"(?:\b(?:phần|tập|mùa|part|season|episode|ep)\s*\d+\b|第\s*[\d一二三四五六七八九十百]+\s*[集季部话]"
    r"|\b\d{3,4}p\b|\b\d+\s*min\b|\bs\d+e\d+\b|\bp\d+\s*t\d+\b)",
    re.IGNORECASE,
)
SHAREABLE_SOURCES = frozenset({"hanviet", "series", "user"})
MIN_ATTESTATIONS = 2


def series_key(title):
    """Normalize a file title to the part that stays the same across episodes."""
    text = unicodedata.normalize("NFC", title or "").casefold()
    text = re.sub(r"\.[a-z0-9]{2,4}$", "", text)
    text = re.sub(r"[\[\(（【].*?[\]\)）】]", " ", text)
    text = re.sub(r"[_|]+", " ", text)
    text = EPISODE_TAGS.sub(" ", text)
    parts = [part.strip(" -–—:,.") for part in re.split(r"\s+[-–—]\s+", text)]
    text = " - ".join(part for part in parts if part)
    return " ".join(text.split())


def series_dir():
    configured = os.environ.get("DUB_SERIES_DIR")
    return Path(configured) if configured else ROOT / "work" / "series"


def _path(key, suffix=""):
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    return series_dir() / f"{digest}{suffix}.json"


def load(key):
    """Entries for a series: {zh: {"vi", "group", "source", "episodes"}} with user overrides applied."""
    if not key:
        return {}
    try:
        entries = dict(read_json(_path(key)).get("entries") or {})
    except (OSError, ValueError, AttributeError):
        entries = {}
    try:
        overrides = read_json(_path(key, ".overrides"))
    except (OSError, ValueError):
        overrides = {}
    for zh, vi in (overrides or {}).items():
        if isinstance(vi, str) and vi.strip():
            entries[zh] = {**entries.get(zh, {}), "vi": vi.strip(), "source": "user"}
    return entries


def apply(bible, entries, text):
    """Fill or replace bible names from the series layer; add series names attested in this film."""
    if not bible or not entries:
        return bible
    updated = dict(bible)
    seen = set()
    for group in ("characters", "glossary"):
        items = []
        for item in bible.get(group) or []:
            zh = str(item.get("zh", "")).strip()
            entry = entries.get(zh)
            seen.add(zh)
            # A user entry wins everywhere; an automatic one never replaces the user's or the genre profile's wording.
            if entry and entry.get("vi") and (entry.get("source") == "user" or item.get("vi_source") not in ("user", "profile")):
                item = {**item, "vi": entry["vi"], "vi_source": "user" if entry.get("source") == "user" else "series"}
            items.append(item)
        updated[group] = items
    for zh, entry in entries.items():
        if zh in seen or not entry.get("vi") or text.count(zh) < 1:
            continue
        group = entry.get("group") if entry.get("group") in ("characters", "glossary") else "glossary"
        updated[group] = list(updated.get(group) or []) + [
            {"zh": zh, "vi": entry["vi"], "vi_source": "user" if entry.get("source") == "user" else "series"}
        ]
    return updated


def record(key, bible, text, episode=""):
    """Save settled names of this film back to the series (deterministic or user-approved only)."""
    if not key or not bible:
        return {}
    entries = load(key)
    changed = False
    for group in ("characters", "glossary"):
        for item in bible.get(group) or []:
            zh, vi = str(item.get("zh", "")).strip(), str(item.get("vi", "")).strip()
            if not zh or not vi or item.get("vi_source") not in SHAREABLE_SOURCES:
                continue
            if text.count(zh) < MIN_ATTESTATIONS or entries.get(zh, {}).get("source") == "user":
                continue
            entry = entries.get(zh) or {"vi": vi, "group": group, "source": "auto", "episodes": []}
            if entry.get("vi") != vi and entry.get("source") != "auto":
                continue
            entry = {**entry, "vi": entry.get("vi") or vi, "group": group}
            if episode and episode not in entry.get("episodes", []):
                entry["episodes"] = list(entry.get("episodes", [])) + [episode]
            entries[zh] = entry
            changed = True
    if changed:
        stored = {zh: entry for zh, entry in entries.items() if entry.get("source") != "user"}
        _path(key).parent.mkdir(parents=True, exist_ok=True)
        write_json(_path(key), {"key": key, "updated": int(time.time()), "entries": stored})
    return entries
