# Stage contract

Rust launches Python with `-u backend/worker.py separate|asr|translate|tts --input PATH --output PATH`. Separation consumes a stereo WAV, writes the backing WAV and accepts --vocals-output PATH for an isolated vocal WAV. ASR consumes 16 kHz mono PCM WAV and produces a JSON list. Translation consumes and produces a JSON list. It preserves the raw zh and may add zh_corrected after conservative contextual repair. TTS writes WAVs and manifest.json to its output directory. Each stdout progress message is newline-delimited JSON with `progress` (0–1) and `message`. A nonzero exit is an incomplete stage. Rust captures child logs and persists checkpoints. See data-model.md for timing fields.

GUI uses Runtime::discover, latest, create, start and load. RunningJob carries a pause signal and completion state. UI polls from a coordinator thread and renders immutable snapshots.

Translation preserves the raw ASR `zh` and both timing fields. A translated row includes `zh_corrected` when a supported contextual homophone repair changes the source sent to the translator.

Performance experiments can override `DUB_SEPARATOR_BATCH` (1–8, default 2), `DUB_ASR_WORKERS` (1–4, default 1), `DUB_TRANSLATE_SLOTS` (1–8, default 4) and `DUB_TTS_BATCH` (1–32, default 8). Translate and TTS checkpoints are tied to their selected profile. ASR preserves source order even when windows finish out of order.
