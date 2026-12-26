"""Grounded E observations. Only the host supplies identity, policy and provenance."""
from copy import deepcopy
import json
import re

from cloud_checkpoint import _hash
from project_bible import _slug_id, detect_hierarchy_inversion


INSTRUCTIONS = """
Cập nhật hồ sơ dựa trên chứng cứ trong out/bible-update.json và viết diễn biến
đã rõ trong out/summary.txt. Đưa chi tiết thiếu căn cứ vào uncertain, không
khẳng định chúng ở các phần khác. Không suy người nghe từ lời nội tâm.
JSON có bốn mảng dưới đây (có thể rỗng) và summary_refs cho tóm tắt.
refs của từng mục và summary_refs là danh sách ID câu nguồn tăng dần,
không rỗng. Có thể dùng bộ ba [ID, start_ms, end_ms] cho từng dẫn chứng.
- characters: zh (tên Hán), vi, aliases (mảng bí danh Hán riêng biệt),
  titles (mảng danh xưng Hán), role (chuỗi, rỗng nếu chưa rõ), refs.
  Tên và từng bí danh, danh xưng phải có nguyên văn trong các dòng dẫn.
- relationships: a, b (hai tên zh chính đã biết, đều có trong dẫn chứng),
  relation, hierarchy (a_above_b, b_above_a hoặc equal), a_to_b và b_to_a
  (mỗi chiều là {"self_vi":"…","other_vi":"…"}), refs. Mỗi thời điểm
  thay đổi ghi riêng, mốc bắt đầu là dẫn chứng đầu tiên. Không đảo chiều.
  Chỉ khi có chuyển biến rõ, thêm transition_zh là trích đoạn chữ Hán nguyên
  văn trong dòng dẫn đầu diễn tả chuyển biến. Xem relationship_history theo
  thứ tự diễn biến, đây là gợi ý cần đối chiếu, không thay khóa hoặc sửa tay.
- glossary: zh (nguyên văn), vi, kind (place hoặc term), meaning, refs.
- uncertain: note, refs. Ghi riêng nghi vấn, xung đột và thiếu căn cứ ở đây.
Không gửi ID Project, khóa, độ tin cậy hoặc trạng thái xác nhận.
"""


def require(ok):
    if not ok:
        raise ValueError("Invalid E Bible update or source evidence")


def read_update(path, lines):
    def unique(pairs):
        require(len(pairs) == len(dict(pairs)))
        return dict(pairs)
    delta = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    require(isinstance(delta, dict))

    def expand(refs):
        require(isinstance(refs, list))
        for index, ref in enumerate(refs):
            if type(ref) is int:
                require(1 <= ref <= len(lines))
                line = lines[ref - 1]
                refs[index] = [ref, line["start_ms"], line["end_ms"]]

    expand(delta.get("summary_refs"))
    for key in ("characters", "relationships", "glossary", "uncertain"):
        require(isinstance(delta.get(key), list))
        for item in delta[key]:
            require(isinstance(item, dict))
            expand(item.get("refs"))
    return delta


