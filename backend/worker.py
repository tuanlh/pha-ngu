"""Windows GPU stage worker. Stdout contains only JSON progress events."""

import argparse
from contextlib import redirect_stdout
import os
from pathlib import Path
import sys
import traceback


# Audio/model libraries may write arbitrary output to stdout. Preserve the original
# for the app protocol and send incidental text to the stage's diagnostic log.
sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    stages = parser.add_subparsers(dest="stage", required=True)
    for name, help_text in [
        ("separate", "Stereo WAV to isolated backing WAV"),
        ("asr", "WAV to timestamped Mandarin JSON"),
        ("translate", "Mandarin JSON to translated Vietnamese JSON"),
        ("tts", "Vietnamese JSON to one voice and a WAV manifest"),
    ]:
        stage = stages.add_parser(name, help=help_text)
        stage.add_argument("--input", required=True, type=Path)
        stage.add_argument("--output", required=True, type=Path)
        if name == "separate":
            stage.add_argument("--vocals-output", type=Path)
    args = parser.parse_args()
    if not args.input.is_file():
        parser.error(f"Input file does not exist: {args.input}")

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import importlib
    import common  # noqa: F401 - capture the protocol stream before redirecting libraries
    try:
        with redirect_stdout(sys.stderr):
            implementation = importlib.import_module(args.stage)
            if args.stage == "separate":
                implementation.run(args.input, args.output, args.vocals_output)
            else:
                implementation.run(args.input, args.output)
    except Exception:
        traceback.print_exc(file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
