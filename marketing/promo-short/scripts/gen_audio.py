"""Generate cloned VieNeu-TTS voiceover (Method 2: chunked breathing pauses + warm studio EQ), BGM/SFX, and timeline.json."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
ROOT = PROJECT_DIR.parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from tts import load_model  # noqa: E402

SAMPLE_RATE = 48000
FPS = 30
BREATH_PAD_FRAMES = 10  # ~0.33s breathing room between scenes
CTA_HOLD_FRAMES = 36    # 1.2s visual hold on final CTA

SCENES = [
    {
        "id": "s1",
        "chunks": [
            ("Mê cày phim Trung Quốc, mà gặp bản thuyết minh ây ai dở tệ...", 200),
            ("nghe chỉ muốn tắt máy ngay đúng không?", 0),
        ],
        "captions": [
            "Mê cày phim Trung Quốc,",
            "mà gặp bản thuyết minh AI dở tệ...",
            "nghe chỉ muốn tắt máy ngay đúng không?",
        ],
    },
    {
        "id": "s2",
        "chunks": [
            ("Đệ tử thì gọi sư phụ là ngươi!", 220),
            ("Tên nhân vật đổi liên tục, nhạc phim lại cứ giật cục.", 360),
            ("Dùng Phá Ngữ là khác hẳn luôn:", 200),
            ("app tự biết ai đang nói với ai, giữ đúng vai vế với tên gọi suốt cả bộ phim.", 0),
        ],
        "captions": [
            "Đệ tử thì gọi sư phụ là ngươi!",
            "Tên nhân vật đổi liên tục, nhạc phim giật cục.",
            "Dùng Phá Ngữ là khác hẳn luôn:",
            "tự biết ai đang nói với ai,",
            "giữ đúng vai vế & tên gọi suốt cả phim.",
        ],
    },
    {
        "id": "s3",
        "chunks": [
            ("Cái hay nhất là Phá Ngữ tách riêng nhạc nền với tiếng cười khóc của diễn viên,", 180),
            ("rồi lồng giọng Việt êm ru lên trên.", 280),
            ("Xem phim vẫn đã tai như ngoài rạp luôn!", 0),
        ],
        "captions": [
            "Tách riêng nhạc nền & tiếng cười khóc,",
            "rồi lồng giọng Việt êm ru lên trên.",
            "Xem phim vẫn đã tai như ngoài rạp luôn!",
        ],
    },
    {
        "id": "s4",
        "chunks": [
            ("Cách dùng trên máy tính cũng cực kỳ đơn giản:", 220),
            ("chỉ cần thả phim vào, chọn một trong hai mươi lăm giọng nam nữ bạn thích,", 180),
            ("rồi bấm nút, chờ nhận phim ngay thôi!", 0),
        ],
        "captions": [
            "Cách dùng trên Windows cực đơn giản:",
            "1. Thả phim vào",
            "2. Chọn 25 giọng nam nữ bạn thích",
            "3. Bấm nút, chờ nhận phim ngay thôi!",
        ],
    },
    {
        "id": "s5",
        "chunks": [
            ("Mà chính giọng bạn đang nghe lúc này, cũng được tạo ngay từ Phá Ngữ đấy!", 300),
            ("Chạy ngay trên máy, miễn phí hoàn toàn luôn, cày tập dài mấy tiếng vẫn mượt.", 0),
        ],
        "captions": [
            "Chính giọng bạn đang nghe lúc này",
            "cũng được tạo ngay từ Phá Ngữ đấy!",
            "Chạy ngay trên máy · Miễn phí hoàn toàn",
            "Cày tập dài mấy tiếng vẫn mượt.",
        ],
    },
    {
        "id": "s6",
        "chunks": [
            ("Tải ngay Phá Ngữ về dùng thử,", 200),
            ("phá rào ngôn ngữ, cày phim sướng tai luôn nhé!", 0),
        ],
        "captions": [
            "Tải ngay Phá Ngữ về dùng thử,",
            "Phá rào ngôn ngữ — Cày phim sướng tai!",
        ],
    },
]


def trim_silence(wave: np.ndarray, threshold: float = 0.012, pad_ms: int = 60) -> np.ndarray:
    abs_w = np.abs(wave)
    indices = np.where(abs_w > threshold)[0]
    if indices.size == 0:
        return wave
    pad = int(SAMPLE_RATE * pad_ms / 1000)
    start = max(0, int(indices[0]) - pad)
    end = min(wave.size, int(indices[-1]) + pad)
    return wave[start:end]


def normalize_wav(src: Path, dst: Path) -> None:
    """Warm studio post-processing: gentle warm EQ, de-harsh, soft comp, subtle room, loudnorm."""
    af_chain = (
        "highpass=f=75,"
        "equalizer=f=210:t=q:w=1.1:g=1.8,"
        "equalizer=f=4200:t=q:w=1.4:g=-2.2,"
        "lowpass=f=11500,"
        "acompressor=threshold=-20dB:ratio=2.2:attack=15:release=140,"
        "aecho=0.8:0.9:18:0.06,"
        "loudnorm=I=-16:TP=-1.5:LRA=8"
    )
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src),
        "-af", af_chain,
        "-ar", str(SAMPLE_RATE), "-ac", "1",
        str(dst),
    ]
    subprocess.run(cmd, check=True)


def synth_bgm(out_path: Path, duration_s: float = 70.0) -> None:
    """Warm, upbeat cinematic pentatonic + lo-fi chord bed (48kHz stereo)."""
    n = int(SAMPLE_RATE * duration_s)
    t = np.linspace(0.0, duration_s, n, endpoint=False, dtype=np.float64)

    chords = [
        [220.00, 261.63, 329.63, 493.88],  # Am9
        [174.61, 220.00, 261.63, 329.63],  # Fmaj7
        [261.63, 329.63, 392.00, 493.88],  # Cmaj7
        [196.00, 246.94, 293.66, 329.63],  # G6
    ]
    chord_len = 2.0
    pad_l = np.zeros(n, dtype=np.float64)
    pad_r = np.zeros(n, dtype=np.float64)

    for idx in range(int(math.ceil(duration_s / chord_len))):
        c_freqs = chords[idx % len(chords)]
        s = int(idx * chord_len * SAMPLE_RATE)
        e = min(n, int((idx + 1) * chord_len * SAMPLE_RATE))
        seg_t = t[s:e] - idx * chord_len
        env = np.minimum(seg_t / 0.18, 1.0) * np.minimum((chord_len - seg_t) / 0.25, 1.0)
        env = np.clip(env, 0.0, 1.0)
        for j, f in enumerate(c_freqs):
            detune = 1.0 + (0.0022 if j % 2 == 0 else -0.0022)
            w_l = np.sin(2 * np.pi * f * seg_t) + 0.25 * np.sin(2 * np.pi * f * 2 * seg_t)
            w_r = np.sin(2 * np.pi * (f * detune) * seg_t) + 0.25 * np.sin(2 * np.pi * (f * detune) * 2 * seg_t)
            pad_l[s:e] += 0.075 * env * w_l
            pad_r[s:e] += 0.075 * env * w_r

    pentatonic = [523.25, 587.33, 659.25, 783.99, 880.00, 783.99, 659.25, 587.33]
    step_s = 0.25
    pluck_l = np.zeros(n, dtype=np.float64)
    pluck_r = np.zeros(n, dtype=np.float64)
    for step in range(int(duration_s / step_s)):
        s = int(step * step_s * SAMPLE_RATE)
        dur = min(n - s, int(0.32 * SAMPLE_RATE))
        if dur <= 0:
            break
        pt = np.arange(dur, dtype=np.float64) / SAMPLE_RATE
        f = pentatonic[step % len(pentatonic)]
        env = np.exp(-pt * 11.0) * np.minimum(pt / 0.008, 1.0)
        tone = np.sin(2 * np.pi * f * pt) + 0.3 * np.sin(2 * np.pi * f * 2.0 * pt)
        pan = 0.5 + 0.25 * math.sin(step * 0.7)
        pluck_l[s:s + dur] += 0.065 * env * tone * (1.0 - pan * 0.4)
        pluck_r[s:s + dur] += 0.065 * env * tone * (0.6 + pan * 0.4)

    beat_s = 0.5
    kick = np.zeros(n, dtype=np.float64)
    for b in range(int(duration_s / beat_s)):
        s = int(b * beat_s * SAMPLE_RATE)
        dur = min(n - s, int(0.14 * SAMPLE_RATE))
        if dur <= 0:
            break
        bt = np.arange(dur, dtype=np.float64) / SAMPLE_RATE
        freq_sweep = 95.0 * np.exp(-bt * 24.0) + 45.0
        phase = 2 * np.pi * np.cumsum(freq_sweep) / SAMPLE_RATE
        env = np.exp(-bt * 18.0) * np.minimum(bt / 0.004, 1.0)
        kick[s:s + dur] += 0.14 * env * np.sin(phase)

    mix_l = pad_l + pluck_l + kick
    mix_r = pad_r + pluck_r + kick

    fade_in = int(0.5 * SAMPLE_RATE)
    fade_out = int(2.0 * SAMPLE_RATE)
    mix_l[:fade_in] *= np.linspace(0.0, 1.0, fade_in)
    mix_r[:fade_in] *= np.linspace(0.0, 1.0, fade_in)
    mix_l[-fade_out:] *= np.linspace(1.0, 0.0, fade_out)
    mix_r[-fade_out:] *= np.linspace(1.0, 0.0, fade_out)

    stereo = np.stack([mix_l, mix_r], axis=1)
    peak = np.max(np.abs(stereo))
    if peak > 0.85:
        stereo = stereo * (0.85 / peak)
    sf.write(out_path, stereo.astype(np.float32), SAMPLE_RATE, subtype="PCM_16")


def synth_sfx(audio_dir: Path) -> None:
    dur_w = 0.35
    nw = int(SAMPLE_RATE * dur_w)
    rng = np.random.default_rng(42)
    noise = rng.normal(0.0, 1.0, nw)
    tw = np.linspace(0.0, dur_w, nw, endpoint=False)
    env_w = np.sin(np.pi * tw / dur_w) ** 1.6
    kernel = np.ones(45) / 45.0
    smooth = np.convolve(noise, kernel, mode="same") * env_w * 0.35
    sf.write(audio_dir / "sfx-whoosh.wav", np.stack([smooth, smooth], axis=1).astype(np.float32), SAMPLE_RATE)

    dur_c = 0.55
    nc = int(SAMPLE_RATE * dur_c)
    tc = np.linspace(0.0, dur_c, nc, endpoint=False)
    env_c = np.exp(-tc * 6.5) * np.minimum(tc / 0.008, 1.0)
    bell = (
        0.55 * np.sin(2 * np.pi * 880.0 * tc)
        + 0.30 * np.sin(2 * np.pi * 1318.5 * tc)
        + 0.15 * np.sin(2 * np.pi * 1760.0 * tc)
    ) * env_c * 0.40
    sf.write(audio_dir / "sfx-chime.wav", np.stack([bell, bell], axis=1).astype(np.float32), SAMPLE_RATE)


def main() -> None:
    audio_dir = PROJECT_DIR / "public" / "audio"
    raw_dir = audio_dir / "raw"
    audio_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    ref_wav = audio_dir / "ref-tai-xai-tech.wav"
    print(f"Cloning voice from reference (Method 2, temp=0.60, denoise=False): {ref_wav}")

    flat_texts: list[str] = []
    scene_slices: list[tuple[dict, int, int]] = []
    for sc in SCENES:
        start_idx = len(flat_texts)
        for text, _pause_ms in sc["chunks"]:
            flat_texts.append(text)
        scene_slices.append((sc, start_idx, len(flat_texts)))

    import torch
    model = load_model(batch_size=8)
    torch.manual_seed(2026)
    all_waves = model.infer_batch(
        flat_texts,
        ref_audio=str(ref_wav),
        batch_size=8,
        denoise=False,
        use_ref_codes=True,
        temperature=0.60,
        top_k=15,
        top_p=0.85,
    )

    timeline = []
    cursor_frame = 0

    for scene, start_idx, end_idx in scene_slices:
        parts: list[np.ndarray] = []
        for offset, (_text, pause_ms) in enumerate(scene["chunks"]):
            trimmed = trim_silence(all_waves[start_idx + offset], pad_ms=60)
            parts.append(trimmed)
            if pause_ms > 0:
                parts.append(np.zeros(int(SAMPLE_RATE * pause_ms / 1000), dtype=np.float32))

        combined = np.concatenate(parts)
        raw_path = raw_dir / f"{scene['id']}.wav"
        out_path = audio_dir / f"{scene['id']}.wav"
        sf.write(raw_path, combined, SAMPLE_RATE, subtype="PCM_16", format="WAV")
        normalize_wav(raw_path, out_path)

        info = sf.info(out_path)
        dur_ms = round(info.frames * 1000 / info.samplerate)
        audio_frames = math.ceil((dur_ms / 1000.0) * FPS)
        extra_frames = CTA_HOLD_FRAMES if scene["id"] == "s6" else BREATH_PAD_FRAMES
        scene_frames = audio_frames + extra_frames

        caps = scene["captions"]
        weights = [max(1, len(c)) for c in caps]
        total_w = sum(weights)
        cap_entries = []
        cap_cursor = 0
        for idx, (c_text, w) in enumerate(zip(caps, weights)):
            if idx == len(caps) - 1:
                c_dur = max(1, audio_frames - cap_cursor)
            else:
                c_dur = max(12, round(audio_frames * (w / total_w)))
            cap_entries.append({
                "text": c_text,
                "startFrame": cap_cursor,
                "durationFrames": c_dur,
            })
            cap_cursor += c_dur

        timeline.append({
            "id": scene["id"],
            "audioFile": f"audio/{scene['id']}.wav",
            "durationMs": dur_ms,
            "audioFrames": audio_frames,
            "startFrame": cursor_frame,
            "durationFrames": scene_frames,
            "captions": cap_entries,
        })
        print(f"  {scene['id']}: {dur_ms} ms ({audio_frames} audio frames, {scene_frames} total frames)")
        cursor_frame += scene_frames

    print(f"Total video frames: {cursor_frame} ({cursor_frame / FPS:.2f}s)")

    synth_bgm(audio_dir / "bgm.wav", duration_s=max(70.0, cursor_frame / FPS + 5.0))
    synth_sfx(audio_dir)

    timeline_path = PROJECT_DIR / "src" / "timeline.json"
    timeline_path.parent.mkdir(parents=True, exist_ok=True)
    timeline_path.write_text(
        json.dumps({"fps": FPS, "totalFrames": cursor_frame, "scenes": timeline}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Wrote {timeline_path}")


if __name__ == "__main__":
    main()
