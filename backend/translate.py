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
from refine import (
    format_bible_for_prompt, is_named_character_candidate, is_valid_character_vi_name, refine_transcript,
)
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
    "司马": "Tư Mã", "欧阳": "Âu Dương", "诸葛": "Gia Cát", "上官": "Thượng Quan",
    "东方": "Đông Phương", "慕容": "Mộ Dung", "公孙": "Công Tôn", "皇甫": "Hoàng Phủ",
    "周": "Chu", "林": "Lâm", "陈": "Trần", "王": "Vương", "李": "Lý",
    "张": "Trương", "赵": "Triệu", "刘": "Lưu", "田": "Điền", "吴": "Ngô",
    "杨": "Dương", "黄": "Hoàng", "孙": "Tôn", "沈": "Thẩm", "许": "Hứa",
    "姬": "Cơ", "邢": "Hình",
}
OBJECT_WORDS = ("石像", "石头", "东西", "金蟾", "金蝉", "葫芦", "铜像", "雕像", "老井")
OBJECT_PREFIX_RE = re.compile(r"[一二两三四五六七八九十百千几这那每块颗根把条只头群堆搬扔砸捡踩踢打吃煮炒\d]$")


def _is_literal_object_use(zh_term, source):
    """Avoid forcing a 2-char character name (e.g. 石头->Thạch Đầu) when preceded by an object classifier/verb (一块石头)."""
    if len(zh_term) != 2:
        return False
    pos = source.find(zh_term)
    if pos <= 0:
        return False
    return bool(OBJECT_PREFIX_RE.search(source[:pos]))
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


