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
    finalize_bible_names, format_bible_for_prompt, is_named_character_candidate, is_valid_character_vi_name, parent_vocative_relation,
    refine_transcript,
)
from subtitle_evidence import apply_evidence, load_evidence
import hanviet
from profiles import compose_name, load_profile, profile_for_bible, resolve_profile_id
import series_glossary
from subtitle_timeline import _syllables, compact


DEFAULT_SLOTS = 8
HAN = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF]")


def historical_reply(lines, index, later_rows):
    if later_rows:
        return mandarin(later_rows[0])
    if index + 1 < len(lines):
        current, following = lines[index:index + 2]
        if (mandarin(current).rstrip().endswith(("？", "?"))
                and following["start_ms"] - current["end_ms"] <= 10000):
            return mandarin(following)
    return ""


def historical_context(source, following):
    notes = []
    if re.search(r"(?:不如|胜过|强过|弱于)我(?:们)?(?:[，。！？、,.!?]|$)", source):
        notes.append("我 after the comparative is the object of comparison (bằng ta / hơn ta). "
                     "If the compared subject is implicit, omit it in Vietnamese. "
                     "Never turn this into the speaker comparing themself with themself.")
    if following and re.match(r"^(?:娘亲|娘|爹爹|爹|妈妈|爸爸)[，,！!？?]", following):
        notes.append(f"The next utterance is {following}. Check whether it answers this speaker as a parent. "
                     "When the parent addresses their child, use 'con' or omit the pronoun. Keep every spoken personal name.")
    return " ".join(notes)


def profile_terms(text, bible):
    """Genre vocabulary from the job's profile that is attested in this text."""
    profile = profile_for_bible(bible)
    return [f"{zh} → {vi}" + (f" ({note})" if note else "") for zh, vi, note in profile.all_terms_in(text)]


MOTHER_VOCATIVE = re.compile(r"^(?:娘亲|娘)(?=[，,！!？?。你我它他她水]|$)")
SURNAME_MAP = {
    "司马": "Tư Mã", "欧阳": "Âu Dương", "诸葛": "Gia Cát", "上官": "Thượng Quan",
    "东方": "Đông Phương", "慕容": "Mộ Dung", "公孙": "Công Tôn", "皇甫": "Hoàng Phủ",
    "周": "Chu", "林": "Lâm", "陈": "Trần", "王": "Vương", "李": "Lý",
    "张": "Trương", "赵": "Triệu", "刘": "Lưu", "田": "Điền", "吴": "Ngô",
    "杨": "Dương", "黄": "Hoàng", "孙": "Tôn", "沈": "Thẩm", "许": "Hứa",
    "姬": "Cơ", "邢": "Hình",
}
OBJECT_WORDS = ("石像", "石头", "东西", "铜像", "雕像", "葫芦", "井")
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


def normalize_dialogue(lines):
    """Keep refine's homophone corrections and drop a correction that equals the raw text."""
    result = []
    for line in lines:
        normalized = dict(line)
        if normalized.get("zh_corrected") == line["zh"]:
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
    if "嘿嘿" in source:
        notes.append("Translate 嘿嘿/嘿嘿嘿 as natural Vietnamese laughter 'hề hề' or 'hắc hắc', NEVER English/chat 'hehe' or 'hehehe'.")
    if re.fullmatch(r"[唉哎]+", re.sub(r"[^\u4e00-\u9fff]", "", source)):
        notes.append("Translate spoken sigh 唉/哎 as natural spoken Vietnamese 'Ôi...' or 'Chà...', NEVER stage direction 'Thở dài.'.")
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
    if ("枪" in source
            and not any(w in source for w in ("火枪", "洋枪", "步枪", "手枪", "机枪", "鸟枪", "开枪", "枪声", "子弹"))
            and (any(w in source for w in ("长枪", "枪头", "枪尖", "枪杆", "出枪", "刺枪", "扎枪", "挑枪", "收枪", "红缨枪"))
                 or any(w in nearby_text for w in ("长矛", "矛", "刺杀", "再刺", "长枪", "刀", "剑", "戟", "弓", "箭", "校场", "骑兵")))):
        notes.append(
            "CRITICAL: In this historical martial/spear context, 枪 means 'spear/lance' ('thương' / 'ngọn thương' / 'giáo'), "
            "NEVER a modern firearm ('súng' / 'bắn'). E.g. 出枪 = 'đâm thương / ra thương', 枪头 = 'mũi thương'."
        )
    if "别说是" in source and any(word in source for word in ("就算", "哪怕")):
        notes.append("别说是 followed by 就算 or 哪怕 means 'đừng nói chi đến / huống chi là', not a request to stop speaking.")
    if source.startswith("哪能") or "哪能" in source[:4]:
        notes.append("哪能 is a rhetorical question expressing impossibility, not a question about location.")
    if FOLLOW_ME_RE.search(source):
        notes.append("跟我/随我/跟着我 + verb is an order to the listener: 'Theo ta/tôi …' or 'Đi theo ta …' "
                     "(the listener follows the speaker), NEVER 'Ta/Tôi theo ngươi'.")
    if COMPARATIVE_SELF.search(source):
        notes.append("X不如我 / 比不上我 means the OTHER person is weaker than the speaker: 'hắn … không bằng ta'. "
                     "The subject is not the speaker, so never write 'Ta/Tôi … không bằng ta/tôi'.")
    if "阳光道" in source and "独木桥" in nearby_text + source:
        notes.append("你走你的阳光道，我过我的独木桥 means 'đường ai nấy đi'.")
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


