"""Measure how audible the Vietnamese narration is in a checkpointed job.

Usage:
    python qa/mix_report.py <job dir> [--mix <mp4/wav>] [--diag <dir with vo.wav and bed.wav>]

Without --diag the report reconstructs the *old* mix from the checkpoint stems (M&E at 0 dB, original voice
ducked -16.5 dB, merge gap 250 ms) and reports, per merged narration span:

* spans are the original subtitle windows (start to end of each line), merged across gaps shorter than 500 ms;
  the narration may run a little past them, which is why the measuring window is not extended.
* DBR: narration loudness minus background (M&E + ducked original voice) loudness, in LU, K-weighted
  (ITU-R BS.1770). Fraunhofer IIS (JAES 2019) asks for >= 10 LU over music and >= 15 LU over ambience;
  below 6 LU listeners need subtitles.
* tempo: narration seconds / fitted slot seconds, which is the speed-up `atempo` applied at export.

With --old-render it renders the *old* graph (the one before this change) from the checkpoint's narration.pcm and
vocal-duck-env.pcm with ffmpeg, so the old mix is measured exactly and not modelled.

With --diag it reads vo.wav and bed.wav written by `qa stage <id> export` when DUB_MIX_DIAG=1 and reports the
same numbers for the new mix, so before and after are measured with the same code.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io import wavfile

RATE = 48_000


def k_filter(fs: int) -> list[tuple[np.ndarray, np.ndarray]]:
    """ITU-R BS.1770 K-weighting biquads for any sample rate (same maths as pyloudnorm)."""
    f0, gain, q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    k = math.tan(math.pi * f0 / fs)
    vh = 10 ** (gain / 20)
    vb = vh**0.4996667741545416
    a0 = 1 + k / q + k * k
    shelf = (
        np.array([(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0]),
        np.array([1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]),
    )
    f0, q = 38.13547087602444, 0.5003270373238773
    k = math.tan(math.pi * f0 / fs)
    a0 = 1 + k / q + k * k
    high = (np.array([1.0, -2.0, 1.0]), np.array([1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]))
    return [shelf, high]


def k_weight(x: np.ndarray, fs: int) -> np.ndarray:
    for b, a in k_filter(fs):
        x = signal.lfilter(b, a, x, axis=0)
    return x


def load_stereo(path: Path) -> np.ndarray:
    """Read any wav as float32 stereo at 48 kHz."""
    fs, data = wavfile.read(path)
    if data.dtype == np.int16:
        data = data.astype(np.float32) / 32768.0
    elif data.dtype == np.int32:
        data = data.astype(np.float32) / 2147483648.0
    else:
        data = data.astype(np.float32)
    if data.ndim == 1:
        data = np.stack([data, data], axis=1)
    if fs != RATE:
        data = signal.resample_poly(data, RATE, fs, axis=0).astype(np.float32)
    return data


def load_narration(path: Path) -> np.ndarray:
    pcm = np.fromfile(path, dtype="<i2").astype(np.float32) / 32768.0
    return np.stack([pcm, pcm], axis=1)


def merged_spans(lines: list[dict], gap_ms: int, total: int) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for line in lines:
        s = int(line["start_ms"] * 48)
        e = int(line["end_ms"] * 48)
        if spans and s <= spans[-1][1] + gap_ms * 48:
            spans[-1] = (spans[-1][0], max(spans[-1][1], e))
        else:
            spans.append((s, e))
    return [(s, min(e, total)) for s, e in spans if s < total]


def span_loudness(kw: np.ndarray, spans: list[tuple[int, int]]) -> np.ndarray:
    """Mean-square K-weighted loudness (LUFS-style, summed over channels) for each span."""
    out = np.full(len(spans), -120.0)
    for i, (s, e) in enumerate(spans):
        if e - s < 480:
            continue
        ms = float(np.sum(np.mean(kw[s:e] ** 2, axis=0)))
        out[i] = -0.691 + 10 * math.log10(ms + 1e-12)
    return out


def speech_loudness(kw: np.ndarray) -> float:
    """Integrated loudness of a narration track with the BS.1770 gates (400 ms blocks, 75 % overlap)."""
    block, step = int(0.4 * RATE), int(0.1 * RATE)
    if len(kw) < block:
        return -120.0
    sq = kw**2
    csum = np.cumsum(np.vstack([np.zeros((1, 2)), sq]), axis=0)
    idx = np.arange(0, len(kw) - block, step)
    z = (csum[idx + block] - csum[idx]) / block
    energy = z.sum(axis=1)
    lufs = -0.691 + 10 * np.log10(energy + 1e-12)
    keep = lufs > -70
    if not keep.any():
        return -120.0
    rel = -0.691 + 10 * np.log10(energy[keep].mean()) - 10
    keep &= lufs > rel
    return float(-0.691 + 10 * np.log10(energy[keep].mean())) if keep.any() else -120.0


def ffmpeg_loudness(path: Path) -> dict:
    run = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    text = run.stderr.split("Summary:")[-1]
    stats = {}
    for key, token in (("I", "I:"), ("LRA", "LRA:"), ("TP", "Peak:")):
        for row in text.splitlines():
            if row.strip().startswith(token):
                stats[key] = float(row.split()[1])
                break
    return stats


def tempo_stats(job: Path, lines: list[dict]) -> dict:
    ratios = []
    cut = 0
    last_end = 0
    for i, line in enumerate(lines):
        start = max(line["start_ms"], last_end)
        nxt = lines[i + 1]["start_ms"] if i + 1 < len(lines) else line["end_ms"] + 650
        end = max(min(line["end_ms"] + 650, nxt), start)
        last_end = end
        slot = max((end - start) / 1000, 0.10)
        seconds = line.get("audio_ms", 0) / 1000
        ratios.append(seconds / slot)
        if seconds / slot > 4.0:
            cut += 1
    r = np.array(ratios)
    return {
        "lines": len(r),
        "share>1.0": float((r > 1.0).mean()),
        "share>1.25": float((r > 1.25).mean()),
        "share>1.5": float((r > 1.5).mean()),
        "share>2.0": float((r > 2.0).mean()),
        "share>4.0 (cut)": float((r > 4.0).mean()),
        "p50": float(np.percentile(r, 50)),
        "p90": float(np.percentile(r, 90)),
        "max": float(r.max()),
        "cut_lines": cut,
    }


def dbr_report(vo: np.ndarray, bed: np.ndarray, spans: list[tuple[int, int]]) -> dict:
    n = min(len(vo), len(bed))
    vo, bed = vo[:n], bed[:n]
    spans = [(s, min(e, n)) for s, e in spans if s < n]
    l_vo = span_loudness(k_weight(vo, RATE), spans)
    l_bed = span_loudness(k_weight(bed, RATE), spans)
    ok = l_vo > -100
    dbr = (l_vo - l_bed)[ok]
    return {
        "spans": int(ok.sum()),
        "dbr_median": float(np.median(dbr)),
        "dbr_p10": float(np.percentile(dbr, 10)),
        "dbr_p90": float(np.percentile(dbr, 90)),
        "share<6LU": float((dbr < 6).mean()),
        "share<10LU": float((dbr < 10).mean()),
        "vo_span_loudness_median": float(np.median(l_vo[ok])),
        "vo_span_loudness_p10": float(np.percentile(l_vo[ok], 10)),
        "vo_span_loudness_p90": float(np.percentile(l_vo[ok], 90)),
        "bed_span_loudness_median": float(np.median(l_bed[ok])),
    }


def rebuild_old_envelope(job: Path, out: Path, total: int) -> Path:
    """Old vocal-duck envelope (-16.5 dB, merge 250 ms, attack 30 ms, release 200 ms) for checkpoints that lack it."""
    lines = json.load(open(job / "voice" / "manifest.json", encoding="utf-8"))
    spans = merged_spans(lines, 250, total)
    env = np.ones(total, dtype="<f4")
    gain = 0.1496
    attack, release = 1440, 9600
    for s, e in spans:
        a0, r1 = max(s - attack, 0), min(e + release, total)
        t_a = np.arange(a0, s) - a0
        env[a0:s] = np.minimum(env[a0:s], 1 + (gain - 1) * 0.5 * (1 - np.cos(np.pi * t_a / max(s - a0, 1))))
        env[s:e] = np.minimum(env[s:e], gain)
        t_r = np.arange(e, r1) - e
        env[e:r1] = np.minimum(env[e:r1], gain + (1 - gain) * 0.5 * (1 - np.cos(np.pi * t_r / release)))
    path = out / "vocal-duck-env.pcm"
    env.tofile(path)
    return path


def old_render(job: Path, out: Path) -> None:
    """Render the pre-change export graph: bed (M&E + original voice at -16.5 dB) and narration, plus the old mix."""
    out.mkdir(parents=True, exist_ok=True)
    envelope = job / "vocal-duck-env.pcm"
    if not envelope.exists():
        envelope = rebuild_old_envelope(job, out, len(np.fromfile(job / "narration.pcm", dtype="<i2")))
    stems = ["-i", str(job / "backing.wav"), "-i", str(job / "vocals.wav"), "-f", "s16le", "-ar", "48000", "-ac", "1",
             "-i", str(job / "narration.pcm"), "-f", "f32le", "-ar", "48000", "-ac", "1", "-i", str(envelope)]
    head = ("[0:a]aresample=48000,aformat=channel_layouts=stereo,acompressor=threshold=0.316:ratio=1.6:attack=25:release=220:knee=4:makeup=1[me];"
            "[1:a]aresample=48000,aformat=channel_layouts=stereo[orig_v];[3:a]aformat=channel_layouts=stereo[duck_env];"
            "[orig_v][duck_env]amultiply[ducked_v];[2:a]aformat=channel_layouts=stereo[tts_v];")
    graph = head + "[me][ducked_v]amix=inputs=2:duration=longest:normalize=0[bed];[tts_v]anull[vo]"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *stems, "-filter_complex", graph,
                    "-map", "[bed]", "-c:a", "pcm_f32le", str(out / "bed.wav"), "-map", "[vo]", "-c:a", "pcm_f32le", str(out / "vo.wav")], check=True)
    graph = head + "[me][ducked_v][tts_v]amix=inputs=3:duration=longest:normalize=0,alimiter=limit=0.95:level=0[mix]"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *stems, "-filter_complex", graph,
                    "-map", "[mix]", "-c:a", "pcm_f32le", str(out / "old-mix.wav")], check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("job", type=Path)
    ap.add_argument("--mix", type=Path, help="final mp4/wav to measure with ebur128")
    ap.add_argument("--diag", type=Path, help="folder with vo.wav and bed.wav from DUB_MIX_DIAG=1")
    ap.add_argument("--gap-ms", type=int, default=500)
    ap.add_argument("--old-render", type=Path, help="render the old graph into this folder and measure it")
    args = ap.parse_args()
    if args.old_render:
        old_render(args.job, args.old_render)
        args.diag = args.old_render
        args.mix = args.old_render / "old-mix.wav"

    lines = json.load(open(args.job / "voice" / "manifest.json", encoding="utf-8"))
    result: dict = {"job": args.job.name, "tempo": tempo_stats(args.job, lines)}
    if args.diag:
        vo = load_stereo(args.diag / "vo.wav")
        bed = load_stereo(args.diag / "bed.wav")
        total = len(vo)
        spans = merged_spans(lines, args.gap_ms, total)
        result["dbr"] = dbr_report(vo, bed, spans)
    else:
        narration = load_narration(args.job / "narration.pcm")
        total = len(narration)
        spans = merged_spans(lines, args.gap_ms, total)
        me = load_stereo(args.job / "backing.wav")[:total]
        ov = load_stereo(args.job / "vocals.wav")[:total]
        # Old mix: M&E untouched (the 1.6:1 compressor above -10 dBFS only trims peaks), original voice
        # at -16.5 dB inside narration spans.
        bed = me.copy()
        duck = 0.1496
        for s, e in spans:
            bed[s:e] += ov[s:e] * duck
        result["dbr"] = dbr_report(narration, bed, spans)
        result["dbr"]["me_only_median_dbr"] = dbr_report(narration, me, spans)["dbr_median"]
    if args.mix:
        result["mix"] = ffmpeg_loudness(args.mix)
    json.dump(result, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