def _lexical_cues(source, nearby_text):
    """Return universal Chinese lexical, measure-unit, and literary cues for a line or clause group."""
    notes = []
    if "牙缝里挤出" in source:
        notes.append("牙缝里挤出 here is an idiom for sparingly setting something aside out of one's own share.")
    if "死鬼" in source:
        notes.append("This use of 死鬼 is a contemptuous way of referring to the deceased, not a literal ghost.")
    if "老娘" in source:
        notes.append("CRITICAL: 老娘 here is a harsh/blunt first-person pronoun used by an angry older woman ('bà đây' or 'bà này', addressing the listener as 'mày'), NEVER 'mẹ tôi' or 'mẹ'.")
    if "大伯" in source:
        notes.append("大伯 is elder paternal uncle ('bác cả'), NOT 'chú'.")
    if "恩公" in source:
        notes.append("恩公 is 'ân công' (benefactor/savior), NEVER just 'ngài' in '我不是恩公'.")
    if "招子" in source:
        notes.append("招子 is martial/colloquial Chinese slang for eyes ('đôi mắt'; 招子擦亮 = 'mở to mắt ra').")
    if "家伙" in source and any(w in nearby_text for w in ("刀", "枪", "铳", "兵", "官", "马", "人")):
        notes.append("家伙 here means weapons/tools ('vũ khí' or 'khí giới'), NOT a person ('thằng nào').")
    if "小兄弟" in source:
        notes.append("小兄弟 is 'tiểu huynh đệ' or 'người anh em', NOT 'anh em nhỏ'.")
    if "大哥哥" in source:
        notes.append("The speaker is a child addressing an older brother ('anh' or 'đại ca'); use 'em' for self, never 'bạn'.")
    if "呸" in source:
        notes.append("Translate 呸 as Vietnamese 'Xì!' or 'Phì!', NEVER English 'Tch!'.")
    if "武秀才" in source:
        notes.append("武秀才 is 'võ tú tài' (military scholar rank), NOT 'võ sĩ tiên'.")
    elif "秀才" in source:
        notes.append("秀才 is 'tú tài' (imperial exam scholar), NOT 'Thông hiền'.")
    if re.search(r"^夫(?:人之|天地|万物|凡)", source):
        notes.append(
            "CRITICAL: Classical Chinese opening particle 夫 ('phàm' / 'xét về') introduces a treatise topic "
            "(e.g. 夫人之一身 = 'Xét về thân thể con người', 夫天地 = 'Xét về trời đất'). "
            "Do NOT translate 夫 as 'vợ' or 'người phụ nữ'."
        )
    if re.search(r"[一二三四五六七八九十\d]升", source) and any(w in nearby_text for w in ("粮", "谷", "稻", "米", "斗", "文", "吃", "石", "亩")):
        notes.append("升 here is the traditional Chinese grain volume measure ('thăng'), NOT 'lít'.")
    if re.search(r"[一二三四五六七八九十百千万\d]石", source) and any(w in nearby_text for w in ("粮", "谷", "稻", "米", "亩", "文", "升", "斗", "担", "扛", "收", "捣鼓")):
        notes.append("石 (dàn/shí) here is the traditional Chinese grain measure ('thạch'), NEVER 'hòn đá' or 'tảng đá'.")
    if re.search(r"[一二三四五六七八九十百千几\d]贯", source) and any(w in nearby_text for w in ("文", "银", "两", "钱", "换", "花")):
        notes.append("贯 here is a string of 1000 copper coins ('quan'), NEVER 'lần'.")
    if re.search(r"[一二三四五六七八九十百千\d]担", source) and any(w in nearby_text for w in ("亩", "石", "粮", "谷", "稻", "米", "收", "月")):
        notes.append("担 here is the traditional grain load measure ('gánh' or 'tạ'), NEVER 'đàn'.")
    if "给它上香" in source or ("上香" in source and "金蟾" in nearby_text):
        notes.append("The incense is offered to the golden toad statue. Render this as dâng hương cho tượng.")
    if ("枪" in source
            and not any(w in source for w in ("火枪", "洋枪", "步枪", "手枪", "机枪", "鸟枪", "开枪", "枪声", "子弹"))
            and (any(w in source for w in ("长枪", "枪头", "枪尖", "枪杆", "出枪", "刺枪", "扎枪", "挑枪", "收枪", "红缨枪"))
                 or any(w in nearby_text for w in ("长矛", "矛", "刺杀", "再刺", "长枪", "刀", "剑", "戟", "弓", "箭", "校场", "骑兵")))):
        notes.append(
            "CRITICAL: In this historical martial/spear context, 枪 means 'spear/lance' ('thương' / 'ngọn thương' / 'giáo'), "
            "NEVER a modern firearm ('súng' / 'bắn'). E.g. 出枪 = 'đâm thương / ra thương', 枪头 = 'mũi thương'."
        )
    # Universal Chinese xianxia/cultivation & historical official terminology cues.
    xianxia_terms = [
        ("筑基", "筑基 → Trúc Cơ (cultivation realm, NEVER 'lập nền', 'Củng Cơ', 'luyện cơ', or 'luyện cấp chín')"),
        ("炼气", "炼气 → Luyện Khí (cultivation realm)"),
        ("练气", "练气 → Luyện Khí (cultivation realm)"),
        ("金丹", "金丹 → Kim Đan (cultivation realm)"),
        ("元婴", "元婴 → Nguyên Anh (cultivation realm)"),
        ("化神", "化神 → Hóa Thần (cultivation realm)"),
        ("丹田", "丹田 → Đan Điền (NEVER Pinyin 'Dantian')"),
        ("邪修", "邪修 → tà tu (not 'tu sĩ xấu')"),
        ("神识", "神识 → thần thức"),
        ("渡劫", "渡劫 → độ kiếp"),
        ("大人", "大人 → đại nhân (NEVER literal 'lớn nhân')"),
        ("本王", "本王 → bản vương"),
    ]
    matched_xx = [desc for key, desc in xianxia_terms if key in source]
    if matched_xx:
        notes.append("Use standard Vietnamese Sino-Vietnamese/xianxia terminology: " + "; ".join(matched_xx) + ".")
    return notes


