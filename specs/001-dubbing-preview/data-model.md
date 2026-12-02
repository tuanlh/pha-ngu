# Data Model

One per-job JSON snapshot records schema, source path and fingerprint, output, stage, status, fraction, last checkpoint and operator-facing message. States are Ready, Running, Paused, Failed and Complete. Stage completion commits the next stage only after validating artifacts. Restart may recover a stale Running snapshot. Progress is 0–1 for the entire pipeline.

ASR line stores nonnegative start_ms and end_ms with end greater than start and original zh. Translation adds vi and an optional zh_corrected. The raw zh remains available for audit. Voice manifest adds a relative audio path confined to its stage directory. The convention is elapsed milliseconds from the first frame.
