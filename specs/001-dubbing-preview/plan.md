# Implementation Plan — Thuyết minh thông minh phim Trung Quốc

## Summary

Rust Windows desktop application (`Phá Ngữ`) for Chinese-only film voice-over narration with automatic Male/Female speaker gender classification, dual Vietnamese narrator voices (one male, one female), and a Non-destructive 3-Stem Architecture with Vocal-Only Ducking.

## Technical Context

Windows x64 MSVC stable, eframe/egui with native file picker, SQLite (`rusqlite`), serde JSON, FFmpeg CUDA/NVENC, and Python CUDA model runners (BS-RoFormer, Qwen3-ASR and Qwen3-ForcedAligner, Wav2Vec2, VieNeu). Antigravity CLI handles Film Bible, Vision, translation and review. The default is `gemini-helium-medium` and two concurrent requests, configurable from one to four. GPU model runs are serial on the single physical GPU. Original videos and audio stay local. The translation service receives dialogue, project context and still images when Vision is active.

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

`backend/agy_client.py` gọi Antigravity CLI và dùng lại phiên `stream-json` đến ngưỡng 200.000 token ngữ cảnh. `backend/cloud_translate.py` chuẩn bị Film Bible, ảnh, dịch, soát và sửa. Rust lưu model cùng số luồng trong SQLite rồi gọi `worker.py cloud-check` để kiểm tra trước khi lưu hoặc chạy công việc cần dịch. CLI quản lý đăng nhập Google.

T129–T134 gom đoạn ASR theo độ dài trong cửa sổ hữu hạn, ưu tiên lõi hiệu năng cho worker âm thanh khi hệ điều hành phân biệt lớp lõi, chuẩn bị ảnh Vision trong lúc lập Bible và bổ sung kiểm tra nghĩa và vai. Cài đặt Antigravity và hộp khôi phục dùng chung kết quả kiểm tra CLI. QA ghi thời gian và tải phần cứng từng stage. Mốc đối chứng được cấp qua `DUB_QA_BASELINE`.

Ứng viên Windows chạy cùng trình dựng bộ cài với tag. Nhánh `release/v*` chạy nghiệm thu trên Windows runner và chụp thiết lập Antigravity với fixture tự tạo. Tag `v*` chạy lại kiểm cài, mở tới lời nhắc chuẩn bị, xác minh DLL app-local và gỡ trước bước đăng bản ổn định. Cài model và kiểm thử NVIDIA thuộc lượt GPU riêng.


## Quyết định thiết kế 2026-12-08 đến 2026-12-11

Lý do, số đo và hướng đã loại của từng mục nằm ở [research.md](research.md) (bảng "Sổ quyết định"); bằng chứng chạy ở [qa.md](qa.md). Mục này chỉ ghi thiết kế cuối cùng.

### Dịch cloud (`backend/cloud_translate.py`)

- **Thứ tự**: Film Bible một request không suy nghĩ; sau đó các khối khoảng 80 dòng, dịch tuần tự, mỗi khối thấy nguyên văn và bản dịch của mọi khối trước trong phần của nó (phim chia phần song song theo mục "Chia song song theo khối" bên dưới; `DUB_CLOUD_HISTORY=0` quay về chia khối song song không lịch sử); dịch, soát và sửa dòng dùng mức suy nghĩ `low`; số request cùng lúc toàn máy theo cài đặt (mặc định 8, tối đa 500 mỗi khóa; từ 2026-12-12, trước đó 3).
- **Request bị cắt** (`DUB_CLOUD_SPLIT_CUT`, mặc định bật): khi một request dùng hết ngân sách token cho suy nghĩ mà không trả dòng nào và khối có ít nhất 24 dòng, hỏi riêng từng nửa (nửa sau đọc nửa trước) thay vì hỏi lại y hệt. Ngân sách `max_tokens` = max(1200, 90 × số dòng) + 4096.
- **Thử nghiệm tắt mặc định, chỉ để so sánh**: `DUB_CLOUD_PART_MINUTES` (phần song song), `DUB_CLOUD_MAIN_REASONING` (mức suy nghĩ riêng cho lượt dịch chính), `DUB_CLOUD_BATCH_LINES` (cỡ lô), `DUB_CLOUD_TRACE` (ghi prompt và câu trả lời). Không đổi mặc định của chúng khi chưa hỏi Tuan.
- **Nhận vai người nói bằng khung hình video** (T093, `backend/vision_speakers.py`, bật mặc định từ 2026-12-14 khi có video nguồn; `DUB_CLOUD_VISION=0` để tắt): trước khi dịch, cắt 1 khung 768px ở giữa mỗi câu thoại (`src/media.rs` truyền `DUB_SUBTITLE_FFMPEG` và `DUB_CLOUD_VISION_VIDEO` cho stage `Translate`), gửi từng mảnh tối đa 24 dòng (+ 6 dòng ngữ cảnh) ở mức suy nghĩ mặc định `DUB_CLOUD_VISION_REASONING=none`, gắn gợi ý `[seen 甲>乙]` cho các nhãn chắc (`h`/`m`) vào lời nhắc dịch và lưu đệm theo khối trong `.cloud-vision.json`.
- **Nhật ký request** (T079, `backend/cloud.py`): mọi request cloud ghi một dòng vào `work/cloud-requests.jsonl`: giờ UTC+7, 4 ký tự cuối của key, slot, số request đang chạy, độ trễ, header, nội dung lỗi; bản mở rộng thêm loại request, khối, số dòng, token vào, token ra, token cache, token suy nghĩ, `finish_reason`, cờ bị cắt, số lần thử lại và nhãn lượt chạy (`DUB_CLOUD_LOG_LABEL`). Không có prompt hay key đầy đủ. `qa/cloud_400_report.py` tóm tắt và đánh dấu request chậm (dưới 40 % token/giây trung vị, hoặc trên 60 giây cho dưới 400 token). Dòng dịch chứa U+FFFD bị coi là lỗi và dịch lại.

### Phim dài (T073)

