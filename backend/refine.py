"""Film-bible rules (merge, de-duplication, name finalisation), homophone checks and address rules
shared by the cloud translator and the post-check, plus the cloud file-name check."""

from functools import lru_cache
import json
import re

from common import write_json
import hanviet
import vietphrase
from profiles import compose_name, load_profile, profile_for_bible, split_entity


HAN_CHAR = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF]")


# Changes to numbers, units, negations and person references require stronger evidence.
PROTECTED_HAN = frozenset("零〇一二三四五六七八九十百千万亿两半斤钱不没无未非勿莫别你我他她它您")
KINSHIP_TERMS = frozenset({"娘", "妈", "妈妈", "母亲", "爹", "爸", "父亲", "婶娘", "婶婶", "大伯", "大哥"})
INVALID_ADDRESSEE_PRONOUNS = frozenset({"ta", "tôi", "mình", "tao", "bà đây", "bà này", "lão nương"})
INVALID_SELF_PRONOUNS = frozenset({"ngài", "mày", "ngươi", "các người", "các ngươi"})


@lru_cache(maxsize=2048)
def _pinyin_set(char):
    from pypinyin import Style, pinyin

    readings = pinyin(char, style=Style.TONE3, heteronym=True, errors="ignore")
    return frozenset(readings[0]) if readings else frozenset()


@lru_cache(maxsize=2048)
def _pinyin_base_set(char):
    from pypinyin import Style, pinyin

    readings = pinyin(char, style=Style.NORMAL, heteronym=True, errors="ignore")
    return frozenset(readings[0]) if readings else frozenset()


def _fuzzy_syllable(syl):
    """Collapse common Mandarin ASR/auto-subtitle confusions (zh/z, n/l, in/ing, yu/lv)."""
    if syl in ("yu", "lv", "nv"):
        return "v"
    s = syl
    for src, dst in (("zh", "z"), ("ch", "c"), ("sh", "s")):
        if s.startswith(src):
            s = dst + s[2:]
            break
    if s.startswith("l"):
        s = "n" + s[1:]
    if s == "hu":
        s = "fu"
    for src, dst in (("ing", "in"), ("eng", "en"), ("ang", "an")):
        if s.endswith(src):
            s = s[:-3] + dst
            break
    return s


def _near_homophone_char(a, b):
    if a == b:
        return True
    pa, pb = _pinyin_base_set(a), _pinyin_base_set(b)
    if not pa or not pb:
        return False
    if pa.intersection(pb):
        return True
    return bool({_fuzzy_syllable(s) for s in pa}.intersection({_fuzzy_syllable(s) for s in pb}))


def is_near_homophone_phrase(wrong, right):
    """True if two >=3-char Han phrases share >=1 char and differ in 1-2 fuzzy-homophonous chars."""
    if not wrong or not right or wrong == right or len(wrong) != len(right) or len(wrong) < 3:
        return False
    if not all(HAN_CHAR.fullmatch(ch) for ch in wrong) or not all(HAN_CHAR.fullmatch(ch) for ch in right):
        return False
    diffs = [(a, b) for a, b in zip(wrong, right, strict=True) if a != b]
    if not (1 <= len(diffs) <= 2) or len(wrong) - len(diffs) < 1:
        return False
    return all(a not in PROTECTED_HAN and b not in PROTECTED_HAN and _near_homophone_char(a, b) for a, b in diffs)


def effective_zh(line):
    return line.get("zh_corrected") or line.get("zh_punctuated") or line["zh"]


@lru_cache(maxsize=1)
def _t2s_converter():
    try:
        from opencc import OpenCC
        return OpenCC("t2s")
    except Exception:
        return None


def _to_simplified(text):
    conv = _t2s_converter()
    return conv.convert(text) if conv is not None else text


