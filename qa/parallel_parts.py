"""Replay the cloud translation of a finished job with the same transcript, evidence and Film Bible, either as the
current sequential stream or in parallel parts of about N minutes (DUB_CLOUD_PART_MINUTES), and record wall time.

  python qa/parallel_parts.py <job folder> <output folder> seq
  python qa/parallel_parts.py <job folder> <output folder> parts [minutes] [tail lines]
  python qa/parallel_parts.py <job folder> <output folder> groups [count] [tail lines]   # equal groups of blocks

The job's cached raw bible and its final bible are reused, so the only difference between the two runs is how the
lines are split into requests. Settings (API key) are read from the app's database; slots, the series glossary and
every output go to <output folder>, so no job data and no other process's slots are touched.
"""
import json
import os
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))


def main():
    job, out, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    out.mkdir(parents=True, exist_ok=True)
    for name in ("asr.json", "subtitles.json", "translation.json.cloud-bible.json", "translation.json.final-bible.json"):
        shutil.copyfile(job / name, out / name)
    (out / "series").mkdir(exist_ok=True)
    main_work = Path(os.environ.get("DUB_MAIN_WORK", r"C:\Users\ad\Code\thuyetminh-video-trung-quoc\work"))
    os.environ.update({
        "DUB_SETTINGS_DB": str(main_work / "pha-ngu.sqlite3"),
        "DUB_CLOUD_LOCK_DIR": str(out / "slots"),
        "DUB_CLOUD_MAX_CONCURRENT": "6",
        "DUB_SERIES_DIR": str(out / "series"),
        "DUB_SUBTITLE_EVIDENCE": str(out / "subtitles.json"),
        "DUB_SERIES_TITLE": "replay",
        "DUB_TRANSLATION_PROFILE": "auto",
    })
    os.environ.pop("DUB_CLOUD_EXTRA_API_KEYS", None)  # the first key only
    os.environ.pop("DUB_SOURCE_TITLE", None)
    if mode == "parts":
        os.environ["DUB_CLOUD_PART_MINUTES"] = sys.argv[4] if len(sys.argv) > 4 else "10"
        if len(sys.argv) > 5:
            os.environ["DUB_CLOUD_PART_TAIL"] = sys.argv[5]
    if mode == "groups":
        os.environ["DUB_CLOUD_PART_GROUPS"] = sys.argv[4] if len(sys.argv) > 4 else "3"
        if len(sys.argv) > 5:
            os.environ["DUB_CLOUD_PART_TAIL"] = sys.argv[5]
    import cloud_translate as ct
    from cloud import Client
    final = json.loads((out / "translation.json.final-bible.json").read_text(encoding="utf-8"))["bible"]
    ct.finalize = lambda *args, **kwargs: final
    def no_new_bible(*args, **kwargs):
        raise RuntimeError("the cached raw bible did not match: refusing to build a new one")
    ct.build_bible = no_new_bible
    client = Client()
    print(f"mode={mode} model={client.model} max_concurrent={client.max_concurrent} keys={len(client.keys)}", flush=True)
    started = time.monotonic()
    ct.run(out / "asr.json", out / "translation.json", client=client)
    wall = time.monotonic() - started
    stats = json.loads((out / "translation.json.cloud-stats.json").read_text(encoding="utf-8"))
    stats.update(mode=mode, wall_seconds=round(wall, 1), job=job.name)
    (out / "run-stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