Từ 2026-12-13 (T085b, Tuan duyệt sau E6) phim mọi độ dài dịch theo nhóm khối (`plan_block_groups`): số nhóm = max(làm tròn(số khối / 3) giới hạn 2 đến 6, ⌈số dòng / `DUB_CLOUD_GROUP_MAX_LINES`⌉ (mặc định 800)), trần dòng thắng giới hạn request (nhóm thừa chờ khe request), mỗi nhóm đọc 40 dòng cuối của nhóm trước kèm bản nháp tiếng Việt (`DUB_CLOUD_PART_GROUPS=0` tắt). Cách cũ cho phim trên 60 phút (bật lại bằng `DUB_CLOUD_LONG_SEGMENTS=1`): cắt tại ranh giới khối sau mỗi 30 phút; phần cuối dưới 30 phút gộp vào phần trước nên mỗi phần dài 30 đến khoảng 63 phút. Các phần dịch song song trong giới hạn request, cùng một Film Bible dựng nhiều phần chỉ trả phần mới (`BIBLE_PRIOR`), mỗi phần có lịch sử riêng từ dòng đầu và 40 dòng cuối của phần trước ở dạng chỉ có tiếng Trung. Lịch sử mỗi request giới hạn bằng `history_from`: giữ 1.500 đến dưới 3.000 dòng gần nhất, đứng yên suốt 1.500 dòng để cache còn trúng; phim dưới 3.000 dòng không đổi. Chạy song song nhiều job (`DUB_GPU_PIPELINE=1`, mặc định tắt) chỉ giữ khóa GPU khi chạy bước dùng GPU.

### Điều phối và an toàn dữ liệu

- **Khóa cứng dọn file trung gian** (T075): `cleanup::LOCKED = true` là hằng số biên dịch; app và `qa` không xóa gì trong `work/`, không có biến môi trường hay cài đặt nào bật lại. Chỉ chủ dự án sửa hằng số này. Lý do: 22 job đã xong bị mất file trung gian ngoài ý muốn (`qa.md` T075). Bản phát hành cũng không dọn.
- **Tự chạy tiếp** (T078, `src/auto_resume.rs`): chỉ job `Failed` trong phiên đang mở; tối đa 3 lần mỗi bước, chờ 30 giây, 2 phút, 5 phút; không bao giờ chạy tiếp job người dùng đã tạm dừng, đóng cửa sổ hay rời trang lỗi; không chạy tiếp lỗi mà thử lại cũng vô ích (khóa bị từ chối, file đã mất); bấm Thử lại/Tiếp tục bằng tay thì đếm lại từ đầu.

### Giọng đọc và trộn âm

- **Giọng**: một preset cho mọi câu, mặc định Hải Đăng do Tuan chọn sau khi nghe 25 giọng; đổi giọng sau khi xuất chạy lại từ bước giọng đọc (T076, `tts-voice.md`). Phần 4 của Design ở trên mô tả luồng.
- **Trộn**: giọng Việt cân K-weighted từng câu, giọng gốc và M&E hạ theo đường bao tất định thích ứng (M&E ba dải), master khoảng -16 LUFS, true peak ≤ -1 dBTP sau AAC (T074, `mix.md`). Mô tả hạ cố định -16,5 dB ở Design trên là thiết kế cũ; `mix.md` là thiết kế hiện hành.

### Phát hành (T071)

Bộ cài mỏng (Inno Setup, khoảng 142 MB) cộng chuẩn bị lần đầu `pha-ngu-setup.exe` (Python bằng `uv venv --managed-python`, PyTorch cu128, model tải từ Hugging Face đúng revision đã ghim); dữ liệu ở `%LOCALAPPDATA%\PhaNgu\{work,runtime,models,tools}`; ký mã và tự cập nhật để sau, cập nhật thủ công trước; release theo tag `vX.Y.Z` qua `.github/workflows/release.yml`. Chi tiết và các hướng đã loại (một exe, bộ cài đầy đủ offline) ở [de-xuat-dong-goi.md](de-xuat-dong-goi.md).

Ứng dụng và chương trình chuẩn bị lần đầu cùng dùng `vcruntime140.dll` x64 đặt cạnh hai executable. Trình dựng lấy tệp từ thư mục Redist của Visual Studio và báo lỗi rõ nếu thiếu. Bộ cài vẫn chạy theo tài khoản hiện tại.

- **Dịch cloud, tên riêng và xưng hô (T082 đến T084)**: sau khi dựng Film Bible và sửa đồng âm, `run()` gọi `review_names` (một request `low`) để chốt các nhóm tên khác nhau một chữ, ghi `zh_corrected` và `name_variant_repairs`, rồi mới `finalize` với kho series. Prompt v16 xếp bậc trước khi viết cặp xưng hô; hậu kiểm thêm các mã xưng hô ngược vai vế. Trần request đồng thời 500 mỗi key ở backend và giao diện. Chi tiết, số đo và hướng bị loại ở `research.md`.

Lượt soát của mỗi khối có thêm luật `REVIEW_RULES` (mặc định bật từ 2026-12-13, T087, `DUB_CLOUD_REVIEW_RULES=0` để tắt; PROMPT v17): ngân sách `[≤N]` là giới hạn mềm, không bỏ điều kiện, phủ định, số, chủ ngữ, trạng từ mang nghĩa; không thêm họ hay danh xưng mà câu gốc không nói; giữ thuật ngữ chuẩn; không đổi dòng đã đúng. Khi request soát lỗi, khối giữ bản chưa soát và được đếm `review_errors`.
- **Chia song song theo khối (2026-12-12, T081):** phim dưới 60 phút được dịch thành nhóm khối liền nhau chạy song song, số nhóm = làm tròn(số khối / 3) kẹp 2 đến 6 và không vượt `max_concurrent`; mỗi nhóm có lịch sử riêng, khối đầu của nhóm sau đọc bản nháp tiếng Việt của 40 dòng cuối nhóm trước. `DUB_CLOUD_PART_GROUPS=0` tắt. Từ 2026-12-13 áp dụng cho mọi độ dài kèm trần 800 dòng (T085b). Xem `research.md`.

### Bằng chứng phụ đề và âm nền sau khi chuyển stem sang thư mục tạm (T109)

- Rust truyền `--subtitle-output` cho worker `Separate` để ghi `subtitles.json` trong thư mục job hoặc thư mục kiểm chứng tương ứng. `Asr` và `Translate` ưu tiên đường dẫn trong job, sau đó đọc bản OCR ở thư mục stem cũ nếu còn. `Asr` nhận chính xác đường dẫn `backing.wav` do `ensure_stems` trả về qua `DUB_BACKING_WAV`.
- Bộ lọc ASR dùng các câu đã ghép phụ đề làm mốc âm lượng. Với một cụm liên tiếp chưa có phụ đề, bộ lọc chỉ mở rộng vùng bỏ tiếng hát khi đủ câu và phần lớn các câu đều yếu, có âm nền lấn rõ. Phụ đề đã đối chiếu và lời nói có mức giọng nổi rõ kết thúc cụm.
- T110 bổ sung trường hợp ba mẩu ASR kéo dài ít nhất 8 giây cho cùng bộ lọc cụm. Khi câu ngắn từ thẻ OCR rõ trên một track thoại gặp một đoạn ASR mâu thuẫn, bộ ghép nghe lại đúng cửa sổ của thẻ. Giữ thẻ nếu lượt nghe lại khớp lời, giữ ranh giới câu và bỏ qua thẻ chứa chữ số trong nhánh nghe lại này.
- T110 bảo vệ cách viết xuất hiện trên ít nhất hai thẻ phụ đề đã xác nhận có nội dung khác nhau. Sửa đồng âm tự động và lượt gộp tên đều kiểm tra bằng chứng đó trước khi thay bằng cách viết vắng mặt ở phụ đề. Giữ quyền ưu tiên của mục người dùng khóa.