RHETORICAL_BUSHI_RE = re.compile(r"(?:是不是|岂不是|莫不是|若不是|要不是|可不是|哪不是|还不都是|不就是|不会是|难道不是)")
VI_NEGATION_RE = re.compile(
    r"\b(?:không|chẳng|chả|chưa|đừng|chớ|nào phải|đâu phải|nào có|đâu có|vô|phi|bất|khỏi|miễn|thiếu|mất|ngoại trừ|trừ khi|chỉ là)\b",
    re.IGNORECASE,
)


ENGLISH_LEAK_RE = re.compile(r"\b(?:realm|cultivation|cultivator|hehe+|tch|stage)\b", re.IGNORECASE)


def detect_english_leaks(vi_text):
    """Detect English prompt/glossary/chat words leaked into Vietnamese dialogue."""
    if not vi_text:
        return []
    return list(dict.fromkeys(m.group(0) for m in ENGLISH_LEAK_RE.finditer(vi_text)))


VI_PLAIN_SYLLABLE = re.compile(r"(?:ngh|ng|nh|ch|gh|gi|kh|ph|th|tr|qu|[bcdghklmnprstvx])?[aeiouy]{1,3}(?:ch|nh|ng|[cmnpt])?")


VI_LOAN_WORDS = frozenset(
    "carbon cacbon natri clorua silic dioxit wolfram vonfram hecta hydrocarbon polyvinyl chloride "
    "wifi virus vitamin internet online video email laser".split())


def detect_foreign_words(vi_text):
    """Words that cannot be Vietnamese: four or more plain letters that do not form one syllable
    ('Lifting soil', 'garrison'). Loan words stay, and so does a capitalized name inside a Vietnamese line."""
    words = re.findall(r"[^\W\d_]+", vi_text or "")
    vietnamese = any(not word.isascii() for word in words)
    return list(dict.fromkeys(
        word for word in words
        if len(word) >= 4 and word.isascii() and (word.islower() or not vietnamese)
        and word.lower() not in VI_LOAN_WORDS and not VI_PLAIN_SYLLABLE.fullmatch(word.lower())))


def leak_hint(leaks):
    """The retry instruction for (word, source) leaks; the source 'English' marks a foreign word."""
    pinyin = ", ".join(f"'{w}' for {zh}" for w, zh in leaks if zh != "English")
    foreign = ", ".join(f"'{w}'" for w, zh in leaks if zh == "English")
    hint = ""
    if pinyin:
        hint += (f"\nCRITICAL: Do NOT output Chinese Pinyin ({pinyin}). Convert every Chinese proper place/person "
                 "name into natural Sino-Vietnamese (Hán-Việt) with proper Vietnamese diacritics and spaces between syllables.")
    if foreign:
        hint += f"\nCRITICAL: Write Vietnamese only. Say {foreign} in Vietnamese words."
    return hint


def numeric_line(source):
    """A subtitle that is only a number needs no model; a thousands comma would be read out as a decimal."""
    if not any(ch.isdigit() for ch in source or "") or any(ch.isalpha() for ch in source):
        return ""
    text = re.sub(r"(?<=\d)[,，](?=\d{3}(?!\d))", "", source)
    return text.translate(str.maketrans("。？！，", ".?!,")).strip()


def detect_dropped_negation(source_zh, vi_text):
    """Detect unambiguous declarative '不是' negation dropped into an affirmative Vietnamese line."""
    if not source_zh or not vi_text or "不是" not in source_zh:
        return False
    if "?" in source_zh or "？" in source_zh or RHETORICAL_BUSHI_RE.search(source_zh):
        return False
    # 不是A就是B "either A or B" (often split over two subtitle lines) → "hoặc (là) A".
    if re.search(r"\bhoặc\b", vi_text, re.IGNORECASE):
        return False
    return not bool(VI_NEGATION_RE.search(vi_text))


NON_CASUAL_OTHER_PROS = frozenset({
    "nương nương", "ngài", "điện hạ", "bệ hạ", "vương gia", "đại nhân", "tướng quân",
    "sư phụ", "tiền bối", "lão tổ", "ngươi", "các ngươi", "em", "cháu", "các cháu",
    "con", "cô", "cô nương", "bà", "mẹ", "chị", "tỷ", "muội", "nàng",
})


# "bạn" is also the noun "friend" (người bạn, kết bạn, bạn bè); only the pronoun use is forbidden.
FORBIDDEN_PRONOUN_EXCEPTIONS = {
    "bạn": (r"(?<!người )(?<!kết )(?<!làm )(?<!những )(?<!các )(?<!là )", r"(?!\s+(?:bè|đồng|học|đời|tù|cũ|thân))"),
}


def forbidden_pronoun_pattern(word):
    before, after = FORBIDDEN_PRONOUN_EXCEPTIONS.get(word, ("", ""))
    return before + rf"\b{re.escape(word)}\b" + after


FOLLOW_ME_RE = re.compile(r"(?:^|[，,！!。])\s*(?:快|都|你们?)?(?:跟|随)(?:着)?我(?:去|走|来|回|上|进|出|到)")
COMPARATIVE_SELF = re.compile(r"(?:不如|胜过|强过|弱于|比不上)我(?:们)?(?:[，。！？、,.!?]|$)")
# "Tôi … không bằng tôi" with nothing else as subject: no third person and no speech/perception verb before it.
VI_SELF_COMPARED = re.compile(
    r"^\s*(tôi|ta)\b(?:(?!\b(?:hắn|nó|y|họ|người|kẻ|ai|tên|gã|thằng|con|đó|kia|ấy|anh ta|cô ta|thấy|nói|bảo|nghĩ|biết|xem|tin|e|sợ|đoán)\b).)*?"
    r"\b(?:bằng|hơn|như)\s+(tôi|ta)\b", re.IGNORECASE)
