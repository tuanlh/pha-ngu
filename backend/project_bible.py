"""Project-wide Film Bible v2 and episode merge policy.

Priority when layers disagree: user_locked > project_settled > episode_bible > genre_profile.
Locked entries are never overwritten automatically; conflicts are routed to pending_conflicts for review.
"""

import time

from project_bible_store import commit_episode, empty, load, save, save_snapshot
from project_portraits import (_extract_portraits, add_confirmed_reference_cast, build_reference_sheet,
                               reference_portraits, refresh_project_portraits)
import hanviet


def _slug_id(prefix, zh, existing_ids):
    code = "_".join(f"{ord(ch):x}" for ch in (zh or "")[:8]) or "item"
    base = f"{prefix}-{code}"
    candidate = base
    n = 2
    while candidate in existing_ids:
        candidate = f"{base}-{n}"
        n += 1
    existing_ids.add(candidate)
    return candidate


def detect_hierarchy_inversion(rel):
    """Mirror T083/T097: flag when a lower-ranked speaker uses 'ta' or calls a superior 'ngươi'."""
    def _bad(terms, who):
        if not isinstance(terms, dict):
            return None
        s = str(terms.get("self_vi") or "").lower()
        o = str(terms.get("other_vi") or "").lower()
        if any(p.strip() == "ta" for p in s.split("/")) or any(p.strip() == "ngươi" for p in o.split("/")):
            return f"Cảnh báo đảo vai vế ({who}): '{terms.get('self_vi', '')}' / '{terms.get('other_vi', '')}'"
        return None

    h = rel.get("hierarchy") or "equal"
    if h == "a_above_b":
        return _bad(rel.get("b_to_a"), "B->A")
    if h == "b_above_a":
        return _bad(rel.get("a_to_b"), "A->B")
    return None


def _zh_by_id(project_bible):
    return {c.get("id"): str(c.get("zh") or "").strip() for c in project_bible.get("characters") or [] if c.get("id")}


def locked_addresses(book):
    """Return unambiguous directed address pairs explicitly locked by the owner."""
    names = _zh_by_id(book)
    result = {}
    for rel in book.get("relationships") or []:
        if not rel.get("locked"):
            continue
        a, b = (names.get(rel.get(k)) for k in ("char_a_id", "char_b_id"))
        if not a or not b or a == b:
            continue
        for key, direction in ((f"{a}>{b}", "a_to_b"), (f"{b}>{a}", "b_to_a")):
            terms = rel.get(direction) or {}
            pair = tuple(str(terms.get(k) or "").strip() for k in ("self_vi", "other_vi"))
            if all(t and t.replace(" ", "").isalpha() for t in pair):
                result[key] = pair if result.get(key, pair) == pair else None
    return result