### Ảnh tham chiếu được người dùng xác nhận (T111)

- Vision chọn tối đa chín nhân vật có ảnh, ưu tiên ảnh đã được xác nhận trước ảnh tự chọn. Tên gắn với ảnh đã xác nhận được giữ trong hồ sơ của đoạn cắt dù không được gọi thành tiếng.
- Vision nhận từng ảnh đã xác nhận với tên nhân vật dưới dạng văn bản trong yêu cầu nhận diện. Ảnh tự chọn vẫn dùng bảng gộp. Bảng dùng phông hỗ trợ chữ Hán và tiếng Việt để tên khớp với danh sách nhân vật.

### Lời thoại đã xác nhận khi chạy lại (T112)

- Worker dịch đọc danh sách xác nhận tùy chọn từ `DUB_CONFIRMED_DIALOGUE`. Ghép mỗi dòng bằng câu nguồn và mốc bắt đầu lệch tối đa 750 ms. Dừng khi không tìm được đúng một dòng hoặc hai mục xác nhận cùng trỏ vào một dòng.
- Cặp người nói, người nghe và cách xưng hô theo lượt đi vào cả lời nhắc dịch lẫn lời nhắc hậu kiểm. Nếu có câu Việt được duyệt, worker giữ nguyên câu đó qua các lần sửa tự động. Thay đổi dữ liệu xác nhận làm mất hiệu lực bộ nhớ đệm của bản dịch cũ.
- Khâu ghép OCR gộp thẻ dài nhấp nháy có cùng câu đầy đủ, cách nhau tối đa 200 ms giữa các mẩu và chỉ có tiếng đệm khi nghe lại. Không gộp lượt có lời thoại đối chiếu.

### Dựng Film Bible riêng từ nguồn đã kiểm kê (T113)

- `qa/series_bible_scan.py` quét các khoảng trong danh sách đã duyệt và lưu cue theo thời gian tuyệt đối của video gốc. Khôi phục bằng JSON của các cửa sổ đã xong. `qa/series_bible_audio.py` dùng bộ phát hiện tiếng nói để chọn đoạn thiếu chữ; ASR chạy tuần tự trên GPU và đưa dòng trở về mốc nguồn.
- `qa/series_bible_collect.py` lấp các khoảng bằng dữ liệu đã lưu trước khi nhận OCR mới hoặc ASR kiểm tra, xuất danh sách khoảng còn trống. `qa/series_bible.py` phân tích từng đoạn độc lập song song. Cộng dồn theo thứ tự thời gian và giữ tệp ứng viên để kiểm tra tên, quan hệ và tóm tắt trước khi dùng cho Project chính.

## T114 — Toàn vẹn Project Bible

Rust và Python dùng chung khóa tệp bible.lock trên Windows. Mỗi lần ghi kiểm tra phiên bản, giữ bản trước, thay nguyên tử. Worker đọc lại dưới khóa khi hợp nhất. GUI từ chối ghi bản cũ. Lưu bằng chứng đồng âm theo phương án và tập, tương thích hồ sơ v2.

## T115–T117 — Đồng bộ, chất lượng và chi phí

Ghi yêu cầu đồng bộ bền vững trong job, lưu mã yêu cầu đã áp dụng cùng giao dịch với Project Bible. Thử lại sau xuất và qua CLI cục bộ. Theo dõi các chỉ số API theo công đoạn, tách số đo khỏi đơn giá do người dùng cung cấp. Kiểm tra xuyên tập dùng câu nguồn và đáp án cố định độc lập với model dịch.

## T118 — Cấu trúc module và kiểm thử

Tách điều phối Rust theo job, Project và cấu hình, tách chuẩn bị media khỏi xuất video, và tách ba trang Project theo nội dung. Backend tách kế hoạch dịch, checkpoint, kiểm tra câu, lưu Project Bible và ảnh tham chiếu. CI và máy phát triển dùng chung lệnh kiểm thử Windows.

## T119 — Cổng release cho mẫu T103

Chạy từ đầu qua Project với bản release. Đối chiếu OCR, lời dịch, vai nói và tệp xuất trên mẫu cắt. Kiểm tra SHA-256 của luồng hình, giải mã CPU và CUDA, đo độ lớn và đỉnh âm thanh sau AAC. Đồng bộ ngân sách lời dịch với thời điểm kết thúc video mà Rust đã đo bằng FFprobe. Lọc nhãn người nói và người nghe trùng nhau trước khi dùng cho dịch hoặc cập nhật ảnh tham chiếu.

## T120 — Che chữ Trung và ghi chữ Việt lên MP4, phương án triển khai

Dùng lời Việt và timeline từ bản dịch cuối. Với nguồn có chữ dính hình, xác định vùng chữ theo bằng chứng OCR nếu có đủ thông tin vị trí, ổn định vùng giữa các câu và kiểm tra sai lệch với mẫu dọc/ngang, chữ hai dòng hoặc đổi vị trí. Nếu thiếu bằng chứng, cho người dùng xác nhận vùng che từ khung mẫu trước khi xuất. Vùng phủ cố định đã đo là điểm chuẩn, cần thử vùng phủ chỉ trong khoảng có chữ gốc để giảm che hình ở quãng im.

Ghi ASS làm đầu vào nội bộ cho libass, vẽ nền đặc trước chữ Việt, mã hóa trong lần xuất cuối bằng NVDEC/H.264 NVENC và ghép AAC đã chuẩn hóa. Kiểm tra dấu Việt, xuống dòng, vùng che kín chữ gốc, đồng bộ thoại và hình/tiếng trước công bố MP4. Đo riêng thời gian mã hóa và chênh lệch Export so với đường stream copy trên cùng mẫu phim đã cắt.

Sau khi thử thực tế, hướng cho mẫu chữ Trung cố định là mask mềm theo hộp từng cue, giới hạn theo thời gian xuất hiện và giữ bitrate video gần nguồn khi mã hóa. Ưu tiên tái dùng tọa độ OCR và chỉ dò lại các biên thời gian cần làm rõ. Xem QA T120 về cue thiếu hộp và giới hạn xác minh chuyển câu.

