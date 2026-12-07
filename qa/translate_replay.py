"""Re-run only the translation stage of finished QA jobs, with the same lines and Film Bible.

Refine, ASR and OCR are not repeated, so a difference between the two outputs comes from the translation
code. Usage (from the repo root, on the GPU, one job at a time):

    python qa/translate_replay.py <jobs dir> <out dir> <label> [<label> ...]

Each job directory needs translation.json and translation.json.final-bible.json.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from common import read_json, write_json  # noqa: E402
import translate  # noqa: E402


def load_job(job):
    """The translator's inputs, recovered from a finished job: its rows without 'vi', and its final bible."""
    rows = read_json(job / "translation.json")
    bible = read_json(job / "translation.json.final-bible.json")["bible"]
    return rows, [{key: value for key, value in row.items() if key != "vi"} for row in rows], bible


def main(jobs, out, labels):
    with translate.server(out / "replay-llama.log", translate.DEFAULT_SLOTS) as (opener, endpoint), \
            ThreadPoolExecutor(max_workers=translate.DEFAULT_SLOTS) as pool:
        for label in labels:
            started = time.monotonic()
            _, lines, bible = load_job(jobs / label)
            scenes = translate.split_groups_into_scenes(lines, translate.build_clause_groups(lines))
            futures = [pool.submit(translate.translate_scene, opener, endpoint, lines, scene, bible)
                       for scene in scenes]
            rows = [row for future in futures for row in future.result()]
            (out / label).mkdir(parents=True, exist_ok=True)
            write_json(out / label / "translation.json", rows)
            write_json(out / label / "translation.json.final-bible.json", {"bible": bible})
            print(f"{label}: {len(rows)} lines in {time.monotonic() - started:.0f}s", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    destination = Path(sys.argv[2])
    destination.mkdir(parents=True, exist_ok=True)
    main(Path(sys.argv[1]), destination, sys.argv[3:])