SECOND_PERSON_ZH = ("你", "您", "汝", "尔")
# Verbs that take an unstated "you" as object after 我 (我不会放过 → ta sẽ không tha cho ngươi).
IMPLIED_YOU_VERBS = re.compile(r"放过|饶|收拾|教训|成全|给过?|救|帮|杀了?|宰|抓|拿下|处置|惩罚|原谅|等着|奉陪|送")
# …unless the object is named: 我送了他一把刀 / 我去救她 / 我给自己留了后路 still must not become 'ngươi'.
# A demonstrative or a kinship/master word right after the verb names someone else, too (抓住那个贼, 帮师父).
THIRD_PERSON_OBJECT = re.compile(r"他|她|它|自己|那个|这个|那些|这些|那位|这位|那群|这群"
                                 r"|(?:放过|饶|收拾|教训|成全|救|帮|杀|宰|抓|拿下|处置|惩罚|原谅|送)(?:了|住|下|回|走)?"
                                 r"(?:师父|师傅|师尊|师兄|师姐|师弟|师妹|爹|娘|爷爷|奶奶|哥哥?|姐姐?|弟弟?|妹妹?|大哥|大人|将军|公主|城池|全城|百姓)")
# Verbs whose subject is the unstated speaker: 求你 / 谢谢你 / 告诉你 / 给你 … ("con xin mẹ" is right).
SPEAKER_ACTS_ON_YOU = re.compile(r"(?:求|谢谢?|告诉|给|拜托|恳请|劝|请|帮|陪|问|叫|让|带|教|送|还|跟|替|向|对|喊)(?:求)?你")
# The self pronoun as the subject of a clause, not a classifier ("con gà"): it is followed by a verb word.
VI_SUBJECT_VERB = r"(?:không|chưa|chẳng|chả|có|đã|sẽ|đang|vẫn|cũng|lại|còn|mới|vừa|định|muốn|phải|nghe|thấy|biết|cứ|hãy|đợi|chờ|yên tâm|nghỉ)\b"


def detect_subject_swap(source_zh, vi_text, discourse=None):
    """'娘你没有听见吗' → 'Mẹ ơi, con không nghe thấy sao?': after calling the listener, the line makes the
    speaker the subject although the Chinese has 你 and no 我."""
    disc = discourse or {}
    self_pro, other_pro = (disc.get("s") or "").strip().lower(), (disc.get("o") or "").strip().lower()
    if not (source_zh and vi_text and self_pro and other_pro and self_pro != other_pro):
        return False
    if not any(p in source_zh for p in ("你", "您")) or any(p in source_zh for p in ("我", "咱", "俺")):
        return False
    if SPEAKER_ACTS_ON_YOU.search(source_zh):
        return False
    pattern = rf"^\W*{re.escape(other_pro)}(?:\s+ơi)?\W+{re.escape(self_pro)}\s+{VI_SUBJECT_VERB}"
    return bool(re.search(pattern, vi_text.lower()))


# Kin words a parent or elder uses for themself (娘就去… = "mother will go …").
KIN_SELF_WORDS = {"mẹ": ("娘", "妈", "母亲"), "cha": ("爹", "爸", "父亲"), "bố": ("爹", "爸", "父亲"),
                  "ông": ("爷爷",), "bà": ("奶奶",)}


def detect_kin_self_swap(source_zh, vi_text, discourse=None):
    """'娘就去请陈婶给你量尺寸' → 'Con đi mời …': the parent names themself as subject, but the line makes the
    listener ('con') the one who acts."""
    disc = discourse or {}
    self_pro, other_pro = (disc.get("s") or "").strip().lower(), (disc.get("o") or "").strip().lower()
    words = KIN_SELF_WORDS.get(self_pro)
    if not (source_zh and vi_text and words and other_pro and other_pro != self_pro):
        return False
    source = re.sub(r"^[\s\"'“‘「『]+", "", source_zh)
    word = next((w for w in words if source.startswith(w)), "")
    rest = source[len(word):len(word) + 1]
    # 娘，… / 娘你… is a vocative; 娘子 or 娘家 is another word.
    if (not word or not rest or rest in "，,！!、。？?你您子亲家娘们的妈爹爸" or parent_vocative_relation(source)
            or source[len(word):len(word) + 2] == "大人"):
        return False
    low = vi_text.lower()
    return bool(re.match(rf"^\W*{re.escape(other_pro)}\b(?![\s,]*ơi)", low)
                and not re.search(rf"\b{re.escape(self_pro)}\b", low))


def detect_vocative_flip(source_zh, vi_text, discourse=None):
    """'娘你已经数了十几遍' → 'Con, mẹ đã đếm …': the line calls the listener by the speaker's own word."""
    disc = discourse or {}
    self_pro, other_pro = (disc.get("s") or "").strip().lower(), (disc.get("o") or "").strip().lower()
    if not (source_zh and vi_text and self_pro and other_pro and self_pro != other_pro):
        return False
    if not parent_vocative_relation(source_zh):
        return False
    return bool(re.match(r"^\W*" + re.escape(self_pro) + r"(?:\s+ơi)?\s*[,!]", vi_text.lower()))