Căn chữ Việt vào tâm vùng chữ Trung đã làm mờ. Mẫu có vùng chữ ổn định dùng vị trí Y=938 ở chiều cao 1080 px. Nguồn có vị trí thay đổi cần căn theo vùng đã xác định cho cue đó.

Thiết kế T120 đã triển khai bằng cờ `burn_subtitles` theo job. Giữ tọa độ chuẩn hóa ở `subtitles.json` (cue ảnh riêng khi còn ưu tiên track chữ cho dịch), tạo hai lớp ASS nội bộ từ tọa độ và bản dịch cuối, mã hóa sau khi đã chuẩn hóa AAC. Kiểm tra thành phẩm trước công bố. Tắt tùy chọn giữ đường stream copy sẵn có. Nếu OCR không tạo được bằng chứng ở bước tách âm, bước xuất thử đọc lại; nguồn không có hộp hợp lệ chỉ ghi chữ Việt theo timeline dịch.

## T121 — Thử tách nhánh hình và tiếng khi xuất phụ đề

Điều khiển thử bằng `DUB_PARALLEL_CAPTION_EXPORT=1`. Mã hóa hình trực tiếp từ video nguồn trong khi tạo AAC bằng bộ trộn hiện có. Chờ cả hai nhánh rồi ghép stream copy, kiểm tra timestamp và đầu-cuối trước khi công bố. Giữ đường tuần tự để so sánh và không thay lịch TTS.

## T122 — Tinh chỉnh thời gian mask trước khi xuất

Worker đọc vùng OCR ở các cửa sổ quanh biên, dùng dấu vết nét chữ để chốt khung bật và tắt. Lưu bằng chứng biên riêng, chỉ dùng cho mask hình. Giữ bản dịch, mốc Việt, dữ liệu OCR gốc và âm thanh. Kiểm mẫu T119 ở chế độ song song và rà các cửa sổ chuyển câu.

## T123 — Chồng cả dò biên và mã hóa hình với trộn âm

Trong chế độ thử song song, chuyển chuẩn bị vùng phụ đề vào cùng worker hình, giữ thứ tự dò biên → mã hóa. Worker âm dùng manifest TTS riêng. Chờ cả hai rồi ghép và kiểm tra trước khi công bố. Đường tuần tự giữ thứ tự hiện có.

## T124 — Bật mặc định lịch xuất phụ đề song song

Tuan duyệt đưa lịch T123 vào app. Khi bật xuất phụ đề Việt và job có thoại cùng stem, dò biên rồi mã hóa hình trong một worker, song song với trộn âm. `DUB_PARALLEL_CAPTION_EXPORT=0` chọn đường tuần tự để đối chiếu. Tùy chọn ghi phụ đề Việt trong GUI vẫn mặc định tắt.

## T125 — Kiểm FPS và phục hồi MP4 đã trộn

So FPS trung bình theo giá trị phân số, chấp nhận sai số tích lũy tối đa nửa khung trên thời lượng nguồn và đối chiếu số khung khi FFprobe có số liệu. Lệnh QA phục hồi giữ nguyên MP4 trộn tạm ở tên riêng, bật phụ đề trên job hiện có, kiểm tệp trộn và dùng lại AAC khi ghi phụ đề lên hình. Dùng cơ chế công bố nguyên tử và hoàn tất checkpoint của app.

## T126 — Bật sẵn phụ đề Việt và hậu kiểm bản dịch

Bật sẵn tùy chọn trên hai luồng tạo job GUI. Hậu kiểm bản dịch job đã phục hồi bằng dữ liệu lưu, đối chiếu cảnh báo với thoại gốc và ngữ cảnh. Sửa nguyên nhân hệ thống khi xác nhận lỗi nghiêm trọng.

## Thử hợp đồng đầu ra riêng cho lượt soát DeepSeek

Thử `DUB_CLOUD_STRICT_REVIEW=1` trên mẫu cắt T119, giữ chế độ hiện tại làm đối chứng. Hợp đồng soát nhận `OK` hoặc các dòng sửa có mã và nhãn vai. Phản hồi rỗng, sai cấu trúc hoặc bị cắt phải được phục hồi có giới hạn hoặc tính là lượt soát lỗi. Dùng chung ASR, OCR, Film Bible và nhãn Vision đã chốt. Giữ suy luận `low` và cỡ lô mục tiêu 80. Đo thời gian tường, token, lần phục hồi và lỗi nặng trước khi xét mặc định.

## Neo danh tính người nói theo lời tự giới thiệu

Kiểm tra sự nhất quán của vai trong Film Bible. Nếu lời tự giới thiệu tiếp ngay một lượt đáp ngôi thứ nhất, cho Vision dùng ảnh lượt đáp và phân biệt người theo ngoại hình trước khi app ghép tên. Cho phép dùng lại ảnh tham chiếu khi qua khoảng ngắt và cả hai phía có độ tin cậy cao. Ưu tiên ảnh người dùng đã xác nhận khi có. Hậu kiểm nhãn người nói với lời thoại và khung gốc. Kiểm thử hồi quy xuyên phim, chạy lại riêng bước Translate trên mẫu cắt T119 ở `low`, lô mục tiêu 80 và chế độ soát mặc định.

## Hậu kiểm tập 747–796

Đọc toàn bộ bản dịch lưu và xác nhận theo khung nguồn ở mốc nghi vấn. Bổ sung kiểm tra để giữ tình thái khả năng và gắn cảnh giới với đối tượng đứng ngay sau nó. Dùng phát ngôn ngôi thứ nhất sau câu báo một người tới để Vision phân biệt người vừa đến với người đang tường trình. Thử lại theo đoạn cắt riêng và giữ kết quả đã xuất của job gốc.

Xuất bản v2 theo luồng T112 bằng lời thoại đã đối chiếu làm đầu vào xác nhận, workspace kết xuất riêng và các stem đã có của job. Hậu kiểm trước khi tạo giọng Hải Đăng, giữ phụ đề Việt trên hình. Xác minh video mới và đối chiếu bản cũ trước khi công bố cạnh phim nguồn.

## Thử cho Vision và dịch chạy xen kẽ

`DUB_CLOUD_VISION_OVERLAP=1` thử lịch xen kẽ khi Vision bật và kế hoạch hiện tại có nhiều nhóm dịch. Một nhóm sẵn sàng khi các khối Vision giao với lời thoại, ngữ cảnh bản nháp, lời thoại sau khối và khoảng rà ngược của bước lọc nhãn đều trả kết quả. Nhóm đọc bản nhãn cố định cho phạm vi đó, rồi dịch tuần tự từng khối trong nhóm. Chia sẻ trần request của cùng một client. Checkpoint nhóm có khóa chứa cảnh nguồn và nhãn trong ngữ cảnh nhóm. Bản dịch cuối đợi tất cả Vision và dịch chạy thành công. Mặc định giữ lịch đợi Vision toàn mẫu trong lúc thử.

