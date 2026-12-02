"""Download pinned model snapshots during setup. Inference runs offline."""

import logging

from common import (
    ASR_MODEL, ASR_REVISION, CODEC_MODEL, CODEC_REVISION, CODEC_FILES, MT_FILE, MT_MODEL,
    MT_REVISION, SEPARATOR_MODEL, TTS_FILES, TTS_MODEL, TTS_REVISION, separator_models,
    verify_separator_files,
)


def main():
    from huggingface_hub import hf_hub_download, snapshot_download

    for repo, revision, patterns in (
        (ASR_MODEL, ASR_REVISION, ["*.json", "model.bin"]),
        (TTS_MODEL, TTS_REVISION, TTS_FILES),
        (CODEC_MODEL, CODEC_REVISION, CODEC_FILES),
    ):
        print(f"Preparing {repo} at {revision} ...", flush=True)
        snapshot_download(repo, revision=revision, allow_patterns=patterns)
    print(f"Preparing {MT_MODEL} at {MT_REVISION} ...", flush=True)
    hf_hub_download(MT_MODEL, MT_FILE, revision=MT_REVISION)

    from audio_separator.separator import Separator

    print(f"Preparing {SEPARATOR_MODEL} ...", flush=True)
    directory = separator_models()
    directory.mkdir(parents=True, exist_ok=True)
    separator = Separator(model_file_dir=str(directory), log_level=logging.WARNING, info_only=True)
    separator.download_model_and_data(SEPARATOR_MODEL)
    verify_separator_files(directory)


if __name__ == "__main__":
    main()
