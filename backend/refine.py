"""Rolling Film Bible extraction and Pinyin-guarded Chinese ASR homophone repair on CUDA."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import time
import warnings
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from common import (
    REFINE_FILE, REFINE_MODEL, REFINE_REVISION, ROOT, bounded_env_int, progress, read_json, write_json,
)
import hanviet
import vietphrase
from profiles import compose_name, load_profile, profile_for_bible, resolve_profile_id, split_entity


HAN_CHAR = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF]")
# A comma or space that subtitle fusion dropped inside a word (你这畜，生); sentence ends are kept.
INNER_PUNCT_RE = re.compile(r"(?<=[\u3400-\u9FFF])[，,、\s]+(?=[\u3400-\u9FFF])")
BIBLE_CHUNK_LINES = 100
REPAIR_BLOCK_LINES = 35
REPAIR_CONTEXT_LINES = 4
SCENE_GAP_MS = 5000
SCENE_BLOCK_MAX = 28
REFINE_VERSION = "refine-v33"

# Visually confusable Han characters that OCR engines occasionally misread (never arbitrary speech words).
VISUAL_OCR_GROUPS = (
    frozenset("理埋"), frozenset("控抗"), frozenset("永水"), frozenset("千干"),
    frozenset("己已巳"), frozenset("未末"), frozenset("土士"), frozenset("日曰"),
    frozenset("人入"), frozenset("大太犬"), frozenset("天夫"), frozenset("白百"),
    frozenset("自目"), frozenset("田由甲申"), frozenset("侯候"), frozenset("拔拨"),
    frozenset("拆折"), frozenset("待侍"), frozenset("徒徙"), frozenset("竟竞"),
    frozenset("梁粱"), frozenset("辨辩瓣"), frozenset("崇祟"), frozenset("盲育"),
    frozenset("赢嬴"), frozenset("戊戌戍"), frozenset("冶治"), frozenset("准淮"),
    frozenset("钓钩钧"), frozenset("刺剌"), frozenset("茶荼"), frozenset("粟栗"),
    frozenset("壁璧"), frozenset("稿狗"), frozenset("乌鸟"), frozenset("今令"),
    frozenset("冷令"), frozenset("买卖"), frozenset("画昼"), frozenset("茶菜"),
)

PLACE_SUFFIX_LABELS = {
    "山": "mountain name", "岭": "mountain ridge name", "峰": "peak name",
    "寨": "fortress name", "村": "village name", "镇": "town name",
    "城": "city name", "县": "county name", "州": "prefecture name",
    "府": "prefecture name", "沟": "ravine name", "谷": "valley name",
    "河": "river name", "江": "river name", "溪": "stream name",
    "湖": "lake name", "湾": "bay name", "崖": "cliff name",
    "关": "pass name", "坡": "slope name", "口": "pass name",
}
TITLE_CASE_CALQUE_RE = re.compile(r"^(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)$")


def _is_visual_ocr_pair(a, b):
    return a != b and any(a in group and b in group for group in VISUAL_OCR_GROUPS)


def _asr_confirms_char_in_context(original_zh, pos, replacement, asr_joined):
    if not asr_joined or replacement not in asr_joined:
        return False
    left = original_zh[pos - 1] + replacement if pos > 0 else ""
    right = replacement + original_zh[pos + 1] if pos + 1 < len(original_zh) else ""
    if left and left in asr_joined:
        return True
    if right and right in asr_joined:
        return True
    return len(original_zh) <= 2 and replacement in asr_joined


def _has_visual_ocr_asr_hint(text, asr_joined):
    """True when ASR differs from a clean OCR line by a single visually confusable Han character."""
    if not text or not asr_joined:
        return False
    clean_t = "".join(ch for ch in text if HAN_CHAR.fullmatch(ch))
    clean_a = "".join(ch for ch in asr_joined if HAN_CHAR.fullmatch(ch))
    if not clean_t or not clean_a:
        return False
    # Check direct same-length alignment or sliding window inside a slightly longer ASR line.
    if len(clean_a) < len(clean_t):
        return False
    for start in range(0, len(clean_a) - len(clean_t) + 1):
        sub = clean_a[start:start + len(clean_t)]
        diffs = [(a, b) for a, b in zip(clean_t, sub) if a != b]
        if len(diffs) == 1 and _is_visual_ocr_pair(diffs[0][0], diffs[0][1]):
            return True
    return False


def _meaning_contains_pinyin(zh, meaning):
    han_chars = [ch for ch in zh if HAN_CHAR.fullmatch(ch)]
    if len(han_chars) < 2 or not meaning:
        return False
    try:
        from pypinyin import lazy_pinyin
        syls = [s.lower() for s in lazy_pinyin("".join(han_chars))]
    except Exception:
        return False
    if len(syls) != len(han_chars):
        return False
    collapsed = re.sub(r"[^a-z]+", "", meaning.lower())
    for span in (2, 3):
        for i in range(0, len(syls) - span + 1):
            tok = "".join(syls[i:i + span])
            if len(tok) >= 4 and tok in collapsed:
                return True
    return False


def _sanitize_glossary_meaning(zh, meaning):
    """Replace literal English place calques or Pinyin-leaking glossary notes (e.g. 'Black Stone Mountain',
    'Qingzhou', 'Anchang County', 'dantian sea', 'yuan婴 cultivator') so Pass 1 never seeds Pinyin into MT."""
    if not zh or not meaning:
        return meaning
    cleaned = meaning.strip()
    if len(zh) >= 2 and zh[-1] in PLACE_SUFFIX_LABELS:
        if TITLE_CASE_CALQUE_RE.match(cleaned) or _meaning_contains_pinyin(zh, cleaned):
            return PLACE_SUFFIX_LABELS[zh[-1]]
    if HAN_CHAR.search(cleaned) or _meaning_contains_pinyin(zh, cleaned):
        return ""
    return cleaned

# Changes to numbers, units, negations and person references require stronger evidence.
PROTECTED_HAN = frozenset("零〇一二三四五六七八九十百千万亿两半斤钱不没无未非勿莫别你我他她它您")
KINSHIP_TERMS = frozenset({"娘", "妈", "妈妈", "母亲", "爹", "爸", "父亲", "婶娘", "婶婶", "大伯", "大哥"})
VALID_SELF_PRONOUNS = frozenset({
    "tôi", "mình", "ta", "tao", "con", "cháu", "em", "anh", "chị",
    "mẹ", "cha", "bố", "bác", "chú", "cô", "thím", "ông", "bà", "bà đây", "bà này",
})
VALID_OTHER_PRONOUNS = frozenset({
    "bạn", "cậu", "mày", "ngươi", "ngài", "ông", "bà", "bác", "chú", "cô", "thím",
    "mẹ", "cha", "bố", "con", "cháu", "em", "anh", "chị", "các người", "các ngươi",
})
FEMALE_ONLY_PRONOUNS = frozenset({"mẹ", "bà", "bà đây", "bà này", "cô", "thím", "chị"})
MALE_ONLY_PRONOUNS = frozenset({"cha", "bố", "bác", "chú", "ông", "anh"})
INVALID_ADDRESSEE_PRONOUNS = frozenset({"ta", "tôi", "mình", "tao", "bà đây", "bà này", "lão nương"})
INVALID_SELF_PRONOUNS = frozenset({"ngài", "mày", "ngươi", "các người", "các ngươi"})


def llama_exe():
    configured = os.environ.get("DUB_LLAMA_SERVER")
    if configured:
        return Path(configured).resolve()
    bundled = ROOT / ".runtime" / "llama.cpp" / "llama-server.exe"
    return bundled if bundled.is_file() else Path(shutil.which("llama-server") or bundled)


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


def is_valid_contextual_edit(original_zh, corrected_zh, asr_snippets=(), canonical_terms=()):
    """Allow tone-insensitive homophone fixes, canonical Bible variant fixes, and ASR-backed fixes."""
    if not isinstance(corrected_zh, str) or len(original_zh) != len(corrected_zh):
        return False
    if _to_simplified(original_zh) == _to_simplified(corrected_zh):
        return False
    if _to_simplified(original_zh) == original_zh and _to_simplified(corrected_zh) != corrected_zh:
        return False
    if is_valid_homophone_edit(original_zh, corrected_zh):
        return True
    differences = [(a, b) for a, b in zip(original_zh, corrected_zh, strict=True) if a != b]
    if not differences or len(differences) > 2:
        return False
    # Accept replacing a near-homophone or ASR-confirmed 1-char variant with an established canonical Bible term
    # (e.g. 老江鱼->老犟驴, 玄心石->泉心石 when ASR heard 全心石, 二稿子->二狗子 when ASR heard 二狗子).
    asr_joined = "".join(asr_snippets or ())
    for term in canonical_terms or ():
        if len(term) >= 3 and term in corrected_zh and term not in original_zh:
            pos = corrected_zh.find(term)
            while pos != -1:
                orig_sub = original_zh[pos:pos + len(term)]
                if original_zh[:pos] + term + original_zh[pos + len(term):] == corrected_zh:
                    if is_near_homophone_phrase(orig_sub, term):
                        return True
                    single_diff = sum(a != b for a, b in zip(orig_sub, term)) == 1
                    if single_diff and asr_joined and (
                        term in asr_joined
                        or any(
                            is_near_homophone_phrase(asr_joined[k:k + len(term)], term)
                            for k in range(max(0, len(asr_joined) - len(term) + 1))
                        )
                    ):
                        return True
                pos = corrected_zh.find(term, pos + 1)
    diff_positions = [(i, a, b) for i, (a, b) in enumerate(zip(original_zh, corrected_zh, strict=True)) if a != b]
    for pos, a, b in diff_positions:
        if a in "0123456789" and b in "零〇一二两三四五六七八九":
            if {"0": "零〇", "1": "一", "2": "二两", "3": "三", "4": "四", "5": "五",
                    "6": "六", "7": "七", "8": "八", "9": "九"}.get(a, "") and b in {"0": "零〇", "1": "一", "2": "二两", "3": "三", "4": "四", "5": "五",
                    "6": "六", "7": "七", "8": "八", "9": "九"}[a]:
                continue
        if not (HAN_CHAR.fullmatch(a) and HAN_CHAR.fullmatch(b)):
            return False
        # Allow gendered third-person homophone repair (他 <-> 她 <-> 它)
        if a in {"他", "她", "它"} and b in {"他", "她", "它"}:
            continue
        if a in PROTECTED_HAN or b in PROTECTED_HAN:
            return False
        # Tone-insensitive same-syllable homophone (e.g. 4顿->4吨, 东京->东井, 喝茶->禾茬, 全新->泉心)
        if _pinyin_base_set(a).intersection(_pinyin_base_set(b)):
            continue
        # Non-homophone ASR-backed repair is restricted to a single visually confusable OCR pair
        # confirmed in local context by ASR (e.g. 被理->被埋, 相控->相抗, 吃永->吃水),
        # never arbitrary ASR word swaps (e.g. 制完->吃完, 出红砖->铺红砖, 走起->都听).
        if (len(diff_positions) == 1
                and _is_visual_ocr_pair(a, b)
                and _asr_confirms_char_in_context(original_zh, pos, b, asr_joined)):
            continue
        return False
    return True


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


def _format_transcript_lines(lines, start_idx=0, include_asr=False, include_time=False):
    rows = []
    prev_end = None
    for offset, line in enumerate(lines):
        tag = "F" if line.get("gender") == "female" else "M"
        text = effective_zh(line)
        prefix = ""
        if include_time and "start_ms" in line:
            if prev_end is not None and line["start_ms"] - prev_end > SCENE_GAP_MS:
                gap_s = round((line["start_ms"] - prev_end) / 1000)
                rows.append(f"--- scene break (+{gap_s}s) ---")
            sec = line["start_ms"] // 1000
            prefix = f"[{sec // 60:02d}:{sec % 60:02d}] "
            prev_end = line.get("end_ms", line["start_ms"])
        hint = ""
        if include_asr and line.get("subtitle_asr"):
            asr_joined = "".join(line["subtitle_asr"]).strip()
            if asr_joined and asr_joined != text and asr_joined != line["zh"]:
                hint = f"  (ASR heard: {asr_joined})"
        rows.append(f"{start_idx + offset + 1}.{prefix}[{tag}] {text}{hint}")
    return "\n".join(rows)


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
        if zh in seen_chars:
            prev = merged["characters"][seen_chars[zh]]
            merged["characters"][seen_chars[zh]] = {
                "zh": zh,
                "vi": entry["vi"] or prev.get("vi", ""),
                "gender": entry["gender"] or prev.get("gender", ""),
                "role": entry["role"] or prev.get("role", ""),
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


def format_bible_for_prompt(bible):
    """Render a compact, high-signal Film Bible string for repair and translation prompts."""
    if not bible:
        return ""
    parts = []
    if bible.get("summary"):
        parts.append(f"Plot context: {bible['summary']}")
    chars = bible.get("characters") or []
    if chars:
        rendered = "; ".join(
            (f"{c['zh']} → {c['vi']}" if c.get("vi") else c["zh"])
            + (f" ({', '.join(x for x in (c.get('gender', ''), c.get('role', '')) if x)})"
               if (c.get("gender") or c.get("role")) else "")
            for c in chars[:24] if c.get("zh")
        )
        if rendered:
            parts.append(f"Characters & kinship: {rendered}")
    glossary = bible.get("glossary") or []
    if glossary:
        rendered_items = []
        for g in glossary[:24]:
            if not g.get("zh"):
                continue
            note = _sanitize_glossary_meaning(g["zh"], g.get("meaning") or g.get("note") or "")
            label = f"{g['zh']} → {g['vi']}" if g.get("vi") else g["zh"]
            if note:
                label += f" ({note})"
            rendered_items.append(label)
        rendered = "; ".join(rendered_items)
        if rendered:
            parts.append(f"Key terms & artifacts: {rendered}")
    rels = bible.get("relationships") or []
    if rels:
        rendered = "; ".join(
            f"{r['pair']}: self='{r['self_vi']}', other='{r['other_vi']}'"
            for r in rels[:16] if r.get("pair") and r.get("self_vi") and r.get("other_vi")
        )
        if rendered:
            parts.append(f"Vietnamese pronoun conventions: {rendered}")
    return "\n".join(parts)


@contextmanager
def refine_server(log_path, context_size=16384, purpose="rà lỗi đồng âm", slots=1):
    from huggingface_hub import hf_hub_download

    exe = llama_exe()
    if not exe.is_file():
        raise RuntimeError("Thiếu llama-server CUDA. Chạy backend/bootstrap.ps1 hoặc đặt DUB_LLAMA_SERVER.")
    model = hf_hub_download(REFINE_MODEL, REFINE_FILE, revision=REFINE_REVISION, local_files_only=True)
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    opener = build_opener(ProxyHandler({}))
    api_key = secrets.token_hex(32)
    opener.addheaders.append(("Authorization", f"Bearer {api_key}"))
    endpoint = f"http://127.0.0.1:{port}"
    command = [
        str(exe), "-m", model, "--host", "127.0.0.1", "--port", str(port),
        # Each slot keeps the full per-request context (--no-kv-unified splits -c evenly between slots).
        "-c", str(context_size * slots), "--device", "CUDA0", "-ngl", "999", "--jinja",
        "--api-key", api_key, "-lv", "4",
        "--parallel", str(slots), "-fa", "on", "--cache-type-k", "q8_0", "--cache-type-v", "q8_0",
        "--no-kv-unified", "--cache-ram", "0",
    ]
    with log_path.open("wb") as log:
        child = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                if child.poll() is not None:
                    raise RuntimeError(f"llama-server (refine) thoát với mã {child.returncode}. Xem {log_path}")
                try:
                    with opener.open(endpoint + "/health", timeout=2) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError, OSError):
                    time.sleep(0.5)
            else:
                raise RuntimeError(f"llama-server (refine) chưa sẵn sàng sau 180 giây. Xem {log_path}")
            diagnostics = log_path.read_text(encoding="utf-8", errors="replace")
            layers = re.search(r"offloaded (\d+)/(\d+) layers to GPU", diagnostics)
            if not layers or layers.group(1) != layers.group(2) or int(layers.group(1)) == 0:
                raise RuntimeError(f"Không xác nhận được Qwen2.5-14B chạy hoàn toàn trên CUDA. Xem {log_path}")
            progress(0.02, f"Qwen2.5-14B CUDA đã nạp {layers.group(1)} lớp lên GPU để {purpose}.")
            yield opener, endpoint + "/v1/chat/completions"
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def _chat(opener, endpoint, system_prompt, user_prompt, max_tokens=1536, temperature=0.08):
    body = {
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "top_p": 0.85,
        "max_tokens": max_tokens,
        "seed": 42,
        "response_format": {"type": "json_object"},
    }
    request = Request(endpoint, data=json.dumps(body).encode("utf-8"),
                      headers={"Content-Type": "application/json"})
    with opener.open(request, timeout=180) as response:
        choice = json.load(response)["choices"][0]
    if choice.get("finish_reason") == "length":
        raise ValueError("LLM JSON response reached its token limit")
    return choice["message"]["content"] or ""


def build_film_bible(opener, endpoint, lines, chunk_size=BIBLE_CHUNK_LINES, source_title=""):
    """Pass 1: Read the film transcript in large rolling chunks to build one whole-film bible."""
    bible = _empty_bible()
    complete = True
    system = (
        "You are an expert Chinese film editor and story analyst. "
        "You analyze Mandarin film dialogue (from burned-in subtitles and ASR, which may occasionally "
        "contain homophone typos) and build a concise, consistent Film Bible with canonical Chinese names, "
        "roles, and domain terms in English. "
        "Output ONLY a valid JSON object with keys: summary, characters, glossary."
    )
    title_block = (
        f"Source video title hint (use as a clue to disambiguate Mandarin homophones when supported by dialogue): {source_title}\n\n"
        if source_title
        else ""
    )
    total_chunks = max(1, (len(lines) + chunk_size - 1) // chunk_size)

    def analyze_chunk(chunk, start, chunk_idx):
        nonlocal bible, complete
        transcript_text = _format_transcript_lines(chunk, start, include_time=True)
        prior_json = json.dumps(bible, ensure_ascii=False)
        user = (
            title_block
            + f"Existing Film Bible (update & keep canonical Chinese names consistent):\n{prior_json}\n\n"
            + f"Transcript chunk {chunk_idx + 1}/{total_chunks} ([M]=Male voice, [F]=Female voice):\n"
            + f"{transcript_text}\n\n"
            "Return ONLY a JSON object:\n"
            "{\n"
            '  "summary": "2-3 concise sentences summarizing the WHOLE film plot so far (accumulate earlier plot + this chunk, do not drop earlier events)",\n'
            '  "characters": [{"zh": "canonical Chinese person/spirit name", "gender": "male|female", "role": "short English role/kinship if explicitly stated"}],\n'
            '  "glossary": [{"zh": "proper place, artifact, herb, or special term as attested in Chinese", "meaning": "short English category/meaning"}]\n'
            "}\n"
            "Rules:\n"
            "- Only include real proper names/nicknames of characters or speaking beings in 'characters' (NOT objects/herbs/stones and NOT generic kinship words like 娘/爹/婶娘/大伯).\n"
            "- Only include proper places, magical artifacts, herbs, or domain-specific terms in 'glossary' (skip common everyday words like 水/盐/肉/地/钱/枯井).\n"
            "- In BOTH 'summary' and 'glossary', keep proper character and place names in Chinese characters (never pinyin like 'Lin Xiaoman' and never literal English calques).\n"
            "- Do NOT output Vietnamese translations in 'characters' or 'glossary'.\n"
            "- Output valid JSON only, no extra commentary."
        )
        try:
            raw = _chat(opener, endpoint, system, user, max_tokens=1792, temperature=0.1)
            parsed = extract_json_object(raw)
            if (not isinstance(parsed, dict) or not isinstance(parsed.get("summary"), str)
                    or not parsed["summary"].strip()
                    or any(not isinstance(parsed.get(field), list) for field in ("characters", "glossary"))):
                raise ValueError("Film Bible response is incomplete")
            bible = merge_bible(bible, parsed)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            if len(chunk) > 25:
                mid = len(chunk) // 2
                analyze_chunk(chunk[:mid], start, chunk_idx)
                analyze_chunk(chunk[mid:], start + mid, chunk_idx)
            else:
                complete = False
                warnings.warn(f"Film Bible: skipped lines {start + 1}–{start + len(chunk)}: {exc}")

    for chunk_idx, start in enumerate(range(0, len(lines), chunk_size)):
        analyze_chunk(lines[start:start + chunk_size], start, chunk_idx)
        progress(
            0.03 + 0.04 * (chunk_idx + 1) / total_chunks,
            f"Đã phân tích ngữ cảnh toàn phim ({chunk_idx + 1}/{total_chunks}).",
        )
    return bible, complete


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


def _bible_for_repair(bible, lines):
    """For Pass 2 proofreading, keep only recurring (>=2 mentions or variant-backed) glossary terms
    so a single-occurrence burned-in typo (e.g. 东京) does not block itself from being repaired."""
    if not bible or not lines:
        return bible
    all_text = "\n".join(effective_zh(row) for row in lines)
    filtered = dict(bible)
    confirmed_glossary = []
    for item in bible.get("glossary") or []:
        zh = str(item.get("zh", "")).strip()
        if not zh:
            continue
        if all_text.count(zh) >= 2:
            confirmed_glossary.append(item)
    filtered["glossary"] = confirmed_glossary
    return filtered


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
PERSON_GLOSSARY_ROLE_RE = re.compile(
    r"\b(?:girl|boy|woman|man|lady|sister|brother|general|officer|leader|nickname|character|person|spirit|demon|fairy|master|disciple|doctor|servant|guard)\b",
    re.IGNORECASE,
)
NON_CHARACTER_SUFFIXES = (
    "一族", "家族", "强者", "修士", "邪修", "边军", "土匪", "百姓", "军民",
    "护卫队", "商队", "军队", "兵团", "卫队", "国军", "大军",
    "殿下", "大人", "老爷", "先生", "县令",
    "之海", "丹", "草", "石", "剑", "符", "丸", "田", "炉", "茧", "丝", "谷", "米",
)
LITERAL_VI_PREFIXES = ("con ", "hòn ", "cục ", "viên ", "cái ", "chiếc ", "người ", "cô ", "chú ", "ông ", "bà ", "kẻ ", "thằng ", "đứa ")
ENGLISH_NAME_WORDS = frozenset({
    "spider", "bear", "rat", "mouse", "fox", "wolf", "tiger", "dragon", "snake", "bird",
    "lady", "girl", "boy", "man", "woman", "stone", "rock", "black", "white", "red",
    "rainbow", "robe", "general", "officer", "master", "demon", "spirit", "king", "queen",
    "prince", "princess", "lord", "sister", "brother", "uncle", "aunt", "doctor",
})
NON_VI_PINYIN_SYL_RE = re.compile(r"^(?:sh|zh|[fjwz])|[fjwz]")
ER_NON_NICKNAME_PREFIX = frozenset(
    "这那哪点会事话玩头边门劲份味样气声影活词曲歌信本伴"
    "人女孩男婴孤胎徒干亲义养宠娇傻乖小老大儿"
    "一二三四五六七八九十几半整满空早晚今明昨前后左右上下里外中间旁底顶角缝洞块条根张件个双对片串"
    "花鸟鱼马牛羊猪鸡鸭鹅水火风雨土泥沙灰烟灯光字画衣鞋帽裤裙碗盘瓶盒袋船车手脚眼嘴心耳鼻牙发皮肉骨血泪汤茶酒饭菜"
)
ER_PRECEDED_OBJECT_RE = re.compile(r"[一二两三四五六七八九十几这那哪每各某半满整个只条棵朵张块片串点些什么]$")
ER_VOCATIVE_FOLLOW = tuple("，,！!？?。我你您咱别快慢来去走听看说问帮救挡护躲跑逃等醒睡吃喝拿给大二三四五小哥姐弟妹娘爹妈爸师叔伯婶姑姨")


def promote_person_glossary_entries(bible):
    """Move misclassified person/nickname entries (e.g. '蛛儿 (spider girl)') from glossary to characters."""
    if not bible:
        return bible
    chars = list(bible.get("characters") or [])
    seen_chars = {str(c.get("zh", "")).strip() for c in chars if isinstance(c, dict)}
    kept_glossary = []
    for item in bible.get("glossary") or []:
        if not isinstance(item, dict):
            continue
        zh = str(item.get("zh", "")).strip()
        meaning = str(item.get("meaning") or item.get("note") or "").strip()
        is_person_like = (
            2 <= len(zh) <= 4
            and zh not in GENERIC_ROLE_ONLY
            and not zh.endswith(NON_CHARACTER_SUFFIXES)
            and bool(PERSON_GLOSSARY_ROLE_RE.search(meaning))
            and not any(w in meaning.lower() for w in ("stage", "cultivation", "kingdom", "country", "village", "county", "prefecture", "pill", "herb", "artifact", "weapon"))
        )
        if is_person_like:
            if zh not in seen_chars:
                gender = "female" if any(w in meaning.lower() for w in ("girl", "woman", "lady", "sister", "mother", "aunt", "fairy")) else "male"
                chars.append({"zh": zh, "vi": str(item.get("vi", "")).strip(), "gender": gender, "role": meaning})
                seen_chars.add(zh)
            continue
        kept_glossary.append(item)
    return {**bible, "characters": chars, "glossary": kept_glossary}


def extract_diminutive_nicknames(lines, bible):
    """Deterministically detect recurring vocative 2-char Chinese nicknames ending in 儿 missed by Pass 1."""
    if not bible or not lines:
        return bible
    counts = {}
    standalone = {}
    initial_voc = {}
    non_object_hits = {}
    for row in lines:
        zh = effective_zh(row).strip()
        if not zh:
            continue
        compact_zh = "".join(ch for ch in zh if HAN_CHAR.fullmatch(ch))
        if len(compact_zh) == 2 and compact_zh.endswith("儿") and compact_zh[0] not in ER_NON_NICKNAME_PREFIX:
            standalone[compact_zh] = standalone.get(compact_zh, 0) + 1
        for m in re.finditer(r"([\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF])儿", zh):
            cand = m.group(0)
            if cand[0] in ER_NON_NICKNAME_PREFIX:
                continue
            counts[cand] = counts.get(cand, 0) + 1
            if not ER_PRECEDED_OBJECT_RE.search(zh[:m.start()]):
                non_object_hits[cand] = non_object_hits.get(cand, 0) + 1
            if m.start() == 0:
                after = zh[m.end():]
                if not after or after.startswith(ER_VOCATIVE_FOLLOW):
                    initial_voc[cand] = initial_voc.get(cand, 0) + 1
    chars = list(bible.get("characters") or [])
    seen_chars = {str(c.get("zh", "")).strip() for c in chars if isinstance(c, dict)}
    added = set()
    for cand, cnt in sorted(counts.items(), key=lambda kv: -kv[1]):
        if cnt < 2 or non_object_hits.get(cand, 0) < 2:
            continue
        if standalone.get(cand, 0) >= 1 or initial_voc.get(cand, 0) >= 2:
            if cand not in seen_chars:
                chars.append({"zh": cand, "vi": "", "gender": "", "role": "diminutive nickname"})
                seen_chars.add(cand)
                added.add(cand)
    if not added:
        return bible
    glossary = [g for g in (bible.get("glossary") or []) if not (isinstance(g, dict) and str(g.get("zh", "")).strip() in added)]
    return {**bible, "characters": chars, "glossary": glossary}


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


def is_valid_character_vi_name(zh, vi):
    """Validate that a resolved Vietnamese character name is 1-for-1 Sino-Vietnamese (no Han, Pinyin, English, or literal noun)."""
    if not isinstance(vi, str):
        return False
    cleaned = " ".join(vi.strip().split())
    if not cleaned or len(cleaned) > 32 or HAN_CHAR.search(cleaned):
        return False
    if not any(ch.isalpha() for ch in cleaned):
        return False
    low = cleaned.lower()
    if any(low.startswith(prefix) for prefix in LITERAL_VI_PREFIXES):
        return False
    words = re.findall(r"[A-Za-zÀ-ỹ]+", cleaned)
    if not words:
        return False
    if all(HAN_CHAR.fullmatch(ch) for ch in zh) and len(words) != len(zh):
        return False
    if hanviet.name_mismatches(zh, cleaned):
        return False
    if any(w.lower() in ENGLISH_NAME_WORDS for w in words):
        return False
    try:
        from pypinyin import lazy_pinyin
        syls = [s.lower() for s in lazy_pinyin(zh)]
    except Exception:
        syls = []
    if syls and len(syls) == len(zh):
        concat_tokens = {
            "".join(syls[i:i + span])
            for span in (2, 3)
            for i in range(0, len(syls) - span + 1)
            if len("".join(syls[i:i + span])) >= 4
        }
        single_syls = set(syls)
        for w in words:
            if w.isascii():
                wl = w.lower()
                if wl in concat_tokens:
                    return False
                if wl in single_syls and NON_VI_PINYIN_SYL_RE.search(wl):
                    return False
    return True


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
    and remove generic roles or animal/flock nouns (e.g. '四十二只大鹅') mistakenly listed in characters."""
    if not bible or not lines:
        return bible
    all_text = "\n".join(effective_zh(row) for row in lines)
    cleaned = dict(bible)
    for group in ("characters", "glossary"):
        kept = []
        for item in (bible.get(group) or []):
            zh = str(item.get("zh", "")).strip()
            if not zh or zh not in all_text:
                continue
            if group == "characters":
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