def validate(delta, lines, summary, *, translated=None, vision=False):
    from cloud_translate import heard, mandarin

    def string(value, limit=160):
        require(isinstance(value, str) and bool(value) and (limit is None or len(value) <= limit) and value.strip() == value
                and value.isprintable())

    def refs(items):
        require(isinstance(items, list) and 0 < len(items) <= len(lines))
        last = 0
        texts = []
        for ref in items:
            require(isinstance(ref, list) and len(ref) == 3 and all(type(n) is int for n in ref))
            i, begin, end = ref
            require(last < i <= len(lines))
            row = lines[i-1]
            require((begin, end) == (row["start_ms"], row["end_ms"]))
            texts.append((mandarin(row), heard(row), *row.get("source_subtitles", [])))
            last = i
        return texts

    fields = {"characters": "zh vi aliases titles role", "relationships": "a b relation hierarchy a_to_b b_to_a",
              "glossary": "zh vi kind meaning", "uncertain": "note"}
    require(isinstance(delta, dict) and delta.keys() == fields.keys() | {"summary_refs"})
    require(isinstance(summary, str) and bool(summary.strip()) and "\x00" not in summary)
    refs(delta["summary_refs"])
    grounded = set()
    unverified = {}
    if translated is not None:
        require(len(lines) == len(translated))
    for group, names in fields.items():
        items = delta[group]
        require(isinstance(items, list))
        for index, item in enumerate(items):
            require(isinstance(item, dict))
            expected = set(names.split()) | {"refs"}
            if group == "relationships" and "transition_zh" in item:
                expected.add("transition_zh")
            require(item.keys() == expected)
            texts = refs(item["refs"])
            for key in names.split():
                value = item[key]
                if key in ("aliases", "titles"):
                    require(isinstance(value, list) and len(value) <= 32)
                    for name in value:
                        string(name)
                    require(len(value) == len(set(value)))
                elif key in ("a_to_b", "b_to_a"):
                    require(isinstance(value, dict) and value.keys() == {"self_vi", "other_vi"})
                    # A one-way exchange gives no evidence for the reverse address.
                    if value != {"self_vi": "", "other_vi": ""}:
                        for word in value.values():
                            string(word, 60)
                elif key != "role" or value != "":
                    string(value, None if key in ("note", "role", "meaning", "relation") else 160)
            if group == "relationships":
                require(item["a"] != item["b"] and item["hierarchy"] in ("equal", "a_above_b", "b_above_a"))
                require(item["a_to_b"]["self_vi"] or item["b_to_a"]["self_vi"])
                anchors = [item["a"], item["b"]]
                if "transition_zh" in item:
                    quote = item["transition_zh"]
                    string(quote)
                    require(len(quote) >= 2 and quote not in anchors and re.search(r"[\u3400-\u9fff]", quote)
                            and any(quote in text for text in texts[0]))
                # A vocative may replace a proper name. Labels can link the
                # exchange only after both names have independent source refs.
                if translated is not None and grounded.issuperset(anchors):
                    directions = []
                    if item["a_to_b"]["self_vi"]:
                        directions.append(anchors)
                    if item["b_to_a"]["self_vi"]:
                        directions.append(anchors[::-1])
                    for i, begin, end in item["refs"]:
                        row = translated[i - 1]
                        require((row["start_ms"], row["end_ms"]) == (begin, end))
                        roles = (row.get("speaker_guess") or "").split(">")
                        if roles in directions:
                            anchors = []
                            break
            elif group == "uncertain":
                continue
            else:
                anchors = [item["zh"], *item.get("aliases", []), *item.get("titles", [])]
                if group == "glossary":
                    require(item["kind"] in ("place", "term"))
            missing = []
            for name in anchors:
                require(re.search(r"[\u3400-\u9fff]", name))
                if not any(name in text for readings in texts for text in readings):
                    missing.append(name)
            if missing:
                # Image-only claims are retained as suggestions, never as text evidence.
                require(vision and translated is not None)
                unverified.setdefault(group, []).append(index)
            elif group == "characters":
                grounded.add(item["zh"])
    return unverified


def section_evidence(delta, lines, summary, rows, images):
    held = validate(delta, lines, summary, translated=rows, vision=images)
    return {"unverified": held} if held else {}


def effective(book, base, notes, rules):
    """Never send pending observations, internal paths, receipts or raw history."""
    names = {c["id"]: c["zh"] for c in book["characters"]}
    cast = [{k: v for k, v in c.items() if k not in ("portraits", "first_episode", "last_episode", "id")}
            for c in book["characters"]]
    pairs = [{"a": names[r["char_a_id"]], "b": names[r["char_b_id"]],
              **{k: r.get(k) for k in ("relation_type", "hierarchy", "a_to_b", "b_to_a", "locked")}}
             for r in book["relationships"]]
    timeline = []
    for entry in book.get("e_history", []):
        for row, flag in zip(entry["delta"]["relationships"], entry["statuses"]["relationships"], strict=True):
            if flag not in ("provisional", "transition"):
                continue
            pair = next((r for r in pairs if {r["a"], r["b"]} == {row["a"], row["b"]}), None)
            if pair and not pair["locked"] and _hash(pair) == entry.get("origins", {}).get(_pair_key(row)):
                timeline.append(dict(row, episode=entry["episode"], start=entry["start"], status=flag, origin=_hash(pair)))
    suggestions = {}
    history = book.get("e_history") or []
    if history:
        last = history[-1]
        suggestions = {group: [last["delta"][group][i] for i in indices]
                       for group, indices in last.get("unverified", {}).items()}
    if suggestions:
        if history[-1]["summary"] != book.get("e_summary"):
            suggestions["provisional_summary"] = history[-1]["summary"]
        base = {**base, "unverified_visual": suggestions,
                "visual_note": "Gợi ý từ tập trước chưa đủ chứng cứ chữ. Không dùng làm xác nhận."}
    return {**base, "relationship_history": timeline, "notes": notes, "profile_rules": list(rules), "characters": cast,
            "relationships": pairs, "glossary": book["glossary"],
            "project_overview": book["story_memory"]["rolling_summary"],
            "summary": book.get("e_summary") or book["story_memory"]["rolling_summary"],
            "provisional_summary": book.get("e_summary", ""),
            "guidance": "Tóm tắt tự động chỉ nối diễn biến, chưa được xác nhận. Ưu tiên sửa tay, notes, "
                        "khóa và nguồn hiện tại. project_overview có thể thuộc thời điểm trước."}