def is_valid_homophone_edit(original_zh, corrected_zh):
    if not isinstance(corrected_zh, str) or len(original_zh) != len(corrected_zh):
        return False
    # Never accept Simplified <-> Traditional script flips as homophone repairs (e.g. 云仅 -> 雲僅).
    if _to_simplified(original_zh) == _to_simplified(corrected_zh):
        return False
    if _to_simplified(original_zh) == original_zh and _to_simplified(corrected_zh) != corrected_zh:
        return False
    differences = [(a, b) for a, b in zip(original_zh, corrected_zh, strict=True) if a != b]
    if not differences or len(differences) > 2:
        return False
    return all(
        HAN_CHAR.fullmatch(a) and HAN_CHAR.fullmatch(b)
        and a not in PROTECTED_HAN and b not in PROTECTED_HAN
        and _pinyin_set(a).intersection(_pinyin_set(b))
        for a, b in differences
    )


NICKNAME_SUFFIXES = ("哥", "阁", "格")


def drop_contradicted_fixes(fixes, characters, text):
    """Drop a recurring-misread fix that would rewrite one cast member's name into another's.

    A fix `wrong -> right` is only a repair when `wrong` is a misreading. When `wrong` is itself a cast member in
    the Film Bible and the film says `wrong` more often than `right`, the text disagrees with the fix (an earlier
    episode learned it from a different cast), so applying it would rename the character everywhere.
    Fixes whose `wrong` is not a cast name, or is rarer than `right`, are kept.
    """
    names = {str(c.get("zh") or "").strip() for c in characters or [] if isinstance(c, dict)}
    kept = []
    for fix in fixes or []:
        if not isinstance(fix, dict):
            continue
        wrong = str(fix.get("wrong") or "").strip()
        right = str(fix.get("right") or "").strip()
        if wrong in names and text.count(wrong) > text.count(right):
            continue
        kept.append(fix)
    return kept


def derive_nickname_fixes(characters, text, existing_fixes=()):
    """Find ASR misspellings of a character's nickname (stem + 哥/阁/格) and return fixes plus new aliases.

    A bible alias like `懿阁` is a stem character plus a kinship suffix. When the film contains `一哥`, `义哥`
    or `一格` (same toneless pinyin as the alias, another stem character, a listed suffix) at least twice in total, and
    that string is not already a name or alias, it is the same nickname misheard. Returns
    `(fixes, aliases)` where `aliases` maps the character's `zh` to the canonical nickname spelling.
    """
    known = set()
    for c in characters or []:
        if isinstance(c, dict):
            known.add(str(c.get("zh") or "").strip())
            known.update(str(a).strip() for a in c.get("aliases") or [])
    known.update(str(f.get("wrong") or "").strip() for f in existing_fixes or [] if isinstance(f, dict))
    fixes, aliases = [], {}
    for c in characters or []:
        if not isinstance(c, dict):
            continue
        zh = str(c.get("zh") or "").strip()
        for alias in c.get("aliases") or []:
            alias = str(alias).strip()
            if len(alias) != 2 or alias[1] not in NICKNAME_SUFFIXES or not HAN_CHAR.fullmatch(alias[0]):
                continue
            stem = alias[0]
            target = stem + "哥"
            stem_sounds = _pinyin_base_set(stem)
            found = {}
            for suffix in NICKNAME_SUFFIXES:
                for match in set(re.findall(r"[㐀-䶿一-鿿]" + suffix, text)):
                    first = match[0]
                    if first == stem or match in known or match == target:
                        continue
                    if stem_sounds.intersection(_pinyin_base_set(first)):
                        found[match] = text.count(match)
            if sum(found.values()) < 2:
                continue
            for match in sorted(found):
                fixes.append({"wrong": match, "right": target, "reason": "nickname misheard"})
                known.add(match)
            aliases.setdefault(zh, target)
    return fixes, aliases

