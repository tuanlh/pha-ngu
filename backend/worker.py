"""Windows stage worker (GPU models and the cloud translation client). Stdout contains only JSON progress events."""

import argparse
from contextlib import redirect_stdout
import os
from pathlib import Path
import sys
import time
import traceback
from threading import Thread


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
        ("describe", "Full translated transcript to a short Vietnamese description"),
    ]:
        stage = stages.add_parser(name, help=help_text)
        stage.add_argument("--input", required=True, type=Path)
        stage.add_argument("--output", required=True, type=Path)
        if name == "separate":
            stage.add_argument("--vocals-output", type=Path)
            stage.add_argument("--subtitle-video", type=Path)
    title_stage = stages.add_parser("check-title", help="Evaluate whether a video filename provides useful translation context")
    title_stage.add_argument("--title", required=True)
    title_stage.add_argument("--output", required=True, type=Path)
    cloud_stage = stages.add_parser("cloud-check", help="List the cloud models and send one tiny request")
    cloud_stage.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.stage not in ("check-title", "cloud-check") and not args.input.is_file():
        parser.error(f"Input file does not exist: {args.input}")

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import importlib
    import common  # noqa: F401 - capture the protocol stream before redirecting libraries
    try:
        with redirect_stdout(sys.stderr):
            if args.stage == "check-title":
                import refine
                refine.check_filename_context(args.title, args.output)
            elif args.stage == "cloud-check":
                import cloud
                cloud.check(args.output)
            else:
                implementation = importlib.import_module(args.stage)
                if args.stage == "separate":
                    reader = None
                    subtitle_output = args.output.with_name("subtitles.json")
                    if args.subtitle_video and not subtitle_output.is_file():
                        import subtitles
                        reading = (0, time.monotonic())

                        def on_frames(count):
                            nonlocal reading
                            reading = (count, time.monotonic())

                        reader = Thread(target=subtitles.run,
                                        args=(args.subtitle_video, subtitle_output, on_frames), daemon=True)
                        reader.start()
                    implementation.run(args.input, args.output, args.vocals_output)
                    reported = -1
                    while reader is not None and reader.is_alive():
                        reader.join(timeout=5)
                        count, last_seen = reading
                        if time.monotonic() - last_seen >= 120 and reader.is_alive():
                            print("Đọc phụ đề không tiến triển. Tiếp tục bằng ASR.", file=sys.stderr)
                            break
                        if reader.is_alive() and count != reported:
                            common.progress(0.995, f"Đang hoàn tất đọc phụ đề ({count} khung).")
                            reported = count
                else:
                    implementation.run(args.input, args.output)
    except Exception:
        traceback.print_exc(file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
