"""Measure how often the cloud API answers a tiny request with a bare HTTP 400, per key and per concurrency.

Sends cheap, identical requests (about 40 tokens in, at most 60 out) and writes one JSON line per request to
work/cloud-400/probe-<time>.jsonl with the raw response headers. Keys are masked to their last four characters.
The second key comes from DUB_CLOUD_EXTRA_API_KEYS; the first from the app settings (or DUB_CLOUD_API_KEY).
  python qa/cloud_400_probe.py [--per-cell 48] [--cells 1,3,6]
"""
import argparse, collections, json, math, os, pathlib, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "backend"))
import cloud  # noqa: E402

TZ = timezone(timedelta(hours=7))
PROMPT = "Dịch sang tiếng Việt: 他们大多已经炼气后期。"
KEEP = cloud.HEADERS_KEPT + ("x-ratelimit-reset-requests", "x-ratelimit-reset-tokens", "x-cache", "age")


def mask(key):
    return "..." + key[-4:]


def filler(chars, seed):
    """Chinese dialogue-like lines of about `chars` characters, different per request, then one short instruction."""
    lines, size, n = [], 0, 0
    while size < chars:
        n += 1
        line = f"[{seed}-{n}] 他们大多已经炼气后期,这一次宗门大比的名额只有三个。"
        lines.append(line)
        size += len(line)
    return "\n".join(lines) + "\n只翻译最后一行成越南语,不要解释。"


def one(base, key, effort, concurrency, index, lock, live, out, chars=0, max_tokens=60):
    content = filler(chars, f"{os.getpid()}-{index}-{time.time_ns() % 100000}") if chars else PROMPT
    body = {"model": cloud.load_config()["model"], "max_tokens": max_tokens, "temperature": 0.2,
            "messages": [{"role": "system", "content": "Bạn là dịch giả phim cổ trang Trung Quốc."},
                         {"role": "user", "content": content}]}
    if effort:
        body["reasoning_effort"] = effort
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(cloud.endpoint(base, "/v1/chat/completions"), data=data, method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + key,
                                              "User-Agent": "pha-ngu-probe/1.0"})
    with lock:
        live[0] += 1
        flight = live[0]
    started = time.monotonic()
    stamp = datetime.now(TZ).isoformat(timespec="milliseconds")
    event = {"t": stamp, "key": mask(key), "concurrency": concurrency, "effort": effort or "default", "n": index,
             "in_flight": flight, "request_bytes": len(data), "chars": chars, "max_tokens": max_tokens}
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            payload = json.load(response)
            event.update(status=response.status, headers={k.lower(): v for k, v in response.headers.items() if k.lower() in KEEP},
                         completion_tokens=(payload.get("usage") or {}).get("completion_tokens"))
    except urllib.error.HTTPError as exc:
        text = exc.read(400).decode("utf-8", "replace")
        event.update(status=exc.code, body=text.replace(key, "***"),
                     headers={k.lower(): v for k, v in exc.headers.items() if k.lower() in KEEP})
    except Exception as exc:  # noqa: BLE001
        event.update(status="error", body=f"{type(exc).__name__}: {exc}".replace(key, "***"))
    event["ms"] = round((time.monotonic() - started) * 1000)
    with lock:
        live[0] -= 1
        out.write(json.dumps(event, ensure_ascii=False) + "\n")
        out.flush()
    return event


def wilson(bad, total):
    if not total:
        return 0.0, 0.0
    z, p = 1.96, bad / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return max(0.0, centre - half), min(1.0, centre + half)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-cell", type=int, default=48)
    parser.add_argument("--cells", default="1,3,6")
    parser.add_argument("--sizes", default="", help="comma list of user-text sizes in characters; runs a size matrix at 3 and 6 streams")
    parser.add_argument("--max-tokens", type=int, default=6000)
    args = parser.parse_args()
    config = cloud.load_config()
    keys = [config["api_key"], *config.get("extra_api_keys", [])]
    base = config["base_url"]
    folder = pathlib.Path(__file__).resolve().parent.parent / "work" / "cloud-400"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"probe-{datetime.now(TZ):%Y%m%d-%H%M%S}.jsonl"
    if args.sizes:
        cells = [(i, key, "low", c, int(size)) for size in args.sizes.split(",") for c in (3, 6) for i, key in enumerate(keys)]
    else:
        cells = [(i, key, "low", c, 0) for c in map(int, args.cells.split(",")) for i, key in enumerate(keys)]
        cells += [(i, key, "none", 3, 0) for i, key in enumerate(keys)]
    results = collections.defaultdict(list)
    lock, live = threading.Lock(), [0]
    with open(path, "w", encoding="utf-8") as out:
        for index, key, effort, concurrency, chars in cells:
            with ThreadPoolExecutor(concurrency) as pool:
                events = list(pool.map(lambda n: one(base, key, effort, concurrency, n, lock, live, out, chars,
                                                     args.max_tokens if chars else 60), range(args.per_cell)))
            results[(mask(key), effort, concurrency, chars)] = events
            bad = sum(1 for e in events if e["status"] == 400)
            print(f"key {mask(key)} effort={effort:4s} concurrency={concurrency} chars={chars}: {bad}/{len(events)} HTTP 400", flush=True)
    print(f"raw log: {path}")
    print("\nkey      effort concurrency  chars  400s  other-errors  rate   95% interval")
    for (key, effort, concurrency, chars), events in results.items():
        bad = sum(1 for e in events if e["status"] == 400)
        other = sum(1 for e in events if e["status"] not in (200, 400))
        low, high = wilson(bad, len(events))
        print(f"{key}  {effort:5s}  {concurrency:11d}  {chars:5d}  {bad:4d}  {other:12d}  {bad / len(events):5.1%}  {low:.1%} to {high:.1%}")


if __name__ == "__main__":
    main()
