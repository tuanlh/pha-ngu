"""Check a fixed cross-episode sample offline. No generated Bible is used as the answer key."""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from postcheck_rules import check_register
from translate import detect_dropped_negation


def evaluate(gold, episodes):
    findings = []
    total = failed = 0
    for episode, cases in gold["episodes"].items():
        index = {}
        for row in episodes.get(episode, []):
            index.setdefault(row["start_ms"], []).append(row)
        for case in cases:
            total += 1
            ms = case["start_ms"]
            rows = index.get(ms, [])
            errors = []
            if len(rows) != 1 or rows[0]["zh"] != case["zh"]:
                errors.append("source_missing_or_changed")
            else:
                row = rows[0]
                vi = row.get("vi", "")
                if case.get("term"):
                    term = gold["terms"][case["term"]]
                    if not re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", vi, re.I):
                        errors.append("term")
                if not vi or not re.search(case.get("require", ""), vi, re.I):
                    errors.append("meaning")
                if case.get("forbid") and re.search(case["forbid"], vi, re.I):
                    errors.append("address")
                if case.get("speaker") and row.get("speaker_guess") != case["speaker"]:
                    errors.append("speaker")
                if detect_dropped_negation(case["zh"], vi):
                    errors.append("negation")
                errors.extend(i.code for i in check_register(ms, row) if i.severity == "error")
            if errors:
                failed += 1
                findings.append({"episode": episode, "start_ms": ms, "errors": errors})
    if not total:
        raise ValueError("Empty evaluation")
    return {"episodes": len(gold["episodes"]), "cases": total, "passed": total - failed, "findings": findings}


def load_episodes(root, gold):
    files = {key: root / key / "translation.json" for key in gold["episodes"]}
    return {k: json.loads(p.read_text(encoding="utf8")) for k, p in files.items() if p.is_file()}


def compare(before, after):
    def keys(result):
        return {(f["episode"], f["start_ms"], code) for f in result["findings"] for code in f["errors"]}
    old, new = keys(before), keys(after)
    return {"fixed": sorted(old - new), "introduced": sorted(new - old), "remaining": sorted(old & new)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--gold", type=Path, default=Path(__file__).parent / "gold/series.json")
    parser.add_argument("--baseline", type=Path, help="Previous run with the same episode keys")
    args = parser.parse_args()
    gold = json.loads(args.gold.read_text(encoding="utf8"))
    result = evaluate(gold, load_episodes(args.root, gold))
    if args.baseline:
        result["comparison"] = compare(evaluate(gold, load_episodes(args.baseline, gold)), result)
    print(json.dumps(result, indent=2))
    sys.exit(bool(result["findings"]))
