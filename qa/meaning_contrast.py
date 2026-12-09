"""Research probe: cut the meaning judge's false alarms with checks that do not ask "is this wrong?" again.

First pass: the meaning judge (qa/meaning_judge.py SYSTEM prompt) flags a line and proposes a fix.
Then, for each flagged line, two independent second opinions are recorded:
  contrast  - the current line and the proposed fix are shown as A/B (both orders); the flag stands only if
              the model says they tell a viewer different facts AND picks the fix as the faithful one both times.
  backtrans - the Vietnamese line is translated back to Chinese literally, and the model compares the
              back-translation with the original Chinese monolingually (same fact or not).
Everything is saved so combinations can be scored offline. No film-specific rules.

  python qa/meaning_contrast.py --model REPO --file FILE [--extra "--n-cpu-moe 14"] --out NAME
"""
import argparse
import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "qa"))
sys.path.insert(0, str(ROOT / "backend"))

import meaning_judge as mj  # noqa: E402

FIRST = mj.SYSTEM.replace(
    "\"explanation\": short English",
    "\"explanation\": at most 25 English words",
)

CONTRAST = (
    "Two Vietnamese voice-over renderings, A and B, of the CURRENT Chinese film line are shown with context.\n"
    "Step 1: would a viewer of A and a viewer of B understand the same fact (who does what to whom, negation,\n"
    "question/order/condition/choice, the thing or name meant)? Wording, style, register and pronoun choice\n"
    "do not count as a difference.\n"
    "Step 2: if they differ, which one says what the Chinese says?\n"
    "Answer JSON: {\"same_fact\": true or false, \"faithful\": \"A\" or \"B\" or \"both\"}."
)

BACK = (
    "Translate the Vietnamese line into Chinese as literally as possible, keeping who does what, negation,\n"
    "and whether it is a statement, question, order or condition. Do not fix or improve it; if it is odd or\n"
    "nonsensical, keep it odd. Answer JSON: {\"zh\": \"...\"}."
)

COMPARE = (
    "A Chinese film line (with context) and a literal Chinese back-translation of its Vietnamese dub are shown.\n"
    "Would a viewer of the dub understand a different fact from the original: different actor or target,\n"
    "reversed polarity, a question/order/condition/choice turned into something else, an idiom taken\n"
    "literally into another meaning, or a different thing, number, place or name? Wording, style, register,\n"
    "pronoun choice and dropped particles do not count. Judge the CURRENT line only.\n"
    "Answer JSON: {\"different\": true or false, \"reason\": at most 20 English words}."
)


def parse(raw):
    result = mj.parse(raw)
    if result.get("verdict") == "unparsed":
        # A reply cut off mid-explanation still carries its verdict.
        match = re.search(r'"verdict"\s*:\s*"(\w+)"', raw)
        result = {"verdict": match.group(1) if match else "unparsed", "raw": raw[:300]}
    return result


def contrast(opener, endpoint, context, current, fix):
    picks = []
    for a, b, fix_label in ((current, fix, "B"), (fix, current, "A")):
        user = f"Context:\n{context}\n\nA: {a}\nB: {b}"
        reply = parse(mj.chat(opener, endpoint, CONTRAST, user, 120))
        same = reply.get("same_fact")
        picks.append({"same_fact": same, "faithful": reply.get("faithful"), "fix_label": fix_label})
    stands = all(p["same_fact"] is False and p["faithful"] == p["fix_label"] for p in picks)
    return {"stands": stands, "runs": picks}


def backtranslate(opener, endpoint, rows, i):
    back = parse(mj.chat(opener, endpoint, BACK, f"Vietnamese: {rows[i].get('vi', '')}", 200)).get("zh", "")
    lines = []
    for j in range(max(0, i - 3), i):
        lines.append(f"  earlier: {rows[j]['zh']}")
    lines.append(f"  CURRENT original: {rows[i]['zh']}")
    lines.append(f"  CURRENT back-translation of the dub: {back}")
    for j in range(i + 1, min(len(rows), i + 3)):
        lines.append(f"  later: {rows[j]['zh']}")
    reply = parse(mj.chat(opener, endpoint, COMPARE, "\n".join(lines), 200))
    return {"back": back, "different": reply.get("different"), "reason": reply.get("reason", "")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="")
    parser.add_argument("--file", default="")
    parser.add_argument("--model-path", default="", help="a local GGUF instead of --model/--file")
    parser.add_argument("--extra", default="")
    parser.add_argument("--out", default="contrast")
    parser.add_argument("--all-backtrans", action="store_true", help="back-translate every line, not only flagged ones")
    args = parser.parse_args()
    from huggingface_hub import hf_hub_download
    model_path = args.model_path or hf_hub_download(args.model, args.file, local_files_only=True)
    sample = json.loads((ROOT / "work/qa-meaning/sample.json").read_text(encoding="utf-8"))
    out_dir = ROOT / "work/qa-meaning"
    jobs, results = {}, []
    started = time.monotonic()
    with mj.judge_server(model_path, out_dir / f"{args.out}-llama.log", args.extra.split()) as (opener, endpoint):
        for item in sample:
            rows = jobs.setdefault(item["clip"], json.loads(
                (mj.JOBS / item["clip"] / "translation.json").read_text(encoding="utf-8")))
            i = item["i"]
            context = mj.context_block(rows, i)
            first = parse(mj.chat(opener, endpoint, FIRST, "Lines (Chinese => Vietnamese):\n" + context, 1200))
            entry = {**item, "first": first}
            flagged = first.get("verdict") == "error"
            fix = str(first.get("fix") or "").strip()
            if flagged and fix and fix != rows[i].get("vi", "").strip():
                entry["contrast"] = contrast(opener, endpoint, context, rows[i].get("vi", ""), fix)
            if flagged or args.all_backtrans:
                entry["backtrans"] = backtranslate(opener, endpoint, rows, i)
            results.append(entry)
            print(f"{len(results)}/{len(sample)}", flush=True)
    scored = [r for r in results if r["label"] != "minor"]

    def score(name, rule):
        tp = sum(rule(r) and r["label"] == "error" for r in scored)
        fp = sum(rule(r) and r["label"] == "ok" for r in scored)
        return {"rule": name, "tp": tp, "fp": fp}

    def flagged(r):
        return r["first"].get("verdict") == "error"

    def stands(r):
        return r.get("contrast", {}).get("stands") is True

    def differs(r):
        return r.get("backtrans", {}).get("different") is True

    summary = {"model": args.model_path or f"{args.model}/{args.file}", "seconds": round(time.monotonic() - started), "scores": [
        score("first", flagged),
        score("first+contrast", lambda r: flagged(r) and stands(r)),
        score("first+backtrans", lambda r: flagged(r) and differs(r)),
        score("first+(contrast|backtrans)", lambda r: flagged(r) and (stands(r) or differs(r))),
        score("first+contrast+backtrans", lambda r: flagged(r) and stands(r) and differs(r)),
    ]}
    if args.all_backtrans:
        summary["scores"].append(score("backtrans alone", differs))
    (out_dir / f"{args.out}.json").write_text(json.dumps({"summary": summary, "results": results},
                                                         ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
