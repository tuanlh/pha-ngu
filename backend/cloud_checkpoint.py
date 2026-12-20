"""Translation checkpoint serialization and validation."""

import hashlib
import json

from common import read_json, write_json


def _hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _source_key(lines):
    return [{k: line.get(k) for k in ("start_ms", "end_ms", "zh", "zh_corrected", "zh_punctuated", "subtitle_asr",
                                      "gender")} for line in lines]


def restore_batches(checkpoint_path, run_key, lines, batches):
    saved = {}
    try:
        record = read_json(checkpoint_path)
        if record.get("key") == run_key and isinstance(record.get("batches"), dict):
            saved = record["batches"]
    except (OSError, ValueError, AttributeError):
        pass
    results = {}
    who = {}
    for start, end in batches:
        entry = saved.get(f"{start}-{end}")
        if (isinstance(entry, dict) and entry.get("hash") == _hash(_source_key(lines[start:end]))
                and isinstance(entry.get("vi"), list) and len(entry["vi"]) == end - start
                and all(isinstance(v, str) and v.strip() for v in entry["vi"])):
            results.update({start + k: v for k, v in enumerate(entry["vi"])})
            speakers = entry.get("who")
            if isinstance(speakers, list):
                who.update({start + k: w for k, w in enumerate(speakers[:end - start])
                            if isinstance(w, str) and w})
    return saved, results, who


def save_batch(path, run_key, model, saved, lines, start, end, translated, speakers):
    saved[f"{start}-{end}"] = {
        "hash": _hash(_source_key(lines[start:end])),
        "vi": [translated[i] for i in range(start, end)],
        "who": [speakers.get(i, "") for i in range(start, end)],
    }
    write_json(path, {"key": run_key, "model": model, "batches": saved})
