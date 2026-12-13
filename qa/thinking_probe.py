"""Replay one recorded translation request several times under prompt variants and measure how long the model thinks.

  python qa/thinking_probe.py <trace.jsonl> <first line number> <variants,comma> <draws> <out.jsonl> [reasoning]

The trace is a DUB_CLOUD_TRACE file; the request replayed is the first-attempt translation request whose first numbered
line is <first line number>. Variants: base, nobudget (no [≤N] tags and no syllable rule), noasr (no 'ASR heard' hints),
nolabels (answer is `number|Vietnamese`), nocontext (no earlier lines), minimal (a two-line system prompt and only the
lines to translate). Every draw is sent with a generous max_tokens, so the length is the model's, not our cap; the first
API key of the app is used and every request is logged to <out.jsonl> (kind, variant, tokens, thinking tokens, seconds).
"""
import json
import os
from pathlib import Path
import re
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))


def find(trace, first):
    for text in open(trace, encoding="utf-8"):
        entry = json.loads(text)
        user = entry["user"]
        if "Translate these lines" not in user or "fixing the problems noted" in user:
            continue
        block = user.split("Translate these lines", 1)[1]
        numbers = re.findall(r"^(\d+)\|", block, re.M)
        if numbers and int(numbers[0]) == first and entry.get("reasoning") == "low":
            return entry
    raise SystemExit("request not found")


def variant(entry, name):
    system, user = entry["system"], entry["user"]
    if name in ("nobudget", "all"):
        system = re.sub(r"\n- A row tagged \[≤N\].*?(?=\n- |\nAnswer with)", "", system, flags=re.S)
        user = re.sub(r"\[≤\d+\]", "", user)
    if name in ("noasr", "all"):
        user = re.sub(r"  \(ASR heard: [^)]*\)", "", user)
    if name in ("nolabels", "all"):
        system = re.sub(r"Answer with exactly one line per numbered input.*$",
                        "Answer with exactly one line per numbered input, formatted `number|Vietnamese`, and nothing else.",
                        system, flags=re.S)
    if name == "nocontext":
        head, tail = user.split("Translate these lines", 1)
        user = "Translate these lines" + tail
    if name == "minimal":
        tail = user.split("Translate these lines", 1)[1]
        tail = re.sub(r"\[[MF?]\]\[[\d.]+s\]\[≤\d+\] ", "", tail)
        tail = re.sub(r"  \(ASR heard: [^)]*\)", "", tail)
        system = ("Translate each numbered Chinese film line into natural spoken Vietnamese. "
                  "Answer with one line per input, formatted `number|Vietnamese`, and nothing else.")
        user = "Lines:" + tail
    return system, user


def main():
    trace, first, names, draws, out = sys.argv[1], int(sys.argv[2]), sys.argv[3].split(","), int(sys.argv[4]), sys.argv[5]
    effort = sys.argv[6] if len(sys.argv) > 6 else "low"
    os.environ["DUB_CLOUD_LOG"] = out
    os.environ.setdefault("DUB_SETTINGS_DB", r"C:\Users\ad\Code\thuyetminh-video-trung-quoc\work\pha-ngu.sqlite3")
    os.environ["DUB_CLOUD_LOCK_DIR"] = str(Path(out).parent / "probe-slots")
    os.environ["DUB_CLOUD_MAX_CONCURRENT"] = "12"
    os.environ.pop("DUB_CLOUD_EXTRA_API_KEYS", None)
    from cloud import Client
    client = Client()
    entry = find(trace, first)

    def one(job):
        name, draw = job
        system, user = variant(entry, name)
        text, truncated = client.chat(system, user, max_tokens=15000, temperature=entry["temperature"], reasoning=effort,
                                      tag={"kind": "probe", "variant": name, "draw": draw, "first": first,
                                           "input_chars": len(system) + len(user)})
        with open(out + ".answers.jsonl", "a", encoding="utf-8") as handle:  # the model's answers, for reading
            handle.write(json.dumps({"variant": name, "draw": draw, "answer": text}, ensure_ascii=False) + "\n")
        return name, draw, len(text), truncated

    jobs = [(n, d) for n in names for d in range(draws)]
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        for name, draw, chars, truncated in pool.map(one, jobs):
            print(name, draw, chars, truncated, flush=True)


if __name__ == "__main__":
    main()
