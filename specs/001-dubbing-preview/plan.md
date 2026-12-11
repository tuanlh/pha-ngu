# Implementation Plan — Thuyết minh thông minh phim Trung Quốc

## Summary

Rust Windows desktop application (`Phá Ngữ`) for Chinese-only film voice-over narration with automatic Male/Female speaker gender classification, dual Vietnamese narrator voices (one male, one female), and a Non-destructive 3-Stem Architecture with Vocal-Only Ducking.

## Technical Context

Windows x64 MSVC stable, eframe/egui with native file picker, SQLite (`rusqlite`), serde JSON, FFmpeg CUDA/NVENC, Python CUDA model runners (BS-RoFormer, Qwen3-ASR 1.7B and Qwen3-ForcedAligner 0.6B, Wav2Vec2 gender classifier `prithivMLmods/Common-Voice-Geneder-Detection`, VieNeu v3 Turbo). Translation, video description and the file-name check call a cloud LLM (OpenAI-compatible or Anthropic Messages, detected automatically; default `deepseek-v4.1-flash`) with at most 3 concurrent requests machine-wide. GPU model runs are serial on the single physical GPU. Audio and video stay local; only dialogue text and the file name are sent.

## Constitution Check

Chinese-only scope enforced across spec, ASR (`language="Chinese"`), translation, and UI. Clear stage contracts and CUDA evidence are mandatory. Each completed task records verification evidence.

## Project Structure

- `src/` desktop UI, job engine, 3-stem audio mixer & media export, SQLite store, cleanup, and QA CLI.
- `backend/` CUDA worker modules (`separate.py`, `asr.py` + `gender.py`, `translate.py`, `tts.py`, `voices.py`, `prepare_models.py`).
- `assets/voices/catalog.json` 25 Vietnamese voice presets tagged with verified `gender` (`male` / `female`).
- `specs/001-dubbing-preview/` requirements, contracts, tasks, and QA evidence.

## Design

1. **Prepare & 3-Stem Separation**: Rust extracts 44.1 kHz stereo `original.wav`. BS-RoFormer separates it on CUDA into **Stem 1 (`backing.wav` — M&E)** and **Stem 2 (`vocals.wav` — Original Vocals)**.
2. **Chinese ASR & Male/Female Gender Classification**: Qwen3-ASR 1.7B and Qwen3-ForcedAligner 0.6B transcribe 16 kHz mono `asr-input.wav` (derived from `vocals.wav`) strictly in Chinese (`language="Chinese"`). Right after ASR deduplication, `backend/gender.py` runs `prithivMLmods/Common-Voice-Geneder-Detection` (Wav2Vec2-base, Apache-2.0) on CUDA over each utterance's isolated vocal slice in `asr-input.wav`, tagging every line with `gender` (`"male"` or `"female"`) and `gender_confidence`. Classify each utterance from its own audio and preserve the classifier label and confidence.
3. **Chinese → Vietnamese Translation**: the cloud LLM (`backend/cloud_translate.py`: film bible, ~80-line batches with one review pass, app-composed Hán-Việt names, per-line checks and repair) translates Chinese dialogue to concise spoken Vietnamese, preserving `start_ms`, `end_ms`, `zh`, `gender`, and `gender_confidence` untouched.
4. **Single-voice Vietnamese TTS (Stem 3)**: VieNeu v3 Turbo reads every line with one preset (`DUB_VOICE_ID`, default `hai-dang`), in consecutive batches in timeline order. `backend/tts_text.py` first cleans the text (ellipsis, quotes, question marks, one clause comma when the slot has room; `DUB_TTS_PREPARE=0` turns it off) and `manifest.json` records `voice_id` and the `speech` text read. The voice files of each voice live in `voice-<id>/` of the job, so a new voice never overwrites an earlier one. Gender stays in `translation.json` for the translation only. `Runtime::restart_with_voice` re-runs a finished job from the voice stage (describe is skipped when its file exists).
5. **Non-destructive 3-Stem Mix & Vocal-Only Ducking**:
   - Rust measures active dialogue RMS of Stem 2 (`vocals.wav`) over `[start_ms, end_ms]` and RMS-matches every TTS line in Stem 3 (`narration.pcm`, 48 kHz mono) to Stem 2's speech loudness (with peak protection).
   - Rust generates a smooth 48 kHz mono `f32le` gain envelope (`vocal-duck-env.pcm`): `1.0` (0 dB) during silence, smoothly ramping (30 ms attack, 200 ms release, bridging < 250 ms micro-gaps) to `0.15` (**-16.5 dB**, within -15 to -18 dB) whenever TTS speaks.
   - FFmpeg combines all 3 independent stems:
     - **Stem 1 (`backing.wav` — M&E)**: Kept at **0 dB** unity gain throughout; never ducked by speech; only gentle protective compression (`acompressor=threshold=0.316:ratio=1.6:attack=25:release=220:knee=4:makeup=1`) caps masking-level peaks (> -10 dBFS) by ~2–3 dB.
     - **Stem 2 (`vocals.wav` — Original Vocals)**: Multiplied (`amultiply`) by `vocal-duck-env.pcm` so original vocals stay at 0 dB between lines and dip to -16.5 dB during VN narration.
     - **Stem 3 (`narration.pcm` — VN TTS Vocals)**: Loudness-matched Vietnamese narration.
     - Summed via `amix=inputs=3:duration=longest:normalize=0,alimiter=limit=0.95:level=0,apad[mix]`, muxed with `-c:v copy`, and verified via full CUDA decode.