def _pair_key(row):
    return _hash(sorted([row["a"], row["b"]]))


def merge(book, sections, episode, title, policy):
    """Apply the same conservative rules in memory and under the Project writer lock."""
    require(policy in ("auto_merge_safe", "ask_before_overwrite", "strict_lock"))
    sections = deepcopy(sections)
    out = deepcopy(book)
    history = out.setdefault("e_history", [])
    known = {_hash({k: v for k, v in x.items() if k not in ("statuses", "origins", "conflicts")})
             for x in history}
    cast = {c["zh"]: c for c in out["characters"]}
    terms = {g["zh"]: g for g in out["glossary"]}
    ids = {c["id"] for c in cast.values()} | {r["id"] for r in out["relationships"]}

    def conflict(label, old, new):
        # Legacy conflict actions only implement homophone decisions. Preserve
        # structured proposals with their own provenance outside that UI queue.
        conflicts.append(dict(label=label, old=deepcopy(old), proposed=new))
        return "pending"

    def apply(group, item):
        row = {k: v for k, v in item.items() if k != "refs"}
        if group == "uncertain" or any(r[0] in uncertain_ids for r in item["refs"]):
            return "uncertain"
        if group == "relationships":
            a, b = row["a"], row["b"]
            if a in held or b in held:
                return "uncertain"
            if a not in cast or b not in cast:
                if any(c["label"] in (a, b) for c in conflicts):
                    return conflict(f"{a} ↔ {b}", None, row)
                raise ValueError("Unknown E Bible relationship member")
            ai, bi = cast[a]["id"], cast[b]["id"]
            pair = next((r for r in out["relationships"] if
                         {ai, bi} == {r["char_a_id"], r["char_b_id"]}), None)
            data = dict(char_a_id=ai, char_b_id=bi, relation_type=row["relation"],
                        hierarchy=row["hierarchy"], a_to_b=row["a_to_b"], b_to_a=row["b_to_a"])
            if pair and pair["char_a_id"] == bi:
                data.update(char_a_id=bi, char_b_id=ai, a_to_b=row["b_to_a"], b_to_a=row["a_to_b"],
                            hierarchy={"equal":"equal", "a_above_b":"b_above_a",
                                       "b_above_a":"a_above_b"}[row["hierarchy"]])
            if pair and "transition_zh" in row and not pair.get("locked") and policy == "auto_merge_safe":
                # Require a previous automatic event, still matching the original
                # pair in both directions. A manual change invalidates its chain.
                previous = next((event for event in reversed(timeline) if _pair_key(event) == _pair_key(row)), None)
                if (previous and not detect_hierarchy_inversion(data) and
                        (previous["episode"] != episode or previous["refs"][0][1] < item["refs"][0][1])):
                    origins[_pair_key(row)] = previous["origin"]
                    timeline.append(dict(item, episode=episode, origin=previous["origin"]))
                    return "transition"
            if pair and all(pair.get(k) == v for k, v in data.items()):
                return "consistent"
            if pair or detect_hierarchy_inversion(data) or "transition_zh" in row:
                return conflict(f"{a} ↔ {b}", pair, row)
            origin = _hash(dict(a=a, b=b, locked=False, **{k: data[k] for k in
                           ("relation_type", "hierarchy", "a_to_b", "b_to_a")}))
            origins[_pair_key(row)] = origin
            timeline.append(dict(item, episode=episode, origin=origin))
            out[group].append(dict(data, id=_slug_id("rel", a+"_"+b, ids), locked=False,
                                   evidence_episodes=[episode]))
            return "provisional"
        name = row["zh"]
        if group == "glossary":
            data = dict(zh=name, vi=row["vi"], proper=row["kind"] == "place", meaning=row["meaning"])
            if name in terms:
                old = terms[name]
                if any(old.get(k) != v for k, v in data.items()):
                    return conflict(name, old, row)
                return "consistent"
            owner = next((c for c in cast.values() if name in
                          [c["zh"], *c.get("aliases", []), *c.get("titles", [])]), None)
            if owner:
                return conflict(name, owner, row)
            terms[name] = dict(data, locked=False)
            out[group].append(terms[name])
            return "provisional"
        old = cast.get(name)
        if name in ambiguous:
            return conflict(name, old, row)
        for token in [name, *row["aliases"], *row["titles"]]:
            owner = next((c for c in cast.values() if c is not old and
                          token in [c["zh"], *c.get("aliases", []), *c.get("titles", [])]), None)
            if owner or token in terms:
                return conflict(name, owner or terms[token], row)
        if old:
            additions = {k: [x for x in row[k] if x not in old.get(k, [])] for k in ("aliases", "titles")}
            if any(row[k] and old.get(k) != row[k] for k in ("vi", "role")):
                return conflict(name, old, row)
            if any(additions.values()):
                if old.get("locked") or policy != "auto_merge_safe":
                    return conflict(name, old, row)
                for key, values in additions.items():
                    old.setdefault(key, []).extend(values)
                return "provisional"
            return "consistent"
        cast[name] = dict(row, id=_slug_id("char", name, ids), locked=False,
                          first_episode=episode, last_episode=episode)
        out[group].append(cast[name])
        return "provisional"

    timeline = effective(book, {}, "", [])["relationship_history"]
    for section in sections:
        conflicts, origins = [], {}
        delta = section["delta"]
        # Old journals used cue-wide uncertainty. In a goal-driven session the
        # agent separates uncertain claims from facts, even on the same cue.
        agent_led = section.get("agent_led", False)
        uncertain_ids = set() if agent_led else {r[0] for item in delta["uncertain"] for r in item["refs"]}
        held = {c["zh"] for c in delta["characters"] if any(r[0] in uncertain_ids for r in c["refs"])}
        unverified = section.get("unverified", {})
        held.update(delta["characters"][i]["zh"] for i in unverified.get("characters", []))
        owners = {}
        ambiguous = set()
        for i, c in enumerate(delta["characters"]):
            if i in unverified.get("characters", []):
                continue
            for token in [c["zh"], *c["aliases"], *c["titles"]]:
                prior = owners.setdefault(token, c["zh"])
                if prior != c["zh"]:
                    ambiguous.update([prior, c["zh"]])
        statuses = {}
        for group in ("characters", "relationships", "glossary", "uncertain"):
            statuses[group] = ["uncertain" if i in unverified.get(group, []) else apply(group, item)
                               for i, item in enumerate(delta[group])]
        record = dict(section, episode=episode)
        key = _hash(record)
        if key not in known:
            history.append(dict(record, statuses=statuses, origins=origins, conflicts=conflicts))
            known.add(key)
        cited = {ref[0] for ref in delta["summary_refs"]}
        anchors = [item["vi"].casefold() for item in delta["characters"] + delta["glossary"]
                   if any(ref[0] in cited for ref in item["refs"])]
        safe = agent_led or (not delta["uncertain"] and not any("pending" in v for v in statuses.values())
                and (any(name in section["summary"].casefold() for name in anchors)
                     or (not anchors and section.get("excerpt") is True)))
        # Keep visual-only claims out of the ordinary episode timeline.
        if any(ref[0] in cited for group, indices in unverified.items()
               for i in indices for ref in delta[group][i]["refs"]):
            safe = False
        if unverified and any(delta[group][i][key].casefold() in section["summary"].casefold()
                              for group in ("characters", "glossary")
                              for i in unverified.get(group, []) for key in ("vi", "zh")):
            safe = False
        if safe:
            out["e_summary"] = section["summary"]
    memory = out["story_memory"]
    summaries = memory["episode_summaries"]
    if sections and safe and not any(s["episode_id"] == episode for s in summaries):
        summaries.append(dict(episode_id=episode, title=title, summary=sections[-1]["summary"]))
    return out