def detect_follow_reversal(source_zh, vi_text, discourse=None):
    """'跟我去X' ordered the listener to follow; 'Tôi theo ngươi đến X' turns it around.

    The leading pronoun counts as the speaker only when it is the speaker's pronoun for this turn
    (tôi/ta when unknown) and not the listener's ('Con đi theo mẹ' from a mother is right)."""
    if not (source_zh and vi_text and FOLLOW_ME_RE.search(source_zh)):
        return False
    disc = discourse or {}
    self_pro, other_pro = (disc.get("s") or "").strip().lower(), (disc.get("o") or "").strip().lower()
    speakers = {self_pro} if self_pro else {"tôi", "ta"}
    speakers.discard(other_pro)
    match = re.match(r"^\W*(\w+(?:\s+\w+)?)\s+(?:sẽ\s+|đi\s+)?(?:theo|đi theo)\b", vi_text.lower())
    if not match:
        return False
    lead = match.group(1)
    return lead in speakers or lead.split()[0] in speakers


def detect_comparison_reversal(source_zh, vi_text):
    return bool(source_zh and vi_text and COMPARATIVE_SELF.search(source_zh) and VI_SELF_COMPARED.search(vi_text))


def detect_pronoun_violation(source_zh, vi_text, discourse=None, historical=False, forbidden=()):
    """Return a concise correction hint if Vietnamese output disobeys Pass 3 xưng hô or mixes registers."""
    if not source_zh or not vi_text:
        return ""
    low = vi_text.lower()
    disc = discourse or {}
    other_pro = (disc.get("o") or "").strip().lower()
    self_pro = (disc.get("s") or "").strip().lower()
    has_you = any(p in source_zh for p in ("你", "您"))
    has_i = any(p in source_zh for p in ("我", "咱", "本王", "本官", "本座", "在下"))
    has_brother_word = any(w in source_zh for w in ("哥", "兄", "夫", "郎"))

    if has_you and other_pro in NON_CASUAL_OTHER_PROS:
        # Catch Hy-MT2 ignoring a specific Pass 3 addressee pronoun and defaulting to casual 'anh' or 'cậu'.
        if re.search(r"\bcậu\b", low) or (not has_brother_word and re.search(r"\banh\b(?!\s+(?:ấy|ta|hùng|em|trai))", low)):
            return (
                f"CRITICAL pronoun error: you used casual 'anh'/'cậu', which violates the addressee's gender/rank! "
                f"Translate 你/您 strictly as '{other_pro}'."
            )
    if historical and (has_you or has_i):
        for word in tuple(forbidden) or ("cậu",):
            pattern = forbidden_pronoun_pattern(word)
            if re.search(pattern, low):
                target = (other_pro if has_you else self_pro) or ("ngươi" if has_you else "ta")
                return (f"CRITICAL pronoun error: NEVER use modern casual '{word}' in a historical/xianxia setting. "
                        f"Use '{target}' instead.")
    # The speaker talks about themself (我…, no 你/汝/尔) but the Vietnamese turns it on a 'ngươi'. Unstated-'you'
    # orders and threats (站住, 找死, 还敢狡辩) are fine: they carry no 我.
    if (any(p in source_zh for p in ("我", "咱", "俺")) and not any(p in source_zh for p in SECOND_PERSON_ZH)
            and not (IMPLIED_YOU_VERBS.search(source_zh) and not THIRD_PERSON_OBJECT.search(source_zh))
            and re.search(r"\b(?:tôi|ta)\b", low) and re.search(r"\bngươi\b", low)
            and not re.search(r"\b(?:các ngươi|chúng ta)\b", low)):
        return ("CRITICAL: the Chinese line is about the speaker and has no 'you' (你/您); do not invent an addressee "
                "'ngươi'. Keep the original subject and object; what the speaker does to themself stays 'mình'.")
    if re.search(r"\btôi\b", low) and re.search(r"\bngươi\b", low):
        target_s = self_pro if (self_pro and self_pro != "tôi") else "ta"
        return f"CRITICAL register mismatch: NEVER mix modern 'tôi' with classical 'ngươi' in the same sentence; use '{target_s}' with 'ngươi'."
    if detect_subject_swap(source_zh, vi_text, discourse):
        return (f"CRITICAL meaning error: 你 is the listener ('{other_pro}'), and the line has no 我. "
                f"Make '{other_pro}' the subject, never '{self_pro}'.")
    if detect_vocative_flip(source_zh, vi_text, discourse):
        return (f"CRITICAL meaning error: the line opens by calling the listener; address them as '{other_pro}', "
                f"never '{self_pro}'.")
    if detect_kin_self_swap(source_zh, vi_text, discourse):
        return (f"CRITICAL meaning error: the speaker calls themself '{self_pro}' and is the subject; "
                f"start with '{self_pro}', never '{other_pro}'.")
    if detect_follow_reversal(source_zh, vi_text, discourse):
        return "CRITICAL meaning error: 跟我/随我 orders the LISTENER to follow the speaker: 'Theo ta …' / 'Đi theo ta …'."
    if detect_comparison_reversal(source_zh, vi_text):
        return "CRITICAL meaning error: the speaker compared themself with themself. The subject is the other person: 'hắn … không bằng ta'."
    return ""