def find_bible_variant_hints(text, canonical_terms, all_text, asr_snippets=()):
    """Find substrings in `text` that are near-homophones or ASR-confirmed variants of a dominant canonical Bible term."""
    hints = []
    seen = set()
    asr_joined = "".join(asr_snippets or ())
    # Include 2-char suffixes of >=4-char canonical terms (e.g. 镇泉金蟾 -> 金蟾) for exact homophone repair.
    expanded_terms = list(canonical_terms)
    seen_t = set(expanded_terms)
    for term in canonical_terms:
        if len(term) >= 4:
            suffix = term[-2:]
            if suffix not in seen_t and all_text.count(suffix) >= 4:
                expanded_terms.append(suffix)
                seen_t.add(suffix)
    for term in expanded_terms:
        tlen = len(term)
        if tlen < 2 or term in text:
            continue
        term_count = all_text.count(term)
        if tlen == 2 and term_count < 4:
            continue
        asr_confirms_term = bool(asr_joined) and (
            term in asr_joined
            or (tlen >= 3 and any(
                is_near_homophone_phrase(asr_joined[k:k + tlen], term)
                for k in range(max(0, len(asr_joined) - tlen + 1))
            ))
        )
        for pos in range(0, len(text) - tlen + 1):
            sub = text[pos:pos + tlen]
            if (sub, term) in seen or sub == term:
                continue
            sub_count = all_text.count(sub)
            if sub_count >= 2 and term_count < 2 * sub_count:
                continue
            if tlen == 2:
                if is_valid_homophone_edit(sub, term) and term_count >= max(4, 2 * sub_count):
                    seen.add((sub, term))
                    hints.append((sub, term))
                continue
            if is_near_homophone_phrase(sub, term) or (
                asr_confirms_term
                and all(HAN_CHAR.fullmatch(ch) for ch in sub)
                and sum(a != b for a, b in zip(sub, term)) == 1
            ):
                seen.add((sub, term))
                hints.append((sub, term))
    return hints


