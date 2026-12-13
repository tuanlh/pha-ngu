"""Probe: does the cloud model (app settings) accept video frames, and do frames fix speaker attribution?

Usage: python qa/vision_probe.py JOB_DIR FRAME_DIR FIRST LAST MODE RUNS
MODE = text | frames. Uses the app's own cloud client (key never printed). Writes probe-<mode>-<n>.json.
"""
import base64, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import cloud  # noqa: E402

job, frames, first, last, mode, runs = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5], int(sys.argv[6])
lines = json.load(open(Path(job) / "translation.json", encoding="utf-8"))
client = cloud.Client(cloud.load_config())
fmt = client.config["format"]

SYSTEM = ("Bạn xác định người nói trong phim hoạt hình Trung Quốc. Với mỗi dòng thoại, cho biết ai nói và nói với ai, "
          "chọn trong danh sách nhân vật hoặc '?' nếu không chắc. Khi có khung hình: khung lấy ở giữa dòng thoại; "
          "người đang mở miệng, cận cảnh, hoặc đang làm hành động khớp lời thoại thường là người nói; nhớ ngoại hình "
          "từng nhân vật qua các dòng trước (ví dụ ai được gọi tên khi đang ở trước camera). "
          "Trả về JSON: {\"lines\":[{\"id\":số,\"speaker\":\"tên\",\"listener\":\"tên\",\"why\":\"≤12 từ\"}],"
          "\"looks\":{\"tên\":\"ngoại hình\"}}")

def img_block(path):
    data = base64.b64encode(path.read_bytes()).decode()
    if fmt == "anthropic":
        return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + data}}

def text_block(t):
    return {"type": "text", "text": t}

head = ("Nhân vật trong cảnh: 张二狗 (Trương Nhị Cẩu), 胡堂主 (Hồ đường chủ). Dòng thoại (id, giây, chữ Hán):\n")
content = [text_block(head)]
for i in range(first, last + 1):
    l = lines[i]
    row = f"[{i}] {l['start_ms']/1000:.1f}s {l['zh']}"
    if mode == "frames":
        content.append(text_block(row + "  (khung hình:)"))
        content.append(img_block(frames / f"L{i:03d}.jpg"))
    else:
        content.append(text_block(row))
content.append(text_block("Trả JSON."))
user = content if mode == "frames" else "\n".join(b["text"] for b in content)

for n in range(1, runs + 1):
    t0 = time.time()
    text, truncated = client.chat(SYSTEM, user, max_tokens=3000, temperature=0.2, json_mode=(fmt == "openai"),
                       reasoning="low", tag={"probe": f"vision-{mode}-{n}"})
    out = {"mode": mode, "run": n, "seconds": round(time.time() - t0, 1), "usage": client.usage, "answer": text, "truncated": truncated,
           "model": client.model, "format": fmt}
    Path(frames / f"probe-{mode}-{n}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("mode", "run", "seconds", "model", "format")}), flush=True)
