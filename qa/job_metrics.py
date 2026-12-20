"""Offline stage timing and API usage. Prices are USD per million tokens, keyed by model."""
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path


def estimate(row, rates):
    rate = rates.get(row.get("model"))
    if not rate or not row.get("usage_reported", True):
        return None
    incoming, cached, outgoing = (row.get(k) for k in ("input_tokens", "cached_tokens", "output_tokens"))
    written = row.get("cache_write_tokens", 0)
    if not all(type(v) is int and v >= 0 for v in (incoming, cached, outgoing, written)):
        return None
    if row.get("format") == "openai":
        incoming -= cached
    elif row.get("format") != "anthropic":
        return None
    if incoming < 0:
        return None
    total = 0
    for key, n in (("input", incoming), ("cached", cached), ("output", outgoing), ("write", written)):
        if not n:
            continue
        price = rate.get(key)
        if not isinstance(price, (float, int)) or not math.isfinite(price) or price < 0:
            return None
        total += price * n
    return total / 1_000_000


def report(folder, rates):
    job = json.loads((folder / "job.json").read_text(encoding="utf8"))
    stages = {s: {"elapsed_ms": (job.get("stage_elapsed_ms") or {}).get(s)}
              for s in ("preview", "separate", "asr", "translate", "voice", "export")}
    log = folder / "cloud-usage.jsonl"
    legacy = folder / "translation.json.cloud-stats.json"
    rows = defaultdict(list)
    invalid = 0
    if log.exists():
        with log.open(encoding="utf8") as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                    if event["stage"] not in stages or type(event["ok"]) is not bool:
                        raise ValueError
                    rows[event["stage"]].append(event)
                except (TypeError, ValueError, KeyError):
                    invalid += 1
    origin = "attempts" if rows else "missing"
    if not rows["translate"] and legacy.exists():
        summary = json.loads(legacy.read_text(encoding="utf8"))
        rows["translate"].append(dict(summary, ok=True, aggregate=True))
        origin = "legacy_translation_stats" if not log.exists() else "mixed"
    for name, stage in stages.items():
        attempts = rows[name]
        if not attempts:
            continue
        ok = [r for r in attempts if r["ok"]]
        costs = [estimate(r, rates) for r in ok]
        stage.update(requests=sum(r.get("requests", 1) for r in ok),
                     retries=sum(r.get("retries", 0) if r.get("aggregate") else int(r.get("attempt", 1) > 1)
                                 for r in attempts),
                     failed_attempts=None if attempts[0].get("aggregate") else len(attempts) - len(ok),
                     models=sorted({r["model"] for r in attempts if r.get("model")}),
                     estimated_usd=sum(costs) if costs and None not in costs and not invalid else None)
        for k in ("input_tokens", "output_tokens", "cached_tokens", "cache_write_tokens"):
            stage[k] = (sum(r[k] for r in ok) if ok and all(r.get(k) is not None and
                        r.get("usage_reported", True) for r in ok) else None)
        if not attempts[0].get("aggregate"):
            kinds = {}
            for r in attempts:
                kind = kinds.setdefault(r.get("kind") or "other", {"attempts": 0, "request_ms": 0, "estimated_usd": 0})
                kind["attempts"] += 1
                kind["request_ms"] += r.get("ms", 0)
                if not r["ok"]:
                    kind["failed_attempts"] = kind.get("failed_attempts", 0) + 1
                    continue
                for k in ("input_tokens", "cached_tokens", "output_tokens", "cache_write_tokens"):
                    count = r.get(k) if r.get("usage_reported", True) else None
                    if kind.get(k, 0) is not None:
                        kind[k] = None if count is None else kind.get(k, 0) + count
                price = estimate(r, rates)
                if kind["estimated_usd"] is not None:
                    kind["estimated_usd"] = None if price is None or invalid else kind["estimated_usd"] + price
            for kind in kinds.values():
                if kind["attempts"] == kind.get("failed_attempts"):
                    kind["estimated_usd"] = None
            stage["operations"] = kinds
    return {"job": job["id"], "elapsed_ms": job.get("elapsed_ms"), "source": origin,
            "invalid_events": invalid, "stages": stages}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs", nargs="+", type=Path)
    parser.add_argument("--rates", type=Path)
    args = parser.parse_args()
    prices = json.loads(args.rates.read_text(encoding="utf8")) if args.rates else {}
    print(json.dumps({"usd_per_million": prices, "jobs": [report(p, prices) for p in args.jobs]}, indent=2))