def _breaks_recurring_phrase(original_zh, corrected_zh, all_text, canonical_terms=()):
    """Block ASR-driven homophone regressions that replace a recurring >=2-char OCR compound
    (e.g. 金蟾->金蝉 or 救娘->舅娘) with an unattested word that is not a canonical Bible term."""
    if len(original_zh) != len(corrected_zh):
        return False
    # Allow if this edit introduces an attested canonical Bible term.
    if any(term in corrected_zh and term not in original_zh for term in canonical_terms or ()):
        return False
    changed = [i for i, (a, b) in enumerate(zip(original_zh, corrected_zh)) if a != b]
    for pos in changed:
        for start in (pos - 1, pos):
            if start < 0 or start + 2 > len(original_zh):
                continue
            old_bi = original_zh[start:start + 2]
            new_bi = corrected_zh[start:start + 2]
            if old_bi == new_bi:
                continue
            if all(HAN_CHAR.fullmatch(c) for c in old_bi + new_bi):
                if all_text.count(old_bi) >= 2 and all_text.count(new_bi) == 0:
                    return True
    return False


def repair_block(opener, endpoint, lines, start, end, bible):
    """Pass 2: Repair Mandarin homophones and burned-in subtitle typos in a 35-line block."""
    all_text = "\n".join(effective_zh(row) for row in lines)
    repair_bible = _bible_for_repair(bible, lines)
    canonical_terms = tuple(
        item["zh"] for group in ("characters", "glossary")
        for item in (bible.get(group) or [])
        if len(item.get("zh", "")) >= 3 and item["zh"] in all_text
    )
    ctx_before = _format_transcript_lines(lines[max(0, start - REPAIR_CONTEXT_LINES):start], max(0, start - REPAIR_CONTEXT_LINES))
    target_rows = []
    for offset, line in enumerate(lines[start:end]):
        text_i = effective_zh(line)
        asr_snippets = line.get("subtitle_asr") or ()
        asr_joined = "".join(asr_snippets).strip()
        variants = find_bible_variant_hints(text_i, canonical_terms, all_text, asr_snippets)
        # Do NOT flood high-confidence burned-in OCR lines with noisy ASR homophone guesses;
        # only expose (ASR heard: ...) for ASR-only lines, flagged Bible term variants,
        # or single-character visual OCR confusions (e.g. 被理 vs 被埋, 相控 vs 相抗).
        show_asr = (
            not line.get("subtitle_primary")
            or bool(variants)
            or _has_visual_ocr_asr_hint(text_i, asr_joined)
        )
        base_row = _format_transcript_lines([line], start + offset, include_asr=show_asr)
        if variants:
            v_str = ", ".join(
                f"{w} [{all_text.count(w)}×]→{r} [{all_text.count(r)}×]"
                for w, r in variants
            )
            base_row += f"  (possible Bible term typo: {v_str}?)"
        target_rows.append(base_row)
    target_text = "\n".join(target_rows)
    ctx_after = _format_transcript_lines(lines[end:min(len(lines), end + REPAIR_CONTEXT_LINES)], end)
    bible_summary = format_bible_for_prompt(repair_bible)
    system = (
        "You are a strict Mandarin Chinese film subtitle & ASR proofreader. "
        "Most lines come from high-accuracy burned-in subtitles, which are far more reliable than ASR on historical, "
        "classical, and technical terms. Fix ONLY clearly broken Chinese homophone/auto-subtitle typos, "
        "wrong gendered pronouns (他↔她↔它), or flagged Film Bible term typos:\n"
        "- If a line has '(possible Bible term typo: X [n×]→Y [m×]?)' where canonical Y strongly dominates X in the film and refers to the same character/item/place, replace X with Y.\n"
        "- If a line has '(ASR heard: ...)' that fixes a clear visual OCR typo (e.g. 被理→被埋, 相控→相抗, 吃永→吃水), prefer the contextually accurate wording.\n"
        "- Fix clearly absurd burned-in homophone typos contradicted by the scene (e.g. "
        "喝茶 sprouting rice → 禾茬; 4顿 harvested grain → 4吨; 亡命之图 → 亡命之徒; 当鸡仔 slaughtered → 当鸡宰; 搬动离合 → 扳动离合).\n"
        "Leave valid, idiomatic, historical, or technical OCR wording UNTOUCHED (e.g. 赈粮, 制完, 旧圆土窑, 贵地, 出红砖, 走起, 木石铁匠). "
        "Never paraphrase, add, or remove characters. "
        "Output ONLY a JSON object {\"<line_number>\": \"<corrected_zh>\"}. If no lines need correction, output {}."
    )
    profile = profile_for_bible(bible)
    if profile.confusions:
        attested = [pair for pair in profile.confusions if any(word in all_text for word in pair)]
        if attested:
            system += (" Genre homophone pairs that ASR often confuses (a hint only, never evidence by itself): "
                       + "; ".join("/".join(pair) for pair in attested[:12]) + ".")
    if profile.historical:
        system += (" Treat sects, places, ranks and cultivation terms as possible readings of a homophone "
                   "only when supported by scene meaning and attested spelling in the film. "
                   "A genre convention alone is insufficient evidence to edit a subtitle.")
    user = (
        f"{bible_summary}\n\n"
        f"Context before:\n{ctx_before}\n\n"
        f"Target lines to proofread:\n{target_text}\n\n"
        f"Context after:\n{ctx_after}\n\n"
        "Return ONLY a JSON object {\"<line_number>\": \"<corrected_zh>\"} containing ONLY the lines that had a clear error. "
        "Each corrected line MUST have the exact same character length as the original line."
    )
    raw = _chat(opener, endpoint, system, user, max_tokens=1536, temperature=0.05)
    parsed = extract_json_object(raw)
    if not isinstance(parsed, dict):
        raise ValueError("Expected a JSON object for homophone review")

    # Block introducing an unattested hallucinated glossary term OR breaking a recurring established term.
    unobserved_terms = [
        item["zh"] for group in ("characters", "glossary")
        for item in bible.get(group, [])
        if len(item.get("zh", "")) >= 2 and item["zh"] not in all_text
    ]
    established_terms = set()
    for group in ("characters", "glossary"):
        for item in bible.get(group, []):
            zh = item.get("zh", "")
            if len(zh) >= 2 and all_text.count(zh) >= 2:
                established_terms.add(zh)
            # Also protect 2-char suffixes of >=4-char canonical terms (e.g. 镇泉金蟾 -> 金蟾).
            if len(zh) >= 4 and all_text.count(zh[-2:]) >= 2:
                established_terms.add(zh[-2:])
    accepted = {}
    for key, value in parsed.items():
        try:
            line_num = int(str(key).strip())
        except ValueError:
            continue
        idx = line_num - 1
        if start <= idx < end and isinstance(value, str):
            original_zh = effective_zh(lines[idx])
            asr_snippets = lines[idx].get("subtitle_asr") or ()
            if (is_valid_contextual_edit(original_zh, value, asr_snippets, canonical_terms=canonical_terms)
                    and not _breaks_recurring_phrase(original_zh, value, all_text, canonical_terms=canonical_terms)
                    and not any(original_zh.count(term) != value.count(term) for term in unobserved_terms)
                    and not any(original_zh.count(term) > value.count(term) for term in established_terms)):
                accepted[idx] = value
    return accepted


