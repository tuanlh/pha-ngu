"""Genre translation profiles: data packages with inheritance (base → co-trang → tien-hiep …).

A profile carries genre vocabulary, title and place-type rules for naming, register rules for the
translation prompt, forbidden pronouns for post-checks, and homophone hint pairs for refine. Profiles
hold only genre conventions, never names or lines from a particular film.
"""
from dataclasses import dataclass, field
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re

import hanviet

PROFILE_DIR = Path(__file__).resolve().parent / "profiles"
PROFILE_IDS = ("base", "co-trang", "tien-hiep", "xuyen-khong", "hien-dai")
# Values accepted in DUB_TRANSLATION_PROFILE. "historical" is the value saved by jobs created before
# genre profiles existed; its label was "Tiên hiệp / Tu tiên / Cổ trang", the scope of tien-hiep.
ALIASES = {"historical": "tien-hiep", "historical-v1": "tien-hiep"}
KEYED_LISTS = {"terms": "zh", "titles": "zh", "place_types": "zh"}


@dataclass(frozen=True)
class Profile:
    id: str
    version: str
    label: str
    setting: str
    chain: tuple
    terms: tuple = ()
    titles: tuple = ()
    place_types: tuple = ()
    proper_suffixes: tuple = ()
    prompt_rules: tuple = ()
    forbidden_pronouns: tuple = ()
    confusions: tuple = ()
    markers: tuple = ()
    min_hits: int = 0
    data: dict = field(default_factory=dict, compare=False, repr=False)

    @property
    def historical(self):
        return self.setting == "historical"

    @property
    def fingerprint(self):
        blob = json.dumps(self.data, ensure_ascii=False, sort_keys=True).encode("utf-8")
        digest = hashlib.sha256(blob + hanviet.DATA_PATH.read_bytes()).hexdigest()[:12]
        return f"{self.version}:{digest}"

    def terms_in(self, text):
        """(zh, vi, note) for every profile term attested in the text and not blocked by its context rule."""
        found = []
        covered = []
        for term in sorted(self.terms, key=lambda item: -len(item["zh"])):
            zh = term["zh"]
            if zh not in text or not term.get("vi"):
                continue
            if term.get("block") and re.search(term["block"], text):
                continue
            # A longer term already matched (炼气期) covers its shorter parts (炼气).
            if any(zh in longer for longer in covered):
                continue
            covered.append(zh)
            found.append((zh, term["vi"], term.get("note", "")))
        return found

    def all_terms_in(self, text):
        """Profile terms plus the unambiguous genre terms marked universal in any profile."""
        found = self.terms_in(text)
        known = {zh for zh, _, _ in found}
        for zh, vi, note in universal_profile().terms_in(text):
            if zh not in known and not any(zh in other for other in known):
                found.append((zh, vi, note))
        return found

    def term(self, zh):
        return next((item for item in self.terms if item["zh"] == zh), None)


def _read(profile_id):
    path = PROFILE_DIR / f"{profile_id}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _merge(parent, child):
    merged = dict(parent)
    for key, value in child.items():
        if key in KEYED_LISTS and isinstance(value, list):
            ident = KEYED_LISTS[key]
            items = {item[ident]: item for item in parent.get(key, [])}
            for item in value:
                items[item[ident]] = item
            merged[key] = list(items.values())
        elif isinstance(value, list) and key in ("prompt_rules", "forbidden_pronouns", "confusions", "proper_suffixes"):
            seen = list(parent.get(key, []))
            merged[key] = seen + [item for item in value if item not in seen]
        else:
            merged[key] = value
    return merged


@lru_cache(maxsize=16)
def load_profile(profile_id="base"):
    profile_id = ALIASES.get(profile_id, profile_id)
    if profile_id not in PROFILE_IDS:
        raise ValueError(f"Unknown translation profile: {profile_id}")
    chain = []
    current = profile_id
    while current:
        if current in chain:
            raise ValueError(f"Profile inheritance cycle at {current}")
        chain.append(current)
        current = _read(current).get("extends")
    data = {}
    for item in reversed(chain):
        data = _merge(data, _read(item))
    data.pop("extends", None)
    version = "+".join(f"{item}@{_read(item)['version']}" for item in chain)
    detect = data.get("detect") or {}
    return Profile(
        id=profile_id, version=version, label=data.get("label", profile_id),
        setting=data.get("setting", "general"), chain=tuple(chain),
        terms=tuple(data.get("terms", [])), titles=tuple(data.get("titles", [])),
        place_types=tuple(data.get("place_types", [])),
        proper_suffixes=tuple(data.get("proper_suffixes", [])),
        prompt_rules=tuple(data.get("prompt_rules", [])),
        forbidden_pronouns=tuple(data.get("forbidden_pronouns", [])),
        confusions=tuple(tuple(pair) for pair in data.get("confusions", [])),
        markers=tuple(detect.get("markers", [])), min_hits=int(detect.get("min_hits", 0)),
        data=data,
    )


