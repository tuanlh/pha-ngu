"""Analyze T093 Vision v2 runs vs base runs across 22496, 17992, 21052, and 4588 (read-only on work/qa-vision/runs)."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent.parent
MAIN_WORK = Path("C:/Users/ad/Code/thuyetminh-video-trung-quoc/work")
RUNS_DIR = MAIN_WORK / "qa-vision" / "runs"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

import cloud_translate as ct
import postcheck_rules as pr
from qa.vision.score_pairs import answers as load_answers, score as score_truth


FILMS = ["22496", "17992", "21052", "4588"]
BASE_RUNS = ["base-1", "base-2", "v2-1", "v2-2"]
NONE_RUNS = ["none-1", "none-2"]


def runs_for(film):
    runs = list(BASE_RUNS)
    for r in NONE_RUNS:
        if (RUNS_DIR / film / r / "translation.json").is_file():
            runs.append(r)
    return runs


def sign_test_two_sided(wins, losses):
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    p = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2.0 * p)


def pair_breakdown():
    print("=== 3A. LISTENING PAIRS BREAKDOWN ===")
    a22 = load_answers(ROOT / "qa/vision/listen-22496-answers.txt")
    a17 = load_answers(ROOT / "qa/vision/listen-17992-answers.txt")
    key17 = json.loads((ROOT / "qa/e5_voice/listen-17992-key.json").read_text(encoding="utf-8"))
    def pair_key(p):
        k0 = tuple(p["pair"])
        k1 = (p["pair"][0] - 1, p["pair"][1] - 1)
        return k1 if k1 in a17 else k0

    x_pairs = {pair_key(p): a17[pair_key(p)] for p in key17 if p.get("type") == "X"}
    v_pairs = {pair_key(p): a17[pair_key(p)] for p in key17 if p.get("type") == "V"}

    for film, truth in [("22496", a22), ("17992", a17)]:
        print(f"\nFilm {film} ({len(truth)} pairs):")
        run_correct = {}
        for run in runs_for(film):
            rows = json.loads((RUNS_DIR / film / run / "translation.json").read_text(encoding="utf-8"))
            sp = {i: r.get("speaker_guess") for i, r in enumerate(rows)}
            sc = score_truth(truth, sp)
            # per-pair boolean (True if right, False if wrong/unknown)
            per_pair = {}
            for (a, b), val in truth.items():
                sa = (sp.get(a) or "").partition(">")[0].strip()
                sb = (sp.get(b) or "").partition(">")[0].strip()
                sa = None if sa in ("", "?") else sa
                sb = None if sb in ("", "?") else sb
                per_pair[(a, b)] = None if (sa is None or sb is None) else ((sa == sb) == (val == "C"))
            run_correct[run] = per_pair
            extra = ""
            if film == "17992":
                sx = score_truth(x_pairs, sp)
                sv = score_truth(v_pairs, sp)
                extra = f" | X({len(x_pairs)})={sx['right']}/{sx['wrong']}/{sx['unknown']} V({len(v_pairs)})={sv['right']}/{sv['wrong']}/{sv['unknown']}"
            seen_path = RUNS_DIR / film / run / "translation.json.vision-labels.json"
            frames_str = ""
            if seen_path.is_file():
                data = json.loads(seen_path.read_text(encoding="utf-8"))
                sf = score_truth(truth, {int(i): v["seen"] for i, v in data.items()})
                frames_str = f" | frames={sf['right']}/{sf['wrong']}/{sf['unknown']}"
            print(f"  {run:6s}: trans={sc['right']}/{sc['wrong']}/{sc['unknown']}{extra}{frames_str}")

        # McNemar / sign test: both v2 right & both base wrong vs both base right & both v2 wrong
        v2_only = sum(1 for k in truth if run_correct["v2-1"][k] is True and run_correct["v2-2"][k] is True
                      and run_correct["base-1"][k] is not True and run_correct["base-2"][k] is not True)
        base_only = sum(1 for k in truth if run_correct["base-1"][k] is True and run_correct["base-2"][k] is True
                        and run_correct["v2-1"][k] is not True and run_correct["v2-2"][k] is not True)
        print(f"  Consistent both-v2-right vs both-base-right: v2_only={v2_only}, base_only={base_only}, "
              f"two-sided sign p={sign_test_two_sided(v2_only, base_only):.4f}")
        # Also compare v2-1 vs base-1 and v2-2 vs base-2
        for r_v, r_b in [("v2-1", "base-1"), ("v2-2", "base-2")]:
            w = sum(1 for k in truth if run_correct[r_v][k] is True and run_correct[r_b][k] is not True)
            l = sum(1 for k in truth if run_correct[r_b][k] is True and run_correct[r_v][k] is not True)
            print(f"  {r_v} vs {r_b}: +{w} / -{l} (p={sign_test_two_sided(w, l):.4f})")
        if "none-1" in run_correct and "none-2" in run_correct:
            for other_name, other_runs in [("base", ("base-1", "base-2")), ("v2", ("v2-1", "v2-2"))]:
                n_only = sum(1 for k in truth if run_correct["none-1"][k] is True and run_correct["none-2"][k] is True
                             and run_correct[other_runs[0]][k] is not True and run_correct[other_runs[1]][k] is not True)
                o_only = sum(1 for k in truth if run_correct[other_runs[0]][k] is True and run_correct[other_runs[1]][k] is True
                             and run_correct["none-1"][k] is not True and run_correct["none-2"][k] is not True)
                print(f"  Consistent both-none-right vs both-{other_name}-right: none_only={n_only}, {other_name}_only={o_only}, "
                      f"two-sided sign p={sign_test_two_sided(n_only, o_only):.4f}")


def frame_agreement():
    has_none = any((RUNS_DIR / film / "none-1" / "translation.json.vision-labels.json").is_file() for film in FILMS)
    if not has_none:
        return
    print("\n--- Frame-label agreement: none vs v2 ---")
    for film in FILMS:
        p_v = RUNS_DIR / film / "v2-1" / "translation.json.vision-labels.json"
        p_n = RUNS_DIR / film / "none-1" / "translation.json.vision-labels.json"
        if not (p_v.is_file() and p_n.is_file()):
            continue
        dv = json.loads(p_v.read_text(encoding="utf-8"))
        dn = json.loads(p_n.read_text(encoding="utf-8"))
        both = [k for k in dv if k in dn and dv[k]["seen"].split(">")[0] not in ("?", "")
                and dn[k]["seen"].split(">")[0] not in ("?", "")]
        agree = sum(1 for k in both if dv[k]["seen"].split(">")[0] == dn[k]["seen"].split(">")[0])
        pct = 100.0 * agree / len(both) if both else 0.0
        print(f"  {film}: v2-1 vs none-1 speaker agreement = {agree}/{len(both)} ({pct:.1f}%)")


def targeted_cases_and_postcheck():
    frame_agreement()
    print("\n=== 3B. TARGETED CASES & POST-CHECK AUDIT ===")
    print("\n--- 22496 forest disguise scene (lines 21-38, 1-based) ---")
    for run in runs_for("22496"):
        rows = json.loads((RUNS_DIR / "22496" / run / "translation.json").read_text(encoding="utf-8"))
        l34_38 = [rows[i] for i in range(33, 38)]
        hu_cnt = sum(1 for r in l34_38 if (r.get("speaker_guess") or "").split(">")[0].strip() == "胡堂主")
        thuoc_ha = sum(1 for r in l34_38 if "thuộc hạ" in r["vi"].lower())
        seen_34_38 = [r.get("speaker_seen", "-") for r in l34_38]
        print(f"  {run:6s}: L34-38 Hu={hu_cnt}/5, 'thuộc hạ'={thuoc_ha}/5, seen={seen_34_38}")
        print(f"    L34: sp={rows[33].get('speaker_guess')} | vi={rows[33]['vi']}")
        print(f"    L35: sp={rows[34].get('speaker_guess')} | vi={rows[34]['vi']}")

    print("\n--- 21052 E6 'thuộc hạ' monologue slice (slice lines 145-184, 1-based = film 3094-3133) ---")
    for run in runs_for("21052"):
        rows = json.loads((RUNS_DIR / "21052" / run / "translation.json").read_text(encoding="utf-8"))
        seg = rows[144:184]
        th_lines = [145 + k for k, r in enumerate(seg) if "thuộc hạ" in r["vi"].lower() or "tại hạ" in r["vi"].lower()]
        all_th = [i + 1 for i, r in enumerate(rows) if "thuộc hạ" in r["vi"].lower() or "tại hạ" in r["vi"].lower()]
        print(f"  {run:6s}: L145-184 humble={len(th_lines)} {th_lines} | whole-slice humble={len(all_th)} {all_th[:10]}")

    print("\n--- Post-check & deterministic problems across all runs ---")
    print(f"{'Film':5s} {'Run':6s} {'?':>3s} {'humble_unmk':>11s} {'self_inv':>8s} {'pair_err':>8s} {'line_prob':>9s}")
    for film in FILMS:
        for run in runs_for(film):
            p = RUNS_DIR / film / run
            rows = json.loads((p / "translation.json").read_text(encoding="utf-8"))
            bible = json.loads((p / "translation.json.final-bible.json").read_text(encoding="utf-8"))["bible"]
            qmark = sum(1 for r in rows if not (r.get("speaker_guess") or "").strip() or (r.get("speaker_guess") or "").startswith("?"))
            unmk = sum(1 for i, r in enumerate(rows) if pr.check_unmarked_humble(i, r))
            reg_issues = [iss for i, r in enumerate(rows) for iss in pr.check_register(i, r, bible)]
            inv = sum(1 for iss in reg_issues if "self_register" in iss.get("code", ""))
            pair_e = sum(1 for iss in reg_issues if "pair_" in iss.get("code", ""))
            lp = sum(1 for r in rows if ct.line_problems(r, r["vi"], bible))
            print(f"{film:5s} {run:6s} {qmark:3d} {unmk:11d} {inv:8d} {pair_e:8d} {lp:9d}")


def cost_and_vision_cut_diagnosis():
    print("\n=== 3C. COST, LATENCY & VISION_CUT DIAGNOSIS ===")
    reqs = defaultdict(list)
    with open(MAIN_WORK / "cloud-requests.jsonl", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            r = str(d.get("run") or "")
            if r.startswith("vision-replay-"):
                reqs[(r, d.get("pid"))].append(d)

    # Map each run folder to its cloud-requests stats by matching run label + exact total output_tokens / input_tokens
    all_logs = []
    with open(MAIN_WORK / "cloud-requests.jsonl", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if str(d.get("run") or "").startswith("vision-replay-"):
                all_logs.append(d)

    by_run_pid = defaultdict(list)
    for d in all_logs:
        by_run_pid[(d["run"], d["pid"])].append(d)

    print(f"{'Film':5s} {'Run':6s} {'Wall':>6s} {'Tag%':>6s} {'VReq':>4s} {'VCut':>4s} {'InTok':>8s} {'Cache%':>6s} {'OutTok':>7s} {'ReasTok':>7s} {'USD':>6s} {'RevErr':>6s}")
    for film in FILMS:
        for run in runs_for(film):
            p = RUNS_DIR / film / run
            s = json.loads((p / "run-stats.json").read_text(encoding="utf-8"))
            tag_pct = 100.0 * s.get("vision_tagged", 0) / s["lines"] if s.get("vision_tagged") else 0.0
            in_t = s.get("input_tokens", 0)
            ca_t = s.get("cached_tokens", 0)
            out_t = s.get("output_tokens", 0)
            # Match pid in cloud-requests.jsonl using run label and exact input_tokens
            arm = "vision-none" if run.startswith("none") else "vision" if run.startswith("v2") else "base"
            label = f"vision-replay-{arm}-{run}"
            matched_logs = []
            for (r_lbl, pid), items in by_run_pid.items():
                if r_lbl == label and sum(x.get("input_tokens", 0) for x in items if x.get("ok")) == in_t:
                    matched_logs = items
                    break
            reas_t = sum(x.get("reasoning_tokens", 0) for x in matched_logs if x.get("ok"))
            # DeepSeek pricing from research.md §8: 0.30/M uncached input, 0.006/M? wait: check 0.03 or 0.006 - let's check both or standard 0.30/0.03/1.20 vs 0.30/0.006/1.20
            # Wait: research.md §8 literally wrote "0,30 / 0,006 / 1,20 USD" (or 0.03? Let's compute exact formula used in research.md §8: (4.46-3.30)*0.30 + 3.30*0.006 + 0.650*1.20 = 0.348 + 0.02 + 0.78 = 1.148 ~ 1.14!). Yes! 0.30 / 0.006 / 1.20 per 1M!
            uncached = max(0, in_t - ca_t)
            usd = (uncached * 0.30 + ca_t * 0.006 + out_t * 1.20) / 1_000_000
            ca_pct = 100.0 * ca_t / in_t if in_t else 0.0
            print(f"{film:5s} {run:6s} {s['wall_seconds']:6.1f} {tag_pct:5.1f}% {s.get('vision_requests',0):4d} {s.get('vision_cut',0):4d} "
                  f"{in_t:8d} {ca_pct:5.1f}% {out_t:7d} {reas_t:7d} {usd:6.3f} {s.get('review_errors',0):6d}")

    # Diagnose 21052 vision_cut from trace.jsonl
    print("\n--- Vision chunk cut diagnosis from trace.jsonl ---")
    for film in FILMS:
        for run in ["v2-1", "v2-2"]:
            tp = RUNS_DIR / film / run / "trace.jsonl"
            if not tp.is_file():
                continue
            v_entries = []
            with open(tp, encoding="utf-8") as f:
                for line in f:
                    d = json.loads(line)
                    if (d.get("tag") or {}).get("kind") == "vision":
                        v_entries.append(d)
            by_size = Counter()
            cut_by_size = Counter()
            for e in v_entries:
                n = e["tag"]["lines"]
                by_size[n] += 1
                if e.get("truncated") or e.get("finish_reason") == "length":
                    cut_by_size[n] += 1
            if v_entries:
                print(f"  {film} {run}: total_vision_trace={len(v_entries)}, cut_sizes={dict(sorted(cut_by_size.items()))}, all_sizes={dict(sorted(by_size.items()))}")


if __name__ == "__main__":
    pair_breakdown()
    targeted_cases_and_postcheck()
    cost_and_vision_cut_diagnosis()