def to_translation_prior(project_bible, transcript_text="", confirmed_references=()):
    """Convert Project Bible v2 into (prior_bible_for_cloud, locked_overrides).

    Includes locked, attested, and reference-confirmed characters plus the core cast.
    """
    id_to_zh = _zh_by_id(project_bible)
    chars_out = []
    locked_names = {}
    kept_zh = set()
    for ch in project_bible.get("characters") or []:
        zh = str(ch.get("zh") or "").strip()
        if not zh:
            continue
        aliases = [str(a).strip() for a in (ch.get("aliases") or []) if str(a).strip()]
        attested = zh in transcript_text or any(a in transcript_text for a in aliases)
        if ch.get("locked") or attested or zh in confirmed_references or len(chars_out) < 12:
            item = {
                "zh": zh,
                "vi": str(ch.get("vi") or "").strip(),
                "gender": str(ch.get("gender") or ""),
                "role": str(ch.get("role") or ""),
            }
            if aliases:
                item["aliases"] = aliases
            if ch.get("visual_description"):
                item["visual_description"] = str(ch["visual_description"])
            if ch.get("portraits"):
                item["portraits"] = list(ch["portraits"])
            if ch.get("locked"):
                item["vi_source"] = "user"
                if item["vi"]:
                    locked_names[zh] = item["vi"]
            chars_out.append(item)
            kept_zh.add(zh)

    rels_out = []
    for rel in project_bible.get("relationships") or []:
        za = id_to_zh.get(rel.get("char_a_id"), "")
        zb = id_to_zh.get(rel.get("char_b_id"), "")
        if not za or not zb:
            continue
        if rel.get("locked") or (za in kept_zh and zb in kept_zh):
            a_to_b = rel.get("a_to_b") or {}
            b_to_a = rel.get("b_to_a") or {}
            if a_to_b.get("self_vi") or a_to_b.get("other_vi"):
                rels_out.append({
                    "pair": f"{za} → {zb}",
                    "self_vi": str(a_to_b.get("self_vi") or ""),
                    "other_vi": str(a_to_b.get("other_vi") or ""),
                })
            if b_to_a.get("self_vi") or b_to_a.get("other_vi"):
                rels_out.append({
                    "pair": f"{zb} → {za}",
                    "self_vi": str(b_to_a.get("self_vi") or ""),
                    "other_vi": str(b_to_a.get("other_vi") or ""),
                })

    gloss_out = []
    for g in project_bible.get("glossary") or []:
        zh = str(g.get("zh") or "").strip()
        if not zh:
            continue
        item = {
            "zh": zh,
            "vi": str(g.get("vi") or "").strip(),
            "proper": bool(g.get("proper")),
            "meaning": str(g.get("meaning") or ""),
        }
        if g.get("locked"):
            item["vi_source"] = "user"
            if item["vi"]:
                locked_names[zh] = item["vi"]
        gloss_out.append(item)

    fixes_out = [
        {"wrong": str(f.get("wrong") or ""), "right": str(f.get("right") or "")}
        for f in project_bible.get("homophone_fixes") or []
        if f.get("wrong") and f.get("right")
    ]

    summary = str((project_bible.get("story_memory") or {}).get("rolling_summary") or "").strip()
    prior = {
        "summary": summary,
        "characters": chars_out,
        "glossary": gloss_out,
        "relationships": rels_out,
        "homophone_fixes": fixes_out,
    }
    return prior, locked_names


def enforce_locked_names(bible, locked_names):
    """Ensure user-locked Project Bible names/terms always win over episode auto-naming."""
    if not bible or not locked_names:
        return bible
    out = dict(bible)
    for group in ("characters", "glossary"):
        items = []
        for item in bible.get(group) or []:
            zh = str(item.get("zh") or "").strip()
            if zh in locked_names:
                item = {**item, "vi": locked_names[zh], "vi_source": "user"}
            items.append(item)
        out[group] = items
    return out


def _infer_hierarchy(rel):
    a_to_b = rel.get("a_to_b") or {}
    b_to_a = rel.get("b_to_a") or {}
    a_self = str(a_to_b.get("self_vi") or "").lower()
    b_self = str(b_to_a.get("self_vi") or "").lower()
    humble = ("đệ tử", "tiểu nhân", "thuộc hạ", "vãn bối", "con", "cháu", "hạ quan", "dân nữ")
    lordly = ("ta", "vi sư", "bổn tọa", "lão phu", "bản quan", "bản tướng")
    a_humble = any(h in a_self for h in humble)
    b_humble = any(h in b_self for h in humble)
    a_lord = any(l == p.strip() for l in lordly for p in a_self.split("/"))
    b_lord = any(l == p.strip() for l in lordly for p in b_self.split("/"))
    if (a_lord and not b_lord) or (b_humble and not a_humble):
        return "a_above_b"
    if (b_lord and not a_lord) or (a_humble and not b_humble):
        return "b_above_a"
    return "equal"


