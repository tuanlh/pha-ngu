"""Summarise work/cloud-requests.jsonl (written by backend/cloud.py for every cloud request) for the API provider.

  python qa/cloud_400_report.py [path] [--examples 5] [--since 2026-12-11T08:00] [--slow 0.4] [--top 15]

Shows, per key, request kind, requests in flight and 10-minute window: how many requests, how many failed (HTTP 400
and others), the typical and the slowest latency, and the output speed in tokens per second (thinking tokens count:
the provider generates them). Then it lists the requests that were abnormally slow (speed far below the median, or
latency far above the typical one for the same kind of request), the cut-off answers, the retries, and raw examples
of every error with the response headers. Times are UTC+7. No prompt text or whole key is ever in the log."""
import argparse, collections, json, pathlib, statistics

OK = 200


def percentile(values, fraction):
    values = sorted(values)
    if not values:
        return None
    return values[min(len(values) - 1, int(round(fraction * (len(values) - 1))))]


def fmt(value, spec="{:.0f}"):
    return "-" if value is None else spec.format(value)


def load(path, since=None):
    events = []
    with open(path, encoding="utf-8") as handle:
        for number, text in enumerate(handle, 1):
            if not text.strip():
                continue
            try:
                events.append(json.loads(text))
            except ValueError:
                print(f"skipping a damaged line {number}")
    events = [e for e in events if "t" in e]
    if since:
        events = [e for e in events if e["t"] >= since]
    return events


def speed(event):
    """Output tokens per second of a good answer, or None when it is too short to tell."""
    if event.get("status") != OK or not event.get("ms") or (event.get("output_tokens") or 0) < 200:
        return None
    return event["output_tokens"] / (event["ms"] / 1000)


def table(events, title, keyfn):
    groups = collections.defaultdict(list)
    for event in events:
        groups[keyfn(event)].append(event)
    print(f"\n{title:22s} {'requests':>8s} {'400':>4s} {'other':>5s} {'fail%':>6s} {'p50 s':>6s} {'p95 s':>6s} {'max s':>6s}"
          f" {'tok/s med':>9s} {'tok/s p10':>9s} {'cut':>4s}")
    for key in sorted(groups, key=str):
        rows = groups[key]
        failed = [e for e in rows if e.get("status") != OK]
        bad = sum(1 for e in failed if e.get("status") == 400)
        seconds = [e["ms"] / 1000 for e in rows if e.get("ms") is not None and e.get("status") == OK]
        speeds = [s for s in map(speed, rows) if s is not None]
        cut = sum(1 for e in rows if e.get("truncated"))
        print(f"{str(key):22s} {len(rows):8d} {bad:4d} {len(failed) - bad:5d} {len(failed) / len(rows):6.1%}"
              f" {fmt(percentile(seconds, 0.5), '{:.1f}'):>6s} {fmt(percentile(seconds, 0.95), '{:.1f}'):>6s}"
              f" {fmt(max(seconds) if seconds else None, '{:.1f}'):>6s} {fmt(percentile(speeds, 0.5)):>9s}"
              f" {fmt(percentile(speeds, 0.1)):>9s} {cut:4d}")