def extract_json_object(text):
    """Extract the first valid JSON object from an LLM response (handles markdown fences)."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            cleaned = cleaned[start:end + 1]
    return json.loads(cleaned)


def _empty_bible():
    return {"summary": "", "characters": [], "glossary": [], "relationships": [], "homophone_fixes": []}


def merge_bible(base, update):
    """Deterministically merge an incremental Film Bible JSON update into the rolling bible."""
    merged = {
        "summary": str(update.get("summary") or base.get("summary") or "").strip(),
        "characters": list(base.get("characters", [])),
        "glossary": list(base.get("glossary", [])),
        "relationships": list(base.get("relationships", [])),
        "homophone_fixes": list(base.get("homophone_fixes", [])),
    }
    seen_chars = {str(c.get("zh", "")).strip(): i for i, c in enumerate(merged["characters"]) if isinstance(c, dict)}
    for item in update.get("characters", []) or []:
        if not isinstance(item, dict):
            continue
        zh = str(item.get("zh", "")).strip()
        if not zh or zh in KINSHIP_TERMS:
            continue
        entry = {
            "zh": zh,
            "vi": str(item.get("vi", "")).strip(),
            "gender": str(item.get("gender", "")).strip(),
            "role": str(item.get("role", "")).strip(),
        }
        aliases = [str(a).strip() for a in item.get("aliases") or [] if str(a).strip() and str(a).strip() != zh]
        if aliases:
            entry["aliases"] = list(dict.fromkeys(aliases))
        if item.get("foreign") is True:
            entry["foreign"] = True
        if zh in seen_chars:
            prev = merged["characters"][seen_chars[zh]]
            merged["characters"][seen_chars[zh]] = {
                "zh": zh,
                "vi": entry["vi"] or prev.get("vi", ""),
                "gender": entry["gender"] or prev.get("gender", ""),
                "role": entry["role"] or prev.get("role", ""),
                **({"aliases": list(dict.fromkeys(list(prev.get("aliases") or []) + aliases))}
                   if aliases or prev.get("aliases") else {}),
                **({"foreign": True} if entry.get("foreign") or prev.get("foreign") else {}),
            }
        else:
            seen_chars[zh] = len(merged["characters"])
            merged["characters"].append(entry)

    seen_terms = {str(g.get("zh", "")).strip(): i for i, g in enumerate(merged["glossary"]) if isinstance(g, dict)}
    for item in update.get("glossary", []) or []:
        if not isinstance(item, dict):
            continue
        zh = str(item.get("zh", "")).strip()
        if not zh or len(zh) < 2:
            continue
        entry = {
            "zh": zh,
            "vi": str(item.get("vi", "")).strip(),
            "meaning": str(item.get("meaning") or item.get("note") or "").strip(),
        }
        if zh in seen_terms:
            prev = merged["glossary"][seen_terms[zh]]
            merged["glossary"][seen_terms[zh]] = {
                "zh": zh,
                "vi": entry["vi"] or prev.get("vi", ""),
                "meaning": entry["meaning"] or prev.get("meaning", ""),
            }
        else:
            seen_terms[zh] = len(merged["glossary"])
            merged["glossary"].append(entry)

    seen_rels = {str(r.get("pair", "")).strip(): i for i, r in enumerate(merged["relationships"]) if isinstance(r, dict)}
    for item in update.get("relationships", []) or []:
        if not isinstance(item, dict):
            continue
        pair = str(item.get("pair", "")).strip()
        self_vi = str(item.get("self_vi", "")).strip().lower()
        other_vi = str(item.get("other_vi", "")).strip().lower()
        if not pair or not self_vi or not other_vi:
            continue
        if self_vi in INVALID_SELF_PRONOUNS or other_vi in INVALID_ADDRESSEE_PRONOUNS or self_vi == other_vi:
            continue
        entry = {"pair": pair, "self_vi": self_vi, "other_vi": other_vi}
        if pair in seen_rels:
            merged["relationships"][seen_rels[pair]] = entry
        else:
            seen_rels[pair] = len(merged["relationships"])
            merged["relationships"].append(entry)

    seen_fixes = {str(f.get("wrong", "")).strip(): i for i, f in enumerate(merged["homophone_fixes"]) if isinstance(f, dict)}
    for item in update.get("homophone_fixes", []) or []:
        if not isinstance(item, dict):
            continue
        wrong = str(item.get("wrong", "")).strip()
        right = str(item.get("right", "")).strip()
        if not wrong or not right or wrong == right:
            continue
        if is_valid_homophone_edit(wrong, right):
            entry = {"wrong": wrong, "right": right, "reason": str(item.get("reason", "")).strip()}
            if wrong not in seen_fixes:
                seen_fixes[wrong] = len(merged["homophone_fixes"])
                merged["homophone_fixes"].append(entry)
    return merged


def deduplicate_bible(bible, lines):
    """Merge >=3-char near-homophone duplicates in characters/glossary toward the canonical spelling."""
    if not bible or not lines:
        return bible
    all_text = "\n".join(effective_zh(row) for row in lines)
    cleaned = dict(bible)
    for group in ("characters", "glossary"):
        items = list(bible.get(group) or [])
        # Rank by frequency descending, preserving original order on ties.
        ranked = sorted(
            enumerate(items),
            key=lambda pair: (-all_text.count(pair[1].get("zh", "")), pair[0]),
        )
        kept = []
        for _, item in ranked:
            zh = str(item.get("zh", "")).strip()
            if not zh:
                continue
            if any(is_near_homophone_phrase(zh, existing["zh"]) for existing in kept):
                continue
            kept.append(item)
        cleaned[group] = kept
    return cleaned


GENERIC_ROLE_ONLY = frozenset({
    "先生", "老爷", "老太爷", "东家", "掌柜", "老掌柜", "县令", "县太爷", "县尊",
    "大姐", "二姐", "三姐", "四姐", "大哥", "二哥", "三哥", "四哥", "小弟", "小妹",
    "兄长", "兄弟", "师兄", "师姐", "师弟", "师妹", "师父", "师傅",
    "娘", "爹", "母亲", "父亲", "妈", "爸", "婶娘", "婶婶", "大伯", "叔", "伯",
    "将军", "参军", "队长", "总旗", "千户", "百户", "郎中", "大夫", "大人", "殿下",
    "皇上", "陛下", "皇子", "皇帝", "太子", "王爷", "太监", "衙役", "官兵",
    "大鹅", "小鹅", "老头", "老太", "村长", "族长", "宗主", "掌门", "长老",
    "夫人", "小姐", "公子", "娘娘", "大侠", "前辈", "晚辈", "恩公", "小兄弟", "大哥哥",
    "何方妖孽",
})


def is_named_character_candidate(zh):
    if not zh or len(zh) < 2 or len(zh) > 4:
        return False
    if zh in GENERIC_ROLE_ONLY or zh in KINSHIP_TERMS:
        return False
    if zh.endswith((
        "家", "族", "一族", "家族", "妖孽", "卫队", "国军", "大军", "护卫队", "商队", "军队", "兵团",
        "帮", "派", "宗", "教", "门", "营", "卫",
        "胖子", "瘦子", "矮子", "瞎子", "瘸子", "疯子", "傻子",
        "先生", "老爷", "老太爷", "掌柜", "东家", "县令", "队长", "总旗",
        "大姐", "二姐", "三姐", "大哥", "二哥", "三哥", "大伯", "大叔", "大婶", "大娘", "夫人",
        "师兄", "师姐", "师父", "师傅",
    )):
        return False
    return all(HAN_CHAR.fullmatch(ch) for ch in zh)


def finalize_bible_names(bible, profile):
    """Fill empty or invalid Vietnamese names in the bible from the Hán-Việt table and profile rules.

    Character names are composed as Hán-Việt with titles split off (齐王殿下 → Tề vương điện hạ,
    邢队长 → đội trưởng Hình). Glossary terms take the profile vocabulary first, then a Hán-Việt
    proper name when the profile marks the suffix as a named item or place (火灵草 → Hỏa Linh Thảo).
    Ordinary nouns stay empty so the translator renders their meaning.
    """
    if not bible:
        return bible
    updated = dict(bible)
    characters = []
    for item in bible.get("characters") or []:
        if not isinstance(item, dict):
            continue
        zh = str(item.get("zh", "")).strip()
        vi = str(item.get("vi", "")).strip()
        # A word the genre profile defines as vocabulary (金蟾 → cóc vàng) keeps that rendering, not a Hán-Việt name;
        # the entry stays a character so scene analysis still knows its role and gender.
        if item.get("vi_source") == "foreign":  # a Western name kept in Latin letters (hien-dai profile)
            characters.append(item)
            continue
        term = profile.term(zh)
        if term and term.get("vi") and item.get("vi_source") not in ("user", "series"):
            if vi and vi != term["vi"]:
                item = {**item, "vi_rejected": vi}
            characters.append({**item, "vi": term["vi"], "vi_source": "profile"})
            continue
        core, before, after, place = split_entity(zh, profile)
        titled = bool(before or after or place) and bool(core) and all(HAN_CHAR.fullmatch(ch) for ch in core)
        composed = compose_name(zh, profile, "person") if (is_named_character_candidate(zh) or titled) else ""
        if composed and (not vi or (item.get("vi_source") not in ("user", "series")
                                    and hanviet.name_mismatches(zh, vi))):
            item = {**item, "vi": composed, "vi_source": "hanviet"}
            if vi and vi != composed:
                item["vi_rejected"] = vi
        characters.append(item)
    updated["characters"] = characters
    glossary = []
    for item in bible.get("glossary") or []:
        if not isinstance(item, dict):
            continue
        zh = str(item.get("zh", "")).strip()
        if not str(item.get("vi", "")).strip():
            term = profile.term(zh)
            if term and term.get("vi"):
                item = {**item, "vi": term["vi"], "vi_source": "profile"}
            else:
                title = next((t for t in profile.titles if t["zh"] == zh and t.get("vi")), None)
                composed = compose_name(zh, profile, "term")
                core, _, _, place = split_entity(zh, profile)
                if place and len(core) == 1 and vietphrase.lookup(zh):
                    # A one-character "name" before a place word is an ordinary word (京城 kinh thành, 皇城).
                    composed = ""
                # Community VietPhrase comes last: it fills a genre word nothing above rendered (灵根 → Linh căn).
                phrase = "" if title else vietphrase.lookup(zh)
                if title:
                    item = {**item, "vi": title["vi"], "vi_source": "profile"}
                elif composed:
                    item = {**item, "vi": composed, "vi_source": "hanviet"}
                elif phrase:
                    item = {**item, "vi": phrase, "vi_source": "vietphrase"}
        glossary.append(item)
    updated["glossary"] = glossary
    return updated


ANIMAL_CLASSIFIER_RE = re.compile(r"[一二两三四五六七八九十百千万几这那每\d][只头匹条群窝对]$")


def _prune_unattested_bible(bible, lines):
    """Drop Bible entries whose Chinese form no longer appears after Pass 2 typo repairs,
    remove generic roles or animal/flock nouns (e.g. '四十二只大鹅') mistakenly listed in characters,
    and merge character entries superseded by `homophone_fixes` (wrong -> right) into the canonical entry."""
    if not bible or not lines:
        return bible
    all_text = "\n".join(effective_zh(row) for row in lines)
    cleaned = dict(bible)
    fix_map = {
        str(fix.get("wrong", "")).strip(): str(fix.get("right", "")).strip()
        for fix in (bible.get("homophone_fixes") or [])
        if str(fix.get("wrong", "")).strip() and str(fix.get("right", "")).strip()
        and str(fix.get("wrong", "")).strip() != str(fix.get("right", "")).strip()
    }
    char_by_zh = {
        str(item.get("zh", "")).strip(): item
        for item in (bible.get("characters") or [])
        if str(item.get("zh", "")).strip()
    }
    superseded = {}
    for wrong, right in fix_map.items():
        if wrong in char_by_zh and right in char_by_zh:
            superseded[wrong] = right
    merged_meta = {}
    for wrong, right in superseded.items():
        src = char_by_zh[wrong]
        dst = merged_meta.setdefault(right, {})
        for field in ("gender", "role", "visual_description", "portrait"):
            if src.get(field) and not char_by_zh[right].get(field) and not dst.get(field):
                dst[field] = src[field]
        src_aliases = [str(a).strip() for a in src.get("aliases") or [] if str(a).strip()]
        if src_aliases:
            dst.setdefault("aliases", []).extend(src_aliases)
    for group in ("characters", "glossary"):
        kept = []
        for item in (bible.get(group) or []):
            zh = str(item.get("zh", "")).strip()
            if group == "characters" and zh in superseded:
                continue
            if group == "characters" and zh in merged_meta:
                meta = merged_meta[zh]
                combined_aliases = list(dict.fromkeys(
                    [str(a).strip() for a in item.get("aliases") or [] if str(a).strip()]
                    + meta.get("aliases", [])
                ))
                item = {**item, **{k: v for k, v in meta.items() if k != "aliases"}, "aliases": combined_aliases}
            aliases = [a for a in item.get("aliases") or [] if a in all_text] if group == "characters" else []
            if not zh or (zh not in all_text and not aliases):
                continue
            if group == "characters":
                if item.get("aliases"):
                    item = {**item, "aliases": aliases}
                if zh in GENERIC_ROLE_ONLY or zh in KINSHIP_TERMS:
                    continue
                if len(zh) <= 2 and any(
                    ANIMAL_CLASSIFIER_RE.search(all_text[max(0, m.start() - 2):m.start()])
                    for m in re.finditer(re.escape(zh), all_text)
                ):
                    continue
            kept.append(item)
        cleaned[group] = kept
    return cleaned


# Self-aggrandizing first person (本官 / 本王 / 朕 …): the speaker talks down, never up.
# Not inside another word (日本官员, 根本官司, 书本王子, 基本座位, 笔记本, 一本座右铭) and not 本 = "originally"
# after a pronoun (我本将心托明月, 他本将离去, 我本帅哥).
AUTHORITY_SELF_RE = re.compile(r"(?<![日根基书资版课剧原样账记一两几这那我你他她它们])"
                               r"(?:本官(?![员方司僚网])|本王(?![子朝国牌])|本座(?![位椅右])"
                               r"|本宫|本将(?:军|(?![心来要是会就欲]))|本帅(?![哥气])|本府(?![县城])|本县(?![城人])|本侯|本尊|朕|寡人)")
# Respect in the line itself: a turn that says 您 or bows to the listener is not part of a scolding run.
DEFERENCE_IN_LINE_RE = re.compile(r"您|大人|殿下|陛下|前辈|恩公|饶命|饶了|息怒|恕罪|降罪")
# Kinship or honorific last characters: 李大哥 / 王婶 / 张伯 are respectful forms of address, not bare names.
# 韩老 / 李公 / 张君 address an elder or a gentleman respectfully.
HONORIFIC_SUFFIXES = frozenset("老公君翁")
KINSHIP_SUFFIXES = frozenset("哥姐叔婶伯爷奶娘妈爹兄弟妹嫂姨舅姑公婆父母师君")
VOCATIVE_FOLLOW = "，,！!？?。、你"


def bare_name_vocative(line_zh, bible, profile=None):
    """The bible name a line opens by calling out bare (no title or kinship term), e.g. "阿明，你…".

    Chinese speakers do not hail a superior or an elder by bare given name, so such a turn is never deferential.
    """
    text = (line_zh or "").lstrip(" …“\"「")
    profile = profile or profile_for_bible(bible)
    for character in sorted((bible or {}).get("characters") or [], key=lambda c: -len(str(c.get("zh", "")))):
        zh = str(character.get("zh", "")).strip()
        if len(zh) < 2 or not text.startswith(zh) or text[len(zh):len(zh) + 1] not in VOCATIVE_FOLLOW:
            continue
        if zh[-1] in KINSHIP_SUFFIXES or zh[-1] in HONORIFIC_SUFFIXES or zh in GENERIC_ROLE_ONLY:
            return ""
        # Any known title or vocabulary word, from this film's profile or the widest ones, is a form of address
        # (师尊, 道长, 仙子 hailed on their own), not a bare personal name.
        for candidate in (profile, load_profile("tien-hiep"), load_profile("xuyen-khong"), load_profile("hien-dai")):
            if candidate.term(zh) or any(title["zh"] == zh for title in candidate.titles):
                return ""
            _, before, after, place = split_entity(zh, candidate)
            if before or after or place:
                return ""
        return zh
    return ""


# A turn that opens by calling the listener mother or father (娘，… / 爹你…) is spoken by the child.
PARENT_VOCATIVE_RE = re.compile(r"^[\s\"'“‘「『]*(?:(娘亲|娘|妈妈|妈|母亲)|(爹爹|爹|爸爸|爸|父亲))(?=大人|[\s，,！!、。？?你您]|$)")


def parent_vocative_relation(line_zh):
    """child_to_mother / child_to_father when the line addresses a parent, else ''."""
    match = PARENT_VOCATIVE_RE.match(line_zh or "")
    if not match:
        return ""
    return "child_to_mother" if match.group(1) else "child_to_father"


