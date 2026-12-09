"""Prototype: an LLM judge for subtle meaning errors (who does what, polarity, question vs statement,
conditions, idioms), scored against the hand-labelled sample in work/qa-meaning/sample.json.

Usage: python qa/meaning_judge.py --model REPO --file FILE [--revision REV] [--verify] [--out NAME]
No film-specific rules: the prompt describes error kinds only.
"""
import argparse
import json
from pathlib import Path
import sys
import os
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import refine  # noqa: E402
from contextlib import contextmanager  # noqa: E402
import secrets  # noqa: E402
import socket  # noqa: E402
import subprocess  # noqa: E402
from urllib.request import ProxyHandler, Request, build_opener  # noqa: E402

JOBS = ROOT / "work" / "qa-profiles-30min"

SYSTEM = (
    "You review Vietnamese voice-over translations of Chinese film dialogue for MEANING errors only.\n"
    "A meaning error is one where a Vietnamese viewer would understand a different fact than the Chinese says:\n"
    "- wrong actor or target (who does what to whom), wrong person addressed or named;\n"
    "- polarity reversed or a negation/rhetorical question turned into its opposite;\n"
    "- a question, order, condition (若/如果/…就), comparison or 与其…不如 choice changed into something else;\n"
    "- an idiom or set phrase translated literally so it means something else;\n"
    "- a key word mistranslated (a thing, number, place or name becomes another one), or the line is nonsense.\n"
    "NOT errors: style, word order, register or politeness, the choice of Vietnamese pronoun or term of\n"
    "address (ta/tôi/ngươi/cô/huynh/nó…), an exclamation or surprise rendered as a question or vice versa when\n"
    "the fact is the same, dropped particles, Sino-Vietnamese readings of names and terms, a translation that\n"
    "is free but keeps the meaning, and a short clause whose meaning is completed by the neighbouring lines.\n"
    "When in doubt, answer ok: flag only a change a viewer would notice as a different story.\n"
    "Read the context: subtitles split sentences across cards. Judge the CURRENT line only.\n"
    "Answer JSON: {\"verdict\": \"ok\" or \"error\", \"category\": one of [actor, polarity, mood, idiom, "
    "mistranslation, name, nonsense, none], \"explanation\": short English, \"fix\": corrected Vietnamese "
    "for the current line or \"\"}."
)

VERIFY = (
    "Another reviewer claims the Vietnamese voice-over line below has a meaning error. You are strict about\n"
    "false alarms: reject the claim if the Vietnamese still lets a viewer understand the same fact, actor,\n"
    "polarity and sentence type as the Chinese (style, register and free wording are fine), or if the claim\n"
    "misreads the Chinese. Confirm only a real change of meaning.\n"
    "Answer JSON: {\"confirmed\": true or false, \"reason\": short English}."
)