def fix_address_roles(source_zh, vi_text, discourse=None):
    """Last resort after retries: after calling the listener, put the listener's word back where the line
    used the speaker's ('Con, mẹ đã đếm' → 'Mẹ, mẹ đã đếm'; 'Mẹ ơi, con yên tâm' → 'Mẹ ơi, mẹ yên tâm')."""
    disc = discourse or {}
    self_pro, other_pro = (disc.get("s") or "").strip(), (disc.get("o") or "").strip()
    if not (vi_text and self_pro and other_pro) or " " in self_pro or " " in other_pro:
        return vi_text

    def cased(word, like):
        return word[:1].upper() + word[1:] if like[:1].isupper() else word

    if detect_vocative_flip(source_zh, vi_text, disc):
        vi_text = re.sub(r"^(\W*)(" + re.escape(self_pro) + r")\b",
                         lambda m: m.group(1) + cased(other_pro, m.group(2)), vi_text, count=1, flags=re.IGNORECASE)
    if detect_subject_swap(source_zh, vi_text, disc):
        vi_text = re.sub(r"^(\W*" + re.escape(other_pro) + r"(?:\s+ơi)?\W+)(" + re.escape(self_pro) + r")\b",
                         lambda m: m.group(1) + cased(other_pro, m.group(2)), vi_text, count=1, flags=re.IGNORECASE)
    return vi_text


def fix_approx_tens(source_zh, vi_text):
    """Last resort after retries: X多 with X a round ten of 20 or more ('20多岁') is 'more than X', never
    'mười mấy' (ten-odd), which the model tends to write. The first 'mười mấy' becomes 'hơn hai mươi'."""
    from postcheck_rules import missing_numbers, spell_vi
    match = re.search(r"(\d+)多", source_zh or "")
    if not match or "mười mấy" not in (vi_text or "").lower():
        return vi_text
    value = int(match.group(1))
    if value < 20 or value % 10 or value not in missing_numbers(source_zh, vi_text):
        return vi_text
    spelled = next(iter(sorted(spell_vi(value), key=len)))
    return re.sub(r"(?i)mười mấy", lambda m: ("H" if m.group(0)[0].isupper() else "h") + "ơn " + spelled,
                  vi_text, count=1)


def fix_register_mix(vi_text):
    """Last resort after retries: 'tôi' beside 'ngươi' becomes the classical 'ta'."""
    if not (re.search(r"\btôi\b", vi_text, re.IGNORECASE) and re.search(r"\bngươi\b", vi_text, re.IGNORECASE)):
        return vi_text
    return re.sub(r"\b([Tt])ôi\b", lambda m: "Ta" if m.group(1) == "T" else "ta", vi_text)




TITLE_SUFFIXES = ("殿下", "陛下", "大人", "娘娘", "将军", "队长", "师傅", "姑娘", "前辈")
REGION_MARKS = "卫县州府郡"
# Titles and kinship words that follow a surname but are said to anyone: 大人 does not name 王大人.
GENERIC_ADDRESS = frozenset(TITLE_SUFFIXES) | frozenset(
    "大哥 大姐 大嫂 大叔 大伯 大爷 大娘 大妈 大婶 大师 师兄 师姐 师弟 师妹 师叔 师伯 公子 小姐 先生 夫人 老爷 "
    "少爷 太爷 掌柜 县令 知府 太守 道长 道友 长老 宗主 门主 帮主 总管 管家 都尉 统领 教头 总旗 兄弟 老弟 老哥 "
    "哥哥 姐姐 弟弟 妹妹 叔叔 婶婶 婶子 伯伯 爷爷 奶奶 老头 老汉 老人 老师 医生 老板 经理 主任".split())


def _place_forms(zh):
    """The term, and the bare place name of a post or unit named after it (绥德卫总旗 is also said as 绥德)."""
    return [zh, zh[:2]] if len(zh) >= 3 and zh[2] in REGION_MARKS else [zh]


def _name_forms(zh):
    """The ways dialogue says a character: the full name, the given name alone, the name without its title
    and the place a post is named after."""
    forms = _place_forms(zh)
    if len(zh) == 3 and zh[:1] in SURNAME_MAP and zh[1:] not in GENERIC_ADDRESS:
        forms.append(zh[1:])
    if zh.endswith(TITLE_SUFFIXES) and len(zh) >= 4:
        forms.append(zh[:-2])
    return [form for form in forms if form]


def _family_forms(zh):
    """How dialogue names the family of a three-character name (姜月初 → 姜家). Matched as written only."""
    if len(zh) != 3 or zh[0] in "老小大阿":
        return []
    return [zh[0] + "家", zh[0] + "府"]


def _toned(text):
    from pypinyin import Style, lazy_pinyin
    return tuple(lazy_pinyin(text, style=Style.TONE3))


def _contains(heard, sounds):
    return bool(sounds) and any(heard[k:k + len(sounds)] == sounds for k in range(len(heard) - len(sounds) + 1))


def _said(forms, text):
    """True when the text writes or sounds one of the forms. The first form is the full name, matched without
    tones (the ASR writes 陈世珍 for 陈时珍). A shorter form is a common sound, so its tones must agree too:
    时祯 is 时珍, 是真 is not."""
    if any(form in text for form in forms):
        return True
    return any(len(form) >= 2 and _contains(*(
        (_syllables(text), _syllables(form)) if position == 0 else (_toned(text), _toned(form))))
        for position, form in enumerate(forms))


def scene_bible(bible, focus, nearby):
    """The part of the Film Bible this prompt may show.

    A listed name or term that the line never says gets used for a near word (枪杆子 → the rendering of 钻杆,
    大姐 → another person's name), so a glossary term has to be in the translated text itself (`focus`) and a
    character has to be named there or in the dialogue around it (`nearby`)."""
    if not bible:
        return bible
    def named(zh):
        return _said(_name_forms(zh), nearby) or any(form in nearby for form in _family_forms(zh))

    return {**bible,
            "characters": [c for c in bible.get("characters") or [] if named(str(c.get("zh", "")).strip())],
            "glossary": [g for g in bible.get("glossary") or []
                         if (term := str(g.get("zh", "")).strip()) and any(form in focus for form in _place_forms(term))]}


