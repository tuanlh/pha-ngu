"""Build a source-grounded, blinded comparison of two translation model runs."""
import argparse
import json
import os
from pathlib import Path
from random import SystemRandom
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from agy_client import AgyClient
from cloud_translate import dialogue_system, translate_batch
from profiles import load_profile
from translate import normalize_dialogue

GOLD = ROOT / "qa" / "gold"
ARCHIVE = ROOT / "work" / "qa-agy-poc-20261223"
SEVERITIES = ("pass", "minor", "major", "pending")
RUBRIC = {
    "pass": "Giữ nghĩa và ngữ dụng của cảnh, kể cả khi có cách diễn đạt khác.",
    "minor": "Mất chi tiết phụ, sai sắc thái hoặc câu gượng nhưng người nghe vẫn hiểu đúng diễn biến.",
    "major": "Đảo người nói/vai vế, đổi phủ định, hành động chính, đối tượng hoặc số lượng làm sai nghĩa.",
    "pending": "Nguồn hoặc ngữ cảnh chưa đủ căn cứ để khẳng định.",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def scene_input(source, cases):
    lines = read(source)
    by_start = {line["start_ms"]: i for i, line in enumerate(lines)}
    focus = {}
    context = set()
    for case in cases:
        index = by_start[case["start_ms"]]
        row = lines[index]
        # The answer key supplies the Chinese that was directly verified on the image.
        # Keep competing ASR or punctuation out of this controlled translation comparison.
        lines[index] = {key: row[key] for key in ("start_ms", "end_ms", "gender") if key in row}
        lines[index]["zh"] = case["zh"]
        focus[row["start_ms"]] = case["id"]
        context.update(range(max(0, index - 3), min(len(lines), index + 5)))
    excerpt = normalize_dialogue([lines[i] for i in sorted(context)])
    actual = {line["start_ms"] for line in excerpt}
    if focus.keys() - actual:
        raise ValueError(f"Normalization removed target cues: {focus.keys() - actual}")
    return excerpt, focus


def generate(output, models, linh_ho):
    output.mkdir(parents=True, exist_ok=False)
    os.environ["DUB_CLOUD_LOG"] = str((output / "requests.jsonl").resolve())
    os.environ["DUB_CLOUD_REVIEW"] = "1"
    sources = {"linh-ho": linh_ho, "coc-vang": GOLD / "coc/asr.json", "luu-dan": GOLD / "luu/asr.json"}
    gold = read(GOLD / "agy-scenes.json")["clips"]
    rows = {}
    for clip, data in gold.items():
        lines, ids = scene_input(sources[clip], data["cases"])
        bible = {"setting": "historical"}
        profile = load_profile(data["profile"])
        system = dialogue_system(bible, profile, vision=False)
        results = {}
        for model in models:
            client = AgyClient(config={"model": model, "max_concurrent": 2})
            try:
                text, _ = translate_batch(client, lines, 0, len(lines), {}, bible, profile, system)
                results[model] = {ids[line["start_ms"]]: text[i]
                                  for i, line in enumerate(lines) if line["start_ms"] in ids}
                print(f"{clip}: translated {len(lines)} lines and retained {len(ids)} targets", flush=True)
            finally:
                client.close()
        rows[clip] = results
    return rows


def make_packet(gold, runs, models):
    rng = SystemRandom()
    packet, key = [], {}
    for clip, data in gold.items():
        for case in data["cases"]:
            ident = case["id"]
            order = rng.sample(models, k=2)
            key[ident] = dict(zip(("A", "B"), order, strict=True))
            packet.append({**case, "clip": clip,
                           **{label: runs[clip][model][ident] for label, model in key[ident].items()}})
    return packet, key


def validate_scores(packet, scores):
    if {case["id"] for case in packet} != scores.keys() or len(packet) != len(scores):
        raise ValueError("Each case must be scored exactly once before revealing models")
    for case in packet:
        ident = case["id"]
        verdict = scores[ident]
        if set(verdict) != {"A", "B", "note"} or not str(verdict["note"]).strip():
            raise ValueError(f"{ident}: both answers need a score and a rationale")
        if any(verdict[label] not in SEVERITIES for label in ("A", "B")):
            raise ValueError(f"{ident}: invalid severity")


def reveal(packet, key, scores):
    if set(scores) != set(key):
        raise ValueError("Key does not match the frozen scores")
    summary = {}
    for case in packet:
        ident = case["id"]
        verdict = scores[ident]
        for label in ("A", "B"):
            severity = verdict[label]
            model = key[ident][label]
            for group in ("all", case["clip"]):
                counts = summary.setdefault(group, {}).setdefault(model, dict.fromkeys(SEVERITIES, 0))
                counts[severity] += 1
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="command", required=True)
    run = cmd.add_parser("run")
    run.add_argument("output", type=Path)
    run.add_argument("--linh-ho", type=Path)
    score = cmd.add_parser("reveal")
    score.add_argument("folder", type=Path)
    score.add_argument("scores", type=Path)
    args = parser.parse_args()
    if args.command == "run":
        models = ["gemini-helium-medium", "gemini-helium-low"]
        source = args.linh_ho or next((ARCHIVE / "full-run").glob("*/asr.json"))
        runs = generate(args.output, models, source)
        packet, key = make_packet(read(GOLD / "agy-scenes.json")["clips"], runs, models)
        write(args.output / "model-key.json", key)
        write(args.output / "blind.json", {"rubric": RUBRIC, "cases": packet})
    else:
        packet = read(args.folder / "blind.json")["cases"]
        scores = read(args.scores)
        validate_scores(packet, scores)
        write(args.folder / "scores-frozen.json", scores)
        result = reveal(packet, read(args.folder / "model-key.json"), scores)
        write(args.folder / "result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