def split_scene_blocks(lines):
    """Group dialogue into ~12-28 line blocks, breaking cleanly at >5s silence gaps."""
    if not lines:
        return []
    blocks = []
    start = 0
    for idx in range(1, len(lines)):
        gap = lines[idx].get("start_ms", 0) - lines[idx - 1].get("end_ms", 0)
        size = idx - start
        if size >= SCENE_BLOCK_MAX or (gap > SCENE_GAP_MS and size >= 12):
            blocks.append((start, idx))
            start = idx
    blocks.append((start, len(lines)))
    return blocks


def _clean_pronoun(value, valid_set):
    cleaned = " ".join(str(value or "").strip().lower().split())
    return cleaned if cleaned in valid_set else ""


PRONOUN_TRIGGER_RE = re.compile(r"[我你您咱俺吾汝]|本王|本官|本座|老娘|在下|小女子|末将|属下|臣")
HISTORICAL_MARKERS = (
    "筑基", "金丹", "元婴", "炼气", "练气", "邪修", "修士", "法力", "灵力", "丹田", "道长", "仙子", "老祖", "老魔",
    "娘娘", "将军", "大人", "县令", "县尊", "知州", "朝廷", "皇上", "陛下", "本王", "本官", "殿下", "王爷",
    "老爷", "公子", "姑娘", "师父", "前辈", "衙役", "官军", "银两", "大周", "大明", "末将", "在下", "小女子",
)
COMBAT_HOSTILE_RE = re.compile(
    r"(?:杀|耗死|一起死|该死|死无|剑|阵被破|围攻|滚|跪|奸细|冒充|放开|突围|处斩|妖孽|贼|寇"
    r"|若敢|敢伤|求生不得|怪不得我|别怪我|找死|送死|拿命来|不客气)"
)
THIRD_PERSON_PREFIX_RE = re.compile(r"(?:请|找|见|杀|抓|救|怕|被|跟|随|像|是|的|叫|称|问|替|帮|给|向|让|叫他|连)$")
REL_CODES = frozenset({
    "enemy", "to_superior", "superior_to_inferior", "elder_to_young", "young_to_elder",
    "lovers", "child_to_mother", "mother_to_child", "child_to_father", "father_to_child",
    "peer", "monologue",
})