Trong cảnh nghi có mạo danh, Vision đọc các câu tranh chấp danh tính và lời hé lộ quanh khối. Dùng cả tiêu đề đang được nhận và người thực sự có mặt để xác định vai của lượt nói. Khi một người ra lệnh rồi nói sẽ đi, lời đáp ngay sau của cả nhóm hướng về người ra lệnh kể cả khi dùng danh hiệu mạo danh. Khi lời thoại xác nhận duy nhất danh tính của thi thể, lọc tên đó khỏi lượt nhân vật còn sống báo tin, dặn trông xác và lời đáp sát sau. Lời hứa xin lui sau khi xin lỗi tiền bối giữ lối xưng hô nhún nhường. Rà điều kiện và hệ quả qua hai thẻ liền nhau để giữ điều kiện rút gọn và câu nêu khả năng.

### T127 — Thư viện và màn hình theo dõi Project

- Dùng ảnh bìa JPEG 640×360 và thẻ cao vừa phải, bố cục 2–3 cột, một nút tạo mới, bộ lọc và menu thao tác theo Project. Giao diện kính tối dùng lớp màu bán trong, viền sáng và gradient. Nền tiến độ dùng mesh nhẹ và sóng chuyển động, có tùy chọn dừng hiệu ứng.
- Giữ điều hướng Project cho Process/Result. Bỏ trang tạo job riêng lẻ và luồng Start ngoài Project khỏi GUI. CLI QA tiếp tục hỗ trợ mẫu độc lập.
- Thêm dữ liệu ảnh bìa JPEG và dấu xóa logic trong SQLite. Đổi tên theo ID, xóa yêu cầu xác nhận và không đụng tệp. Giải mã ảnh và tìm khung từ MP4 ngoài luồng UI, không chiếm hàng đợi tiến độ.

### T128 — Sửa các luồng Project đã tái hiện

Giữ bản nháp cài đặt riêng bên GUI tới khi SQLite trả xác nhận. Khi mở lại Lịch sử, giữ điểm trở về. Dùng cùng kênh lỗi trên danh sách tập, kết quả và lịch sử; gắn tên nút biểu tượng qua AccessKit. Cảnh báo xóa nêu hậu quả đối với tập dở, đọc số tập từ SQLite khi mở xác nhận và giữ dữ liệu để tránh xóa nhầm. Kiểm thử Rust không cửa sổ cho các hợp đồng nhỏ. Windows UI Automation kiểm tra đường đi thực với dữ liệu giả, chạy được riêng với chế độ chụp ảnh.

### Sửa lỗi GUI sau T128

- **Chuyển Project có bản nháp Bible**: thêm `PendingBibleSave`, `PendingProjectTransition` (`LeaveToHub`, `OpenProject`, `CreateProject`), khóa `Đang lưu Bible…` khi đang ghi và banner `Thử lưu lại` / `Hủy chuyển` khi ghi lỗi. Không ghi đè bản nháp khi `Event::ProjectOpened` trả về cùng Project.
- **Khôi phục job lẻ cũ**: `Runtime::discover()` gọi `Store::adopt_legacy_jobs()` sau `import_checkpoints()` trong giao dịch `Immediate`, ghép `project_id IS NULL` vào Project `legacy` mà không đụng bản ghi `archived` khi không còn job mồ côi.
- **Đổi giọng, phụ đề & preflight cloud**: tách `Event::StartError { job_id, error }` / `Event::StartCancelled`, chạy `run_start_preflight()` ngoài vòng lặp worker với cờ hủy `AtomicBool` và `Runtime::start_prechecked()`. Chỉ đổi `active_project` sau khi `start_with_voice` thành công; giữ nguyên `burn_subtitles` theo job đã lưu khi `Resume`/`Revoice` và đặt lại `true` khi chọn MP4 mới hoặc chuyển Project.
- **Ràng buộc lỗi & thiết lập hệ thống**: gắn `ShellOrigin` cho `Event::ShellError`, chặn mở/tiếp tục/đổi giọng trên Project đã xóa qua `Runtime::project_is_visible()`, và tách `system_animations` khỏi `animate_override` để theo thiết lập Windows khi app đang mở.

### T129 — Antigravity và rà lại chất lượng trên mẫu

Mỗi lượt `stream-json` dùng cùng thời hạn cho ghi yêu cầu và đợi kết quả. Lượt dò model trước job thử một lần với thời hạn 60 giây cho phần gọi model. Log lượt thành công ghi thời gian thực thi CLI, thời gian chờ luồng và tổng thời gian. Giữ ngưỡng cắt phiên theo Constitution.

Bước ghép OCR/ASR bảo vệ chữ ngay sau số ở cue OCR ổn định, vì từ chỉ đơn vị ít gặp có thể vắng trong từ điển dùng để so ký tự. Prompt v42 và hậu kiểm xác định các trường hợp làm nhẹ lời khẳng định về khả năng. Nếu vẫn còn lỗi thuộc mẫu kiểm sau vòng sửa, dừng lô để người dùng có thể chạy lại.

Bộ cảnh đối chứng lưu chữ tiếng Trung đã đối chiếu trên ảnh, mốc và tiêu chí ngữ nghĩa trước khi sinh bản dịch. Hai model dùng cùng đoạn thoại, câu lân cận và profile. File chấm trộn A/B theo từng cảnh, file khóa lưu riêng. Ghi nhận lỗi nghĩa nặng, lỗi nhẹ, đạt hoặc chưa đủ căn cứ trước khi mở khóa. Đo toàn pipeline bằng bản sao mẫu cắt và lấy thời lượng stage từ checkpoint. Chỉ so hiệu quả riêng của batch hoặc worker khi đầu vào và điều kiện đo giống nhau.

### T130 — ASR theo độ dài đoạn thoại

Trong mỗi nhóm tối đa bốn lô, xếp đoạn VAD theo số mẫu audio để giảm phần đệm và chênh lệch thời gian sinh giữa các đoạn trong một lô. Giữ trần lô hiện hành, trọng số, chế độ nhận dạng và phạm vi căn mốc. Gắn kết quả với chỉ số đoạn VAD gốc và ghi theo thứ tự thời gian trước khi ghép phụ đề. Lượt nghe lại theo OCR chạy theo thứ tự của bộ ghép hiện hành.