6. **Desktop UI & SQLite**: `assets/voices/catalog.json` tags all 25 voices with `gender`. SQLite `settings` stores `narrator_voice` (the older `voice`, `voice_male`, `voice_female` keys are ignored). `Cài đặt nâng cao` lets users browse, preview and select one voice; the result and history pages offer `Đổi giọng đọc`.

## Tích hợp phụ đề hỗ trợ dịch

Điều phối tùy chọn theo job trong Rust. Worker tách thoại chạy đọc phụ đề song song trên CPU trong cùng cây tiến trình được giám sát. Lưu kết quả theo job và đưa vào dịch sau bước hiệu chỉnh ASR. Mẫu cũ mặc định tắt. Hồ sơ kết quả giữ chứng cứ của từng sửa.

## Ưu tiên phụ đề

Ghép câu phụ đề ở bước ASR trước khi phân loại giọng. Đọc lại đoạn audio ngắn nếu thiếu bằng chứng. Phụ đề OCR gần trùng ASR giữ chữ ASR khi thiếu xác nhận cho thay thế đơn lẻ.

## Hồi quy Liễu Khê

Ưu tiên mục từ đã xác minh trong prompt, chuẩn hóa biến thể đầu ra ở đúng câu nguồn và đổi phiên bản checkpoint dịch.

## Hồi quy đoạn thím mắng Nhị Cẩu Tử

Cho phép mức 0,92 với ít nhất ba khung; riêng lệch chữ xưng hô yêu cầu cụm lặp tại câu khác. Kiểm tra lệch pha OCR khi nhãn giọng yếu.

## Rà nội dung Linh Hồ

Thêm xử lý cụm thành ngữ và cue ngắn có audio khớp; xuất mẫu với bản dịch đã hiệu đính bên cạnh đường dẫn QA.

## Rà Cóc Vàng

Đối chiếu bản chạy hiện tại với OCR theo thời gian. Áp dụng thuật ngữ chắc chắn trong mã chung và lưu bản hiệu đính riêng cho mẫu.

## Mô tả và kiểm thử phút 10–20

Tạo mô tả sau bước giọng và trước khi xuất MP4. Lưu vào trường tùy chọn của Job qua checkpoint và snapshot SQLite hiện có. GUI trình bày mô tả ở kết quả; lịch sử dùng popup riêng. Cắt chính xác hai video gốc thành mẫu 600 giây, chạy GPU nối tiếp, rà và xuất lại từ lời Việt hiệu đính.

Truyền profile từ GUI qua Job sang worker Translate, đưa lựa chọn vào khóa phục hồi của refine và dịch. So sánh hai chế độ trên năm đoạn mở đầu, tách hậu kiểm nhận dạng khỏi hậu kiểm dịch.

## Dịch bằng LLM cloud (T065)

`backend/cloud.py` là client chung (OpenAI/Anthropic, tự nhận diện, thử lại có backoff, khóa liên tiến trình giới hạn request đồng thời). `backend/cloud_translate.py` thay hẳn đường dịch cục bộ (Hy-MT2, Qwen2.5 và llama.cpp đã gỡ khỏi mã và bootstrap). Rust lưu cấu hình ở `settings.cloud_api` (`src/cloud.rs`), gọi `worker.py cloud-check` trước khi lưu và trước stage dịch; worker đọc key trực tiếp từ SQLite qua `DUB_SETTINGS_DB`.