def is_historical_film(lines, bible=None):
    """Detect ancient/historical/xianxia Chinese film setting from attested dialogue markers."""
    sample = "\n".join(effective_zh(row) for row in (lines or ()))
    if bible and bible.get("summary"):
        sample += "\n" + str(bible["summary"])
    return sum(1 for m in HISTORICAL_MARKERS if m in sample) >= 3


def _is_direct_title_in_context(title, nearby_zh):
    """True when a Chinese title (e.g. 娘娘, 师父, 将军) appears as a plausible addressee, not purely a 3rd-person object."""
    if not title or title not in nearby_zh:
        return False
    for m in re.finditer(re.escape(title), nearby_zh):
        before = nearby_zh[max(0, m.start() - 2):m.start()]
        if not THIRD_PERSON_PREFIX_RE.search(before):
            return True
    return False


DEFERENTIAL_RELS = ("to_superior", "young_to_elder")
# Insults aimed at the listener: nobody calls a superior or an elder these.
# Only an insult aimed at the listener counts ("你这畜生", "混账东西，你…"), not one about a third party,
# an animal, or the speaker running themself down.
INSULT_RE = re.compile(r"(?:你|你们)(?:这|个|这个|这些|这群|这帮)?(?:畜生|混账|混蛋|王八蛋|蠢货|废物|贱人|狗东西|兔崽子|白眼狼|不要脸的|死丫头|臭小子|小崽子|败家子|奸臣|小人(?!物)|逆贼|奸贼|狗官)"
                       r"|^(?:畜生|混账|混蛋|王八蛋|蠢货|废物|贱人|狗东西|兔崽子|白眼狼|不要脸的|死丫头|臭小子|小崽子|败家子)(?:东西)?(?:[，,！!]|你)")
# Self-aggrandizing first person (本官 / 本王 / 朕 …): the speaker talks down, never up.
# Not inside another word (日本官员, 根本官司, 书本王子, 基本座位, 笔记本, 一本座右铭) and not 本 = "originally"
# after a pronoun (我本将心托明月, 他本将离去, 我本帅哥).
AUTHORITY_SELF_RE = re.compile(r"(?<![日根基书资版课剧原样账记一两几这那我你他她它们])"
                               r"(?:本官(?![员方司僚网])|本王(?![子朝国牌])|本座(?![位椅右])"
                               r"|本宫|本将(?:军|(?![心来要是会就欲]))|本帅(?![哥气])|本府(?![县城])|本县(?![城人])|本侯|本尊|朕|寡人)")
