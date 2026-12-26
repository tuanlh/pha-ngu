"""Compare agy PoC translation + hardware telemetry against DeepSeek p2t1-A2 baseline."""

import json
from pathlib import Path
import re
import sys

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "backend"))
import postcheck_rules  # noqa: E402

JOB_DIR = REPO / "work" / "qa-agy-poc-20261223" / "full-run" / "00000000000001798036294353651700-27728"
POC_DIR = REPO / "work" / "qa-agy-poc-20261223" / "full-run"
DS_FILE = REPO / "work" / "qa-vision-overlap-20261220" / "p2t1-A2" / "translation.json"

HAN_RE = re.compile(r"[\u4e00-\u9fff]")


def load_lines(path: Path):
    obj = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(obj, list):
        return obj
    return obj.get("lines") or obj.get("segments") or []


def main():
    agy_lines = load_lines(JOB_DIR / "translation.json")
    ds_lines = load_lines(DS_FILE)
    print(f"Lines: AGY={len(agy_lines)} | DeepSeek(p2t1-A2)={len(ds_lines)}")

    # Print cloud-stats.json
    stats_path = JOB_DIR / "translation.json.cloud-stats.json"
    if stats_path.is_file():
        print("\n=== translation.json.cloud-stats.json ===")
        print(stats_path.read_text(encoding="utf-8"))

    # Breakdown agy-requests.jsonl by kind
    reqs = [
        json.loads(line)
        for line in (POC_DIR / "agy-requests.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    by_kind = {}
    for r in reqs:
        if not r.get("ok"):
            continue
        k = r.get("kind") or r.get("pool") or "other"
        d = by_kind.setdefault(k, {"n": 0, "ms": 0, "in": 0, "cache": 0, "out": 0, "think": 0, "tot": 0})
        d["n"] += 1
        d["ms"] += int(r.get("ms") or 0)
        d["in"] += int(r.get("input_tokens") or 0)
        d["cache"] += int(r.get("cached_tokens") or 0)
        d["out"] += int(r.get("output_tokens") or 0)
        d["think"] += int(r.get("thinking_tokens") or 0)
        d["tot"] += int(r.get("total_tokens") or 0)

    print("\n=== AGY REQUESTS BY KIND ===")
    tot_in = tot_cache = tot_out = tot_think = 0
    for k, d in sorted(by_kind.items()):
        hit = d["cache"] / (d["in"] + d["cache"]) * 100 if (d["in"] + d["cache"]) else 0
        print(
            f"  {k:10s}: n={d['n']:2d} | sum={d['ms']/1000:6.1f}s | in={d['in']:7d} "
            f"| cache={d['cache']:7d} ({hit:4.1f}%) | out={d['out']:6d} (think={d['think']:5d})"
        )
        tot_in += d["in"]
        tot_cache += d["cache"]
        tot_out += d["out"]
        tot_think += d["think"]
    tot_hit = tot_cache / (tot_in + tot_cache) * 100 if (tot_in + tot_cache) else 0
    print(
        f"  {'TOTAL':10s}: n={sum(d['n'] for d in by_kind.values()):2d} | in={tot_in:7d} "
        f"| cache={tot_cache:7d} ({tot_hit:4.1f}%) | out={tot_out:6d} (think={tot_think:5d})"
    )

    # Export readable transcript
    transcript_rows = []
    for idx, line in enumerate(agy_lines, 1):
        mm, ss = divmod(int(line["start_ms"] / 1000), 60)
        g = "Nam" if line.get("gender") == "male" else ("Nữ" if line.get("gender") == "female" else "?")
        zh = line.get("zh_corrected") or line.get("zh") or ""
        vi = line.get("vi") or ""
        spk = line.get("speaker") or line.get("seen") or ""
        spk_tag = f" ({spk})" if spk else ""
        transcript_rows.append(f"{idx:03d} [{mm:02d}:{ss:02d}] [{g}]{spk_tag} ZH: {zh}\n    VI: {vi}")
    transcript_path = POC_DIR / "agy-transcript.txt"
    transcript_path.write_text("\n".join(transcript_rows), encoding="utf-8")
    print(f"\nWrote readable transcript: {transcript_path}")

    # Side-by-side comparison file (match by start_ms within 1500ms)
    ds_by_t = [(l["start_ms"], l) for l in ds_lines]
    diff_rows = []
    matched = 0
    for idx, line in enumerate(agy_lines, 1):
        mm, ss = divmod(int(line["start_ms"] / 1000), 60)
        best = min(ds_by_t, key=lambda x: abs(x[0] - line["start_ms"])) if ds_by_t else None
        ds_vi = ""
        if best and abs(best[0] - line["start_ms"]) <= 1500:
            matched += 1
            ds_vi = best[1].get("vi") or ""
        zh = line.get("zh_corrected") or line.get("zh") or ""
        agy_vi = line.get("vi") or ""
        diff_rows.append(f"{idx:03d} [{mm:02d}:{ss:02d}] ZH : {zh}\n    AGY: {agy_vi}\n    DS : {ds_vi}")
    diff_path = POC_DIR / "agy-vs-deepseek.txt"
    diff_path.write_text("\n".join(diff_rows), encoding="utf-8")
    print(f"Wrote side-by-side diff ({matched}/{len(agy_lines)} matched): {diff_path}")

    # Basic + postcheck_rules comparison
    print("\n=== QUALITY CHECKS ===")
    for label, tr_path, lines in [
        ("AGY (helium-medium)", JOB_DIR / "translation.json", agy_lines),
        ("DeepSeek (p2t1-A2)", DS_FILE, ds_lines),
    ]:
        empty = sum(1 for l in lines if not str(l.get("vi") or "").strip())
        han = sum(1 for l in lines if HAN_RE.search(str(l.get("vi") or "")))
        print(f"  {label:22s}: lines={len(lines)} | empty={empty} | han_leak={han}")

    # Split hardware-samples-resume.jsonl into Translate vs Voice vs Export precisely
    # using job.json stage_elapsed_ms: translate=285.9s, voice=29.7s, export=22.4s
    resume_rows = [
        json.loads(l)
        for l in (POC_DIR / "hardware-samples-resume.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    tr_rows = [r for r in resume_rows if r["stage"] == "Translate"]
    exp_rows = [r for r in resume_rows if r["stage"] == "Export"]
    # Voice ran during the last ~30s of tr_rows (where qa.exe printed "Running Voice")
    voice_rows = tr_rows[-30:] if len(tr_rows) > 30 else []
    only_tr_rows = tr_rows[:-30] if len(tr_rows) > 30 else tr_rows

    def st(arr, k):
        v = [x[k] for x in arr if k in x and x[k] is not None]
        return (round(sum(v) / len(v), 1), round(max(v), 1)) if v else (0.0, 0.0)

    print("\n=== RESUME HARDWARE BREAKDOWN (SPLIT VOICE FROM TRANSLATE) ===")
    for name, arr in [("Translate(agy)", only_tr_rows), ("Voice(VieNeu)", voice_rows), ("Export(3-stem)", exp_rows)]:
        print(
            f"  {name:16s}: n={len(arr):3d}s | CPU avg/max={st(arr,'cpu_pct')} "
            f"| GPU avg/max={st(arr,'gpu_util')} | VRAM avg/max={st(arr,'vram_used_mb')} "
            f"| Power avg/max={st(arr,'gpu_power_w')} | RAM avg/max={st(arr,'ram_used_gb')}"
        )

    # Check output MP4 metadata
    out_mp4 = REPO / "work" / "qa-vision-overlap-20261220" / "p2t1-12min_thuyetminh.mp4"
    if out_mp4.is_file():
        print(f"\nOutput MP4: {out_mp4} ({out_mp4.stat().st_size / (1024*1024):.1f} MB)")


if __name__ == "__main__":
    main()
