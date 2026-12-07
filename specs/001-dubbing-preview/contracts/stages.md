# Stage contract

Rust launches Python with `-u backend/worker.py separate|asr|translate|tts --input PATH --output PATH`.

- **Separate**: Consumes stereo `original.wav`, writes Stem 1 (`backing.wav` — M&E) to `--output` and Stem 2 (`vocals.wav` — Original Vocals) to `--vocals-output`.
- **ASR + Gender**: Consumes 16 kHz mono PCM WAV (`asr-input.wav`, derived from `vocals.wav`) and produces `asr.json` in Chinese. Silero VAD runs in overlapping windows. Qwen3-ASR 1.7B transcribes without text hints. Qwen3-ForcedAligner 0.6B timestamps are bounded by the corresponding VAD chunk. Punctuation and time gaps split utterances before fusion and CUDA Wav2Vec2 gender classification. When `DUB_SUBTITLE_EVIDENCE` is provided, `subtitle_timeline.fuse()` merges verified subtitles (normalizing Arabic/Chinese numerals and expanding digits to Mandarin syllables for phonetic alignment, transferring ASR punctuation onto `zh_punctuated` while keeping raw `zh`, dropping overlapping ASR echoes and pure sound effects, and clamping non-overlapping spans). When `DUB_BACKING_WAV` (or sibling `backing.wav`) is present, `filter_non_speech_and_singing()` compares per-turn `backing.wav` vs `vocals.wav` RMS to drop unsubtitled quiet background singing/bleed while keeping foreground speech. Store the original label and score in `gender` and `gender_confidence`.
- **Translate**: Consumes `asr.json` and produces `translation.json`. Qwen2.5-14B builds a Chinese/English film bible (Chinese proper names, no Vietnamese glosses, near-homophone deduplication) from bounded transcript chunks, with optional `DUB_SOURCE_TITLE` when the job enables filename context, and runs ASR- and Bible-variant-aware homophone/typo proofreading (`refine-v8`, tone-insensitive homophone + canonical Bible near-homophone + Arabic/Chinese digit + ASR-corroborated single-char + `他↔她↔它` checks while protecting established recurring terms). Store accepted substitutions in `zh_corrected` alongside raw `zh` and `zh_punctuated`. Hy-MT2 7B Q8 translates 2–3-line same-gender clause groups sequentially within each scene and in parallel across independent scenes (`dialogue-v21`), preserving exact timestamps, raw `zh`, gender and confidence.
- **TTS**: Consumes `translation.json` and writes Stem 3 per-line WAVs + `manifest.json` to its output directory. Uses `DUB_MALE_VOICE_ID` (default `hai-dang`) for `gender == "male"` and `DUB_FEMALE_VOICE_ID` (default `truc-ly`) for `gender == "female"`. Falls back to `DUB_VOICE_ID` / male voice for legacy lines without `gender`.
- **Export (3-Stem Vocal-Only Ducking)**: Rust reads Stem 1 (`backing.wav`), Stem 2 (`vocals.wav`), and Stem 3 WAVs (`voice/manifest.json`), RMS-matches Stem 3 to Stem 2 dialogue loudness into `narration.pcm`, generates smooth Vocal-Only Ducking envelope `vocal-duck-env.pcm` (`0 dB` silence, `-16.5 dB` during TTS), and mixes all 3 stems in FFmpeg with Stem 1 (M&E) at `0 dB` (gentle 2–3 dB peak protection only above -10 dBFS).

Each stdout progress message is newline-delimited JSON with `progress` (0–1) and `message`. A nonzero exit is an incomplete stage. Rust captures child logs and persists checkpoints.

Performance overrides: `DUB_SEPARATOR_BATCH` (1–8, default 2), `DUB_ASR_BATCH` (1–32, default 16), `DUB_TRANSLATE_SLOTS` (1–8, default 4), `DUB_TTS_BATCH` (1–32, default 8).

## Dữ liệu phụ đề tùy chọn

Separate có thể tạo `subtitles.json` gồm `kind` và `cues` có `start_ms`, `end_ms`, `text`, `samples`, `confidence`. Với video chỉ có phụ đề đóng sẵn (`kind="ocr"`), pipeline OCR chạy CPU 5 bước trong lúc tách thoại: (1) lấy mẫu 3 fps nguyên độ phân giải và phát hiện khung thay đổi vùng phụ đề bằng mặt nạ chữ sáng có viền tối (fallback edge-diff); (2) phát hiện full-frame KHÔNG crop trước (`use_cls=False`), lọc tọa độ tâm theo hướng khung hình (`cy/H ∈ [0.80, 1.00]` cho ngang, `[0.55, 0.96]` cho dọc) trước khi crop nguyên độ phân giải cho `PP-OCRv6_small_rec` và tự kiểm chứng bằng `PP-OCRv5_server_det` + `PP-OCRv5_server_rec` khi `confidence < 0.96` (hoặc toàn bộ khung nếu `DUB_OCR_MODE=server`); (3) lọc `score >= 0.65`, ghép dòng trên→dưới, trái→phải; (4) bỏ khoảng trắng thừa, chuẩn hóa Phồn→Giản qua OpenCC `t2s` và sửa `I/l→1` sát chữ số; (5) gộp liên tiếp theo thời gian và xuất `subtitles.json`. Trạng thái thiếu dữ liệu giữ luồng ASR thông thường. Khóa checkpoint dịch gồm dấu vết phụ đề dùng cho lượt dịch.

## Ưu tiên phụ đề

`asr.json` chứa câu thoại đã ghép trước phân loại. Câu lấy từ phụ đề ghi `subtitle_primary` và các đoạn ASR liên quan. Translate và Voice tiếp tục kiểm tra tính liên tục từ đầu ra ASR.

## Describe

Đọc `translation.json` đầy đủ, dùng Qwen local và ghi nguyên tử `description.json` gồm chuỗi `description`. Rust xác thực trước khi chuyển sang Export. Tạm dừng giữ các bước đã hoàn tất, mô tả được lưu trong Job trước khi xuất video.

Translate nhận DUB_TRANSLATION_PROFILE (auto hoặc historical). Job cũ đọc mặc định auto. Historical tách cache refine và dịch. ASR lưu thêm asr.raw.json gồm các lượt nhận dạng đã căn thời gian ngay trước khi ghép phụ đề, lọc và phân loại giới tính. Danh sách rỗng khi VAD không có đoạn thoại. Khi hậu kiểm một job cũ thiếu tệp này, subtitle_asr chỉ là các mảnh liên kết với phụ đề.