# A subordinate's own self-reference or a plural "we": that turn is somebody else answering the official.
# 臣 / 小人 inside an insult or a third-party noun (你这奸臣, 你这小人, 忠臣, 大臣) is not self-reference.
SUBORDINATE_SELF_RE = re.compile(r"属下|下官|末将|(?<![这个卑鄙真伪])小人|卑职|草民|民女|(?<![奸佞忠大权重贼逆乱功朝群这个老])臣"
                                 r"|微臣|老臣|奴婢|在下|晚辈|弟子|我们|咱们")
# A challenge thrown back at the official (你敢！ / 你说什么 / 你凭什么 / 你算什么): the other person is answering.
RETORT_RE = re.compile(r"^(?:你们?)(?:敢|竟敢|怎敢|凭什么|说什么|胡说|血口喷人|含血喷人|欺人太甚)"
                       r"|^你们?(?:是谁|是什么人|算什么|算老几|想怎样|想干什么)")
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


def _not_the_officials_order(line_zh):
    """An official's run only carries on through lines that still address 你/你们 and are not a subordinate's reply.

    Gender is the only voice cue, so a neighbouring '我…' or '属下明白' may be another person of the same gender."""
    text = (line_zh or "").strip(" …“”\"「」")
    return bool(SUBORDINATE_SELF_RE.search(text) or RETORT_RE.search(text)) or "你" not in text


def _opens_with_address(line_zh, bible, profile):
    """True when a line opens by calling someone: a bible name or a profile title followed by a pause or 你."""
    text = (line_zh or "").lstrip(" …“\"「")
    words = [str(c.get("zh", "")).strip() for c in (bible or {}).get("characters") or []]
    words += [title["zh"] for title in profile.titles]
    return any(word and text.startswith(word) and text[len(word):len(word) + 1] in VOCATIVE_FOLLOW for word in words)


# A turn that opens by calling the listener mother or father (娘，… / 爹你…) is spoken by the child.
PARENT_VOCATIVE_RE = re.compile(r"^[\s\"'“‘「『]*(?:(娘亲|娘|妈妈|妈|母亲)|(爹爹|爹|爸爸|爸|父亲))(?=大人|[\s，,！!、。？?你您]|$)")


def parent_vocative_relation(line_zh):
    """child_to_mother / child_to_father when the line addresses a parent, else ''."""
    match = PARENT_VOCATIVE_RE.match(line_zh or "")
    if not match:
        return ""
    return "child_to_mother" if match.group(1) else "child_to_father"


def map_relation_to_pronouns(rel, speaker_gender, addressee_gender, line_zh, nearby_zh, historical):
    """Deterministically map a universal social relationship + genders to idiomatic Vietnamese xưng hô."""
    sg = "F" if speaker_gender == "female" else "M"
    ag = addressee_gender if addressee_gender in ("M", "F") else ""
    plural_you = any(p in line_zh for p in ("你们", "诸位", "各位", "尔等"))
    has_benwang = "本王" in line_zh
    has_benguan = "本官" in line_zh
    has_laoniang = "老娘" in line_zh

    # The model sometimes turns the roles round (娘你已经数了十几遍 as mother_to_child).
    if rel in ("mother_to_child", "father_to_child") and parent_vocative_relation(line_zh):
        rel = parent_vocative_relation(line_zh)

    # Promote historical/xianxia combat/threat lines to hostile/martial register (ta / ngươi).
    if historical and rel in ("peer", "to_superior") and COMBAT_HOSTILE_RE.search(line_zh):
        rel = "enemy"

    s, o = "", ""
    if rel == "enemy":
        s = "bản vương" if has_benwang else ("bản quan" if has_benguan else ("bà đây" if has_laoniang and sg == "F" else "ta"))
        o = "các ngươi" if plural_you else "ngươi"
    elif rel == "to_superior":
        if plural_you:
            s = "tại hạ" if (historical and sg == "M" and "在下" in line_zh) else ("ta" if historical else "tôi")
            o = "các vị" if historical else "mọi người"
        elif ag == "F" and _is_direct_title_in_context("娘娘", nearby_zh):
            s = "tại hạ" if (historical and sg == "M") else ("vãn bối" if historical else "tôi")
            o = "nương nương"
        elif ag == "F" and any(_is_direct_title_in_context(k, nearby_zh) for k in ("夫人", "仙子", "前辈", "老祖")):
            s = "tại hạ" if (historical and sg == "M") else ("vãn bối" if historical else "tôi")
            o = "ngài"
        elif any(_is_direct_title_in_context(k, nearby_zh) for k in ("陛下", "皇上")):
            s = "thần"
            o = "bệ hạ"
        elif ag != "F" and any(_is_direct_title_in_context(k, nearby_zh) for k in ("王爷", "殿下", "王上")):
            s = "tại hạ" if sg == "M" else "tiểu nữ"
            o = "điện hạ"
        elif ag != "F" and any(_is_direct_title_in_context(k, nearby_zh) for k in ("大人", "县尊")):
            s = "thuộc hạ" if "属下" in nearby_zh else "tôi"
            o = "đại nhân"
        elif ag != "F" and _is_direct_title_in_context("将军", nearby_zh) and "末将" in nearby_zh:
            s = "mạt tướng"
            o = "tướng quân"
        elif any(_is_direct_title_in_context(k, nearby_zh) for k in ("师父", "师傅")) and not any(k in line_zh for k in ("请师傅", "请师父")):
            s = "con"
            o = "sư phụ"
        else:
            s = "tại hạ" if ("在下" in line_zh) else ("cháu" if (not historical and sg == "F") else "tôi")
            o = "ngài"
    elif rel == "superior_to_inferior":
        s = "bản vương" if has_benwang else ("bản quan" if has_benguan else "ta")
        o = "các ngươi" if plural_you else "ngươi"
    elif rel == "elder_to_young":
        s = "ta" if historical else ("bà" if sg == "F" else "ông")
        o = "các cháu" if plural_you else "cháu"
    elif rel == "young_to_elder":
        s = "cháu"
        if historical and any(k in nearby_zh for k in ("神", "仙", "老祖", "前辈", "老爷", "大人")):
            o = "ngài"
        else:
            o = "bà" if ag == "F" else "ông"
    elif rel == "lovers":
        if sg == "M":
            s, o = "anh", "em"
        else:
            s, o = "em", "anh"
    elif rel == "child_to_mother":
        s, o = "con", "mẹ"
    elif rel == "mother_to_child":
        s, o = "mẹ", "con"
    elif rel == "child_to_father":
        s, o = "con", ("cha" if historical else "bố")
    elif rel == "father_to_child":
        s, o = ("cha" if historical else "bố"), "con"
    elif rel == "peer":
        if historical:
            s = "ta" if any(k in line_zh for k in ("杀", "战", "剑", "阵", "死")) else "tôi"
            if plural_you:
                o = "các huynh đệ" if ag == "M" else "mọi người"
            elif ag == "F":
                o = "cô nương" if "姑娘" in nearby_zh else "cô"
            elif ag == "M":
                if any(k in line_zh for k in ("哥", "兄")):
                    o = "anh"
                elif s == "ta":
                    o = "ngươi"
                elif sg == "M":
                    o = "huynh"
                else:
                    o = ""
            else:
                o = "ngươi" if s == "ta" else ""
        else:
            s = "tôi"
            o = "mọi người" if plural_you else ("cô" if ag == "F" else ("anh" if ag == "M" else ""))
    elif rel == "monologue":
        s = "ta" if historical else "tôi"
        o = ""

    # Register & gender consistency guards.
    if o in ("ngươi", "các ngươi") and s == "tôi":
        s = "ta"
    if sg == "M" and s in FEMALE_ONLY_PRONOUNS:
        s = "ta" if historical else "tôi"
    if sg == "F" and s in MALE_ONLY_PRONOUNS:
        s = "ta" if historical else "tôi"
    if s and o and s == o:
        o = ""
    return s, o


def _scene_bible_summary(bible, lines, start, end):
    """Include plot summary + ONLY characters active in this scene window so Pass 3 never hallucinates off-screen roles."""
    window_text = "\n".join(
        effective_zh(lines[i])
        for i in range(max(0, start - 8), min(len(lines), end + 5))
    )
    chars = []
    for c in (bible.get("characters") or []):
        zh = str(c.get("zh", "")).strip()
        if zh and (zh in window_text or (len(zh) >= 3 and zh[-2:] in window_text)):
            role = str(c.get("role") or "").strip()
            g = str(c.get("gender") or "").strip()
            meta = ", ".join(p for p in (g, role) if p)
            chars.append(f"{zh} ({meta})" if meta else zh)
    parts = []
    if bible.get("summary"):
        parts.append(f"Film plot: {bible['summary']}")
    if chars:
        parts.append("Characters active in this scene: " + "; ".join(chars))
    return "\n".join(parts)