def merge_episode(
    project_bible,
    episode_bible,
    episode_id="",
    episode_title="",
    policy="auto_merge_safe",
    seen_labels=None,
    frames_dir=None,
    lines=None,
    project_dir=None,
):
    """Merge an episode's finalized Film Bible into the Project Bible without clobbering locked entries."""
    out = {
        **empty(project_bible.get("project_id", "")),
        **project_bible,
        "characters": [dict(c) for c in project_bible.get("characters") or []],
        "relationships": [dict(r) for r in project_bible.get("relationships") or []],
        "glossary": [dict(g) for g in project_bible.get("glossary") or []],
        "homophone_fixes": [dict(f) for f in project_bible.get("homophone_fixes") or []],
        "story_memory": {
            "rolling_summary": str((project_bible.get("story_memory") or {}).get("rolling_summary") or ""),
            "episode_summaries": list((project_bible.get("story_memory") or {}).get("episode_summaries") or []),
        },
        "pending_conflicts": [dict(c) for c in project_bible.get("pending_conflicts") or []],
    }
    ep_label = episode_title or episode_id or "Tập mới"

    char_ids = {c.get("id") for c in out["characters"] if c.get("id")}
    char_by_zh = {str(c.get("zh") or "").strip(): c for c in out["characters"] if c.get("zh")}
    conflict_keys = {(c.get("kind"), c.get("target_label"), c.get("new_value")) for c in out["pending_conflicts"]}

    def add_conflict(kind, target_label, old_val, new_val):
        key = (kind, target_label, new_val)
        if key in conflict_keys:
            return
        conflict_keys.add(key)
        out["pending_conflicts"].append({
            "id": f"conf-{int(time.time())}-{len(out['pending_conflicts']) + 1}",
            "kind": kind,
            "target_label": target_label,
            "old_value": old_val,
            "new_value": new_val,
            "episode_id": ep_label,
        })

    # 1. Characters
    for item in episode_bible.get("characters") or []:
        zh = str(item.get("zh") or "").strip()
        if not zh:
            continue
        vi = str(item.get("vi") or "").strip()
        aliases = [str(a).strip() for a in (item.get("aliases") or []) if str(a).strip() and str(a).strip() != zh]
        if zh in char_by_zh:
            cur = char_by_zh[zh]
            cur["last_episode"] = ep_label
            merged_aliases = list(dict.fromkeys(list(cur.get("aliases") or []) + aliases))
            cur["aliases"] = merged_aliases
            if not cur.get("role") and item.get("role"):
                cur["role"] = str(item["role"])
            if not cur.get("gender") and item.get("gender"):
                cur["gender"] = str(item["gender"])
            if not cur.get("visual_description") and item.get("visual_description"):
                cur["visual_description"] = str(item["visual_description"])
            if vi and cur.get("vi") and vi != cur["vi"]:
                if cur.get("locked") or policy in ("ask_before_overwrite", "strict_lock"):
                    add_conflict("ten_nhan_vat", f"{cur['vi']} ({zh})", cur["vi"], vi)
                else:
                    cur["vi"] = vi
        else:
            cid = _slug_id("char", zh, char_ids)
            entry = {
                "id": cid,
                "zh": zh,
                "vi": vi,
                "aliases": aliases,
                "gender": str(item.get("gender") or ""),
                "faction": str(item.get("faction") or "Trung lập"),
                "tier": str(item.get("tier") or ""),
                "role": str(item.get("role") or ""),
                "visual_description": str(item.get("visual_description") or ""),
                "portraits": list(item.get("portraits") or []),
                "first_episode": ep_label,
                "last_episode": ep_label,
                "locked": False,
                "notes": "",
            }
            out["characters"].append(entry)
            char_by_zh[zh] = entry

    # 2. Relationships (supports both cloud_translate's {"pair": "A → B", "self_vi", "other_vi"}
    #    and structured {"a", "b", "a_to_b", "b_to_a"} shapes)
    rel_ids = {r.get("id") for r in out["relationships"] if r.get("id")}
    rel_by_pair = {(r.get("char_a_id"), r.get("char_b_id")): r for r in out["relationships"]}

    ep_gloss_vi = {
        str(g.get("zh") or "").strip(): str(g.get("vi") or "").strip()
        for g in (episode_bible.get("glossary") or [])
        if g.get("zh") and g.get("vi")
    }
    proj_gloss_vi = {
        str(g.get("zh") or "").strip(): str(g.get("vi") or "").strip()
        for g in out["glossary"]
        if g.get("zh") and g.get("vi")
    }

    GENERIC_PRONOUNS = frozenset({
        "ta", "ngươi", "các ngươi", "tôi", "mình", "tao", "mày", "hắn", "nàng", "y",
        "huynh", "đệ", "muội", "tỷ", "ca", "anh", "em", "con", "cháu", "vãn bối",
        "tiểu nhân", "thuộc hạ", "đệ tử", "lão phu", "bổn tọa", "ngài", "ông", "bà",
    })

    def _cap_role(text):
        clean = str(text or "").split("/", 1)[0].strip()
        if not clean or clean.lower() in GENERIC_PRONOUNS:
            return ""
        return " ".join(w[:1].upper() + w[1:] for w in clean.split())

    def _ensure_char(zh_name, fallback_vi=""):
        if zh_name in char_by_zh:
            return char_by_zh[zh_name]
        hv_name = hanviet.transliterate(zh_name, name=True, capitalize=True).strip()
        vi_name = ep_gloss_vi.get(zh_name) or proj_gloss_vi.get(zh_name) or _cap_role(fallback_vi) or hv_name or zh_name
        cid = _slug_id("char", zh_name, char_ids)
        entry = {
            "id": cid,
            "zh": zh_name,
            "vi": vi_name,
            "aliases": [],
            "gender": "",
            "faction": "Trung lập",
            "tier": "",
            "role": "Vai phụ / Xưng hô",
            "visual_description": "",
            "portraits": [],
            "first_episode": ep_label,
            "last_episode": ep_label,
            "locked": False,
            "notes": "",
        }
        out["characters"].append(entry)
        char_by_zh[zh_name] = entry
        return entry

    grouped_pairs = {}
    for rel in episode_bible.get("relationships") or []:
        if "pair" in rel and ("→" in str(rel["pair"]) or "->" in str(rel["pair"])):
            raw_pair = str(rel["pair"]).replace("->", "→")
            parts = [p.strip() for p in raw_pair.split("→", 1)]
            if len(parts) != 2 or not parts[0] or not parts[1] or parts[0] == parts[1]:
                continue
            za, zb = parts
            canon = tuple(sorted((za, zb)))
            bucket = grouped_pairs.setdefault(canon, {"a": canon[0], "b": canon[1], "relation": "Xưng hô", "a_to_b": {}, "b_to_a": {}})
            terms = {"self_vi": str(rel.get("self_vi") or ""), "other_vi": str(rel.get("other_vi") or "")}
            if za == canon[0]:
                bucket["a_to_b"] = terms
            else:
                bucket["b_to_a"] = terms
        else:
            za = str(rel.get("a") or "").strip()
            zb = str(rel.get("b") or "").strip()
            if not za or not zb or za == zb:
                continue
            canon = tuple(sorted((za, zb)))
            if za == canon[0]:
                grouped_pairs[canon] = {
                    "a": za,
                    "b": zb,
                    "relation": str(rel.get("relation") or "Liên quan"),
                    "a_to_b": dict(rel.get("a_to_b") or {}),
                    "b_to_a": dict(rel.get("b_to_a") or {}),
                }
            else:
                grouped_pairs[canon] = {
                    "a": zb,
                    "b": za,
                    "relation": str(rel.get("relation") or "Liên quan"),
                    "a_to_b": dict(rel.get("b_to_a") or {}),
                    "b_to_a": dict(rel.get("a_to_b") or {}),
                }

    for rel in grouped_pairs.values():
        a_fallback = (rel.get("b_to_a") or {}).get("other_vi") or ""
        b_fallback = (rel.get("a_to_b") or {}).get("other_vi") or ""
        ca, cb = _ensure_char(rel["a"], a_fallback), _ensure_char(rel["b"], b_fallback)
        pair = (ca["id"], cb["id"])
        rev_pair = (cb["id"], ca["id"])
        if pair in rel_by_pair or rev_pair in rel_by_pair:
            existing = rel_by_pair.get(pair) or rel_by_pair.get(rev_pair)
            if ep_label not in existing.get("evidence_episodes", []):
                existing["evidence_episodes"] = list(existing.get("evidence_episodes") or []) + [ep_label]
            continue
        candidate = {
            "id": _slug_id("rel", f"{rel['a']}_{rel['b']}", rel_ids),
            "char_a_id": ca["id"],
            "char_b_id": cb["id"],
            "relation_type": str(rel.get("relation") or "Xưng hô"),
            "hierarchy": _infer_hierarchy(rel),
            "a_to_b": {
                "self_vi": str((rel.get("a_to_b") or {}).get("self_vi") or ""),
                "other_vi": str((rel.get("a_to_b") or {}).get("other_vi") or ""),
            },
            "b_to_a": {
                "self_vi": str((rel.get("b_to_a") or {}).get("self_vi") or ""),
                "other_vi": str((rel.get("b_to_a") or {}).get("other_vi") or ""),
            },
            "locked": False,
            "evidence_episodes": [ep_label],
        }
        warn = detect_hierarchy_inversion(candidate)
        if warn:
            add_conflict(
                "xung_ho",
                f"{ca.get('vi') or rel['a']} ↔ {cb.get('vi') or rel['b']}",
                "Chưa chốt (nghi đảo vai vế)",
                warn,
            )
        out["relationships"].append(candidate)
        rel_by_pair[pair] = candidate

    # 3. Glossary
    gloss_by_zh = {str(g.get("zh") or "").strip(): g for g in out["glossary"] if g.get("zh")}
    for g in episode_bible.get("glossary") or []:
        zh = str(g.get("zh") or "").strip()
        vi = str(g.get("vi") or "").strip()
        if not zh or not vi:
            continue
        if zh in gloss_by_zh:
            cur = gloss_by_zh[zh]
            if vi != cur.get("vi"):
                if cur.get("locked") or policy in ("ask_before_overwrite", "strict_lock"):
                    add_conflict("thuat_ngu", f"{zh}", cur.get("vi", ""), vi)
                else:
                    cur["vi"] = vi
        else:
            entry = {
                "zh": zh,
                "vi": vi,
                "proper": bool(g.get("proper")),
                "meaning": str(g.get("meaning") or ""),
                "locked": False,
            }
            out["glossary"].append(entry)
            gloss_by_zh[zh] = entry

    # 4. Homophone fixes
    fix_by_wrong = {str(f.get("wrong") or "").strip(): f for f in out["homophone_fixes"] if f.get("wrong")}
    for f in episode_bible.get("homophone_fixes") or []:
        wrong = str(f.get("wrong") or "").strip()
        right = str(f.get("right") or "").strip()
        if not wrong or not right:
            continue
        entry = fix_by_wrong.get(wrong)
        if entry is None:
            entry = {"wrong": wrong, "right": right, "count": 0, "locked": False}
            out["homophone_fixes"].append(entry)
            fix_by_wrong[wrong] = entry
        elif entry["right"] != right:
            add_conflict("dong_am", wrong, entry["right"], right)
            entry = next(c for c in out["pending_conflicts"] if
                         (c["kind"], c["target_label"], c["new_value"]) == ("dong_am", wrong, right))
        evidence = entry.get("evidence_episodes", [])
        source = episode_id or episode_title
        if source and source not in evidence:
            entry["evidence_episodes"] = [*evidence, source]
            entry["count"] = entry.get("count", 0) + 1
        elif not source:
            entry["count"] = max(1, entry.get("count", 0))

    # 5. Story memory
    ep_sum = str(episode_bible.get("summary") or "").strip()
    if ep_sum:
        summaries = [s for s in out["story_memory"]["episode_summaries"] if s.get("episode_id") != episode_id]
        summaries.append({"episode_id": episode_id, "title": ep_label, "summary": ep_sum})
        out["story_memory"]["episode_summaries"] = summaries
        out["story_memory"]["rolling_summary"] = ep_sum

    # 6. Auto-extract Vision portraits
    if project_dir and seen_labels and frames_dir and lines:
        _extract_portraits(project_dir, out, seen_labels, frames_dir, lines, episode_id or ep_label)

    return out


if __name__ == "__main__":
    import sys

    if len(sys.argv) >= 4 and sys.argv[1] == "refresh-portraits":
        count = refresh_project_portraits(sys.argv[2], sys.argv[3], sys.argv[4:])
        print(f"Refreshed {count} portraits.")
    else:
        print("Usage: python project_bible.py refresh-portraits <project_dir> <work_dir> <job_id>...")
        raise SystemExit(2)
