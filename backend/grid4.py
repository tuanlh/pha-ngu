"""Dialogue and editorial pass in a single autonomous AGY session."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import cloud_translate
import vision_speakers
from agy_autonomous import AGENT_PROMPT, check_stop
from autonomous_translate import packet
from cloud_checkpoint import _hash
from common import read_json, write_json

TEMPLATES = Path(__file__).with_name("grid4_templates")


def task(count, images=True):
    hint = ("Có thể xem ảnh ghép 4×4 trong frames nếu hữu ích. Tên tệp ghi khoảng ID. "
            "Mỗi ô có ID câu ở góc trên bên trái, theo thứ tự từ trái sang phải rồi xuống dòng.")
    return (TEMPLATES / "task.txt").read_text("utf8").format(
        count=count, vision=hint if images else "Không có ảnh.")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def dialogue(lines):
    return "ID\tstart_ms\tend_ms\tOCR_zh\tASR\tgiọng\n" + packet(
        (i, x["start_ms"], x["end_ms"], cloud_translate.mandarin(x),
         cloud_translate.heard(x), cloud_translate.voice(x))
        for i, x in enumerate(lines, 1))


def parse(text, lines):
    rows = []
    for i, (raw, x) in enumerate(zip(text.splitlines(), lines, strict=True), 1):
        idx, vi = raw.split("\t")
        if idx != str(i) or not vi.strip() or "\x00" in vi:
            raise ValueError(f"Invalid translation at {i}")
        rows.append(dict(id=i, start_ms=x["start_ms"], end_ms=x["end_ms"], zh=x["zh"], vi=vi))
    return rows


def sheets(folder, target, count):
    # Number before tiling so that partial last sheets keep the original IDs.
    subprocess.run([
        os.getenv("DUB_SUBTITLE_FFMPEG") or "ffmpeg", "-nostdin", "-v", "error", "-n", "-start_number", "1",
        "-i", str(folder / "%03d.jpg"), "-vf",
        "drawtext=font=Arial:text='%{frame_num}':start_number=1:fontsize=50:"
        "fontcolor=white:box=1:boxcolor=black:boxborderw=6:x=10:y=10,tile=4x4:color=black",
        "-q:v", "2", str(folder.parent / "%05d.jpg")
    ], check=True)
    target.mkdir()
    for k, start in enumerate(range(1, count + 1, 16), 1):
        name = f"{start:03d}-{min(start + 15, count):03d}.jpg"
        shutil.copyfile(folder.parent / f"{k:05d}.jpg", target / name)
    return {p.name: digest(p) for p in target.iterdir()}


def translate(client, lines, output, images, progress, waiting):
    root = output.parent / "autonomous"
    root.mkdir(exist_ok=True)
    check_stop(root)
    source = dialogue(lines)
    goal = task(len(lines), images)
    rules = (TEMPLATES / "rules.txt").read_text("utf8")
    goal += "\nGiữ tên theo phim, không tự đổi tên để sửa mâu thuẫn kịch bản."
    confirmed = {str(i): x["confirmed_dialogue"] for i, x in enumerate(lines, 1) if x.get("confirmed_dialogue")}
    if confirmed:
        goal += "\nGiữ các xác nhận tay theo ID trong confirmed.json."
    paths = []
    if images:
        folder = vision_speakers.frames_dir(output)
        paths = [folder / vision_speakers.frame_name(x) for x in lines]
        if any(not p.is_file() for p in paths):
            progress(0.05, "Đang lấy ảnh giữa câu cho bảng 4×4.")
            vision_speakers.cut_frames(vision_speakers.video_path(output), lines, folder)
    hashes = [digest(p) for p in paths]
    key = _hash(["grid4-v1", client.model, os.getenv("DUB_PROJECT_ID"), os.getenv("DUB_EPISODE_ID"),
                 source, lines, hashes, goal, rules, AGENT_PROMPT])
    checkpoint = root / f"grid4-{key}.json"
    check_stop(root)
    cached = checkpoint.exists()
    if cached:
        saved = read_json(checkpoint)
        text = saved["tsv"]
        if saved["digest"] != _hash([key, text]):
            raise ValueError("Invalid grid4 checkpoint")
    else:
        evidence = Path(tempfile.mkdtemp(dir=root, prefix="grid4-"))
        ws = evidence / "workspace"
        (ws / "out").mkdir(parents=True)
        (ws / "thoại.tsv").write_text(source, encoding="utf8")
        if confirmed:
            write_json(ws / "confirmed.json", confirmed)
        if images:
            progress(0.10, "Đang ghép bảng ảnh 4×4.")
            with tempfile.TemporaryDirectory(dir=evidence) as tmp:
                inputs = Path(tmp) / "inputs"
                inputs.mkdir()
                for i, path in enumerate(paths, 1):
                    check_stop(root)
                    dst = inputs / f"{i:03d}.jpg"
                    shutil.copyfile(path, dst)
                    if digest(dst) != hashes[i - 1]:
                        raise ValueError("Vision input changed")
                grid = sheets(inputs, ws / "frames", len(lines))
            write_json(evidence / "grid.json", grid)
        check_stop(root)
        message = f"AGY đang dịch và biên tập {len(lines)} câu."
        progress(0.15, message)
        with waiting(0.15, message):
            response = client.run_autonomous_task(evidence, ws, goal, stop_root=root, agent_led=True, rules=rules)
        check_stop(root)
        write_json(evidence / "usage.json", response.get("usage") or {})
        if ((ws / "thoại.tsv").read_text("utf8") != source
                or (confirmed and read_json(ws / "confirmed.json") != confirmed)
                or (images and {p.name: digest(p) for p in (ws / "frames").iterdir()} != grid)):
            raise ValueError("Grid4 inputs changed during translation")
        text = (ws / "out/final.tsv").read_text(encoding="utf-8-sig")
    rows = []
    for line, answer in zip(lines, parse(text, lines), strict=True):
        approved = line.get("confirmed_dialogue") or {}
        row = dict(line, vi=approved.get("vi") or answer["vi"])
        if approved.get("speaker"):
            row["speaker_guess"] = approved["speaker"] + ">" + approved["listener"]
        rows.append(row)
    check_stop(root)
    if not cached:
        write_json(checkpoint, {"tsv": text, "digest": _hash([key, text])})
    return rows, cached
