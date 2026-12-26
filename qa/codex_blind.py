"""Private, append-only reference ranges and single-candidate Codex text packets."""
import argparse
import hashlib
import json
from pathlib import Path

FIELDS = ("meaning", "speaker", "listener", "address", "names", "numbers",
          "negation", "variants", "evidence", "confidence", "unknown")
IDENTITY = ("id", "start_ms", "end_ms", "zh")
UNKNOWN = "chưa xác định"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()


def save(path, obj):
    with path.open("xb") as stream:
        stream.write(encode(obj))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def scope(meta):
    return (meta["project"], meta["source"], meta["segment"], meta["version"],
            meta["start_ms"], meta["end_ms"], meta["offset_ms"], meta["source_sha256"])


def validate(book, source):
    meta = book["meta"]
    require(set(meta) == {"project", "source", "segment", "version", "start_ms", "end_ms",
                          "offset_ms", "source_sha256", "origin"}, "Invalid metadata")
    require(all(map(nonempty, scope(meta)[:4])) and meta["origin"] in ("independent", "retrospective"),
            "Missing scope or origin")
    require(all(type(v) is int and v >= 0 for v in scope(meta)[4:7]), "Invalid range")
    require(digest(source.read_bytes()) == meta["source_sha256"], "Wrong source hash")
    lines = read(source)
    require(lines and len(lines) == len(book["rows"]), "Incomplete range")
    previous = meta["start_ms"]
    for i, (line, row) in enumerate(zip(lines, book["rows"]), 1):
        begin = line["start_ms"] + meta["offset_ms"]
        end = line["end_ms"] + meta["offset_ms"]
        require(previous <= begin < end <= meta["end_ms"], f"Time outside range at {i}")
        previous = begin
        require(set(row) == set(IDENTITY + FIELDS + ("asr",)), f"Invalid fields at {i}")
        require(encode([row[k] for k in IDENTITY]) == encode([i, begin, end, line["zh"]])
                and row["asr"] == (line.get("subtitle_asr") or []), f"Source mismatch at {i}")
        require(isinstance(row["asr"], list) and all(map(nonempty, row["asr"]))
                and all(nonempty(row[k]) for k in FIELDS), f"Incomplete evidence at {i}")
        require(row["confidence"] in ("high", "medium", "partial", "unknown"), "Bad confidence")
        missing = row["evidence"].strip().casefold() in (UNKNOWN, "—", "-", "?", "n/a", "unknown")
        if missing or (not nonempty(row["zh"]) and not row["asr"]):
            require(row["confidence"] == "unknown" and all(row[k] == UNKNOWN for k in FIELDS[:8]),
                    f"Unsupported answer at {i}")
        if row["confidence"] in ("partial", "unknown"):
            require(row["unknown"].strip() not in ("—", "-", "?"), f"Specify uncertainty at {i}")
        elif UNKNOWN in (row["meaning"], row["speaker"], row["listener"], row["address"]):
            raise ValueError(f"Mark incomplete reference at {i} as partial")


def lock(vault, source, draft):
    book = read(draft)
    validate(book, source)
    meta = book["meta"]
    vault.mkdir(parents=True, exist_ok=True)
    # One writer per source. Even a version bump cannot replace an existing interval.
    group = vault / digest(encode(scope(meta)[:2]))
    group.mkdir(exist_ok=True)
    guard = group / "writing"
    guard.mkdir()
    try:
        for old in group.glob("*.json"):
            require(digest(old.read_bytes()) == old.stem, "Damaged lock")
            prior = read(old)["meta"]
            require(prior["segment"] != meta["segment"] and
                    (meta["start_ms"] >= prior["end_ms"] or meta["end_ms"] <= prior["start_ms"]),
                    "Existing segment or overlapping range")
        path = group / (digest(encode(book)) + ".json")
        save(path, book)
        return path
    finally:
        guard.rmdir()


def packet(reference, expected, source, candidate, output):
    raw = reference.read_bytes()
    require(digest(raw) == expected, "Reference does not match pinned SHA-256")
    book = json.loads(raw)
    validate(book, source)
    arm = read(candidate)
    require(arm["meta"] == book["meta"] and len(arm["rows"]) == len(book["rows"]), "Wrong scope")
    rows = []
    for ref, item in zip(book["rows"], arm["rows"]):
        require(encode([item[k] for k in IDENTITY]) == encode([ref[k] for k in IDENTITY]),
                f"Candidate mismatch at {ref['id']}")
        answer = {k: item[k] for k in ("speaker", "listener", "vi")}
        require(all(isinstance(v, str) for v in answer.values()), "Text fields only")
        rows.append({"origin": book["meta"]["origin"], "reference": ref, "candidate": answer})
    # Same text with a new label is still the same candidate.
    receipt = reference.with_suffix(".issued-" + digest(encode([r["candidate"] for r in rows])))
    require(not output.exists(), "Output exists")
    save(receipt, {"reference": expected, "packet": digest(encode(rows))})
    try:
        save(output, rows)
    except OSError:
        receipt.unlink()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="action")
    freeze = commands.add_parser("lock")
    issue = commands.add_parser("packet")
    for name in ("vault", "source", "draft"):
        freeze.add_argument(name, type=Path)
    for name in ("reference", "sha256", "source", "candidate", "output"):
        issue.add_argument(name, type=str if name == "sha256" else Path)
    opts = vars(parser.parse_args())
    if opts.pop("action") == "lock":
        print(lock(**opts))
    else:
        packet(expected=opts.pop("sha256"), **opts)


if __name__ == "__main__":
    main()
