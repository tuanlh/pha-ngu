"""T093: replay the cloud translation of a finished job with and without speaker labels from video frames.

  python qa/vision_replay.py <job folder> <output folder> base|vision [first line] [last line]

Lines first..last (1-based, inclusive; default all) of the job's transcript are translated with the job's cached raw
and final Film Bible, so the only difference between arms is DUB_CLOUD_VISION. Frames are cut once per job into
work/qa-vision/<job>/frames and shared by every run. Settings (API key) come from the app's database; slots, the
series glossary and every output go to <output folder>, so no job data is touched.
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
    job, out, arm = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    first = int(sys.argv[4]) - 1 if len(sys.argv) > 4 else 0
    last = int(sys.argv[5]) if len(sys.argv) > 5 else None
    out.mkdir(parents=True, exist_ok=True)
    asr = json.loads((job / "asr.json").read_text(encoding="utf-8"))
    lines = asr[first:last]
    (out / "asr.json").write_text(json.dumps(lines, ensure_ascii=False), encoding="utf-8")
    for name in ("subtitles.json", "translation.json.cloud-bible.json", "translation.json.final-bible.json"):
        if name != "subtitles.json" or (job / name).is_file():
            shutil.copyfile(job / name, out / name)
    (out / "series").mkdir(exist_ok=True)
    main_work = Path(os.environ.get("DUB_MAIN_WORK", ROOT / "work"))
    source = json.loads((job / "job.json").read_text(encoding="utf-8"))["source"]
    vision_on = arm in ("vision", "vision-none")
    os.environ.update({
        "DUB_SETTINGS_DB": os.environ.get("DUB_SETTINGS_DB") or str(main_work / "pha-ngu.sqlite3"),
        "DUB_CLOUD_LOCK_DIR": str(out / "slots"),
        "DUB_CLOUD_MAX_CONCURRENT": os.environ.get("DUB_CLOUD_MAX_CONCURRENT", "8"),
        "DUB_SERIES_DIR": str(out / "series"),
        "DUB_SERIES_TITLE": "replay",
        "DUB_TRANSLATION_PROFILE": "auto",
        "DUB_CLOUD_VISION": "1" if vision_on else "0",
        "DUB_CLOUD_VISION_REASONING": "none" if arm == "vision-none" else "low",
        "DUB_CLOUD_VISION_VIDEO": source,
        "DUB_CLOUD_VISION_FRAMES": str(main_work / "qa-vision" / job.name / "frames"),
        "DUB_CLOUD_LOG_LABEL": f"vision-replay-{arm}-{out.name}",
        # Every prompt and answer of the run (images as size and hash), so the requests can be read afterwards.
        "DUB_CLOUD_TRACE": str(out / "trace.jsonl"),
    })
    if (out / "subtitles.json").is_file():
        os.environ["DUB_SUBTITLE_EVIDENCE"] = str(out / "subtitles.json")
    os.environ.pop("DUB_CLOUD_EXTRA_API_KEYS", None)
    os.environ.pop("DUB_SOURCE_TITLE", None)
    import cloud_translate as ct
    from cloud import Client
    raw = json.loads((out / "translation.json.cloud-bible.json").read_text(encoding="utf-8"))["bible"]
    final = json.loads((out / "translation.json.final-bible.json").read_text(encoding="utf-8"))["bible"]
    ct.build_bible = lambda *args, **kwargs: raw  # the job's own bible, also for a slice of the film
    ct.finalize = lambda *args, **kwargs: final
    client = Client()
    print(f"arm={arm} lines={len(lines)} model={client.model} max_concurrent={client.max_concurrent}", flush=True)
    started = time.monotonic()
    ct.run(out / "asr.json", out / "translation.json", client=client)
    stats = json.loads((out / "translation.json.cloud-stats.json").read_text(encoding="utf-8"))
    stats.update(arm=arm, wall_seconds=round(time.monotonic() - started, 1), job=job.name, first_line=first + 1,
                 last_line=first + len(lines))
    (out / "run-stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
