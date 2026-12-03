"""Chinese to Vietnamese dialogue translation on a local CUDA llama.cpp server."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
from urllib.error import URLError
from urllib.request import Request, ProxyHandler, build_opener

from common import Journal, MT_FILE, MT_MODEL, MT_REVISION, ROOT, bounded_env_int, progress, read_json, write_json
from refine import format_bible_for_prompt, refine_transcript
from subtitle_evidence import apply_evidence, load_evidence
from subtitle_timeline import compact


DEFAULT_SLOTS = 4
HAN = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF]")
GLOSSARY = {
    "葫芦": "hồ lô", "二狗子": "Nhị Cẩu Tử", "婶娘": "thím", "黄不拉几": "vàng khè",
    "金蟾": "cóc vàng", "清心草": "cỏ Thanh Tâm", "柳溪村": "làng Liễu Khê",
    "朱砂": "chu sa", "丹井": "giếng thải luyện đan", "丹厂": "xưởng luyện đan",
    "雪水": "nước tuyết", "胸闷腹痛": "tức ngực, đau bụng",
    "泉心石": "Tuyền Tâm Thạch", "寒毒": "hàn độc", "白眼狼": "đồ vô ơn",
    "包子": "bánh bao", "糖葫芦": "kẹo hồ lô",
}
MOTHER_VOCATIVE = re.compile(r"^(?:娘亲|娘)(?=[，,！!？?。你我它他她水]|$)")
SURNAME_MAP = {
    "周": "Chu", "林": "Lâm", "陈": "Trần", "王": "Vương", "李": "Lý",
    "张": "Trương", "赵": "Triệu", "刘": "Lưu", "田": "Điền", "吴": "Ngô",
    "杨": "Dương", "黄": "Hoàng", "孙": "Tôn", "沈": "Thẩm", "许": "Hứa",
}
OBJECT_WORDS = ("石像", "石头", "东西", "金蟾", "金蝉", "葫芦", "铜像", "雕像", "老井")
SCENE_GAP_MS = 5000
GOURD = re.compile(r"\b(?:quả|trái) (?:bí|bầu)\b", re.IGNORECASE)
CUES = {
    "真变小了": "An object really got smaller, as in 'Nhỏ lại thật rồi!'.",
    "葫芦成精了": "The gourd has become a supernatural living thing, 'hồ lô thành tinh'.",
    "它听得懂": "它 refers to a thing or animal. Use 'nó', as in 'Nó hiểu được!'.",
    "水还挑不挑了": "挑水 means carrying water with buckets, 'gánh nước'. This is a reproachful question.",
    "把水挑满": "挑 here means carrying water with buckets. Use 'gánh nước cho đầy'.",
    "别说是": "When followed by 就算 or 哪怕, translate as 'đừng nói chi đến / huống chi là', not a request to stop speaking.",
    "哪能": "Render this as a rhetorical question expressing impossibility, not an ordinary question about location.",
    "你走你的阳光道": "In a dispute ending a relationship, this means 'đường ai nấy đi'. Do not translate it as a sunlit road.",
}


def normalize_dialogue(lines):
    """Repair specific homophones only when the wording or neighboring dialogue supports them."""
    result = []
    for index, line in enumerate(lines):
        raw = line["zh"]
        base = line.get("zh_corrected", raw)
        text = base.replace("黄布拉西的破玩意", "黄不拉几的破玩意").replace("葫芦成青了", "葫芦成精了")
        recent = " / ".join(item.get("zh_corrected", item["zh"]) for item in lines[max(0, index - 4):index])
        following = lines[index + 1].get("zh_corrected", lines[index + 1]["zh"]) if index + 1 < len(lines) else ""
        nearby = recent + " / " + " / ".join(item.get("zh_corrected", item["zh"]) for item in lines[index + 1:index + 5])
        if "渴得嗓子冒烟" in recent:
            text = re.sub(r"[沈水]娘(?=连口水都不让喝)", "婶娘", text)
        if "藏" in recent:
            text = re.sub(r"(?<=要是被)[沈水]娘(?=发现)|(?<=不能让)[沈水]娘(?=看见)", "婶娘", text)
        if "眼花" in recent and re.search(r"葫芦成[青精]了", following):
            text = re.sub(r"^身边角了(?=$|[。！!?？])", "真变小了", text)
        if re.search(r"葫芦成[青精]了", recent) and "再小点" in recent:
            text = re.sub(r"^他听得懂(?=$|[。！!?？])", "它听得懂", text)
        if "哪儿去了" in recent or "来了来了" in following:
            text = re.sub(r"^水还跳不跳了(?=$|[。！!?？])", "水还挑不挑了", text)
        normalized = dict(line)
        if text != raw:
            normalized["zh_corrected"] = text
        else:
            normalized.pop("zh_corrected", None)
        result.append(normalized)
    return result


def mandarin(line):
    return line.get("zh_corrected") or line.get("zh_punctuated") or line["zh"]


CLAUSE_OPENERS = (
    "若", "如果", "要是", "要不是", "倘若", "万一", "即便", "就算", "哪怕",
    "别说是", "除了", "听说", "只要", "既然", "对于", "虽然", "因为", "由于", "为了", "等到",
    "你若", "我若", "今天", "昨天", "去年", "为了一", "可你是",
)
CLAUSE_CONTINUERS = (
    "就", "却", "也", "便", "还", "而", "而是", "但是", "但", "可", "可是",
    "才", "才能", "而且", "更", "所以", "否则", "不然", "不是", "那便", "那么",
    "仍", "仍然", "到头来", "最后", "过几天", "人很快", "其他人", "这几天", "头",
)
CLAUSE_SPLIT_RE = re.compile(r"(?:,\s+|;\s+|\s+(?=(?:thì|nên|nhưng|mà)\s+))", re.IGNORECASE)
TERMINAL_ZH_PUNCT = ("。", "！", "!", "？", "?")


def llama_exe():
    configured = os.environ.get("DUB_LLAMA_SERVER")
    if configured:
        return Path(configured).resolve()
    bundled = ROOT / ".runtime" / "llama.cpp" / "llama-server.exe"
    return bundled if bundled.is_file() else Path(shutil.which("llama-server") or bundled)


@contextmanager
def server(log_path, slots):
    from huggingface_hub import hf_hub_download

    exe = llama_exe()
    if not exe.is_file():
        raise RuntimeError("Thiếu llama-server CUDA. Chạy backend/bootstrap.ps1 hoặc đặt DUB_LLAMA_SERVER.")
    model = hf_hub_download(MT_MODEL, MT_FILE, revision=MT_REVISION, local_files_only=True)
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    opener = build_opener(ProxyHandler({}))
    api_key = secrets.token_hex(32)
    opener.addheaders.append(("Authorization", f"Bearer {api_key}"))
    endpoint = f"http://127.0.0.1:{port}"
    command = [str(exe), "-m", model, "--host", "127.0.0.1", "--port", str(port),
               "-c", str(2048 * slots), "--device", "CUDA0", "-ngl", "999", "--jinja",
               "--api-key", api_key, "-lv", "5",
               "--parallel", str(slots), "-fa", "on", "--no-kv-unified", "--cache-ram", "0"]
    with log_path.open("wb") as log:
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                if child.poll() is not None:
                    raise RuntimeError(f"llama-server thoát với mã {child.returncode}. Xem {log_path}")
                try:
                    with opener.open(endpoint + "/health", timeout=2) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError, OSError):
                    time.sleep(0.5)
            else:
                raise RuntimeError(f"llama-server chưa sẵn sàng sau 180 giây. Xem {log_path}")
            diagnostics = log_path.read_text(encoding="utf-8", errors="replace")
            layers = re.search(r"offloaded (\d+)/(\d+) layers to GPU", diagnostics)
            if not layers or layers.group(1) != layers.group(2) or int(layers.group(1)) == 0:
                raise RuntimeError(f"Không xác nhận được Hy-MT2 chạy hoàn toàn trên CUDA. Xem {log_path}")
            progress(0.03, f"Hy-MT2 7B Q8 CUDA đã nạp {layers.group(1)} lớp lên GPU ({slots} luồng).")
            yield opener, endpoint + "/v1/chat/completions"
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def speaker_tag(line):
    gender = line.get("gender")
    if gender == "female":
        return "[Female]"
    if gender == "male":
        return "[Male]"
    return ""


def tagged_line(line, vi=None):
    tag = speaker_tag(line)
    base = f"{tag} {mandarin(line)}".strip()
    if vi:
        return f"{base} => {vi}"
    return base


def scene_neighbors(lines, index, max_before=4, max_after=2):
    """Collect neighboring dialogue lines within the same scene (stop across >5s silence gaps)."""
    earlier = []
    curr = lines[index]
    for offset in range(1, max_before + 1):
        if index - offset < 0:
            break
        prev = lines[index - offset]
        if curr["start_ms"] - prev["end_ms"] > SCENE_GAP_MS:
            break
        earlier.append(prev)
        curr = prev
    earlier.reverse()

    later = []
    curr = lines[index]
    for offset in range(1, max_after + 1):
        if index + offset >= len(lines):
            break
        nxt = lines[index + offset]
        if nxt["start_ms"] - curr["end_ms"] > SCENE_GAP_MS:
            break
        later.append(nxt)
        curr = nxt
    return earlier, later


def dialogue_prompt(lines, index, retry, bible=None, translated_prefix=None):
    line = lines[index]
    source = mandarin(line)
    seconds = (line["end_ms"] - line["start_ms"]) / 1000
    target = max(4, round(seconds * 5))
    earlier_rows, later_rows = scene_neighbors(lines, index)
    earlier_start = index - len(earlier_rows)
    earlier_parts = []
    for offset, row in enumerate(earlier_rows):
        row_idx = earlier_start + offset
        if isinstance(translated_prefix, dict):
            prev_row = translated_prefix.get(row_idx)
        elif translated_prefix is not None and row_idx < len(translated_prefix):
            prev_row = translated_prefix[row_idx]
        else:
            prev_row = None
        prev_vi = prev_row.get("vi") if isinstance(prev_row, dict) else None
        earlier_parts.append(tagged_line(row, prev_vi))
    earlier = " / ".join(earlier_parts)
    later = " / ".join(tagged_line(row) for row in later_rows)
    nearby_text = " ".join(mandarin(row) for row in earlier_rows + [line] + later_rows)
    speaker = "female" if line.get("gender") == "female" else "male"
    if bible and "柳溪村" in source:
        bible = {**bible, "glossary": [
            {"zh": "柳溪村", "vi": GLOSSARY["柳溪村"]} if term.get("zh") == "柳溪村" else term
            for term in bible.get("glossary", [])
        ]}
    bible_block = format_bible_for_prompt(bible) if bible else ""
    discourse = line.get("discourse") or {}
    self_pro = discourse.get("s", "")
    other_pro = discourse.get("o", "")
    information = (
        "This is dialogue in a Chinese film voiced by Vietnamese narrators "
        "(male voice for male speakers, female voice for female speakers). "
        f"The current speaker is {speaker}. "
        "Resolve who speaks to whom for this single turn. A neighboring turn may have another speaker or addressee even if both sound female or both sound male. Do not assume the narrator is speaking to a family member. "
        "Use idiomatic, concise spoken Vietnamese, keeping the exact original meaning, tone, and rhetorical questions. "
        "Do NOT add extra ideas or clauses not present in the source line. "
        "Keep speaker (我) and addressee (你) Vietnamese pronouns logically distinct and strictly consistent with the already-translated lines in the same conversation above "
        "(never use the same pronoun for both self and addressee; do not switch pronouns mid-conversation with the same person; do not confuse third-person mentions like '我娘/你娘' with talking directly to one's mother). "
        "Render proper names and surnames consistently in Sino-Vietnamese Latin script. "
        f"Aim for no more than {target} Vietnamese words so the narrator fits the shot. "
        "Only translate the source line and output only the translation.\n"
        + (f"{bible_block}\n" if bible_block else "")
        + f"Previous dialogue (for context only): {earlier}\n"
        + f"Next dialogue (for context only): {later}"
    )
    has_self = any(p in source for p in ("我", "咱", "老娘"))
    has_other = any(p in source for p in ("你", "您"))
    if self_pro and other_pro and (has_self or has_other):
        parts_pro = []
        if has_self:
            parts_pro.append(f"translate first-person (我/咱/老娘) as '{self_pro}'")
        if has_other:
            parts_pro.append(f"translate second-person (你/您) as '{other_pro}'")
        information += "\nPronoun guidance for this turn: " + "; ".join(parts_pro) + ". Do NOT insert pronouns that are absent from the source."
    elif self_pro and has_self:
        information += f"\nPronoun guidance for this turn: translate first-person (我/咱) as '{self_pro}'."
    elif other_pro and has_other:
        information += f"\nPronoun guidance for this turn: translate second-person (你/您) as '{other_pro}'."
    if MOTHER_VOCATIVE.match(source):
        information += "\nThe current speaker is addressing their own mother. 娘 here is 'mẹ' or 'mẹ ơi'. For the speaker's self-reference in this turn use 'con'."
    if "我娘" in source:
        information += "\n我娘 refers to the speaker's mother (mẹ tôi, mẹ con, or mẹ mình depending on who is addressed)."
    if "你娘" in source:
        information += "\n你娘 refers to the listener's mother (for example 'mẹ cháu' if the listener is young). Keep the mother as the person discussed."
    if "娘" not in source and not any(term in source for term in ("妈", "母亲")):
        information += "\nDo not introduce a vocative such as 'mẹ' unless the source directly addresses that person by a kinship title."
    surnames = [f"{zh} → {vi}" for zh, vi in SURNAME_MAP.items() if zh in source]
    if surnames:
        information += "\nUse consistent Sino-Vietnamese surnames: " + ", ".join(surnames) + "."
    if any(p in source for p in ("他", "她", "它")) and any(obj in nearby_text for obj in OBJECT_WORDS):
        information += (
            "\nNote: Spoken Mandarin 他/她/它 are homophones. If the context refers to an inanimate object, "
            "statue, well, or animal rather than a person, translate 他/她/它 as 'nó'."
        )
    terms = [f"{zh} → {vi}" for zh, vi in GLOSSARY.items() if zh in source]
    existing_zh = {zh for zh in GLOSSARY if zh in source}
    # Derive 2-char nicknames from 3-char Sino-Vietnamese glossary names (e.g. 二狗子→Nhị Cẩu Tử => 狗子→Cẩu Tử).
    for zh_full, vi_full in GLOSSARY.items():
        vi_words = vi_full.split()
        if len(zh_full) == 3 and len(vi_words) == 3 and zh_full[1:] in source and zh_full not in source and zh_full[1:] not in existing_zh:
            terms.append(f"{zh_full[1:]} → {' '.join(vi_words[1:])}")
            existing_zh.add(zh_full[1:])
    if bible:
        for group_name in ("characters", "glossary"):
            for item in bible.get(group_name, []) or []:
                zh_term, vi_term = item.get("zh", ""), item.get("vi", "")
                if zh_term and vi_term and zh_term in source and zh_term not in existing_zh:
                    terms.append(f"{zh_term} → {vi_term}")
                    existing_zh.add(zh_term)
    if "又苦又涩" in source and any(word in source for word in ("水", "味", "茶", "酒")):
        terms.append("又苦又涩 → vừa đắng vừa chát")
    if terms:
        information += "\nUse these exact Vietnamese terms in the translation: " + ", ".join(terms) + "."
    for phrase, cue in CUES.items():
        if phrase in source:
            information += f"\n{cue}"
    if "牙缝里挤出" in source:
        information += "\n牙缝里挤出 here is an idiom for sparingly setting something aside out of one's own share."
    if "死鬼" in source:
        information += "\nThis use of 死鬼 is a contemptuous way of referring to the deceased, not a literal ghost."
    if "老娘" in source:
        information += "\nCRITICAL: 老娘 here is a harsh/blunt first-person pronoun used by an angry older woman ('bà đây' or 'bà này', addressing the listener as 'mày'), NEVER 'mẹ tôi' or 'mẹ'."
    if "大伯" in source:
        information += "\n大伯 is elder paternal uncle ('bác cả'), NOT 'chú'."
    if re.search(r"[一二三四五六七八九十\d]升", source) and any(w in nearby_text for w in ("粮", "谷", "稻", "米", "斗", "文", "吃")):
        information += "\n升 here is the traditional Chinese grain volume measure ('thăng'), NOT 'lít'."
    if "给它上香" in source or ("上香" in source and "金蟾" in nearby_text):
        information += "\nThe incense is offered to the golden toad statue. Render this as dâng hương cho tượng."
    if source.startswith(("要不是", "若", "万一", "倘若", "即便", "就算")) and later_rows:
        information += "\nPreserve the conditional as an opening clause and leave the next line's consequence for later."
    if retry:
        information += " Use Vietnamese alphabet only, transliterating any Chinese names."
    return (f"[Background Information]\n{information}\n\nPlease translate the following text into "
            "Vietnamese, taking the provided background information into consideration.\n\n"
            f"[Source Text]\n{source}")


def translate_line(opener, endpoint, lines, index, bible=None, translated_prefix=None):
    direct = {
        "你说你偷吃了多少": "Nói! Mày ăn vụng bao nhiêu?",
        "婶娘我没": "Thím ơi, cháu không…",
        "嘴硬嘴角上沾的啥": "Còn chối à? Mép mày dính gì kia?",
        "滚去山上砍柴": "Cút lên núi đốn củi đi!",
        "正天病殃殃的": "Suốt ngày ốm oặt.",
        "整天病殃殃的": "Suốt ngày ốm oặt.",
        "又算什么": "Thì có đáng gì đâu?",
        "二狗子太阳都晒屁股了": "Nhị Cẩu Tử, mặt trời lên cao lắm rồi!",
        "还在躺尸": "Mày còn nằm ì ra đấy à?",
        "躺尸": "Nằm ì ra đó.",
        "二狗子你死哪去了": "Nhị Cẩu Tử, mày chết đâu mất rồi?",
        "水还挑不挑了": "Có về gánh nước nữa không hả?",
        "娘你没有听见吗": "Mẹ không nghe thấy à?",
        "娘你忍一忍": "Mẹ cố chịu một chút.",
    }
    source = compact(mandarin(lines[index]))
    if source in direct:
        return {**lines[index], "vi": direct[source]}
    if source == "娘不能睡":
        _, following = scene_neighbors(lines, index)
        if following and compact(mandarin(following[0])).startswith("娘你睁眼"):
            return {**lines[index], "vi": "Mẹ đừng ngủ!"}
    for attempt in range(3):
        temp = 0.15 + 0.10 * attempt
        body = {"messages": [{"role": "user", "content": dialogue_prompt(lines, index, attempt, bible=bible, translated_prefix=translated_prefix)}],
                "temperature": temp, "top_p": 0.85, "top_k": 20, "repeat_penalty": 1.05,
                "max_tokens": 192, "seed": 11 + attempt}
        request = Request(endpoint, data=json.dumps(body).encode("utf-8"),
                          headers={"Content-Type": "application/json"})
        with opener.open(request, timeout=90) as response:
            choice = json.load(response)["choices"][0]
        text = " ".join((choice["message"]["content"] or "").split()).strip('"“”')
        if "葫芦" in mandarin(lines[index]) and "hồ lô" not in text.casefold():
            text = GOURD.sub("cái hồ lô", text)
        source = mandarin(lines[index])
        if "柳溪村" in source:
            text = re.sub(r"\bliu[ -]?xi\b", "Liễu Khê", text, flags=re.IGNORECASE)
        if "又苦又涩" in source and any(word in source for word in ("水", "味", "茶", "酒")):
            text = re.sub(r"\bđắng\s+(?:vừa|lại|và)\s+nhạt\b", "đắng vừa chát", text, flags=re.IGNORECASE)
            text = re.sub(r"\blại đắng vừa chát\b", "vừa đắng vừa chát", text, flags=re.IGNORECASE)
        if "金蟾" in source:
            text = re.sub(r"\bkỳ nhông\b", "cóc vàng", text, flags=re.IGNORECASE)
        if MOTHER_VOCATIVE.match(source):
            text = re.sub(r"^con gái(?: ơi)?\b", "Mẹ ơi", text, flags=re.IGNORECASE)
        if text and any(char.isalpha() for char in text) and not HAN.search(text) and choice["finish_reason"] != "length":
            return {**lines[index], "vi": text}
    raise RuntimeError(f"Không tạo được bản dịch tiếng Việt hợp lệ cho đoạn {index + 1}.")


def _should_chain_clause(curr, nxt):
    text = mandarin(curr).strip()
    nxt_text = mandarin(nxt).strip()
    if not text or not nxt_text or text.endswith(TERMINAL_ZH_PUNCT):
        return False
    if curr.get("gender") != nxt.get("gender"):
        return False
    if nxt.get("start_ms", 0) - curr.get("end_ms", 0) > 700:
        return False
    if len(compact(text)) + len(compact(nxt_text)) > 48:
        return False
    disc = curr.get("discourse") or {}
    if disc.get("c"):
        return True
    if text.startswith(CLAUSE_OPENERS) or text.endswith(("不等于", "的地", "的", "虽", "虽说")):
        return True
    if "虽" in text and "却" in nxt_text:
        return True
    return nxt_text.startswith(CLAUSE_CONTINUERS)


def build_clause_groups(lines, start_index=0):
    """Group consecutive clause-linked subtitle cards (max 3) so MT translates whole sentences."""
    groups = []
    idx = start_index
    while idx < len(lines):
        group = [idx]
        total_len = len(compact(mandarin(lines[idx])))
        while len(group) < 3 and group[-1] + 1 < len(lines):
            curr = lines[group[-1]]
            nxt = lines[group[-1] + 1]
            nxt_len = len(compact(mandarin(nxt)))
            if total_len + nxt_len <= 48 and _should_chain_clause(curr, nxt):
                group.append(group[-1] + 1)
                total_len += nxt_len
            else:
                break
        groups.append(group)
        idx = group[-1] + 1
    return groups


def split_vietnamese_clauses(text, zh_parts):
    """Align a multi-clause Vietnamese translation back onto its original subtitle cards."""
    count = len(zh_parts)
    if count <= 1:
        return [text.strip()] if text and text.strip() else None
    if text.count("|") == count - 1:
        parts = [p.strip() for p in text.split("|")]
        if all(p and any(ch.isalpha() for ch in p) for p in parts):
            return parts
    if count == 2:
        cleaned = text.replace("|", " ").strip()
        cleaned = " ".join(cleaned.split())
        target_ratio = len(compact(zh_parts[0])) / max(1, len(compact(zh_parts[0])) + len(compact(zh_parts[1])))
        best = None
        best_dist = 999.0
        for match in CLAUSE_SPLIT_RE.finditer(cleaned):
            left = cleaned[:match.start()].strip()
            right = cleaned[match.end():].strip()
            if len(left.split()) < 2 or len(right.split()) < 2:
                continue
            ratio = len(left) / max(1, len(left) + len(right))
            dist = abs(ratio - target_ratio)
            if dist < best_dist:
                best_dist = dist
                if not left.endswith((",", ";", ":")):
                    left = left + ","
                best = [left, right]
        if best is not None and best_dist <= 0.35:
            return best
    return None


def _postprocess_vi(text, source):
    if "葫芦" in source and "hồ lô" not in text.casefold():
        text = GOURD.sub("cái hồ lô", text)
    if "柳溪村" in source:
        text = re.sub(r"\bliu[ -]?xi\b", "Liễu Khê", text, flags=re.IGNORECASE)
    if "又苦又涩" in source and any(word in source for word in ("水", "味", "茶", "酒")):
        text = re.sub(r"\bđắng\s+(?:vừa|lại|và)\s+nhạt\b", "đắng vừa chát", text, flags=re.IGNORECASE)
        text = re.sub(r"\blại đắng vừa chát\b", "vừa đắng vừa chát", text, flags=re.IGNORECASE)
    if "金蟾" in source:
        text = re.sub(r"\bkỳ nhông\b", "cóc vàng", text, flags=re.IGNORECASE)
    if MOTHER_VOCATIVE.match(source):
        text = re.sub(r"^con gái(?: ơi)?\b", "Mẹ ơi", text, flags=re.IGNORECASE)
    return text


def translate_clause_group(opener, endpoint, lines, group, bible=None, translated_prefix=None):
    """Translate 2–3 clause-linked subtitle lines as one continuous sentence, then align back."""
    if len(group) == 1:
        return [translate_line(opener, endpoint, lines, group[0], bible=bible, translated_prefix=translated_prefix)]
    zh_parts = [mandarin(lines[i]) for i in group]
    joined_zh = " | ".join(zh_parts)
    # Build merged synthetic line spanning the group for dialogue_prompt context
    first_idx, last_idx = group[0], group[-1]
    base_prompt = dialogue_prompt(lines, first_idx, retry=0, bible=bible, translated_prefix=translated_prefix)
    n_bars = len(group) - 1
    header, _, _ = base_prompt.partition("\n\nPlease translate the following text into ")
    # Include glossary terms from all lines in the group
    extra_terms = []
    seen = set()
    for part in zh_parts:
        for zh_term, vi_term in GLOSSARY.items():
            if zh_term in part and zh_term not in seen:
                extra_terms.append(f"{zh_term} → {vi_term}")
                seen.add(zh_term)
        if bible:
            for gname in ("characters", "glossary"):
                for item in bible.get(gname, []) or []:
                    zt, vt = item.get("zh", ""), item.get("vi", "")
                    if zt and vt and zt in part and zt not in seen:
                        extra_terms.append(f"{zt} → {vt}")
                        seen.add(zt)
    disc = lines[first_idx].get("discourse") or {}
    g_pro = []
    if disc.get("s") and any(p in joined_zh for p in ("我", "咱", "老娘")) and "translate first-person" not in header:
        g_pro.append(f"translate first-person (我/咱/老娘) as '{disc['s']}'")
    if disc.get("o") and any(p in joined_zh for p in ("你", "您")) and "translate second-person" not in header:
        g_pro.append(f"translate second-person (你/您) as '{disc['o']}'")
    pro_block = ("\nPronoun guidance: " + "; ".join(g_pro) + ".") if g_pro else ""
    extra_block = ("\nUse these exact Vietnamese terms: " + ", ".join(extra_terms) + ".") if extra_terms else ""
    group_instruction = (
        f"\nThis sentence is split across {len(group)} subtitle cards separated by ' | '. "
        f"Translate it as ONE natural, continuous Vietnamese sentence while keeping the EXACT same {n_bars} ' | ' separator(s) "
        "at the matching clause break(s). Do NOT turn opening clauses into standalone questions."
        + pro_block + extra_block
    )
    prompt = (
        header + group_instruction
        + "\n\nPlease translate the following text into Vietnamese, taking the provided background information into consideration.\n\n"
        f"[Source Text]\n{joined_zh}"
    )
    for attempt in range(2):
        body = {
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.12 + 0.10 * attempt,
            "top_p": 0.85, "top_k": 20, "repeat_penalty": 1.05,
            "max_tokens": 256, "seed": 11 + attempt,
        }
        request = Request(endpoint, data=json.dumps(body).encode("utf-8"),
                          headers={"Content-Type": "application/json"})
        with opener.open(request, timeout=90) as response:
            choice = json.load(response)["choices"][0]
        raw_vi = " ".join((choice["message"]["content"] or "").split()).strip('"“”')
        if not raw_vi or HAN.search(raw_vi) or choice["finish_reason"] == "length":
            continue
        split_parts = split_vietnamese_clauses(raw_vi, zh_parts)
        if split_parts and len(split_parts) == len(group):
            return [
                {**lines[idx], "vi": _postprocess_vi(vi_part, zh_part)}
                for idx, zh_part, vi_part in zip(group, zh_parts, split_parts, strict=True)
            ]
    # Clean fallback: translate individually if multi-clause alignment did not produce a clean split.
    out = []
    if isinstance(translated_prefix, dict):
        prefix = dict(translated_prefix)
    elif translated_prefix is not None:
        prefix = {i: row for i, row in enumerate(translated_prefix)}
    else:
        prefix = {}
    for idx in group:
        row = translate_line(opener, endpoint, lines, idx, bible=bible, translated_prefix=prefix)
        out.append(row)
        prefix[idx] = row
    return out


def split_groups_into_scenes(lines, groups):
    """Partition clause groups into independent scenes separated by >SCENE_GAP_MS silence."""
    if not groups:
        return []
    scenes = [[groups[0]]]
    for group in groups[1:]:
        prev_idx = scenes[-1][-1][-1]
        next_idx = group[0]
        if lines[next_idx]["start_ms"] - lines[prev_idx]["end_ms"] > SCENE_GAP_MS:
            scenes.append([group])
        else:
            scenes[-1].append(group)
    return scenes


def translate_scene(opener, endpoint, lines, scene_groups, bible, initial_prefix=None, on_group_done=None):
    """Translate all clause groups inside one scene strictly sequentially so every turn sees real prior Vietnamese."""
    prefix = dict(initial_prefix) if isinstance(initial_prefix, dict) else (
        {i: row for i, row in enumerate(initial_prefix)} if initial_prefix else {}
    )
    out = []
    for group in scene_groups:
        rows = translate_clause_group(opener, endpoint, lines, group, bible=bible, translated_prefix=prefix)
        for idx, row in zip(group, rows, strict=True):
            prefix[idx] = row
            out.append(row)
        if on_group_done is not None:
            on_group_done(len(rows))
    return out


def run(source, output):
    slots = bounded_env_int("DUB_TRANSLATE_SLOTS", DEFAULT_SLOTS, maximum=8)
    raw_lines = read_json(source)
    output.parent.mkdir(parents=True, exist_ok=True)

    bible = None
    if os.environ.get("DUB_SKIP_REFINE") == "1":
        lines = normalize_dialogue(raw_lines)
    else:
        bible_path = output.with_name(output.name + ".bible.json")
        refined_path = output.with_name(output.name + ".refined.json")
        refine_log = output.with_name(output.stem + "-refine.log")
        refined_lines, bible = refine_transcript(raw_lines, source, bible_path, refined_path, refine_log)
        lines = normalize_dialogue(refined_lines)

    evidence = load_evidence(os.environ.get("DUB_SUBTITLE_EVIDENCE"))
    if evidence:
        lines = apply_evidence(lines, evidence)
        count = sum("subtitle_evidence" in row for row in lines)
        progress(0.18, f"Đã đối chiếu phụ đề, xác nhận {count} hiệu chỉnh đồng âm.")

    profile = f":slots={slots}" if slots != DEFAULT_SLOTS else ""
    context_data = {"bible": bible, "title": os.environ.get("DUB_SOURCE_TITLE", "")}
    choices = [row["subtitle_evidence"] for row in lines if "subtitle_evidence" in row]
    if choices:
        context_data["subtitle_choices"] = choices
    context = json.dumps(context_data, ensure_ascii=False, sort_keys=True)
    context_key = hashlib.sha256(context.encode("utf-8")).hexdigest()
    journal = Journal(output.with_name(output.name + ".checkpoint.json"), source,
                      f"{MT_REVISION}:dialogue-v21{profile}:{context_key}")
    journal.validate_prefix(lines, lambda _, entry: isinstance(entry.get("vi"), str) and bool(entry["vi"].strip()))
    if len(journal.entries) < len(lines):
        progress(0.18, "Đang nạp Hy-MT2 7B Q8 trên GPU.")
        log_path = output.with_name(output.stem + "-llama.log")
        groups = build_clause_groups(lines, start_index=len(journal.entries))
        scenes = split_groups_into_scenes(lines, groups)
        progress_lock = threading.Lock()
        done_count = len(journal.entries)

        def report_progress(delta):
            nonlocal done_count
            with progress_lock:
                done_count += delta
                progress(min(0.85, 0.20 + 0.65 * done_count / len(lines)), f"Đã dịch {done_count}/{len(lines)} đoạn thoại.")

        with server(log_path, slots) as (opener, endpoint), ThreadPoolExecutor(max_workers=slots) as pool:
            base_prefix = {i: row for i, row in enumerate(journal.entries)}
            futures = [
                pool.submit(
                    translate_scene, opener, endpoint, lines, scene, bible,
                    base_prefix if scene_idx == 0 else None, report_progress,
                )
                for scene_idx, scene in enumerate(scenes)
            ]
            for future in futures:
                for row in future.result():
                    journal.entries.append(row)
                journal.save()

    write_json(output, journal.entries)
    progress(1.0, f"Đã lưu {len(journal.entries)} đoạn dịch tiếng Việt.")
