"""Aggregate measured QA arms only. Use codex_blind.py for new review packets."""
import argparse
from collections import defaultdict
import json
from pathlib import Path


FIELDS = ("input_tokens", "cached_tokens", "output_tokens", "thinking_tokens", "total_tokens")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def collect(folder):
    groups = {}
    path = folder / "requests.jsonl"
    if path.is_file():
        for line in path.read_text(encoding="utf8").splitlines():
            row = json.loads(line)
            key = row.get("kind") or (row.get("tag") or {}).get("kind") or row.get("pool", "unknown")
            group = groups.setdefault(key, {"attempts": 0, "ok": 0, "failed": 0, "request_ms": 0, "usage": {},
                                            "missing_usage": defaultdict(int), "batched_usage": defaultdict(int)})
            group["attempts"] += 1
            group["ok" if row.get("ok") else "failed"] += 1
            group["request_ms"] += row.get("ms") or 0
            for field in FIELDS:
                value = row.get(field)
                if type(value) is int:
                    group["usage"][field] = group["usage"].get(field, 0) + value
                    if (row.get("usage_span_turns") or {}).get(field, 1) > 1:
                        group["batched_usage"][field] += 1
                else:
                    group["missing_usage"][field] += 1
    phases = {p.parent.name: read(p) for p in sorted((folder / "profiles").glob("*/summary.json"))}
    stages = [stage for report in phases.values() for stage in report["stages"].values()
              if stage.get("status") != "running"]
    hardware = {"measured_s": sum(stage["seconds"] for stage in stages)}
    for key in ("cpu_pct", "gpu_pct"):
        measured = [(stage["seconds"], stage[key]["avg"]) for stage in stages
                    if stage.get(key, {}).get("avg") is not None]
        weight = sum(seconds for seconds, _ in measured)
        hardware[key] = sum(seconds * avg for seconds, avg in measured) / weight if weight else None
    for key in ("ram_gib", "vram_mib"):
        hardware[f"{key}_peak"] = max((stage[key]["peak"] for stage in stages if key in stage), default=None)
    for key in ("read_bytes", "write_bytes"):
        hardware[key] = sum(stage.get(key, 0) for stage in stages)
    return {
        "agy": groups,
        "phases": phases,
        "hardware_within_measured_phases": hardware,
        "total": read(folder / "total.json") if (folder / "total.json").is_file() else None,
        "quota": {path.stem: read(path) for path in folder.glob("quota-*.json")},
        "gates": {path.stem: read(path) for path in folder.glob("*-gate.json")},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)

    args = parser.parse_args()
    folders = (
        "locked", "full", "full-retest", "selective-vision", "selective-vision-retest", "selective", "text",
        "text-echo-focused-retest", "text-echo-two-cues-retest",
        "full-source-focused-retest", "full-source-context-retest",
    )
    report = {name: collect(args.base / name) for name in folders if (args.base / name).is_dir()}
    (args.base / "trial-metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
