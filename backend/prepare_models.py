"""Download pinned model snapshots during setup. Inference runs offline."""

import logging

from common import (
    ALIGNER_FILES, ALIGNER_MODEL, ALIGNER_REVISION, ASR_FILES, ASR_MODEL, ASR_REVISION,
    CODEC_FILES, CODEC_MODEL, CODEC_REVISION, GENDER_FILES, GENDER_MODEL, GENDER_REVISION,
    OCR_DET_SERVER_MODEL, OCR_DET_SERVER_REVISION, OCR_FILES,
    OCR_REC_FAST_MODEL, OCR_REC_FAST_REVISION, OCR_REC_SERVER_MODEL, OCR_REC_SERVER_REVISION,
    SEPARATOR_MODEL,
    TTS_FILES, TTS_MODEL, TTS_REVISION, separator_models, verify_separator_files,
)


def main():
    from huggingface_hub import snapshot_download

    for repo, revision, patterns in (
        (ASR_MODEL, ASR_REVISION, ASR_FILES),
        (ALIGNER_MODEL, ALIGNER_REVISION, ALIGNER_FILES),
        (GENDER_MODEL, GENDER_REVISION, GENDER_FILES),
        (TTS_MODEL, TTS_REVISION, TTS_FILES),
        (CODEC_MODEL, CODEC_REVISION, CODEC_FILES),
        (OCR_REC_FAST_MODEL, OCR_REC_FAST_REVISION, OCR_FILES),
        (OCR_DET_SERVER_MODEL, OCR_DET_SERVER_REVISION, OCR_FILES),
        (OCR_REC_SERVER_MODEL, OCR_REC_SERVER_REVISION, OCR_FILES),
    ):
        print(f"Preparing {repo} at {revision} ...", flush=True)
        snapshot_download(repo, revision=revision, allow_patterns=patterns)

    from audio_separator.separator import Separator

    print(f"Preparing {SEPARATOR_MODEL} ...", flush=True)
    directory = separator_models()
    directory.mkdir(parents=True, exist_ok=True)
    separator = Separator(model_file_dir=str(directory), log_level=logging.WARNING, info_only=True)
    separator.download_model_and_data(SEPARATOR_MODEL)
    verify_separator_files(directory)


if __name__ == "__main__":
    main()