def annotate_scene_turns(opener, endpoint, lines, start, end, bible, historical=False):
    """Pass 3: Classify speaker-to-addressee social relationships per scene and deterministically map to Vietnamese xưng hô."""
    marked = [idx for idx in range(start, end) if PRONOUN_TRIGGER_RE.search(effective_zh(lines[idx]))]
    if not marked:
        return {}
    ctx_rows = []
    if start > 0:
        for j in range(max(0, start - 4), start):
            tag_j = "F" if lines[j].get("gender") == "female" else "M"
            zh_j = effective_zh(lines[j])
            disc_j = lines[j].get("discourse") or {}
            rel_tag = f" (prev_relation={disc_j['rel']})" if disc_j.get("rel") and (lines[start].get("start_ms", 0) - lines[j].get("end_ms", 0) <= SCENE_GAP_MS) else ""
            ctx_rows.append(f"L{j + 1} [{tag_j}]{rel_tag}: {zh_j}")
    ctx_before = "\n".join(ctx_rows)
    target_rows = []
    for idx in range(start, end):
        zh = effective_zh(lines[idx])
        tag = "F" if lines[idx].get("gender") == "female" else "M"
        star = "*" if idx in marked else " "
        target_rows.append(f"{star}L{idx + 1} [{tag}]: {zh}")
    req_keys = ", ".join(str(idx + 1) for idx in marked)
    system = (
        "You are a film dialogue analyst classifying speaker-to-addressee social relationships for Chinese film lines marked with '*'.\n"
        "For EVERY '*'-marked line number, output [relation, addressee_gender] where:\n"
        "- relation is EXACTLY ONE of: enemy, to_superior, superior_to_inferior, elder_to_young, young_to_elder, "
        "lovers, child_to_mother, mother_to_child, child_to_father, father_to_child, peer, monologue.\n"
        "- addressee_gender is 'M' (male), 'F' (female), or 'U' (plural/unknown/monologue).\n"
        "Strict rules:\n"
        "1. Include EVERY requested line number in \"r\" — do NOT skip any '*'-marked line.\n"
        "2. If Preceding context shows '(prev_relation=...)' within the same ongoing conversation (same two speakers continuing directly), keep that same relation consistent unless a new speaker enters or the relationship shifts.\n"
        "3. Track WHO speaks to WHOM from dialogue wording, film plot, active scene characters, and [M]/[F] voice tags:\n"
        "   - Calling a titled superior (e.g. X娘娘, X大人, X将军, X王, X前辈) and asking them to help/keep a promise = 'to_superior' with the titled person's gender (e.g. 娘娘/夫人/仙子 is 'F').\n"
        "   - A powerful female lady/queen/elder/cultivator fighting or threatening a rival/enemy = 'enemy' (NOT 'to_superior').\n"
        "   - Mortal enemies, rivals, impostors, spies, or combat/threat opponents = 'enemy'.\n"
        "   - Romantic couple / lovers expressing affection or planning life together = 'lovers' (M→F uses 'F'; F→M uses 'M').\n"
        "   - A royal prince/king/general/elder speaking down to a subordinate or subject = 'superior_to_inferior'; subordinate addressing them respectfully = 'to_superior'.\n"
        "   - An ancient spirit or village elder questioning a young child/girl = 'elder_to_young'; young child/girl replying = 'young_to_elder'.\n"
        "   - Plural commands to troops/followers (你们立刻突围/继续/动手) = 'superior_to_inferior' or 'enemy' (addressee 'U'), NEVER 'to_superior'.\n"
        "Output ONLY valid JSON: {\"r\": {\"<line_number>\": [\"<relation>\", \"M|F|U\"], ...}}."
    )
    scene_ctx = _scene_bible_summary(bible, lines, start, end)
    user = (
        (f"{scene_ctx}\n\n" if scene_ctx else "")
        + (f"Preceding context:\n{ctx_before}\n\n" if ctx_before else "")
        + "Target scene lines:\n" + "\n".join(target_rows) + "\n\n"
        + f"Required line numbers in \"r\": [{req_keys}]"
    )
    raw = _chat(opener, endpoint, system, user, max_tokens=1024, temperature=0.05)
    parsed = extract_json_object(raw)
    r_map = parsed.get("r", parsed) if isinstance(parsed, dict) else {}
    if not isinstance(r_map, dict):
        return {}

    raw_rels = {}
    for idx in marked:
        val = r_map.get(str(idx + 1))
        if isinstance(val, list) and val:
            rel = str(val[0] or "").strip().lower()
            ag = str(val[1] if len(val) > 1 else "U").strip().upper()
            if rel in REL_CODES:
                raw_rels[idx] = (rel, ag if ag in ("M", "F", "U") else "U")

    # Fill any rare skipped '*'-marked line from the nearest same-gender annotated turn within 3.5s.
    for idx in marked:
        if idx in raw_rels:
            continue
        g_i = lines[idx].get("gender")
        t_i = lines[idx].get("start_ms", 0)
        best = None
        best_dist = 3501
        for other_idx, pair in raw_rels.items():
            if lines[other_idx].get("gender") == g_i:
                dist = abs(lines[other_idx].get("start_ms", 0) - t_i)
                if dist < best_dist:
                    best_dist = dist
                    best = pair
        if best is not None:
            raw_rels[idx] = best

    result = {}
    profile = profile_for_bible(bible)
    # A speaker who hails the listener by bare name or insults them is not deferring to them: demote the
    # whole unbroken run of that speaker's deferential turns, not just the one line that shows it.
    # A speaker who calls themself 本官/本王 is talking down: the run becomes superior_to_inferior.
    demoted = {}
    ordered = sorted(raw_rels)
    for idx in ordered:
        text_i = effective_zh(lines[idx])
        if raw_rels[idx][0] not in DEFERENTIAL_RELS or DEFERENCE_IN_LINE_RE.search(text_i):
            continue
        # 本官 / 本尊 are self-reference only in a period setting; a modern line says 本尊 = "the real person".
        if historical and AUTHORITY_SELF_RE.search(text_i):
            target = "superior_to_inferior"
        elif INSULT_RE.search(INNER_PUNCT_RE.sub("", text_i)) or bare_name_vocative(text_i, bible, profile):
            target = "peer"
        else:
            continue
        run = [idx]
        for step in (-1, 1):
            j, prev = idx + step, idx
            # Stop at a pause, another voice, a non-deferential turn, or a turn that calls someone by name or title.
            while (0 <= j < len(lines) and lines[j].get("gender") == lines[idx].get("gender")
                   and abs(lines[j].get("start_ms", 0) - lines[prev].get("start_ms", 0)) <= 4000
                   and (j not in raw_rels or raw_rels[j][0] in DEFERENTIAL_RELS)
                   and not DEFERENCE_IN_LINE_RE.search(effective_zh(lines[j]))
                   and not _opens_with_address(effective_zh(lines[j]), bible, profile)
                   and not (target == "superior_to_inferior" and _not_the_officials_order(effective_zh(lines[j])))):
                run.append(j)
                prev, j = j, j + step
        for k in run:
            if k in raw_rels and demoted.get(k) != "superior_to_inferior":
                demoted[k] = target
    for idx, (rel, ag) in raw_rels.items():
        text_i = effective_zh(lines[idx])
        if idx in demoted:
            rel = demoted[idx]
        if rel in ("mother_to_child", "father_to_child") and parent_vocative_relation(text_i):
            rel = parent_vocative_relation(text_i)
        nearby = " ".join(effective_zh(lines[j]) for j in range(max(0, idx - 4), min(len(lines), idx + 2)))
        s, o = map_relation_to_pronouns(rel, lines[idx].get("gender"), ag, text_i, nearby, historical)
        if s or o:
            result[idx] = {"s": s, "o": o, "rel": rel, "c": False}
    return result


ADMIN_PLACE_RE = re.compile(r"[\u4e00-\u9fff][州郡县]")
# 知州 / 知县 are offices and 本县 / 该州 / 各州 point at a place without naming it.
ADMIN_PLACE_NOT_NAME = frozenset("知本该此各全邻外一两几每某")
ADMIN_PLACE_VI_WORDS = frozenset(("châu", "quận", "huyện"))