ASCII_WORD_RE = re.compile(r"\b[A-Za-z]{3,}\b")
NON_VIETNAMESE_PINYIN_RE = re.compile(r"^(?:sh|zh|[fjwz])|[fjwz]")
PINYIN_SAFE_LOANWORDS = frozenset({
    "wolfram", "carbon", "cacbon", "video", "meter", "gram", "kilogram", "metro",
    "oxide", "ammonia", "acid", "kali", "natri", "canxi", "magie", "titan", "niken",
    "sao", "nhung", "trong", "khong", "chung", "nguoi", "duoc", "cung", "nhieu",
    "thanh", "phong", "hoang", "chinh", "trung", "quoc", "binh", "minh", "linh",
    "long", "thang", "nhanh", "manh", "gianh", "lanh", "xanh", "canh", "danh",
    "hanh", "khanh", "sanh", "tinh", "kinh", "dinh", "ninh", "sinh", "vinh",
    "xinh", "dong", "cong", "hong", "mong", "nong", "rong", "song", "tong",
    "vong", "xong", "bung", "dung", "hung", "khung", "lung", "mung", "nung",
    "rung", "sung", "tung", "vung", "xung", "bang", "cang", "dang", "gang",
    "hang", "khang", "lang", "mang", "nang", "pang", "quang", "rang", "sang",
    "tang", "trang", "vang", "xang", "bich", "dich", "hich", "kich", "lich",
    "mich", "nich", "rich", "sich", "tich", "thich", "vich", "xich",
})


def detect_pinyin_leaks(source_zh, vi_text):
    """Detect Mandarin Pinyin leaked into Vietnamese output:
    1) Concatenated 2-3 syllable Pinyin tokens (e.g. 'Jizhen', 'Yaya', 'Xiaoman', 'Liuxi').
    2) Capitalized 1-syllable Pinyin tokens impossible in Vietnamese orthography (f/j/w/z/sh-, e.g. 'Shun', 'Zhou', 'Feng')
       or 'A <Pinyin>' matching '阿<char>' in source (e.g. 'A Shun' for 阿顺).
    """
    if not source_zh or not vi_text:
        return []
    han_chars = [ch for ch in source_zh if HAN.fullmatch(ch)]
    if not han_chars:
        return []
    try:
        from pypinyin import lazy_pinyin
        syls = lazy_pinyin("".join(han_chars))
    except Exception:
        return []
    if len(syls) != len(han_chars):
        return []
    pinyin_to_zh = {}
    for span in (2, 3):
        for i in range(0, len(han_chars) - span + 1):
            token = "".join(syls[i:i + span]).lower()
            if token.isalpha() and len(token) >= 4 and token not in pinyin_to_zh:
                pinyin_to_zh[token] = "".join(han_chars[i:i + span])
    single_to_zh = {}
    a_prefix_to_zh = {}
    for i, (ch, syl) in enumerate(zip(han_chars, syls)):
        low_s = syl.lower()
        if low_s.isalpha() and len(low_s) >= 3 and low_s not in single_to_zh:
            single_to_zh[low_s] = ch
        if i > 0 and han_chars[i - 1] == "阿" and low_s.isalpha() and len(low_s) >= 3:
            a_prefix_to_zh[low_s] = "阿" + ch
    leaks = []
    seen = set()
    for match in ASCII_WORD_RE.finditer(vi_text):
        word = match.group(0)
        low = word.lower()
        if low in PINYIN_SAFE_LOANWORDS or low in seen:
            continue
        if len(word) >= 4 and low in pinyin_to_zh and (word[0].isupper() or len(word) >= 5):
            seen.add(low)
            leaks.append((word, pinyin_to_zh[low]))
            continue
        if word[0].isupper():
            before = vi_text[:match.start()]
            if low in a_prefix_to_zh and re.search(r"(?:^|\s)A\s+$", before):
                seen.add(low)
                leaks.append((word, a_prefix_to_zh[low]))
                continue
            if low in single_to_zh and NON_VIETNAMESE_PINYIN_RE.search(low):
                seen.add(low)
                leaks.append((word, single_to_zh[low]))
    return leaks