def window(event):
    """10-minute bucket (UTC+7) of a request."""
    return event["t"][:15] + "0"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", default=str(pathlib.Path(__file__).resolve().parent.parent / "work" / "cloud-requests.jsonl"))
    parser.add_argument("--examples", type=int, default=5)
    parser.add_argument("--since", help="only requests at or after this ISO time, e.g. 2026-12-11T08:00")
    parser.add_argument("--slow", type=float, default=0.4, help="flag a speed below this share of the median (0.4)")
    parser.add_argument("--top", type=int, default=15, help="how many slow requests to list")
    args = parser.parse_args()
    events = load(args.path, args.since)
    if not events:
        print("empty log")
        return
    print(f"{len(events)} requests, {events[0]['t']} to {events[-1]['t']} (UTC+7)")
    print(f"tokens in {sum(e.get('input_tokens') or 0 for e in events):,} (cached {sum(e.get('cached_tokens') or 0 for e in events):,}),"
          f" out {sum(e.get('output_tokens') or 0 for e in events):,}"
          f" (thinking {sum(e.get('reasoning_tokens') or 0 for e in events):,})")

    table(events, "key", lambda e: e.get("key"))
    table(events, "kind", lambda e: e.get("kind") or "?")
    table(events, "reasoning", lambda e: e.get("reasoning"))
    table(events, "in flight (process)", lambda e: e.get("in_flight_proc"))
    table(events, "busy slots (machine)", lambda e: e.get("busy_slots"))
    table(events, "block lines", lambda e: (e.get("block_lines") or 0) // 20 * 20 if e.get("block_lines") else "-")
    table(events, "window (10 min)", window)

    good = [e for e in events if speed(e) is not None]
    median = statistics.median(speed(e) for e in good) if good else None
    print(f"\nmedian output speed {fmt(median)} tokens/s over {len(good)} answers of 200+ tokens"
          f" (flagging below {args.slow:.0%} of it)")
    slow = []
    for e in events:
        if e.get("status") != OK or not e.get("ms"):
            continue
        slow_speed = median and speed(e) is not None and speed(e) < args.slow * median
        stalled = e["ms"] > 60000 and (e.get("output_tokens") or 0) < 400  # a long wait for a short answer
        if slow_speed or stalled:
            slow.append(e)
    slow.sort(key=lambda e: -e["ms"])
    print(f"\n{len(slow)} abnormally slow requests (speed below {args.slow:.0%} of the median, or over a minute for under 400 tokens), the {min(args.top, len(slow))} slowest:")
    for e in slow[: args.top]:
        print(f"  {e['t']} {e.get('key')} {str(e.get('kind') or '?'):8s} block {e.get('block', '-')} lines {e.get('lines', '-')}"
              f" reasoning {e.get('reasoning')} in-flight {e.get('in_flight_proc')} busy {e.get('busy_slots')}:"
              f" {e['ms'] / 1000:.0f}s, ttfb {fmt((e.get('ttfb_ms') or 0) / 1000 if e.get('ttfb_ms') is not None else None, '{:.0f}')}s,"
              f" out {e.get('output_tokens')} (thinking {e.get('reasoning_tokens')}) = {fmt(speed(e))} tok/s,"
              f" retries {e.get('retries')} id {e.get('response_id')}")

    buckets = collections.defaultdict(list)
    for e in good:
        buckets[window(e)].append(speed(e))
    flagged = [(b, statistics.median(v), len(v)) for b, v in sorted(buckets.items())
               if median and len(v) >= 3 and statistics.median(v) < 0.6 * median]
    if flagged:
        print("\n10-minute windows whose median speed was below 60% of the overall median:")
        for bucket, value, count in flagged:
            print(f"  {bucket}  {value:.0f} tok/s over {count} answers")

    cut = [e for e in events if e.get("truncated")]
    retried = [e for e in events if (e.get("retries") or 0) > 0]
    print(f"\n{len(cut)} answers cut off at max_tokens (finish_reason length), {len(retried)} requests that were retries,"
          f" {sum(1 for e in events if e.get('status') != OK)} failed requests")
    failures = [e for e in events if e.get("status") != OK]
    by_status = collections.Counter(str(e.get("status")) for e in failures)
    if by_status:
        print("failures by status: " + ", ".join(f"{k} x{v}" for k, v in sorted(by_status.items())))
    for status in sorted(by_status):
        rows = [e for e in failures if str(e.get("status")) == status]
        print(f"\nfirst {min(args.examples, len(rows))} of {len(rows)} failures with status {status}:")
        for e in rows[: args.examples]:
            print(json.dumps(e, ensure_ascii=False))


if __name__ == "__main__":
    main()