def add_attested_places(bible, lines, minimum=2):
    """Add administrative places the Bible missed (青州 said seven times) so every line names them alike.

    Only a word the VietPhrase table knows as a proper name (capitalized) is added: 一个州 or ASR noise is not."""
    if not bible:
        return bible
    known = {str(item.get("zh", "")) for group in ("characters", "glossary") for item in bible.get(group) or []}
    counts = {}
    for line in lines:
        text = effective_zh(line)
        for match in ADMIN_PLACE_RE.finditer(text):
            # Try the two-character name before the one-character one (在青州 is 青州).
            end = match.end()
            for size in (3, 2):
                zh = text[end - size:end]
                if len(zh) == size and HAN_CHAR.fullmatch(zh[0]) and vietphrase.lookup(zh):
                    counts[zh] = counts.get(zh, 0) + 1
                    break
    added = []
    for zh, count in sorted(counts.items()):
        vi = vietphrase.lookup(zh)
        if count < minimum or zh in known or any(zh in other or other in zh for other in known if len(other) >= 2):
            continue
        words = vi.split()
        if (zh[0] in ADMIN_PLACE_NOT_NAME or not vi[0].isupper() or len(words) != len(zh)
                or not {words[0].lower(), words[-1].lower()} & ADMIN_PLACE_VI_WORDS):
            continue
        added.append({"zh": zh, "vi": vi, "vi_source": "vietphrase", "meaning": "place"})
    if not added:
        return bible
    return {**bible, "glossary": list(bible.get("glossary") or []) + added}


def _repair_block_split(opener, endpoint, lines, start, end, bible):
    """Repair a block; when the model's JSON outgrows its token budget, review each half on its own."""
    try:
        return repair_block(opener, endpoint, lines, start, end, bible)
    except ValueError as exc:
        if "token limit" not in str(exc) or end - start < 8:
            raise
        middle = (start + end) // 2
        fixes = dict(_repair_block_split(opener, endpoint, lines, start, middle, bible))
        fixes.update(_repair_block_split(opener, endpoint, lines, middle, end, bible))
        return fixes


def refine_transcript(lines, source_path, bible_path, refined_path, log_path):
    """Build Rolling Film Bible, repair homophones/typos, and annotate scene discourse with disk caching."""
    if not lines:
        return lines, _empty_bible()

    source_title = os.environ.get("DUB_SOURCE_TITLE", "").strip()
    genre = (os.environ.get("DUB_TRANSLATION_PROFILE") or "auto").strip()
    requested = None if genre == "auto" else load_profile(resolve_profile_id(genre))
    genre_key = f":profile={requested.fingerprint}".encode("utf-8") if requested else b":profile=auto"
    cache_key = hashlib.sha256(
        genre_key + source_path.read_bytes()
        + f":{REFINE_REVISION}:{REFINE_VERSION}:title={source_title}".encode("utf-8")
    ).hexdigest()
    try:
        cached_bible = read_json(bible_path)
        cached_refined = read_json(refined_path)
        if (cached_bible.get("key") == cache_key
                and cached_refined.get("key") == cache_key
                and isinstance(cached_refined.get("lines"), list)
                and len(cached_refined["lines"]) == len(lines)):
            progress(0.18, "Đã nạp Hồ sơ phim, sửa lỗi đồng âm và ngữ cảnh xưng hô từ checkpoint.")
            return cached_refined["lines"], cached_bible["bible"]
    except (OSError, ValueError, TypeError, KeyError):
        pass

    # Concurrent requests batch on the GPU. Blocks and scenes run in waves of `slots`: a wave sees every
    # repair and relation of the waves before it, so one slot reproduces the sequential pass exactly.
    slots = bounded_env_int("DUB_REFINE_SLOTS", 3, maximum=4)
    progress(0.0, "Đang nạp Qwen2.5-14B trên GPU để phân tích ngữ cảnh và sửa lỗi đồng âm.")
    with refine_server(log_path, slots=slots) as (opener, endpoint), ThreadPoolExecutor(max_workers=slots) as pool:
        bible, complete = build_film_bible(opener, endpoint, lines, source_title=source_title)
        bible = deduplicate_bible(bible, lines)
        if requested:
            bible["profile"] = {"id": requested.id, "version": requested.version, "fingerprint": requested.fingerprint}

        refined = [dict(line) for line in lines]
        total_blocks = max(1, (len(lines) + REPAIR_BLOCK_LINES - 1) // REPAIR_BLOCK_LINES)
        fix_count = 0
        blocks = [(start, min(len(lines), start + REPAIR_BLOCK_LINES))
                  for start in range(0, len(lines), REPAIR_BLOCK_LINES)]
        done_blocks = 0
        for wave in range(0, len(blocks), slots):
            batch = blocks[wave:wave + slots]
            futures = [pool.submit(_repair_block_split, opener, endpoint, refined, start, end, bible) for start, end in batch]
            for (start, end), future in zip(batch, futures):
                try:
                    fixes = future.result()
                except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                    complete = False
                    warnings.warn(f"Homophone review: skipped lines {start + 1}–{end}: {exc}")
                    fixes = {}
                for idx, corrected in fixes.items():
                    if corrected != refined[idx]["zh"]:
                        refined[idx]["zh_corrected"] = corrected
                        fix_count += 1
                done_blocks += 1
                progress(
                    0.08 + 0.10 * done_blocks / total_blocks,
                    f"Đã rà lỗi đồng âm {end}/{len(lines)} câu ({fix_count} câu được chỉnh sửa).",
                )
        bible = _prune_unattested_bible(bible, refined)
        bible = promote_person_glossary_entries(bible)
        bible = extract_diminutive_nicknames(refined, bible)
        if requested:
            profile = requested
        else:
            sample = "\n".join(effective_zh(row) for row in refined) + "\n" + str(bible.get("summary", ""))
            profile = load_profile(resolve_profile_id("auto", sample))
            if profile.id == "base" and is_historical_film(refined, bible):
                profile = load_profile("co-trang")
            bible["profile"] = {"id": profile.id, "version": profile.version, "fingerprint": profile.fingerprint,
                                "detected": True}
        historical = profile.historical
        bible["setting"] = "historical" if historical else "general"
        bible = finalize_bible_names(bible, profile)
        bible = add_attested_places(bible, refined)

        scene_blocks = split_scene_blocks(refined)
        total_scenes = max(1, len(scene_blocks))
        annotated_count = 0
        done_scenes = 0
        for wave in range(0, len(scene_blocks), slots):
            batch = scene_blocks[wave:wave + slots]
            futures = [pool.submit(annotate_scene_turns, opener, endpoint, refined, s_start, s_end, bible,
                                   historical=historical) for s_start, s_end in batch]
            for (s_start, s_end), future in zip(batch, futures):
                try:
                    turns = future.result()
                except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                    complete = False
                    warnings.warn(f"Pronoun discourse review: skipped lines {s_start + 1}–{s_end}: {exc}")
                    turns = {}
                for idx, disc in turns.items():
                    refined[idx]["discourse"] = disc
                    annotated_count += 1
                done_scenes += 1
                progress(
                    0.15 + 0.03 * done_scenes / total_scenes,
                    f"Đã phân tích vai vế xưng hô {done_scenes}/{total_scenes} cảnh ({annotated_count} câu).",
                )

    saved_key = cache_key if complete else None
    write_json(bible_path, {"key": saved_key, "bible": bible})
    write_json(refined_path, {"key": saved_key, "lines": refined})
    return refined, bible


def check_filename_context(title, output_path):
    """Evaluate a standalone video filename with Qwen2.5-14B to decide if it carries useful translation context."""
    cleaned = (title or "").strip()
    if len(cleaned) < 4:
        write_json(output_path, {"use_title": False, "reason": "Filename too short"})
        return
    system = (
        "You evaluate whether a video filename alone contains specific character names, object/artifact names, "
        "or concrete story/plot context (in Vietnamese, Chinese, or English) that would help translate a Chinese film.\n"
        "Rules:\n"
        "- Return {\"use_title\": true} if the filename names concrete story elements, characters, artifacts, or plot "
        "(e.g., 'Tây Du Ký - Tôn Ngộ Không Đại Náo Thiên Cung', '白蛇传之断桥相会').\n"
        "- Return {\"use_title\": false} if the filename is generic, technical, numeric, random, or too vague "
        "(e.g., 'VID_20261203_102233', 'ep05_final_v2', 'Download (3)', 'Phim hay 2026 full HD', 'clip_test_5min', 'video1').\n"
        "Return ONLY valid JSON: {\"use_title\": true|false, \"reason\": \"short reason\"}."
    )
    log_path = output_path.with_name(output_path.stem + "-check-title.log")
    use_title = False
    reason = "Unable to classify"
    try:
        with refine_server(log_path, context_size=1024) as (opener, endpoint):
            raw = _chat(opener, endpoint, system, f"Video filename: {cleaned}", max_tokens=128, temperature=0.0)
            parsed = extract_json_object(raw)
            use_title = bool(parsed.get("use_title"))
            reason = str(parsed.get("reason", "")).strip()
    except Exception as exc:
        reason = str(exc)
    finally:
        log_path.unlink(missing_ok=True)
    write_json(output_path, {"use_title": use_title, "reason": reason})