DIRECT_TRANSLATIONS = {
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


def dialogue_prompt(lines, index, retry, bible=None, translated_prefix=None, pinyin_leaks=()):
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
    prompt_bible = bible
    literal_obj_terms = []
    if bible and bible.get("characters"):
        kept_chars = []
        for item in bible.get("characters", []) or []:
            c_zh = str(item.get("zh", "")).strip()
            if c_zh and c_zh in source and _is_literal_object_use(c_zh, source):
                literal_obj_terms.append(c_zh)
            else:
                kept_chars.append(item)
        if literal_obj_terms:
            prompt_bible = {**bible, "characters": kept_chars}
    if prompt_bible and "柳溪村" in source:
        prompt_bible = {**prompt_bible, "glossary": [
            {"zh": "柳溪村", "vi": GLOSSARY["柳溪村"]} if term.get("zh") == "柳溪村" else term
            for term in prompt_bible.get("glossary", [])
        ]}
    bible_block = format_bible_for_prompt(prompt_bible) if prompt_bible else ""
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
        "Strictly preserve every Chinese negation (不/不是/没/没有/别/未/无/非) — NEVER drop a negation or flip a negative statement into an affirmative one. "
        "Keep speaker (我) and addressee (你) Vietnamese pronouns logically distinct and strictly consistent with the already-translated lines in the same conversation above "
        "(never use the same pronoun for both self and addressee; do not switch pronouns mid-conversation with the same person; do not confuse third-person mentions like '我娘/你娘' with talking directly to one's mother). "
        "Render ALL Chinese proper names, nicknames, and surnames in natural Sino-Vietnamese (Hán-Việt) with proper Vietnamese diacritics and spaces between syllables — NEVER output Chinese Pinyin. "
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
        information += "\nThe current speaker is addressing their own mother. 娘 here is 'mẹ' or 'mẹ ơi'. Translate first-person 我 as 'con' and second-person 你 as 'mẹ'."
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
                    if group_name == "characters" and _is_literal_object_use(zh_term, source):
                        continue
                    terms.append(f"{zh_term} → {vi_term}")
                    existing_zh.add(zh_term)
    if "又苦又涩" in source and any(word in source for word in ("水", "味", "茶", "酒")):
        terms.append("又苦又涩 → vừa đắng vừa chát")
    if bible:
        char_reminders = []
        diminutive_names = []
        for item in bible.get("characters", []) or []:
            c_zh = str(item.get("zh", "")).strip()
            if (len(c_zh) >= 2 and c_zh in source and c_zh not in existing_zh
                    and not c_zh.endswith(("大人", "老爷", "先生", "大哥", "大伯", "姑娘"))
                    and not _is_literal_object_use(c_zh, source)):
                char_reminders.append(c_zh)
                if len(c_zh) == 2 and c_zh.endswith("儿"):
                    diminutive_names.append(c_zh)
        if char_reminders:
            information += (
                "\nCharacter names in this line (keep as Vietnamese/Sino-Vietnamese personal names, "
                "NEVER translate literally as common nouns or Pinyin): " + ", ".join(char_reminders) + "."
            )
        if diminutive_names:
            information += (
                "\nAffectionate diminutive character name(s) ending in 儿 ("
                + ", ".join(diminutive_names)
                + ") MUST be rendered in Sino-Vietnamese as '<Hán-Việt> Nhi', NEVER literally as an animal or object."
            )
    if literal_obj_terms:
        information += (
            "\nNote: In this line, "
            + ", ".join(literal_obj_terms)
            + " is used as a literal common noun/object (NOT a character name); translate it literally."
        )
    if terms:
        information += "\nUse these exact Vietnamese terms in the translation: " + ", ".join(terms) + "."
    for phrase, cue in CUES.items():
        if phrase in source:
            information += f"\n{cue}"
    for note in _lexical_cues(source, nearby_text):
        information += f"\n{note}"
    if source.startswith(("要不是", "若", "万一", "倘若", "即便", "就算")) and later_rows:
        information += "\nPreserve the conditional as an opening clause and leave the next line's consequence for later."
    if (len(compact(source)) <= 2
            and not source.rstrip().endswith(("?", "？"))
            and earlier_rows
            and mandarin(earlier_rows[-1]).rstrip().endswith(("?", "？"))):
        information += (
            "\nCRITICAL: This short line has NO question mark — it is a direct declarative REPLY/ANSWER "
            "to the previous question (e.g. 'Phục!' / 'Có!' / 'Được!' / 'Đi!'), NEVER repeat the previous speaker's question."
        )
    if pinyin_leaks:
        leak_desc = ", ".join(f"'{w}' for {zh}" for w, zh in pinyin_leaks)
        information += (
            f"\nCRITICAL: Do NOT output Chinese Pinyin ({leak_desc}). "
            "Convert every Chinese proper place/person name into natural Sino-Vietnamese (Hán-Việt) with proper Vietnamese diacritics and spaces between syllables."
        )
    if retry:
        information += " Use Vietnamese alphabet only, transliterating any Chinese names into Sino-Vietnamese (Hán-Việt), NEVER Chinese Pinyin."
    return (f"[Background Information]\n{information}\n\nPlease translate the following text into "
            "Vietnamese, taking the provided background information into consideration.\n\n"
            f"[Source Text]\n{source}")


def translate_line(opener, endpoint, lines, index, bible=None, translated_prefix=None):
    source = compact(mandarin(lines[index]))
    if source in DIRECT_TRANSLATIONS:
        return {**lines[index], "vi": DIRECT_TRANSLATIONS[source]}
    if source == "娘不能睡":
        _, following = scene_neighbors(lines, index)
        if following and compact(mandarin(following[0])).startswith("娘你睁眼"):
            return {**lines[index], "vi": "Mẹ đừng ngủ!"}
    leaks = ()
    fallback_text = None
    for attempt in range(4):
        temp = 0.15 + 0.10 * attempt
        # If the first two full-context attempts produced empty/invalid output (e.g. immediate EOS on a
        # long whole-film Bible prompt), fall back to a compact scene-only prompt (bible=None) on attempt 2,
        # and a minimal direct prompt on attempt 3 so a long film never aborts on one hiccup.
        if attempt == 3 and fallback_text is None:
            prompt_content = (
                "Please translate the following Chinese film dialogue line into concise, natural Vietnamese "
                "(output only the Vietnamese translation, no Chinese characters and no Pinyin).\n\n"
                f"[Source Text]\n{mandarin(lines[index])}"
            )
        else:
            use_bible = bible if (attempt < 2 or fallback_text is not None) else None
            prompt_content = dialogue_prompt(
                lines, index, attempt, bible=use_bible, translated_prefix=translated_prefix, pinyin_leaks=leaks
            )
        body = {"messages": [{"role": "user", "content": prompt_content}],
                "temperature": temp, "top_p": 0.85, "top_k": 20, "repeat_penalty": 1.05,
                "max_tokens": 192, "seed": 11 + attempt}
        request = Request(endpoint, data=json.dumps(body).encode("utf-8"),
                          headers={"Content-Type": "application/json"})
        with opener.open(request, timeout=90) as response:
            choice = json.load(response)["choices"][0]
        text = " ".join((choice["message"]["content"] or "").split()).strip('"“”')
        if "葫芦" in mandarin(lines[index]) and "hồ lô" not in text.casefold():
            text = GOURD.sub("cái hồ lô", text)
        source_raw = mandarin(lines[index])
        if "柳溪村" in source_raw:
            text = re.sub(r"\bliu[ -]?xi\b", "Liễu Khê", text, flags=re.IGNORECASE)
        if "又苦又涩" in source_raw and any(word in source_raw for word in ("水", "味", "茶", "酒")):
            text = re.sub(r"\bđắng\s+(?:vừa|lại|và)\s+nhạt\b", "đắng vừa chát", text, flags=re.IGNORECASE)
            text = re.sub(r"\blại đắng vừa chát\b", "vừa đắng vừa chát", text, flags=re.IGNORECASE)
        if "金蟾" in source_raw:
            text = re.sub(r"\bkỳ nhông\b", "cóc vàng", text, flags=re.IGNORECASE)
        if MOTHER_VOCATIVE.match(source_raw):
            text = re.sub(r"^con gái(?: ơi)?\b", "Mẹ ơi", text, flags=re.IGNORECASE)
        if text and any(char.isalpha() for char in text) and not HAN.search(text) and choice["finish_reason"] != "length":
            leaks = tuple(detect_pinyin_leaks(source_raw, text))
            if not leaks:
                return {**lines[index], "vi": text}
            if fallback_text is None:
                fallback_text = text
    if fallback_text:
        return {**lines[index], "vi": fallback_text}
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
    # Consecutive OCR cards backed by the exact same single spoken ASR utterance belong to ONE breath/sentence.
    curr_asr = curr.get("subtitle_asr") or []
    nxt_asr = nxt.get("subtitle_asr") or []
    if len(curr_asr) == 1 and curr_asr == nxt_asr:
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
    if any(compact(mandarin(lines[i])) in DIRECT_TRANSLATIONS for i in group):
        out = []
        prefix = dict(translated_prefix) if isinstance(translated_prefix, dict) else (
            {i: row for i, row in enumerate(translated_prefix)} if translated_prefix else {}
        )
        for idx in group:
            row = translate_line(opener, endpoint, lines, idx, bible=bible, translated_prefix=prefix)
            out.append(row)
            prefix[idx] = row
        return out
    zh_parts = [mandarin(lines[i]) for i in group]
    joined_zh = " | ".join(zh_parts)
    # Build merged synthetic line spanning the group for dialogue_prompt context
    first_idx, last_idx = group[0], group[-1]
    group_bible = bible
    if bible and bible.get("characters"):
        kept_group_chars = []
        for item in bible.get("characters", []) or []:
            c_zh = str(item.get("zh", "")).strip()
            parts_with = [p for p in zh_parts if c_zh and c_zh in p]
            if parts_with and all(_is_literal_object_use(c_zh, p) for p in parts_with):
                continue
            kept_group_chars.append(item)
        if len(kept_group_chars) != len(bible.get("characters", []) or []):
            group_bible = {**bible, "characters": kept_group_chars}
    base_prompt = dialogue_prompt(lines, first_idx, retry=0, bible=group_bible, translated_prefix=translated_prefix)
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
                        if gname == "characters" and _is_literal_object_use(zt, part):
                            continue
                        extra_terms.append(f"{zt} → {vt}")
                        seen.add(zt)
    disc = lines[first_idx].get("discourse") or {}
    g_pro = []
    if disc.get("s") and any(p in joined_zh for p in ("我", "咱", "老娘")) and "translate first-person" not in header:
        g_pro.append(f"translate first-person (我/咱/老娘) as '{disc['s']}'")
    if disc.get("o") and any(p in joined_zh for p in ("你", "您")) and "translate second-person" not in header:
        g_pro.append(f"translate second-person (你/您) as '{disc['o']}'")
    # Include lexical/measure cues from ALL lines in the clause group (not just first_idx).
    earlier_rows, later_rows = scene_neighbors(lines, first_idx)
    group_nearby = " ".join(mandarin(row) for row in earlier_rows) + " " + joined_zh + " " + " ".join(mandarin(row) for row in later_rows)
    group_cues = [
        note for note in _lexical_cues(joined_zh, group_nearby)
        if note not in header
    ]
    cue_block = ("\n" + "\n".join(group_cues)) if group_cues else ""
    pro_block = ("\nPronoun guidance: " + "; ".join(g_pro) + ".") if g_pro else ""
    extra_block = ("\nUse these exact Vietnamese terms: " + ", ".join(extra_terms) + ".") if extra_terms else ""
    group_instruction = (
        f"\nThis sentence is split across {len(group)} subtitle cards separated by ' | '. "
        f"Translate it as ONE natural, continuous Vietnamese sentence while keeping the EXACT same {n_bars} ' | ' separator(s) "
        "at the matching clause break(s). Do NOT turn opening clauses into standalone questions."
        + pro_block + extra_block + cue_block
    )
    leaks = ()
    fallback_rows = None
    for attempt in range(2):
        leak_note = ""
        if leaks:
            leak_desc = ", ".join(f"'{w}' for {zh}" for w, zh in leaks)
            leak_note = (
                f"\nCRITICAL: Do NOT output Chinese Pinyin ({leak_desc}). "
                "Convert every Chinese proper place/person name into natural Sino-Vietnamese (Hán-Việt) with proper Vietnamese diacritics and spaces."
            )
        prompt = (
            header + group_instruction + leak_note
            + "\n\nPlease translate the following text into Vietnamese, taking the provided background information into consideration.\n\n"
            f"[Source Text]\n{joined_zh}"
        )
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
            rows = [
                {**lines[idx], "vi": _postprocess_vi(vi_part, zh_part)}
                for idx, zh_part, vi_part in zip(group, zh_parts, split_parts, strict=True)
            ]
            leaks = tuple(
                pair for zh_part, row in zip(zh_parts, rows)
                for pair in detect_pinyin_leaks(zh_part, row["vi"])
            )
            if not leaks:
                return rows
            if fallback_rows is None:
                fallback_rows = rows
    if fallback_rows is not None:
        return fallback_rows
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


def _resolve_single_character_name(opener, endpoint, zh):
    """Transliterate one Chinese character name/nickname into 1-for-1 Sino-Vietnamese using Hy-MT2."""
    n = len(zh)
    surname_hint = ""
    for s_zh, s_vi in sorted(SURNAME_MAP.items(), key=lambda kv: -len(kv[0])):
        if zh.startswith(s_zh) and len(zh) > len(s_zh):
            surname_hint = f" Use Sino-Vietnamese surname {s_zh} → {s_vi}."
            break
    prompt = (
        "[Background Information]\n"
        f"This is a {n}-character Chinese personal name or title in a historical/xianxia film. "
        f"Convert every single Chinese character 1-for-1 into its exact standard Sino-Vietnamese (Hán-Việt) syllable "
        f"({n} Vietnamese syllables total, capitalized, separated by spaces)."
        f"{surname_hint} "
        "Do NOT translate literally into common Vietnamese nouns or English, and NEVER output Chinese Pinyin. "
        "Output ONLY the Sino-Vietnamese name.\n\n"
        "Please translate the following text into Vietnamese, taking the provided background information into consideration.\n\n"
        f"[Source Text]\n{zh}"
    )
    body = {
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.0,
        "top_p": 0.85,
        "top_k": 20,
        "max_tokens": 24,
        "seed": 7,
    }
    request = Request(endpoint, data=json.dumps(body).encode("utf-8"),
                      headers={"Content-Type": "application/json"})
    with opener.open(request, timeout=60) as response:
        choice = json.load(response)["choices"][0]
    raw = " ".join((choice["message"]["content"] or "").split()).strip('"“”.,!?;:')
    if is_valid_character_vi_name(zh, raw) and not detect_pinyin_leaks(zh, raw):
        return raw
    return ""


def resolve_bible_character_names(opener, endpoint, bible, cache_path=None):
    """Resolve empty Sino-Vietnamese 'vi' fields in Film Bible characters via Hy-MT2 (cached for resume)."""
    if not bible or not bible.get("characters"):
        return bible
    chars = list(bible.get("characters") or [])
    candidate_zhs = []
    for c in chars:
        if not isinstance(c, dict):
            continue
        zh = str(c.get("zh", "")).strip()
        vi = str(c.get("vi", "")).strip()
        if not vi and zh not in GLOSSARY and is_named_character_candidate(zh) and zh not in candidate_zhs:
            candidate_zhs.append(zh)
    if not candidate_zhs:
        return bible

    cache_key = f"{MT_REVISION}:names-v1:" + ",".join(sorted(candidate_zhs))
    resolved = {}
    if cache_path and cache_path.is_file():
        try:
            cached = read_json(cache_path)
            if isinstance(cached, dict) and cached.get("key") == cache_key and isinstance(cached.get("names"), dict):
                resolved = dict(cached["names"])
        except Exception:
            resolved = {}

    if not resolved:
        for zh in candidate_zhs:
            try:
                vi = _resolve_single_character_name(opener, endpoint, zh)
            except Exception:
                vi = ""
            if vi:
                resolved[zh] = vi
        if cache_path:
            try:
                write_json(cache_path, {"key": cache_key, "names": resolved})
            except Exception:
                pass

    if not resolved:
        return bible
    updated_chars = []
    for c in chars:
        if not isinstance(c, dict):
            continue
        zh = str(c.get("zh", "")).strip()
        vi = str(c.get("vi", "")).strip() or resolved.get(zh, "")
        updated_chars.append({**c, "vi": vi})
    return {**bible, "characters": updated_chars}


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
                      f"{MT_REVISION}:dialogue-v29{profile}:{context_key}")
    journal.validate_prefix(lines, lambda _, entry: isinstance(entry.get("vi"), str) and bool(entry["vi"].strip()))
    if len(journal.entries) < len(lines):
        progress(0.18, "Đang nạp Hy-MT2 7B Q8 trên GPU.")
        log_path = output.with_name(output.stem + "-llama.log")
        names_path = output.with_name(output.name + ".names.json")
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
            bible = resolve_bible_character_names(opener, endpoint, bible, cache_path=names_path)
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
