"""Summarise work/cloud-requests.jsonl (written by backend/cloud.py for every cloud request) for the API provider.

  python qa/cloud_400_report.py [path] [--examples 5]
Prints the HTTP 400 rate per key, per number of requests in flight and per hour (UTC+7), then raw examples.
No prompt text or whole key is ever in the log."""
import argparse, collections, json, pathlib


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", default=str(pathlib.Path(__file__).resolve().parent.parent / "work" / "cloud-requests.jsonl"))
    parser.add_argument("--examples", type=int, default=5)
    args = parser.parse_args()
    events = [json.loads(line) for line in open(args.path, encoding="utf-8") if line.strip()]
    if not events:
        print("empty log")
        return
    print(f"{len(events)} requests, {events[0]['t']} to {events[-1]['t']}")

    def table(title, keyfn):
        stats = collections.defaultdict(lambda: [0, 0, 0])
        for e in events:
            row = stats[keyfn(e)]
            row[0] += 1
            row[1] += e["status"] == 400
            row[2] += e["status"] not in (200, 400)
        print(f"\n{title:24s} requests  400s  other  400-rate")
        for key in sorted(stats, key=str):
            n, bad, other = stats[key]
            print(f"{str(key):24s} {n:8d}  {bad:4d}  {other:5d}  {bad / n:7.1%}")

    table("key", lambda e: e.get("key"))
    table("in flight (process)", lambda e: e.get("in_flight_proc"))
    table("reasoning", lambda e: e.get("reasoning"))
    table("size (KB)", lambda e: f"{e.get('request_bytes', 0) // 8192 * 8}-{e.get('request_bytes', 0) // 8192 * 8 + 8}")
    table("hour (UTC+7)", lambda e: e["t"][:13])
    bad = [e for e in events if e["status"] == 400]
    print(f"\nfirst {min(args.examples, len(bad))} of {len(bad)} HTTP 400 examples:")
    for e in bad[: args.examples]:
        print(json.dumps(e, ensure_ascii=False))


if __name__ == "__main__":
    main()
