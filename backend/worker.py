"""Windows stage worker (GPU models and the cloud translation client). Stdout contains only JSON progress events."""

import argparse
from contextlib import redirect_stdout
import os
from pathlib import Path
import sys
import time
import traceback
from threading import Thread


PERFORMANCE_CORE_STAGES = {"separate": "separate", "asr": "asr", "tts": "voice"}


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
        ("subtitles", "MP4 to source subtitle evidence"),
        ("subtitle_boundaries", "Refine the frame boundaries of saved subtitle boxes"),
        ("tts", "Vietnamese JSON to one voice and a WAV manifest"),
    ]:
        stage = stages.add_parser(name, help=help_text)
        stage.add_argument("--input", required=True, type=Path)
        stage.add_argument("--output", required=True, type=Path)
        if name == "subtitle_boundaries":
            stage.add_argument("--evidence", type=Path, required=True)
        if name == "separate":
            stage.add_argument("--vocals-output", type=Path)
            stage.add_argument("--subtitle-video", type=Path)
            stage.add_argument("--subtitle-output", type=Path)
    cloud_stage = stages.add_parser("cloud-check", help="List the cloud models and send one tiny request")
    cloud_stage.add_argument("--output", required=True, type=Path)
    agy_setup = stages.add_parser("agy-setup", help="Run the official Antigravity setup")
    agy_setup.add_argument("action", choices=["install", "login", "reauth"])
    sync = stages.add_parser("sync-project", help="Retry a saved Project Bible update offline")
    sync.add_argument("--input", required=True, type=Path)
    sync.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.stage == "agy-setup":
        import agy_client
        try:
            return agy_client.setup(args.action)
        except (OSError, ValueError):
            return 1
    if args.stage != "cloud-check" and not args.input.is_file():
        parser.error(f"Input file does not exist: {args.input}")

    os.environ["DUB_JOB_STAGE"] = args.stage
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import importlib
    import common  # noqa: F401 - capture the protocol stream before redirecting libraries
    try:
        with redirect_stdout(sys.stderr):
            if args.stage == "sync-project":
                import project_sync
                project_sync.retry(args.input.parent, args.output, os.environ["DUB_PROJECT_ID"],
                                   os.environ["DUB_EPISODE_ID"], current_policy=os.getenv("DUB_PROJECT_POLICY"))
            elif args.stage == "cloud-check":
                import cloud
                cloud.check(args.output)
            else:
                implementation = importlib.import_module(args.stage)
                if args.stage in PERFORMANCE_CORE_STAGES:
                    from cpu_affinity import prefer_performance_cores
                    prefer_performance_cores(PERFORMANCE_CORE_STAGES[args.stage])
                if args.stage == "separate":
                    reader = None
                    subtitle_output = args.subtitle_output or args.output.with_name("subtitles.json")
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
                    stall_seconds = max(60, common.bounded_env_int("DUB_OCR_STALL_SECONDS", default=300, maximum=1800))
                    while reader is not None and reader.is_alive():
                        reader.join(timeout=5)
                        count, last_seen = reading
                        if time.monotonic() - last_seen >= stall_seconds and reader.is_alive():
                            print("Đọc phụ đề không tiến triển. Tiếp tục bằng ASR.", file=sys.stderr)
                            break
                        if reader.is_alive() and count != reported:
                            common.progress(0.995, f"Đang hoàn tất đọc phụ đề ({count} khung).")
                            reported = count
                elif args.stage == "subtitle_boundaries":
                    implementation.run(args.input, args.output, args.evidence)
                elif args.stage == "subtitles":
                    implementation.run(args.input, args.output)
                    if not args.output.is_file():
                        raise RuntimeError("OCR không tạo được tọa độ phụ đề Trung")
                else:
                    implementation.run(args.input, args.output)
    except Exception:
        traceback.print_exc(file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
