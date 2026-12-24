"""Summarize DUB_AGY_TIMING monotonic intervals alongside one QA profile (seconds)."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys


LOCAL_MODEL_PREFIXES = ("asr_", "separate_", "voice_")


def coverage(intervals):
    """Wall time, including how much each label alone occupied, even with nested calls."""
    changes = defaultdict(Counter)
    for key, start, end in intervals:
        if end < start:
            raise ValueError(key)
        changes[start][key] += 1
        changes[end][key] -= 1
    active, exclusive, union = Counter(), Counter(), Counter()
    wall = parallel = 0.0
    previous = None
    for instant, delta in sorted(changes.items()):
        if active:
            dt = instant - previous
            wall += dt
            for key in active:
                union[key] += dt
            if len(active) == 1:
                exclusive[next(iter(active))] += dt
            if sum(active.values()) > 1:
                parallel += dt
        active.update(delta)
        active = +active
        previous = instant
    return dict(wall=wall, parallel=parallel, union=union, exclusive=exclusive)


def parts(row):
    """Disjoint observed windows. A failed exchange can lack a final result."""
    cursor = row["start"]
    for end, key in (("admitted", "queue"), ("prepared", "prepare"),
                     ("spawn_begin", "dispatch" if "prepared" in row else "prepare"),
                     ("spawn_end", "start_check"), ("sent", "submit"),
                     ("init", "to_init"), ("received", "response"),
                     ("retry_begin", "local" if "received" in row else "incomplete"),
                     ("retry_end", "backoff"), ("end", "local" if "received" in row
                                                or "retry_end" in row else "incomplete")):
        if end in row:
            yield key, cursor, row[end]
            cursor = row[end]


def report(rows, stage_s):
    worker = next((r for r in rows if r["name"] == "worker"), None)
    intervals, calls, activity = [], [], []
    phases, totals = {}, defaultdict(Counter)
    for r in rows:
        if ((worker and r["pid"] != worker["pid"]) or r.get("kind") == "probe"
                or r["name"].startswith(LOCAL_MODEL_PREFIXES)):
            continue
        name = r["name"]
        if name != "request":
            phases[name] = r["end"] - r["start"]
            if name in ("frames", "prefetch"):
                activity.append(("frames", r["start"], r["end"]))
            continue
        kind = r["kind"]
        sums = Counter()
        for key, a, b in parts(r):
            sums[key] += b - a
            intervals.append((key, a, b))
            if key not in ("queue", "backoff"):
                activity.append((kind, a, b))
        # CLI init is observed after flushing stdin. This latency overlaps submit.
        cold_s = r["init"] - r["spawn_begin"] if "init" in r else None
        calls.append(dict(r, seconds=sums, cold_to_init_s=cold_s))
        totals[kind].update(sums)
        totals[kind]["cold_to_init_s"] += cold_s or 0
        totals[kind].update(count=1, retries=int(r["attempt"] > 1),
                            errors=int(not r["ok"]), cold_init=int("init" in r))
    front = coverage((r["name"], r["start"], r["end"]) for r in rows
                     if r["name"] in ("prepare_bible", "prefetch", "vision"))
    used = coverage(activity)
    # Each dialogue executor thread runs serially. Include gaps and queue time on
    # the last thread to finish, without charging them to the other streams.
    streams = defaultdict(list)
    for call in calls:
        if call["kind"] in ("main", "review", "fix"):
            streams[call["thread"]].append(call)
    last = max(streams.values(), key=lambda seq: max(c["end"] for c in seq), default=[])
    tail = Counter()
    for c in last:
        tail[c["kind"]] += c["end"] - c["start"]
    if last and "dialogue" in phases:
        tail["other"] = phases["dialogue"] - sum(tail.values())
    return dict(phases=phases, front=front, totals=totals, request_windows=coverage(intervals),
                active=used, stage_s=stage_s,
                outside_active_s=stage_s-used["wall"] if stage_s is not None else None,
                last_dialogue_stream=tail, calls=calls)


def main(folder):
    def records(name):
        if not (folder/name).exists() and (data["status"] != "ok" or "translate" not in data["stages"]):
            return []
        return [json.loads(line) for line in (folder/name).read_text(encoding="utf8").splitlines()]
    profile, = (folder/"work/profiles").glob("*/summary.json")
    data = json.loads(profile.read_text(encoding="utf8"))
    rows = records("timing.jsonl")
    result = report(rows, data["stages"].get("translate", {}).get("seconds"))
    result["status"] = data["status"]
    result["total_s"] = data["total_s"]
    result["local_model_phases"] = [dict(r, seconds=r["end"] - r["start"]) for r in rows
                                    if r["name"].startswith(LOCAL_MODEL_PREFIXES)]
    result["other_processes"] = [r for r in rows if r["name"] == "request"
                                 and r["request_id"] not in {c["request_id"] for c in result["calls"]}]
    logs = records("agy.jsonl")
    result["provider"] = dict(models=sorted({r["model"] for r in logs}), records=len(logs),
                              confirmed=sum(r["provider"] == "agy" and bool(r.get("ok"))
                                            and bool(r.get("conversation_id")) and r.get("usage_reported", False)
                                            for r in logs),
                              cached_tokens=sum(r.get("cached_tokens", 0) for r in logs))
    (folder/"report.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(folder.name, result["provider"], result["stage_s"], result["phases"], result["front"]["parallel"])


if __name__ == "__main__":
    for path in sys.argv[1:]:
        main(Path(path))
