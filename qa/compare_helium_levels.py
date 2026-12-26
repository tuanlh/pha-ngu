"""Compare gemini-helium-low vs gemini-helium-medium on p2t1-12min.mp4 (296 lines)."""

import json
from pathlib import Path
import re

REPO = Path(__file__).resolve().parent.parent
MED_JOB = REPO / "work" / "qa-agy-poc-20261223" / "full-run" / "00000000000001798036294353651700-27728"
MED_DIR = REPO / "work" / "qa-agy-poc-20261223" / "full-run"
LOW_DIR = REPO / "work" / "qa-agy-poc-20261223" / "helium-low"

HAN_RE = re.compile(r"[\u4e00-\u9fff]")


def summarize_reqs(path: Path):
    by_k = {}
    errors = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if not r.get("ok"):
            errors += 1
            continue
        k = r.get("kind") or r.get("pool") or "other"
        if k == "probe":
            continue  # exclude probes for apples-to-apples comparison
        d = by_k.setdefault(k, {"n": 0, "ms": 0, "in": 0, "cache": 0, "out": 0, "think": 0})
        d["n"] += 1
        d["ms"] += int(r.get("ms") or 0)
        d["in"] += int(r.get("input_tokens") or 0)
        d["cache"] += int(r.get("cached_tokens") or 0)
        d["out"] += int(r.get("output_tokens") or 0)
        d["think"] += int(r.get("thinking_tokens") or 0)
    tot = {key: sum(d[key] for d in by_k.values()) for key in ("n", "ms", "in", "cache", "out", "think")}
    return by_k, tot, errors


def main():
    med_stats = json.loads((MED_JOB / "translation.json.cloud-stats.json").read_text(encoding="utf-8"))
    low_stats = json.loads((LOW_DIR / "translation.json.cloud-stats.json").read_text(encoding="utf-8"))

    print("=== STATS (excluding probe) ===")
    for label, st, req_path in [
        ("MEDIUM", med_stats, MED_DIR / "agy-requests.jsonl"),
        ("LOW", low_stats, LOW_DIR / "agy-requests.jsonl"),
    ]:
        by_k, tot, errs = summarize_reqs(req_path)
        hit = tot["cache"] / (tot["in"] + tot["cache"]) * 100 if (tot["in"] + tot["cache"]) else 0
        print(
            f"\n[{label}] vision_s={st['vision_seconds']:.1f}s | translate_s={st['translate_seconds']:.1f}s "
            f"| total_s={st['vision_translate_seconds']:.1f}s | vision_tagged={st['vision_tagged']} "
            f"| vision_missing={st['vision_missing']} | vision_cut={st['vision_cut']} | retries={st['retries']} | errors={errs}"
        )
        print(
            f"  TOTAL: n={tot['n']:2d} | in={tot['in']:7d} | cache={tot['cache']:7d} ({hit:4.1f}%) "
            f"| out={tot['out']:6d} (think={tot['think']:5d}, vis_out={tot['out']-tot['think']:5d})"
        )
        for k, d in sorted(by_k.items()):
            kh = d["cache"] / (d["in"] + d["cache"]) * 100 if (d["in"] + d["cache"]) else 0
            print(
                f"    {k:8s}: n={d['n']:2d} | sum={d['ms']/1000:5.1f}s | in={d['in']:7d} "
                f"| cache={d['cache']:7d} ({kh:4.1f}%) | out={d['out']:6d} (think={d['think']:5d})"
            )

    med_lines = json.loads((MED_JOB / "translation.json").read_text(encoding="utf-8"))
    low_lines = json.loads((LOW_DIR / "translation.json").read_text(encoding="utf-8"))
    if isinstance(med_lines, dict):
        med_lines = med_lines.get("lines") or med_lines.get("segments") or []
    if isinstance(low_lines, dict):
        low_lines = low_lines.get("lines") or low_lines.get("segments") or []

    med_empty = sum(1 for l in med_lines if not str(l.get("vi") or "").strip())
    low_empty = sum(1 for l in low_lines if not str(l.get("vi") or "").strip())
    med_han = sum(1 for l in med_lines if HAN_RE.search(str(l.get("vi") or "")))
    low_han = sum(1 for l in low_lines if HAN_RE.search(str(l.get("vi") or "")))
    print(f"\nBasic checks: MEDIUM(empty={med_empty}, han={med_han}) | LOW(empty={low_empty}, han={low_han})")

    # Export full low-vs-medium diff (only differing lines for focused reading)
    same = 0
    diff_rows = []
    for idx, (m, l) in enumerate(zip(med_lines, low_lines), 1):
        mv = (m.get("vi") or "").strip()
        lv = (l.get("vi") or "").strip()
        if mv == lv:
            same += 1
            continue
        mm, ss = divmod(int(m["start_ms"] / 1000), 60)
        zh = m.get("zh_corrected") or m.get("zh") or ""
        diff_rows.append(f"{idx:03d} [{mm:02d}:{ss:02d}] ZH : {zh}\n    MED: {mv}\n    LOW: {lv}")
    out_diff = LOW_DIR / "low-vs-medium.txt"
    out_diff.write_text("\n".join(diff_rows), encoding="utf-8")
    print(f"\nIdentical lines: {same}/{len(med_lines)} | Differing lines: {len(diff_rows)} -> {out_diff}")


if __name__ == "__main__":
    main()