## T131 — Chốt kiểm tra hiệu năng QA

CLI QA khởi động một tiến trình Python qua stdin/stdout riêng. Runtime gửi sự kiện đồng bộ trước và sau process_stage ở cả luồng job và verify_stage. Số giây dùng Instant của Rust. Lỗi phản hồi trả về qua nhánh lỗi hiện có trước khi vòng lặp tiến sang bước tiếp. GUI không tạo bộ đo. Dữ liệu nằm ngoài snapshot của job, lưu theo lượt. Xem [hướng dẫn](../../docs/phat-trien.md#đo-hiệu-năng-khi-qa-video).

Khi đo mẫu thật, kiểm tra nội dung độc lập với thời gian. Với mẫu lần này, T131 bổ sung v43 vào bước kiểm dịch hiện có để bắt cả biến thể bị động của câu đảo chiều chịu kiểm tra. Làm mới bản dịch theo version và kiểm lại toàn lượt trên cùng Project, không dùng lại checkpoint dịch v42.

### T132 — Đo sâu AGY

Đồng hồ đơn điệu trong worker ghi mốc theo yêu cầu và lần thử, tách probe bằng PID. Dùng cùng quy trình đo và chốt stage T131. Chỉ khi bật Vision, có video và chưa có tệp Bible mới cho một tác vụ cắt hình chạy cùng prepare_bible. Giữ bốn tiến trình cắt tối đa như cũ. Khi Bible lỗi, chặn lượt cắt còn trong hàng đợi và đợi các lệnh đang chạy kết thúc. Lỗi cắt phải truyền lại trước Vision.


## Graphify cục bộ cho repo Windows

Dùng `graphifyy` 0.9.133 trong venv riêng ở `.git/graphify/`. Hook đăng ký trong Git config cục bộ, lấy blob chính quy theo danh sách mã nguồn cho phép từ `HEAD` và dựng snapshot tạm. Chạy `extract --code-only` và `cluster-only --no-label --no-viz` với môi trường đã lọc và chặn kết nối mạng trong tiến trình Python. Xuất `graph.json`, `GRAPH_REPORT.md` và `snapshot.json` vào thư mục Git của worktree. Khóa theo worktree khi ghi lại graph. Cách kiểm tra và gỡ cài đặt ở [qa.md](qa.md#graphify-cục-bộ-cho-repo-windows).
## Khôi phục kết nối AGY (T133)

Worker kiểm tra trạng thái đăng nhập, liệt kê model và gửi một lượt dò ngắn. GUI chạy cài đặt và đăng nhập trên luồng nền có hủy, sau đó tự kiểm tra lại. Mã lỗi AGY được giữ qua worker để chính sách thử lại và hộp khôi phục dùng cùng một phân loại.

## Đo lại hiệu năng sau T133

Dùng cùng mẫu cắt và ảnh chụp dữ liệu Project như T132. Mỗi lượt tạo job, cơ sở dữ liệu, đầu ra và thư mục stem riêng. So khớp hash nguồn, OCR và ASR. Lấy mẫu từng luồng CPU logic bên cạnh các bộ đếm toàn máy và toàn card. Các dấu mốc monotonic tách nạp mô hình khỏi xử lý còn lại và tách thời gian ghi yêu cầu vào CLI khỏi chờ kết quả. Lọc lượt có tác vụ ngoài chạy nặng. Chốt dừng stage dùng mốc T132 B5. Chạy nền tuần tự với worker VM.

Thử ưu tiên lõi hiệu năng cho riêng worker Separate, ASR và Voice trên Windows hybrid sau các lượt chậm và đối chứng cô lập. Dùng EfficiencyClass của CPU Sets để nhận diện lõi, giữ giới hạn affinity từ tiến trình cha, chỉ đổi khi nhóm hiệu năng đủ ít nhất bốn luồng logic và ít nhất một nửa số luồng đang được cấp. Trên hệ một lớp, nhiều processor group hoặc khi API không đọc được, dùng lịch CPU mặc định. Cờ `DUB_PREFER_PERFORMANCE_CORES=0` dùng lịch mặc định để đối chứng với cùng đầu vào. [CPU Sets](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-system_cpu_set_information)

## T135 — Giảm token AGY khi hậu kiểm và sửa dòng

Giữ đủ lượt Vision, dịch và soát trên cùng đầu vào và Film Bible. Ứng viên dùng 40 dòng gần nhất cho review và fix, tương ứng độ dài đuôi dùng để nối nhóm hiện có. Lượt dịch chính giữ đầy đủ lịch sử theo nhóm. Lượt fix giữ toàn cảnh, chữ nguồn, bản Việt đang xét, vai và ghi chú lỗi. Phần yêu cầu sửa chỉ liệt kê mốc dòng và vấn đề khi cảnh đã chứa câu nguồn. Cô lập ứng viên qua cờ thử và chỉ chọn mặc định sau đo A/B và chấm mù đạt. Sổ đếm giữ số cộng dồn gần nhất từng trường mỗi phiên, ghi khoảng bao phủ khi trường quay lại sau một lượt thiếu và giữ giá trị chưa biết trong log.

## T136 — Bảo toàn câu và xử lý mix nóng

Khi chuỗi thẻ OCR ngắn không thể là thoại và ASR thu hẹp chỉ nghe âm đệm, giữ ảnh/chữ nguồn cùng ASR thô và bỏ riêng lời thuyết minh do OCR điền. Giữ bằng chứng cho các sửa ngữ nghĩa theo thẻ kề. Dùng lại WAV không thay đổi khi phục hồi job. Làm tròn giới hạn mẫu về gần nhất trước chốt độ dài cứng. Dùng lề peak thận trọng cho mix nóng và giữ QC sau AAC. Giải mã toàn phần riêng sau khi xuất và rà nội dung độc lập.

### Thử cô lập Goal, Skills và Swarm

Thử một clip khóa SHA với đúng nguồn, Bible và Vision đã lưu. Nhánh Goal dùng planner và reviewer AGY, app giới hạn lượt, chọn dữ liệu và ghép theo ID. Nhánh Swarm dùng hai phần cảnh có mốc không giao nhau và hai cue giáp ranh để đọc, một Bible chung, format ID/tab escape, reviewer và kiểm hợp đồng trước khi ghi bản cuối. Mọi ứng viên giữ cổng thời gian và quota, không có quyền shell tùy ý. Chỉ chấp nhận bản hoàn tất sau reviewer, giữ partial khi timeout, bế tắc hoặc xung đột. Với câu trải nhiều cue, hậu kiểm và sửa trên nhóm câu và đối chiếu các thuật ngữ đã có với nguồn. Không tích hợp phương án thử vào mặc định.
## Kế hoạch QA riêng cho Phần 01 Mang Siêu Thị Về Cổ Đại Xưng Bá

CLI QA có giới hạn dừng sau stage để đo và xác minh trước khi chạy tiếp. Chốt OCR/ASR của job thuộc Project, sao lưu Bible rồi tạo Bible dùng chung chỉ từ chữ. Script QA dùng ba thư mục kết quả và một phiên Helium Medium cho dịch và hậu kiểm mỗi nhánh, kiểm ID/coverage của TSV và lưu JSON nội bộ với mốc clip. TSV bàn giao cộng offset theo manifest để giữ mốc phim. Nhánh A dùng bộ gán Full Vision hiện có. Nhánh B đọc bản sao thư viện Project và chỉ ghi kết quả thử vào bản sao. Nhánh C đọc đúng bộ đầu vào chữ đã khóa.

Lượt đo lại Vision chọn lọc dùng checkpoint cục bộ của cùng clip. Ghi riêng chi phí đọc lại dấu vết cảnh, cụm mặt và vector giọng, chi phí gọi AGY mới và ảnh AGY xin thêm. Tính cả khâu chuẩn bị cục bộ ban đầu khi so với Full Vision từ đầu. Giữ cue thiếu bằng chứng không có nhãn và dịch tiếp qua cùng hợp đồng TSV sau khi qua cổng.

Phép thử D có thư mục riêng. Dịch giả gửi TSV có thêm cột cờ. Reviewer chữ dùng phiên riêng, toàn bộ câu nguồn và nháp theo cửa sổ chồng biên. Hợp cờ, mở tối đa một cue mỗi bên trong cùng lượt gần và hợp các khoảng chồng. Ghi dấu băm danh sách trước pha ảnh. Vision xem theo nhóm cue đã khóa. Hậu kiểm sửa và rà toàn bản theo thứ tự cue, kiểm mốc và ID trước khi khóa màn chấm mù.

E Windows dùng qa/autonomous_project_trial.py với --no-server --dangerously-skip-permissions cho riêng phiên, không truyền cấu hình giới hạn hay sandbox. Workspace tạm chứa nguồn và skill, là thư mục bắt đầu. Không tái dùng launcher lưu trong hồ sơ cũ. Watcher ghi sự kiện, bỏ nội dung suy luận, đếm thao tác theo chữ ký và ID, dừng lần thứ năm, khi có tệp STOP tại thư mục hồ sơ lượt hoặc đến 347,51 giây (125% tổng pha A đã khóa). Giữ kiểm model, phiên, quota, telemetry và hợp đồng TSV. Dừng riêng cây tiến trình đã mở. Không cấp kho chuẩn hay đường dẫn kho cho agent. Tách kho khỏi tài khoản chạy nếu cần cách ly thực sự.

## Bảng chuẩn Codex

1. Dùng một kho riêng cố định, ngoài thư mục bên dịch được phép đọc. Cấm đưa kho, nội dung, gói chấm và ghi chú nguồn vào prompt dịch, Bible hay thư mục chia sẻ. Điều phối tự kiểm quyền đọc và nhật ký điểm đã khóa trước khi phát. Công cụ không cấp ACL, không phát hiện người đã xem ứng viên, không nhận biết điểm cũ trước khi có sổ phát.
2. Người độc lập đọc nguồn chữ trước ứng viên, tạo JSON UTF-8 gồm `meta` và `rows`. Xem fixture `qa/test_codex_blind.py`. Meta gồm project, source (mã phần ổn định), segment, version dạng chuỗi, origin independent, start_ms/end_ms của đoạn nửa mở, offset_ms cộng vào cue tương đối và source_sha256 của chính bytes lines.json. ID từ 1 theo thứ tự, start_ms/end_ms tuyệt đối, zh và asr sao từ nguồn. Điền FIELDS của qa/codex_blind.py, dùng — khi không áp dụng, chưa xác định khi thiếu nguồn, partial kèm unknown chỉ chi tiết tranh chấp, unknown toàn dòng khi không có chứng cứ. Không sao chép ứng viên hay phán quyết.
3. Chạy `python qa/codex_blind.py lock VAULT lines.json draft.json`. Ghim mã SHA-256 tên tệp trả về trong sổ điều phối riêng trước khi nhận ứng viên. Dùng lại khóa nguyên vẹn, đoạn mới chỉ thêm khoảng chưa có, không đổi source hoặc kho để lách. Bảng hồi cứu ghi retrospective. SHA-256 xác nhận nguồn chữ, không chứng nhận tệp phim.
4. Sau khi đóng băng bản mới, điều phối chuẩn hóa JSON từ đầu ra và manifest gốc của chính lượt đó. Meta như trên, từng dòng có id, start_ms, end_ms, zh, speaker, listener, vi. Không lấy mốc/ID từ đáp án để điền lỗ hổng. Kiểm nội dung các trường chữ không lộ mã. Chạy `python qa/codex_blind.py packet REFERENCE SHA256 lines.json candidate.json packet.json`. Giữ biên nhận riêng. Chỉ giao packet.json cho verifier mới trong môi trường chỉ đọc gói này. Không dùng --blind cũ, không xem ảnh, nghe hay gọi Vision. Đối chiếu ý liền mạch, vai và sắc thái, chấp nhận tương đương ngoài ví dụ. Khóa điểm theo cue trước mở mã. Không chấm lại đối chứng, không coi chưa xác định là đạt.

## Rà lượt thoại ngày 26/12

Dùng cùng quy tắc ngắn cho system dịch, hậu kiểm và AGENTS.md. Gợi ý kiểm danh xưng và câu đáp, chỉ nhận đổi nhãn có bằng chứng bổ trợ. Thử riêng hai workspace chữ. Giữ nguyên điểm cũ, chỉ phát thay đổi mới.

Khóa checkpoint đã chứa system. Đổi quy tắc làm thay khóa dịch. Khi chỉ đổi nhãn hoặc dấu, xét lời hỏi có người nghe xác định, nhóm thẻ liên tục được đề nghị sửa và neo người đáp phía sau trên nhãn nháp. Không lấy nhãn mới làm bằng chứng vòng quanh. Giữ các kiểm tra nguồn, giọng, hình và xác nhận tay. Không gọi thêm phiên trong app.

### Phiên tự chủ một nhiệm vụ

Backend AgyClient.run_autonomous_task và E run_agent dùng chung agy_autonomous.run_task với workspace mới do bên gọi cấp. Cấm ghi đè nhiệm vụ, ghi một lần trước Popen, stdin DEVNULL, -p văn bản, stdout stream-json. Giữ model bên gọi và mặc định Helium Medium. GUI mặc định chọn E cho job mới. Chat nhiều lượt được chọn tường minh hoặc dùng cho job cũ thiếu cấu hình phiên. Quyền phiên đầy đủ chỉ áp dụng cho nhiệm vụ tự chủ được duyệt.

Rust lưu CloudSettings trong Job.translation_settings, kiểm model của job khi tiếp tục, đưa DUB_TRANSLATION_MODE, model và giới hạn luồng vào Translate. cloud_translate.run chọn nhánh E trước mọi chat tạo Bible. autonomous_translate.translate_sections chia tuần tự, ghi hồ sơ theo lần thử, dùng lại đoạn xác minh được theo hash, chuyển tám dòng trước và tóm tắt nếu có. Đầu ra đi qua bước giữ mạch và ghi translation.json hiện hữu. Phiên chat cũ có khóa hay cách chia nhóm không tương thích dừng trước ghi đè checkpoint.

QA Translate với nguồn khóa dùng prepare-locked tạo job từ Project qua create_in_project, sau đó nhập nguồn vào checkpoint mới và dùng translate-locked với start_prechecked. Giữ nguyên cấu hình chụp từ app, chỉ cho phép bản sao có dấu QA, theo dõi tới Translate rồi dừng.

## Audit 29

Dựng GUI và qa.exe từ Git, tạo hai tập giả và lưu model trong SQLite của Project riêng. Khóa manifest bên ngoài job, kiểm trước khi mở runtime và kiểm lại đầu vào trong backend. Chỉ chạy Translate, yêu cầu dừng ở Voice và có biên nhận đồng bộ. Đo từng pha và toàn lượt bằng telemetry, giữ cả lỗi. Chỉ tích hợp khi cổng kiểm từ checkout sạch, đối chiếu gói và rà độc lập đạt. [Lệnh chạy](../../docs/phat-trien.md#cổng-qa-e-từ-git-trên-windows).

### Tích lũy Film Bible
Rust cấp notes từ Project của job. Backend đóng gói hồ sơ và toàn bộ nguồn job, kiểm bản cập nhật cuối rồi chuyển hồ sơ có hiệu lực sang job kế tiếp. Rust kiểm liên tục sau Translate rồi phát lại project-sync.json dưới khóa ghi. Giữ đường retry cuối job. Chỉ nhận dữ liệu E theo hợp đồng mới, giữ nguyên QA khóa và chat.

Khi restart Translate, chỉ khôi phục prior khi mã commit dành trước, biên nhận, Project, job và hash snapshot còn khớp. Lần retry so policy hiện hành và giữ strict_lock khi có thay đổi. Khi bản ghi Project bị sửa, dùng lại dữ liệu mới và bỏ đề xuất chuyển biến phụ thuộc cặp cũ.

## AGY tự quyết quy trình dịch

Tách E thường khỏi chuẩn hóa tên, giới hạn khối và hậu sửa câu của chat. Dùng một workspace, một lần gọi CLI, truyền nguồn, ảnh nếu bật, Bible, xác nhận và quy tắc. Kiểm TSV và Bible cuối trước ghi, giữ checkpoint và đồng bộ theo Project. Tách đường QA đã khóa và phát lại biên bản cũ. Kiểm cả phiên giả qua CLI và dữ liệu tổng hợp.

## Vai trò biên dịch phim trong E

Đưa vai trò vào đầu task của E thường, bao gồm trong khóa checkpoint. Kiểm thử độc lập với Vision bật và tắt. Chạy hai nhánh Helium Medium và High trong bản sao riêng, mỗi nhánh kế thừa hồ sơ từ 01 sang 02.

Dùng hàng dịch cuối và mốc nguồn khi kiểm quan hệ, cả khi đồng bộ lại. Kiểm offline từ tệp nguyên vẹn, tách số đo trước và sau sửa, không gọi lại AGY.

Đối chiếu trạng thái chưa xác minh khi phát lại. Không đưa tên chỉ dựa trên ảnh vào quan hệ chính thức. Giữ hai ô rỗng cùng chiều nếu chưa có lời đáp.

Đối chiếu SHA và kiểm lại tệp đã ghi trước khi đồng bộ offline. Mọi thay đổi sau thử nghiệm được kiểm riêng, không thay điểm đã khóa.

## QA Helium High 4×4

Lưu quy trình đã dùng trong qa/grid4_trial.py. Tạo thư mục mới ngoài Project, kiểm SQLite, job, Bible và manifest trước khi ghép ảnh. Dùng đúng prompt hai lượt đã thử. Đo riêng chuẩn bị, dịch và tổng. Không thay luồng GUI.

## Mặc định E 4×4 cho job mới

Rust lưu cờ grid4_translation theo job, thiếu cờ dùng đường cũ. Python dùng chung bộ ghép và prompt QA. Đặt checkpoint riêng theo nguồn, ảnh, nhiệm vụ và model. Bỏ qua đồng bộ Bible.

## Cố định phụ đề Việt khi xuất phim

Thay quyết định tùy chọn T120/T126. GUI, CLI dùng cùng hàm tạo job. Phim đầy đủ dùng OCR định vị chữ và mã hóa phụ đề dù không ưu tiên OCR cho ASR. Preview giữ phạm vi cũ. Kiểm thử job Project, job độc lập, snapshot cũ và giao diện sẵn sàng.

## Video độc lập từ 27/12/2026

Dùng luồng tạo job theo tệp cho GUI và CLI. Lịch sử đọc toàn bộ job. Bỏ truy cập kho hồ sơ, ảnh chân dung, lệnh đồng bộ và các nhánh phụ thuộc. Khi phải dịch lại, E dùng hợp đồng 4×4. Giữ đầu ra đã qua bước dịch.

## E tự biên tập A + B + C từ 28/12/2026

Dùng prompt đã thử trên ba phần Linh Hồ, đối chiếu bằng SHA-256. E gọi AGY một lần, kiểm nguồn và bản cuối rồi lưu checkpoint riêng. Bỏ phụ thuộc nhật ký phiên con. Kiểm offline cả khi tắt Vision, model khác, xác nhận tay, STOP, cache và Chat. Giữ nguyên dữ liệu cũ.

## Giao diện dịch và phát hành 0.5.0 · 28/12/2026

Worker gửi cấu hình cục bộ lúc mở app và sau khi lưu. Màn hình chọn dùng cấu hình đã lưu, hộp thoại dùng bản đang chỉnh. Kiểm giao diện hai chế độ bằng dữ liệu mẫu, đồng bộ ảnh, README, trang tải và CHANGELOG. Đóng gói theo release/README.md và kiểm tệp phát hành.
