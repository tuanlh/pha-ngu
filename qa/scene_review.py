"""Write a local film-review report from saved stages, with playable scene context."""
import argparse
import html
import json
import os
import re
from pathlib import Path
from urllib.parse import quote


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def overlapping(rows, start, end, field):
    return " / ".join(row[field] for row in rows
                      if row["start_ms"] < end and start < row["end_ms"])


def semantic_flags(source, vietnamese):
    flags = []
    if (source.count("我") == 1 and re.search(r"(?:不如|胜过|强过|弱于)我(?:[。，！？、,.!?]|$)", source)
            and re.search(r"^(tôi|ta|tớ|mình)\b.*?\b(?:bằng|hơn|kém|thua) \1\b", vietnamese, re.I)):
        flags.append("Kiểm tra chủ thể và đối tượng so sánh")
    return flags


def render(video, job, output, comparison_asr=None):
    source = read(job / "asr.json")
    translations = read(job / "translation.json")
    if [(r["start_ms"], r["end_ms"]) for r in source] != [
            (r["start_ms"], r["end_ms"]) for r in translations]:
        raise ValueError("Mốc đầu vào và bản dịch không khớp.")
    subtitles = job / "subtitles.json"
    cues = read(subtitles)["cues"] if subtitles.exists() else []
    raw_path = comparison_asr or job / "asr.raw.json"
    if comparison_asr and not comparison_asr.is_file():
        raise FileNotFoundError(comparison_asr)
    raw = read(raw_path) if raw_path.exists() else None
    try:
        video_url = quote(Path(os.path.relpath(video.resolve(), output.resolve().parent)).as_posix())
    except ValueError:  # Different Windows drives require an absolute media URL.
        video_url = video.resolve().as_uri()
    rows = []
    for src, mt in zip(source, translations):
        start, end = src["start_ms"], src["end_ms"]
        heard = (overlapping(raw, start, end, "zh") if raw is not None
                 else " / ".join(src.get("subtitle_asr", [])))
        zh = mt.get("zh_corrected") or mt.get("zh_punctuated") or mt["zh"]
        fields = [overlapping(cues, start, end, "text"), heard, src["zh"],
                  zh, mt["vi"], " / ".join(semantic_flags(zh, mt["vi"]))]
        cells = "".join("<td>" + html.escape(value or "—") + "</td>" for value in fields)
        rows.append(f'<tr><td><button data-time="{start / 1000}">'
                    f'{start // 60000:02}:{(start // 1000) % 60:02}</button></td>{cells}</tr>')
    asr_label = "ASR trước ghép" if raw is not None else "Mảnh ASR lưu từ bước ghép"
    if comparison_asr:
        asr_label = "ASR căn thời gian (lượt chạy đối chứng)"
    output.write_text(f"""<!doctype html><html lang="vi"><meta charset="utf-8"><title>Hậu kiểm theo cảnh</title>
<style>body{{font:16px system-ui;color:#202121;margin:1.2rem}}video{{background:#171717;width:min(700px,100%);height:32vh}}
th,td{{padding:.45rem;text-align:left;border-bottom:1px solid #ddd}}table{{border-collapse:collapse}}
thead{{background:#f4f4f4}}button{{cursor:pointer}}header{{position:sticky;top:0;background:white}}</style>
<h1>{html.escape(video.stem)}</h1><p>Chọn mốc để xem từ ba giây trước câu. Nghe lời gốc và đọc phụ đề trên hình trước khi mở bảng đối chiếu.</p>
<header><video controls preload="metadata" src="{html.escape(video_url, quote=True)}"></video></header>
<details><summary>Đối chiếu {len(rows)} lượt thoại</summary><table><thead><tr><th>Mốc</th>
<th>Phụ đề nhận dạng</th><th>{asr_label}</th><th>Nguồn sau ghép</th><th>Nguồn dịch</th><th>Tiếng Việt</th><th>Cần rà</th>
</tr></thead><tbody>{''.join(rows)}</tbody></table></details>
<script>document.addEventListener('click', e => {{ if (!e.target.dataset.time) return;
const video = document.querySelector('video'); video.currentTime = Math.max(0, Number(e.target.dataset.time)-3);
video.play(); }});</script></html>""", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("job", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--comparison-asr", type=Path)
    args = parser.parse_args()
    render(args.video, args.job, args.output, args.comparison_asr)