def dialogue_prompt(lines, index, retry, bible=None, translated_prefix=None, pinyin_leaks=(), dropped_negation=False, pronoun_note="",
                    focus=""):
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
    bible_block = format_bible_for_prompt(
        scene_bible(prompt_bible, focus or source, f"{nearby_text} {focus}")) if prompt_bible else ""
    discourse = line.get("discourse") or {}
    self_pro = discourse.get("s", "")
    other_pro = discourse.get("o", "")
    if pronoun_note and "NEVER mix modern 'tôi' with classical 'ngươi'" in pronoun_note and self_pro == "tôi":
        self_pro = "ta"
    profile = profile_for_bible(bible)
    setting_rule = " ".join(profile.prompt_rules) + (" " if profile.prompt_rules else "")
    if profile.historical:
        setting_rule += historical_context(source, historical_reply(lines, index, later_rows))
    information = (
        "This is dialogue in a Chinese film voiced by Vietnamese narrators "
        "(male voice for male speakers, female voice for female speakers). "
        f"The current speaker is {speaker}. "
        + setting_rule
        + "Resolve who speaks to whom for this single turn. A neighboring turn may have another speaker or addressee even if both sound female or both sound male. Do not assume the narrator is speaking to a family member. "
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
    # Do NOT treat plural 我们/咱们 as singular 我/咱, and do NOT force a singular 2nd-person pronoun onto plural 你们.
    source_sing_i = source.replace("我们", "").replace("咱们", "")
    source_sing_you = source.replace("你们", "")
    has_self = any(p in source_sing_i for p in ("我", "咱", "老娘", "本王", "本官", "本座", "在下", "小女子", "末将", "属下", "俺"))
    has_plural_you = any(p in source for p in ("你们", "诸位", "各位", "尔等"))
    other_is_plural = other_pro.startswith(("các ", "mọi "))
    has_other = (
        any(p in source_sing_you for p in ("你", "您", "汝"))
        or (has_plural_you and other_is_plural)
    )
    if self_pro and other_pro and (has_self or has_other):
        parts_pro = []
        if has_self:
            parts_pro.append(f"translate first-person (我/咱/老娘) as '{self_pro}'")
        if has_other:
            parts_pro.append(f"translate second-person (你/您) as '{other_pro}'")
        information += "\nPronoun guidance for this turn (FOLLOW STRICTLY): " + "; ".join(parts_pro) + ". Do NOT insert pronouns that are absent from the source."
    elif self_pro and has_self:
        information += f"\nPronoun guidance for this turn (FOLLOW STRICTLY): translate first-person (我/咱) as '{self_pro}'."
    elif other_pro and has_other:
        information += f"\nPronoun guidance for this turn (FOLLOW STRICTLY): translate second-person (你/您) as '{other_pro}'."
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
    terms = profile_terms(source, bible)
    existing_zh = {zh for zh, _, _ in profile.all_terms_in(source)}
    # Derive 2-char nicknames from 3-char Sino-Vietnamese character names (e.g. 王小虎→Vương Tiểu Hổ => 小虎→Tiểu Hổ).
    for item in (bible or {}).get("characters", []) or []:
        zh_full, vi_full = str(item.get("zh", "")), str(item.get("vi", ""))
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
    if bible:
        char_reminders = []
        diminutive_names = []
        for item in bible.get("characters", []) or []:
            c_zh = str(item.get("zh", "")).strip()
            if (len(c_zh) >= 2 and c_zh in source and c_zh not in existing_zh
                    and is_named_character_candidate(c_zh)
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
    information += leak_hint(pinyin_leaks)
    if dropped_negation:
        information += (
            "\nCRITICAL: Your previous translation DROPPED the Chinese negation '不是' and flipped the meaning! "
            "Translate '不是' explicitly with Vietnamese negation ('không phải' / 'chẳng phải')."
        )
    if pronoun_note:
        information += f"\n{pronoun_note}"
    if retry:
        information += " Use Vietnamese alphabet only, transliterating any Chinese names into Sino-Vietnamese (Hán-Việt), NEVER Chinese Pinyin."
    return (f"[Background Information]\n{information}\n\nPlease translate the following text into "
            "Vietnamese, taking the provided background information into consideration.\n\n"
            f"[Source Text]\n{source}")


def name_swap_note(source_zh, vi_text, bible=None):
    """A retry hint when the line drops a Bible name and shows another character's name instead
    (青州总兵夏明远 → 'Trần tướng quân' copied from the previous line)."""
    # Characters, plus proper glossary names (places, sects): 青州 must not come out as another prefecture.
    people = [(str(c.get("zh", "")), str(c.get("vi", "")).strip())
              for group in ("characters", "glossary") for c in (bible or {}).get(group) or []
              if isinstance(c, dict) and c.get("zh") and str(c.get("vi", "")).strip()
              and (group == "characters" or any(ch.isupper() for ch in str(c.get("vi", ""))))]
    low = (vi_text or "").lower()
    named = [(zh, vi) for zh, vi in people if zh in (source_zh or "")]
    missing = [(zh, vi) for zh, vi in named if vi.lower() not in low]
    intruders = [vi for zh, vi in people if zh not in (source_zh or "") and len(vi) > 2 and vi.lower() in low
                 and not any(zh in other or other in zh for other, _ in named)]
    if not missing or not intruders:
        return ""
    return ("CRITICAL: names must follow the Chinese line: "
            + ", ".join(f"{zh} = '{vi}'" for zh, vi in missing)
            + f"; '{intruders[0]}' is not in this line.")


def quantity_note(source_zh, vi_text, bible=None):
    """A retry hint when a quantity of the Chinese line is missing or changed (20多岁 → 'mười mấy tuổi')."""
    from postcheck_rules import missing_numbers  # postcheck imports this module: load it lazily

    skip = [str(item.get("zh", "")) for group in ("characters", "glossary")
            for item in ((bible or {}).get(group) or []) if isinstance(item, dict) and item.get("zh")]
    missing = missing_numbers(source_zh, vi_text, skip)
    if not missing:
        return ""
    return ("CRITICAL: keep every quantity of the Chinese line exactly: "
            + ", ".join(str(n) for n in missing)
            + " (X多 = 'hơn X', 一两/两三 = 'một hai'/'vài', 十几 = 'mười mấy', 几十 = 'mấy chục', 数百 = 'hàng trăm').")


def translate_line(opener, endpoint, lines, index, bible=None, translated_prefix=None):
    number = numeric_line(mandarin(lines[index]))
    if number:
        return {**lines[index], "vi": number}
    leaks = ()
    dropped_neg = False
    pronoun_note = ""
    fallback_text = None
    best = None  # (problems, attempt, text): the attempt with the fewest problems is kept, not merely the first
    profile = profile_for_bible(bible)
    for attempt in range(4):
        temp = 0.15 + 0.10 * attempt
        # If the first two full-context attempts produced empty/invalid output (e.g. immediate EOS on a
        # long whole-film Bible prompt), fall back to a compact scene-only prompt (bible=None) on attempt 2,
        # and a minimal direct prompt on attempt 3 so a long film never aborts on one hiccup.
        # English that survived one corrective retry comes from the context: naming the word again keeps it,
        # the bare line does not.
        stuck_foreign = attempt >= 2 and any(origin == "English" for _, origin in leaks)
        if stuck_foreign or attempt == 3 and fallback_text is None:
            prompt_content = (
                "Please translate the following Chinese film dialogue line into concise, natural Vietnamese "
                "(output only the Vietnamese translation, no Chinese characters and no Pinyin).\n\n"
                f"[Source Text]\n{mandarin(lines[index])}"
            )
        else:
            use_bible = bible if (attempt < 2 or fallback_text is not None) else None
            prompt_content = dialogue_prompt(
                lines, index, attempt, bible=use_bible, translated_prefix=translated_prefix,
                pinyin_leaks=leaks, dropped_negation=dropped_neg, pronoun_note=pronoun_note,
            )
        body = {"messages": [{"role": "user", "content": prompt_content}],
                "temperature": temp, "top_p": 0.85, "top_k": 20, "repeat_penalty": 1.05,
                "max_tokens": 192, "seed": 11 + attempt}
        request = Request(endpoint, data=json.dumps(body).encode("utf-8"),
                          headers={"Content-Type": "application/json"})
        with opener.open(request, timeout=90) as response:
            choice = json.load(response)["choices"][0]
        text = " ".join((choice["message"]["content"] or "").split()).strip('"“”')
        source_raw = mandarin(lines[index])
        text = _postprocess_vi(text, source_raw)
        if text and any(char.isalpha() for char in text) and not HAN.search(text) and choice["finish_reason"] != "length":
            leaks = tuple(detect_pinyin_leaks(source_raw, text))
            eng_leaks = tuple((w, "English") for w in dict.fromkeys(detect_english_leaks(text) + detect_foreign_words(text)))
            leaks = leaks + eng_leaks
            dropped_neg = detect_dropped_negation(source_raw, text)
            role_note = detect_pronoun_violation(source_raw, text, lines[index].get("discourse"),
                                                 historical=profile.historical, forbidden=profile.forbidden_pronouns)
            pronoun_note = role_note
            number_note = quantity_note(source_raw, text, bible)
            name_note = name_swap_note(source_raw, text, bible)
            pronoun_note = " ".join(note for note in (pronoun_note, number_note, name_note) if note)
            if not leaks and not dropped_neg and not pronoun_note:
                return {**lines[index], "vi": text}
            if fallback_text is None:
                fallback_text = text
            problems = 2 * bool(leaks) + 2 * bool(dropped_neg) + bool(role_note) + bool(number_note) + bool(name_note)
            if best is None or problems < best[0]:
                best = (problems, attempt, text)
    if fallback_text:
        fallback_text = best[2] if best else fallback_text
        fallback_text = fix_address_roles(mandarin(lines[index]), fallback_text, lines[index].get("discourse"))
        fallback_text = fix_approx_tens(mandarin(lines[index]), fallback_text)
        return {**lines[index], "vi": fix_register_mix(fallback_text) if profile.historical else fallback_text}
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
    if "又苦又涩" in source and any(word in source for word in ("水", "味", "茶", "酒")):
        text = re.sub(r"\bđắng\s+(?:vừa|lại|và)\s+nhạt\b", "đắng vừa chát", text, flags=re.IGNORECASE)
        text = re.sub(r"\blại đắng vừa chát\b", "vừa đắng vừa chát", text, flags=re.IGNORECASE)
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
    base_prompt = dialogue_prompt(lines, first_idx, retry=0, bible=group_bible, translated_prefix=translated_prefix,
                                  focus=joined_zh)
    n_bars = len(group) - 1
    header, _, _ = base_prompt.partition("\n\nPlease translate the following text into ")
    # Include glossary terms from all lines in the group
    extra_terms = profile_terms(joined_zh, bible)
    seen = {zh for zh, _, _ in profile_for_bible(bible).all_terms_in(joined_zh)}
    for part in zh_parts:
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
    joined_sing_i = joined_zh.replace("我们", "").replace("咱们", "")
    joined_sing_you = joined_zh.replace("你们", "")
    if disc.get("s") and any(p in joined_sing_i for p in ("我", "咱", "老娘", "本王", "本官")) and "translate first-person" not in header:
        g_pro.append(f"translate first-person (我/咱/老娘) as '{disc['s']}'")
    if disc.get("o") and (any(p in joined_sing_you for p in ("你", "您")) or ("你们" in joined_zh and disc["o"].startswith(("các ", "mọi ")))) and "translate second-person" not in header:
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
    pro_note = ""
    fallback_rows = None
    profile = profile_for_bible(bible)
    for attempt in range(2):
        leak_note = leak_hint(leaks)
        if pro_note:
            leak_note += f"\n{pro_note}"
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
            ) + tuple(
                (w, "English") for row in rows
                for w in dict.fromkeys(detect_english_leaks(row["vi"]) + detect_foreign_words(row["vi"]))
            )
            pro_notes = [
                detect_pronoun_violation(zh_part, row["vi"], lines[idx].get("discourse"),
                                         historical=profile.historical, forbidden=profile.forbidden_pronouns)
                for idx, zh_part, row in zip(group, zh_parts, rows)
            ]
            # Quantities are checked per card too (20多岁 must not become 'mười mấy tuổi').
            pro_notes += [quantity_note(zh_part, row["vi"], bible) for zh_part, row in zip(zh_parts, rows)]
            pro_note = next((n for n in pro_notes if n), "")
            if not leaks and not pro_note:
                return rows
            if fallback_rows is None:
                fallback_rows = rows
    if fallback_rows is not None and any(detect_english_leaks(row["vi"]) or detect_foreign_words(row["vi"])
                                         for row in fallback_rows):
        fallback_rows = None  # card by card, translate_line can get past the English
    if fallback_rows is not None:
        fallback_rows = [{**row, "vi": fix_approx_tens(zh_part, fix_address_roles(zh_part, row["vi"], row.get("discourse")))}
                         for zh_part, row in zip(zh_parts, fallback_rows)]
        if profile.historical:
            fallback_rows = [{**row, "vi": fix_register_mix(row["vi"])} for row in fallback_rows]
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
        if not vi and is_named_character_candidate(zh) and zh not in candidate_zhs:
            candidate_zhs.append(zh)
    if not candidate_zhs:
        return bible

    cache_key = f"{MT_REVISION}:names-v2:" + ",".join(sorted(candidate_zhs))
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
            if vi and not hanviet.name_mismatches(zh, vi):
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
        if str(c.get("vi", "")).strip() or zh not in resolved:
            updated_chars.append(c)
        else:
            updated_chars.append({**c, "vi": resolved[zh], "vi_source": "llm"})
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

    transcript_text = "\n".join(mandarin(row) for row in lines)
    if bible is None:
        # Without refine there is no bible; record the requested (or detected) profile on its own.
        chosen = load_profile(resolve_profile_id(os.environ.get("DUB_TRANSLATION_PROFILE"), transcript_text))
        bible = {"profile": {"id": chosen.id, "version": chosen.version, "fingerprint": chosen.fingerprint},
                 "setting": chosen.setting}
    bible = finalize_bible_names(bible, profile_for_bible(bible))
    series = series_glossary.series_key(os.environ.get("DUB_SERIES_TITLE") or os.environ.get("DUB_SOURCE_TITLE", ""))
    bible = series_glossary.apply(bible, series_glossary.load(series), transcript_text)

    evidence = load_evidence(os.environ.get("DUB_SUBTITLE_EVIDENCE"))
    if evidence:
        lines = apply_evidence(lines, evidence)
        count = sum("subtitle_evidence" in row for row in lines)
        progress(0.18, f"Đã đối chiếu phụ đề, xác nhận {count} hiệu chỉnh đồng âm.")

    slot_tag = f":slots={slots}" if slots != DEFAULT_SLOTS else ""
    context_data = {"bible": bible, "title": os.environ.get("DUB_SOURCE_TITLE", "")}
    choices = [row["subtitle_evidence"] for row in lines if "subtitle_evidence" in row]
    if choices:
        context_data["subtitle_choices"] = choices
    context = json.dumps(context_data, ensure_ascii=False, sort_keys=True)
    context_key = hashlib.sha256(context.encode("utf-8")).hexdigest()
    journal = Journal(output.with_name(output.name + ".checkpoint.json"), source,
                      f"{MT_REVISION}:dialogue-v55{slot_tag}:{context_key}")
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
            write_json(output.with_name(output.name + ".final-bible.json"), {"bible": bible})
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
    if series:
        try:
            series_glossary.record(series, bible, transcript_text, episode=os.environ.get("DUB_SERIES_TITLE") or os.environ.get("DUB_SOURCE_TITLE", ""))
        except OSError as exc:
            progress(0.99, f"Không lưu được glossary series: {exc}")
    progress(1.0, f"Đã lưu {len(journal.entries)} đoạn dịch tiếng Việt.")