@lru_cache(maxsize=1)
def universal_profile():
    """A pseudo-profile with the terms every profile may use (realm names, unambiguous official titles)."""
    full = load_profile("tien-hiep")
    return Profile(id="universal", version=full.version, label="", setting="general", chain=(),
                   terms=tuple(term for term in full.terms if term.get("universal")))


def detect_profile_id(text):
    """Auto mode: the most specific profile whose own genre markers are attested often enough."""
    best = "base"
    best_hits = 0
    for profile_id in ("tien-hiep", "xuyen-khong", "co-trang", "hien-dai"):
        profile = load_profile(profile_id)
        own = _read(profile_id).get("detect") or {}
        markers = own.get("markers", [])
        hits = sum(1 for marker in markers if marker in text)
        if markers and hits >= int(own.get("min_hits", 0)) and hits > best_hits:
            best, best_hits = profile.id, hits
    if best == "xuyen-khong" and not any(
            marker in text for marker in load_profile("co-trang").markers):
        return "hien-dai" if best_hits else "base"
    return best


def resolve_profile_id(requested, text=""):
    """Map the job's requested profile (auto, a profile id or the legacy alias) to a profile id."""
    requested = (requested or "auto").strip()
    if requested == "auto":
        return detect_profile_id(text)
    requested = ALIASES.get(requested, requested)
    if requested not in PROFILE_IDS:
        raise ValueError(f"Unknown translation profile: {requested}")
    return requested


def profile_for_bible(bible):
    """The profile recorded in a Film Bible, defaulting by its setting for older bibles."""
    if not bible:
        return load_profile("base")
    recorded = bible.get("profile")
    if isinstance(recorded, dict):
        recorded = recorded.get("id")
    recorded = ALIASES.get(recorded, recorded)
    if recorded in PROFILE_IDS:
        return load_profile(recorded)
    return load_profile("co-trang" if bible.get("setting") == "historical" else "base")


# ---------------------------------------------------------------------------------------------
# Naming: split titles and place types from a name, then compose Vietnamese in Vietnamese order.

def split_entity(zh, profile):
    """Return (core, titles_before, titles_after, place_type) for a Chinese name.

    titles_before / titles_after are Vietnamese strings that go before / after the core name.
    """
    core = zh.strip()
    before, after = [], []
    place = None
    titles = sorted(profile.titles, key=lambda item: -len(item["zh"]))
    changed = True
    while changed and core:
        changed = False
        for title in titles:
            if core.endswith(title["zh"]) and len(core) > len(title["zh"]):
                rest = core[:-len(title["zh"])]
                if title.get("core_max") and len(rest) > title["core_max"] and not before + after:
                    continue
                core = rest
                (before if title.get("order") == "before" else after).insert(0, title["vi"])
                changed = True
                break
    if not before and not after and len(core) >= 2:
        for item in sorted(profile.place_types, key=lambda p: -len(p["zh"])):
            if core.endswith(item["zh"]) and len(core) > len(item["zh"]):
                core, place = core[:-len(item["zh"])], item
                break
    return core, before, after, place


# Place words that are also common last characters of given names.
GIVEN_NAME_PLACE_WORDS = frozenset("山川河江海林峰泉溪湖岭石")
# One-character grades that sit in front of a title rather than being a surname.
RANK_PREFIXES = frozenset("大老小总副正二三四五六七八九")


def compose_name(zh, profile, kind="person"):
    """Deterministic Vietnamese rendering of a name, or "" when a character has no known reading."""
    core, before, after, place = split_entity(zh, profile)
    if kind == "person" and place and place["zh"] in GIVEN_NAME_PLACE_WORDS:
        # A person's given name may end in a nature word (王虎山, 李青山): it is not a mountain.
        # An administrative word (青城县, 柳溪村) still marks a place listed among the characters by mistake.
        core, place = core + place["zh"], None
    if (before or after) and core in RANK_PREFIXES:
        # 大掌柜 / 老掌柜 / 二当家: the prefix grades the title, it is not a surname (đại chưởng quầy).
        prefix = hanviet.transliterate(core).lower()
        return " ".join(part for part in [prefix] + before + after if part) if prefix else ""
    core_vi = hanviet.transliterate(core) if core else ""
    if core and not core_vi:
        return ""
    if place:
        if place.get("style") == "hanviet":
            core_vi = f"{core_vi} {place['hv']}"
        else:
            core_vi = f"{place['native']} {core_vi}"
    elif kind == "term" and not before and not after:
        if not (len(zh) >= 3 and zh[-1] in profile.proper_suffixes):
            return ""
    # Titles keep lowercase Sino-Vietnamese (Tề vương điện hạ, đội trưởng Hình).
    parts = before + ([core_vi] if core_vi else []) + after
    return " ".join(part for part in parts if part)