@contextmanager
def judge_server(model_path, log_path, extra=(), context=8192):
    """llama-server for any GGUF judge; MoE models can keep experts on the CPU (--n-cpu-moe N)."""
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    opener = build_opener(ProxyHandler({}))
    key = secrets.token_hex(16)
    opener.addheaders.append(("Authorization", f"Bearer {key}"))
    command = [os.environ.get("JUDGE_LLAMA_EXE") or str(refine.llama_exe()), "-m", model_path, "--host", "127.0.0.1", "--port", str(port), "-c", str(context),
               "--device", "CUDA0", "-ngl", "999", "--jinja", "--api-key", key, "-fa", "on", *extra]
    with open(log_path, "wb") as log:
        child = subprocess.Popen(command, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            deadline = time.monotonic() + 600
            while time.monotonic() < deadline:
                if child.poll() is not None:
                    raise RuntimeError(f"llama-server exited, see {log_path}")
                try:
                    with opener.open(f"http://127.0.0.1:{port}/health", timeout=2) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(1)
            yield opener, f"http://127.0.0.1:{port}/v1/chat/completions"
        finally:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()


THINK = {"value": False}


def chat(opener, endpoint, system, user, max_tokens):
    """JSON reply; with --think the model reasons first and the JSON is read from its final answer."""
    body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.6, "top_p": 0.95, "max_tokens": 4096, "seed": 42}
    if not THINK["value"]:
        body.update({"temperature": 0.0, "max_tokens": max_tokens, "response_format": {"type": "json_object"},
                     "chat_template_kwargs": {"enable_thinking": False}})
    request = Request(endpoint, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
    with opener.open(request, timeout=600) as response:
        choice = json.load(response)["choices"][0]
    return choice["message"].get("content") or ""


def context_block(rows, i, before=3, after=2):
    parts = []
    for j in range(max(0, i - before), i):
        parts.append(f"  earlier: {rows[j]['zh']}  =>  {rows[j].get('vi', '')}")
    parts.append(f"  CURRENT: {rows[i]['zh']}  =>  {rows[i].get('vi', '')}")
    for j in range(i + 1, min(len(rows), i + 1 + after)):
        parts.append(f"  later:   {rows[j]['zh']}")
    return "\n".join(parts)


def parse(raw):
    try:
        return refine.extract_json_object(raw) or {}
    except ValueError:
        return {"verdict": "unparsed", "raw": raw[:300]}


def judge(opener, endpoint, rows, i, verify=False):
    user = "Lines (Chinese => Vietnamese):\n" + context_block(rows, i)
    raw = chat(opener, endpoint, SYSTEM, user, 700)
    result = parse(raw)
    if verify and result.get("verdict") == "error":
        claim = f"{user}\n\nClaim: {result.get('category')}: {result.get('explanation')}"
        check = parse(chat(opener, endpoint, VERIFY, claim, 300))
        result["confirmed"] = bool(check.get("confirmed"))
        result["verify_reason"] = check.get("reason", "")
        if not result["confirmed"]:
            result["verdict"] = "ok"
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=refine.REFINE_MODEL)
    parser.add_argument("--file", default=refine.REFINE_FILE)
    parser.add_argument("--revision", default=None)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--out", default="judge")
    parser.add_argument("--think", action="store_true")
    parser.add_argument("--model-path", default="", help="a local GGUF instead of --model/--file")
    parser.add_argument("--extra", default="", help="extra llama-server arguments, e.g. '--n-cpu-moe 20'")
    args = parser.parse_args()
    if (args.model, args.file) == (refine.REFINE_MODEL, refine.REFINE_FILE) and args.revision is None:
        args.revision = refine.REFINE_REVISION
    sample = json.loads((ROOT / "work" / "qa-meaning" / "sample.json").read_text(encoding="utf-8"))
    jobs = {}
    out_dir = ROOT / "work" / "qa-meaning"
    results = []
    started = time.monotonic()
    THINK["value"] = args.think
    from huggingface_hub import hf_hub_download
    model_path = args.model_path or hf_hub_download(args.model, args.file, revision=args.revision, local_files_only=True)
    with judge_server(model_path, out_dir / f"{args.out}-llama.log", args.extra.split(),
                      context=16384 if args.think else 8192) as (opener, endpoint):
        for item in sample:
            rows = jobs.setdefault(item["clip"], json.loads((JOBS / item["clip"] / "translation.json").read_text(encoding="utf-8")))
            verdict = judge(opener, endpoint, rows, item["i"], verify=args.verify)
            results.append({**item, "judge": verdict})
    seconds = time.monotonic() - started
    scored = [r for r in results if r["label"] != "minor"]
    tp = sum(r["label"] == "error" and r["judge"].get("verdict") == "error" for r in scored)
    fp = sum(r["label"] == "ok" and r["judge"].get("verdict") == "error" for r in scored)
    fn = sum(r["label"] == "error" and r["judge"].get("verdict") != "error" for r in scored)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    summary = {"model": f"{args.model}/{args.file}", "verify": args.verify, "think": args.think, "tp": tp, "fp": fp, "fn": fn,
               "precision": round(precision, 2), "recall": round(recall, 2), "seconds": round(seconds)}
    (out_dir / f"{args.out}.json").write_text(json.dumps({"summary": summary, "results": results}, ensure_ascii=False,
                                                         indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
