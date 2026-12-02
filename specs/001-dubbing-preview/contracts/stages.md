# Stage contract

Rust launches Python with `-u backend/worker.py asr|translate|tts --input PATH --output PATH`. ASR consumes 16 kHz mono PCM WAV and produces a JSON list. Translation consumes and produces a JSON list. TTS writes WAVs and manifest.json to its output directory. Each stdout progress message is newline-delimited JSON with `progress` (0–1) and `message`. A nonzero exit is an incomplete stage. Rust captures child logs and persists checkpoints. See data-model.md for timing fields.

GUI uses Runtime::discover, latest, create, start and load. RunningJob carries a pause signal and completion state. UI polls from a coordinator thread and renders immutable snapshots.
