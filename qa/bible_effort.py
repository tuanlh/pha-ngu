"""Build the Film Bible of one transcript at different thinking levels and save each, to compare them.

  python qa/bible_effort.py <asr.json> <out dir> <title> none low high

The app builds the bible with thinking off (backend/cloud_translate.py build_bible). This runs the same request with
the effort replaced, so the only difference between the saved bibles is the thinking. The API comes from the app's
saved settings, as in qa/translate_gold.py.
"""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import cloud  # noqa: E402
import cloud_translate as ct  # noqa: E402
from common import read_json, write_json  # noqa: E402
from translate import normalize_dialogue  # noqa: E402


def main(source, out, title, efforts):
    lines = normalize_dialogue(read_json(Path(source)))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for effort in efforts:
        client = cloud.Client()
        chat = client.chat

        def chat_with_effort(*args, _effort=effort, **kwargs):
            kwargs["reasoning"] = _effort
            kwargs["max_tokens"] = max(kwargs.get("max_tokens", 0), 8000)
            return chat(*args, **kwargs)

        client.chat = chat_with_effort
        started = time.monotonic()
        bible = ct.build_bible(client, lines, None, title)
        write_json(out / f"bible-{effort}.json", {"effort": effort, "seconds": round(time.monotonic() - started, 1),
                                                 "usage": client.usage, "bible": bible})
        print(effort, round(time.monotonic() - started, 1), "s", json.dumps(client.usage), flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 5:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
