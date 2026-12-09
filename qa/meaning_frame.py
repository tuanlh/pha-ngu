"""Research probe: compare sentence frames instead of asking "is this translation wrong?".

The Chinese line (with Chinese context) and the Vietnamese line (with Vietnamese context only, so the model
cannot copy one reading onto the other) are each analysed into the same small frame:
  subject  - who does the main action: speaker, listener, third person, thing, or unclear
  mood     - statement, question, order, condition, choice, exclamation
  polarity - what the line effectively claims, positive or negative (a rhetorical question counts as the
             claim it makes)
A line is flagged when the frames clearly disagree. Wording, register and word choice cannot trigger a flag,
which is where the free-form judge makes most of its false alarms. No film-specific rules.

  python qa/meaning_frame.py --model REPO --file FILE [--extra "--n-cpu-moe 14"] [--cache DIR] --out NAME
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "qa"))
sys.path.insert(0, str(ROOT / "backend"))

import meaning_judge as mj  # noqa: E402

FRAME = (
    "Analyse the CURRENT film subtitle line ({lang}). Use the earlier and later lines only to resolve who is\n"
    "meant; subtitles often split one sentence over several lines.\n"
    "subject: who performs the main action or is described by the line: \"speaker\" (I/we), \"listener\"\n"
    "(you), \"third\" (another person), \"thing\" (an object, animal or event), or \"unclear\" if the line has no\n"
    "verb or cannot tell.\n"
    "mood: \"statement\", \"question\" (a real question), \"rhetorical\" (a question that asserts something),\n"
    "\"order\" (command, request, warning), \"condition\" (an if/unless/no-matter clause), \"choice\" (rather X\n"
    "than Y), or \"exclamation\".\n"
    "claim: what the line effectively asserts or asks for, as positive or negative: a rhetorical question\n"
    "counts as the claim it makes (\"how could I give you money?\" = negative), an order as what it orders.\n"
    "Answer JSON: {{\"subject\": ..., \"mood\": ..., \"claim\": \"positive\" or \"negative\", \"gist\": at most\n"
    "12 English words}}."
)

COMPATIBLE_MOODS = [{"statement", "exclamation"}, {"rhetorical", "statement", "exclamation"}]


def frame(opener, endpoint, rows, i, key, lang):
    lines = []
    for j in range(max(0, i - 3), i):
        lines.append(f"  earlier: {rows[j].get(key, '')}")
    lines.append(f"  CURRENT: {rows[i].get(key, '')}")
    for j in range(i + 1, min(len(rows), i + 3)):
        lines.append(f"  later:   {rows[j].get(key, '')}")
    return mj.parse(mj.chat(opener, endpoint, FRAME.format(lang=lang), "\n".join(lines), 200))


def disagreements(zh, vi):
    found = []
    s1, s2 = zh.get("subject"), vi.get("subject")
    if s1 and s2 and "unclear" not in (s1, s2) and s1 != s2:
        found.append(f"subject {s1}->{s2}")
    m1, m2 = zh.get("mood"), vi.get("mood")
    if m1 and m2 and m1 != m2 and not any({m1, m2} <= group for group in COMPATIBLE_MOODS):
        found.append(f"mood {m1}->{m2}")
    c1, c2 = zh.get("claim"), vi.get("claim")
    if c1 and c2 and c1 != c2:
        found.append(f"claim {c1}->{c2}")
    return found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--file", required=True)
    parser.add_argument("--extra", default="")
    parser.add_argument("--out", default="frame")
    args = parser.parse_args()
    from huggingface_hub import hf_hub_download
    model_path = hf_hub_download(args.model, args.file, local_files_only=True)
    sample = json.loads((ROOT / "work/qa-meaning/sample.json").read_text(encoding="utf-8"))
    out_dir = ROOT / "work/qa-meaning"
    jobs, results = {}, []
    started = time.monotonic()
    with mj.judge_server(model_path, out_dir / f"{args.out}-llama.log", args.extra.split()) as (opener, endpoint):
        for item in sample:
            rows = jobs.setdefault(item["clip"], json.loads(
                (mj.JOBS / item["clip"] / "translation.json").read_text(encoding="utf-8")))
            zh = frame(opener, endpoint, rows, item["i"], "zh", "Chinese")
            vi = frame(opener, endpoint, rows, item["i"], "vi", "Vietnamese")
            results.append({**item, "zh_frame": zh, "vi_frame": vi, "diff": disagreements(zh, vi)})
    scored = [r for r in results if r["label"] != "minor"]
    summary = {"model": f"{args.model}/{args.file}", "seconds": round(time.monotonic() - started), "scores": {}}
    for kind in ("any", "subject", "mood", "claim"):
        hit = [r for r in scored if any(d.startswith(kind) or kind == "any" for d in r["diff"])]
        summary["scores"][kind] = {"tp": sum(r["label"] == "error" for r in hit), "fp": sum(r["label"] == "ok" for r in hit)}
    (out_dir / f"{args.out}.json").write_text(json.dumps({"summary": summary, "results": results},
                                                         ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
