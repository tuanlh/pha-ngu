# Data Model

One per-job JSON snapshot records schema, source path and fingerprint, output, `voice`, `voice_folder` (`voice` for jobs made before, else `voice-<id>`), `earlier_outputs`, stage, status, fraction, last checkpoint, elapsed processing time, and operator-facing message. States are Ready, Running, Paused, Failed and Complete. Stage completion commits the next stage only after validating artifacts. Restart may recover a stale Running snapshot. Progress is 0–1 for the entire pipeline.

ASR line stores nonnegative `start_ms` and `end_ms` with `end_ms > start_ms`, original `zh`, `gender` (`"male"` or `"female"`), and `gender_confidence` (`0.0..=1.0`). Translation preserves `start_ms`, `end_ms`, `zh`, `gender`, and `gender_confidence`, adding `vi` and an optional `zh_corrected`. Voice manifest adds a relative `audio` path confined to its stage directory, `audio_ms`, and `voice_id` matching the line's gender.

Voice catalog (`assets/voices/catalog.json`) stores `id`, `name`, `gender` (`"male"` | `"female"`), and `sample` WAV filename. SQLite `settings` stores `narrator_voice` (default `hai-dang`).

- Job lưu `use_subtitles` (mặc định `false` cho job cũ). `subtitles.json` thuộc từng job. Một dòng dịch có thể ghi `subtitle_evidence` gồm loại nguồn, mốc, chữ trên hình và chữ trước sửa.

- Job có trường `description` tùy chọn, tiếng Việt, tối đa 500 từ, được lưu cùng snapshot SQLite. Dữ liệu cũ thiếu trường này vẫn đọc được.

## Video độc lập từ 27/12/2026

Các trường project_id, episode_order và bảng projects cũ chỉ là dữ liệu lưu trữ. Job mới độc lập. Không chuyển job giữa nhóm khi mở app.
