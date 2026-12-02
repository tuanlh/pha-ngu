"""Chinese to Vietnamese dialogue translation on a local CUDA llama.cpp server."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import time
from urllib.error import URLError
from urllib.request import Request, ProxyHandler, build_opener

from common import Journal, MT_FILE, MT_MODEL, MT_REVISION, ROOT, bounded_env_int, progress, read_json, write_json


DEFAULT_SLOTS = 4
HAN = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF]")
GLOSSARY = {"葫芦": "hồ lô", "二狗子": "Nhị Cẩu Tử", "婶娘": "thím", "黄不拉几": "vàng khè"}
GOURD = re.compile(r"\b(?:quả|trái) (?:bí|bầu)\b", re.IGNORECASE)
CUES = {
    "真变小了": "An object really got smaller, as in 'Nhỏ lại thật rồi!'.",
    "葫芦成精了": "The gourd has become a supernatural living thing, 'hồ lô thành tinh'.",
    "它听得懂": "它 refers to a thing or animal. Use 'nó', as in 'Nó hiểu được!'.",
    "水还挑不挑了": "挑水 means carrying water with buckets, 'gánh nước'. This is a reproachful question.",
    "把水挑满": "挑 here means carrying water with buckets. Use 'gánh nước cho đầy'.",
}


def normalize_dialogue(lines):
    """Repair specific homophones only when the wording or neighboring dialogue supports them."""
    result = []
    for index, line in enumerate(lines):
        raw = line["zh"]
        text = raw.replace("黄布拉西的破玩意", "黄不拉几的破玩意").replace("葫芦成青了", "葫芦成精了")
        recent = " / ".join(item["zh"] for item in lines[max(0, index - 4):index])
        following = lines[index + 1]["zh"] if index + 1 < len(lines) else ""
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
        result.append({**line, "zh_corrected": text} if text != raw else line)
    return result


def mandarin(line):
    return line.get("zh_corrected", line["zh"])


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
                except URLError:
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


def dialogue_prompt(lines, index, retry):
    line = lines[index]
    source = mandarin(line)
    seconds = (line["end_ms"] - line["start_ms"]) / 1000
    target = max(4, round(seconds * 5))
    earlier = " / ".join(mandarin(row) for row in lines[max(0, index - 2):index])
    later = mandarin(lines[index + 1]) if index + 1 < len(lines) else ""
    information = (
        "This is dialogue in a Chinese film voiced by one Vietnamese narrator. "
        "Use idiomatic, concise spoken Vietnamese, keeping the original meaning and register. "
        "Render proper names consistently in Latin Vietnamese script, using Sino-Vietnamese for historical names. "
        f"Aim for no more than {target} Vietnamese words so the narrator fits the shot. "
        "Only translate the source line and output only the translation.\n"
        f"Previous dialogue (for context only): {earlier}\n"
        f"Next dialogue (for context only): {later}"
    )
    terms = [f"{zh} → {vi}" for zh, vi in GLOSSARY.items() if zh in source]
    if terms:
        information += "\nUse these exact Vietnamese terms in the translation: " + ", ".join(terms) + "."
    for phrase, cue in CUES.items():
        if phrase in source:
            information += f"\n{cue}"
    if "牙缝里挤出" in source:
        information += "\n牙缝里挤出 here is an idiom for sparingly setting something aside out of one's own share."
    if "死鬼" in source:
        information += "\nThis use of 死鬼 is a contemptuous way of referring to the deceased, not a literal ghost."
    if source.startswith(("要不是", "若不是")) and later:
        information += "\nPreserve the conditional as an opening clause and leave the next line's consequence for later."
    if retry:
        information += " Use Vietnamese alphabet only, transliterating any Chinese names."
    return (f"[Background Information]\n{information}\n\nPlease translate the following text into "
            "Vietnamese, taking the provided background information into consideration.\n\n"
            f"[Source Text]\n{source}")


def translate_line(opener, endpoint, lines, index):
    for attempt in range(3):
        body = {"messages": [{"role": "user", "content": dialogue_prompt(lines, index, attempt)}],
                "temperature": 0.7, "top_p": 0.6, "top_k": 20, "repeat_penalty": 1.05,
                "max_tokens": 192, "seed": 11 + attempt}
        request = Request(endpoint, data=json.dumps(body).encode("utf-8"),
                          headers={"Content-Type": "application/json"})
        with opener.open(request, timeout=90) as response:
            choice = json.load(response)["choices"][0]
        text = " ".join((choice["message"]["content"] or "").split()).strip('"“”')
        if "葫芦" in mandarin(lines[index]) and "hồ lô" not in text.casefold():
            text = GOURD.sub("cái hồ lô", text)
        if text and any(char.isalpha() for char in text) and not HAN.search(text) and choice["finish_reason"] != "length":
            return {**lines[index], "vi": text}
    raise RuntimeError(f"Không tạo được bản dịch tiếng Việt hợp lệ cho đoạn {index + 1}.")


def run(source, output):
    slots = bounded_env_int("DUB_TRANSLATE_SLOTS", DEFAULT_SLOTS, maximum=8)
    lines = normalize_dialogue(read_json(source))
    output.parent.mkdir(parents=True, exist_ok=True)
    profile = f":slots={slots}" if slots != DEFAULT_SLOTS else ""
    journal = Journal(output.with_name(output.name + ".checkpoint.json"), source, f"{MT_REVISION}:dialogue-v3{profile}")
    journal.validate_prefix(lines, lambda _, entry: isinstance(entry.get("vi"), str) and bool(entry["vi"].strip()))
    if len(journal.entries) < len(lines):
        progress(0.0, "Đang nạp Hy-MT2 7B Q8 trên GPU.")
        log_path = output.with_name(output.stem + "-llama.log")
        with server(log_path, slots) as (opener, endpoint), ThreadPoolExecutor(max_workers=slots) as pool:
            for start in range(len(journal.entries), len(lines), slots):
                indices = range(start, min(start + slots, len(lines)))
                batch = [pool.submit(translate_line, opener, endpoint, lines, index) for index in indices]
                for result in batch:
                    journal.entries.append(result.result())
                    journal.save()
                    count = len(journal.entries)
                    progress(min(0.99, max(0.03, count / len(lines))), f"Đã dịch {count}/{len(lines)} đoạn thoại.")
    write_json(output, journal.entries)
    progress(1.0, f"Đã lưu {len(journal.entries)} đoạn dịch tiếng Việt.")
