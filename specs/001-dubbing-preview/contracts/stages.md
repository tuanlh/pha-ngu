# Stage contract

Rust launches Python with `-u backend/worker.py separate|asr|translate|tts --input PATH --output PATH`.

- **Separate**: Consumes stereo `original.wav`, writes Stem 1 (`backing.wav` — M&E) to `--output` and Stem 2 (`vocals.wav` — Original Vocals) to `--vocals-output`.
- **ASR + Gender**: Consumes 16 kHz mono PCM WAV (`asr-input.wav`, derived from `vocals.wav`) and produces `asr.json` in Chinese. Silero VAD runs in overlapping windows. Qwen3-ASR 1.7B transcribes without text hints. Qwen3-ForcedAligner 0.6B timestamps are bounded by the corresponding VAD chunk. Punctuation and time gaps split utterances before fusion and CUDA Wav2Vec2 gender classification. When `DUB_SUBTITLE_EVIDENCE` is provided, `subtitle_timeline.fuse()` merges verified subtitles (normalizing Arabic/Chinese numerals and expanding digits to Mandarin syllables for phonetic alignment, transferring ASR punctuation onto `zh_punctuated` while keeping raw `zh`, dropping overlapping ASR echoes and pure sound effects, and clamping non-overlapping spans). When at least 20 steady OCR cards exist and 75 % of them agree with the speech (a dialogue track), a clear card is also kept if the recognizer misheard it, or if nothing was recognized under it and an audio-only decode of its span returns speech; it is not taken on the track's word when other speech runs under it, when it is mostly digits, or when it stays on screen longer than 2 s + 0.35 s per character. When `DUB_BACKING_WAV` (or sibling `backing.wav`) is present, `filter_non_speech_and_singing()` compares per-turn `backing.wav` vs `vocals.wav` RMS to drop unsubtitled quiet background singing/bleed while keeping foreground speech. Store the original label and score in `gender` and `gender_confidence`.
- **Translate**: Consumes `asr.json` and produces `translation.json` on the configured cloud LLM (`backend/cloud_translate.py`). One request builds the film bible for the whole transcript (summary, characters, glossary, address pairs, OCR/ASR fixes, genre; the app composes Hán-Việt names and applies the genre profile), optional `DUB_SOURCE_TITLE` when the job enables filename context. Lines are translated in batches of about 80 cut at scene gaps (never inside a sentence split over cards), each followed by one review pass (`DUB_CLOUD_REVIEW=0` turns it off; `DUB_CLOUD_REASONING` none|low|medium|high, default low for translate and review only), at most `max_concurrent` requests machine-wide; each line is checked (empty, Chinese, Pinyin, foreign words, dropped negation, quantities, length, repetition) and repaired. Rows keep exact timestamps, raw `zh`, gender and confidence, and add `vi` and `speaker_guess`. Batches are checkpointed in `translation.json.cloud-checkpoint.json`.
- **TTS**: Consumes `translation.json` and writes Stem 3 per-line WAVs + `manifest.json` to its output directory. Reads every line with the one voice `DUB_VOICE_ID` (default `hai-dang`); `gender` is not used. Entries add `voice_id` and `speech` (the prepared text). A new voice or a change of text preparation starts the checkpoint over.
- **Export (3-Stem Ducking Mix)**: Rust reads Stem 1 (`backing.wav`), Stem 2 (`vocals.wav`), and Stem 3 WAVs (`voice/manifest.json`). It levels each TTS line to about -18 LUFS (K-weighted) into `narration.pcm`, builds deterministic ducking envelopes (`env-ov-*.pcm`, `env-me-*.pcm`) that cut the original voice and a three-band M&E adaptively so narration sits about 12 to 18 LU above them, then masters to about -16 LUFS with a 192 kHz true-peak limiter and checks the encoded file (loudness band, true peak ≤ -1 dBTP). Writes `mix-report.json`. Details in `mix.md`.

Each stdout progress message is newline-delimited JSON with `progress` (0–1) and `message`. A nonzero exit is an incomplete stage. Rust captures child logs and persists checkpoints.

Performance overrides: `DUB_SEPARATOR_BATCH` (1–8, default 2), `DUB_ASR_BATCH` (1–32, default 16), `DUB_TTS_BATCH` (1–32, default 8).

## Dữ liệu phụ đề tùy chọn

Separate có thể tạo `subtitles.json` gồm `kind` và `cues` có `start_ms`, `end_ms`, `text`, `samples`, `confidence`. Với video chỉ có phụ đề đóng sẵn (`kind="ocr"`), pipeline OCR chạy CPU 5 bước trong lúc tách thoại: (1) lấy mẫu 3 fps nguyên độ phân giải và phát hiện khung thay đổi vùng phụ đề bằng mặt nạ chữ sáng có viền tối (fallback edge-diff); (2) phát hiện full-frame KHÔNG crop trước (`use_cls=False`), lọc tọa độ tâm theo hướng khung hình (`cy/H ∈ [0.80, 1.00]` cho ngang, `[0.55, 0.96]` cho dọc) trước khi crop nguyên độ phân giải cho `PP-OCRv6_small_rec` và tự kiểm chứng bằng `PP-OCRv5_server_det` + `PP-OCRv5_server_rec` khi `confidence < 0.96` (hoặc toàn bộ khung nếu `DUB_OCR_MODE=server`); (3) lọc `score >= 0.65`, ghép dòng trên→dưới, trái→phải; (4) bỏ khoảng trắng thừa, chuẩn hóa Phồn→Giản qua OpenCC `t2s` và sửa `I/l→1` sát chữ số; (5) gộp liên tiếp theo thời gian và xuất `subtitles.json`. Trạng thái thiếu dữ liệu giữ luồng ASR thông thường. Khóa checkpoint dịch gồm dấu vết phụ đề dùng cho lượt dịch.

## Ưu tiên phụ đề

`asr.json` chứa câu thoại đã ghép trước phân loại. Câu lấy từ phụ đề ghi `subtitle_primary` và các đoạn ASR liên quan. Translate và Voice tiếp tục kiểm tra tính liên tục từ đầu ra ASR.

## Describe

Đọc `translation.json` đầy đủ, dùng Qwen local và ghi nguyên tử `description.json` gồm chuỗi `description`. Rust xác thực trước khi chuyển sang Export. Tạm dừng giữ các bước đã hoàn tất, mô tả được lưu trong Job trước khi xuất video.

Translate nhận DUB_TRANSLATION_PROFILE (auto hoặc historical). Job cũ đọc mặc định auto. Historical tách cache refine và dịch. ASR lưu thêm asr.raw.json gồm các lượt nhận dạng đã căn thời gian ngay trước khi ghép phụ đề, lọc và phân loại giới tính. Danh sách rỗng khi VAD không có đoạn thoại. Khi hậu kiểm một job cũ thiếu tệp này, subtitle_asr chỉ là các mảnh liên kết với phụ đề.

## E Windows tự chủ

Phiên dùng quyền tài khoản hiện tại. Nơi tạo nháp tùy agent. Chỉ nhận out/final.tsv đủ sáu cột ID, đầu ms, cuối ms, người nói, người nghe và câu Việt, đủ 337 ID theo thứ tự và đúng mốc sau khi phiên báo thành công. Dừng hoặc lỗi giữ hồ sơ partial.

## Rà lượt thoại ngày 26/12

Workspace AGY có AGENTS.md. Phiên văn bản app giữ hợp đồng hiện có. Trong thử nghiệm chỉ nhận đề xuất có ID hợp lệ, vai, lời và lý do, yêu cầu chứng cứ công cụ native khi thử reviewer.

Đề xuất thử là OK hoặc từng dòng gồm ID, vai nói, vai nghe, lời Việt và căn cứ, phân tách tab. Giữ self.tsv, peer.tsv, edit.tsv và decisions.txt riêng. SUCCESS một mình không đủ. Kiểm đọc AGENTS.md và với native cần đúng một invoke_subagent hoàn thành, ID phiên con khác và URI log. Đối chiếu transcript và nội dung tệp trước khi kết luận.

### Hợp đồng tự chủ một nhiệm vụ

Phần dưới mô tả giao thức cũ và QA khóa. Job E thường hiện dùng [hợp đồng mục tiêu](#agy-tự-quyết-quy-trình-dịch).

Một thư mục phiên mới với AGENTS.md và TASK.md UTF-8, -p yêu cầu đọc cả hai bằng read_file, không --input-format. Bắt buộc init đúng model, cwd và phiên, sự kiện đọc DONE đúng đường dẫn, result thành công và thoát mã 0. STOP, timeout, gọi lặp lần năm hoặc lỗi kết thúc lượt, giữ bằng chứng và không tự thử lại. Giữ events.jsonl, stderr.log, process.json và goal.json chứa prompt ngắn và task. Hợp đồng TSV và hồ sơ tài nguyên E giữ nguyên.

Chế độ job mới mặc định autonomous, có thể chọn chat trong cấu hình. Job cũ thiếu translation_settings dùng chat. Thư mục autonomous dưới job có STOP và checkpoint riêng theo đoạn, không dùng tệp checkpoint chat. Mỗi workspace nhận Bible.json, thoại.tsv, context.tsv, confirmed.json, skill, ảnh khi bật và hai tệp hướng dẫn. Bắt buộc đọc nháp out/draft.tsv, có out/review.txt và out/final.tsv đúng sáu cột. summary.txt nếu có chỉ dùng cho mạch và ghi nhớ, không thay khóa tên. Mọi lần thử lại do tiếp tục tạo workspace mới cho đoạn thiếu. Hủy worker qua cây tiến trình Windows hiện có.

Riêng QA nguồn khóa, qa-input.json ràng buộc Project, job, SHA nguồn, Bible, ngữ cảnh, từng ảnh và các dòng có mốc theo clip. Chỉ cấp ngữ cảnh trước làm dữ liệu nối. Thiếu ảnh hoặc lệch dữ liệu phải dừng trước yêu cầu dịch. Không nhập bản dịch ứng viên vào job.

Biên nhận AGY Windows chấp nhận hai dạng đường dẫn cùng vị trí có hoặc không tiền tố mở rộng nếu samefile xác nhận. Vẫn yêu cầu read_file DONE thuộc phiên khởi tạo. Không thay đổi đường chat.

## Audit 29

prepare-locked và translate-locked cần DUB_WORK_DIR riêng, DUB_PYTHON và DUB_QA_MODEL. translate-locked kiểm SHA-256 của qa-input.json qua DUB_QA_SHA256, liên kết job với snapshot SQLite, Project, tập trước, nguồn, mốc, Bible, TSV nối, khung và CLI. Chỉ nhánh offline đã kiểm cả wrapper lẫn payload mới dùng CLI giả thay biên nhận preflight thật. Không chạy lại thư mục có .started hoặc đầu ra dịch.

### Bản cập nhật Film Bible E thường

Lịch sử trước khi chuyển sang giao mục tiêu, dùng để hiểu nhật ký cũ.
Trước nháp, đọc Bible.json, confirmed.json, nguồn và đọc lại out/bible-update.json bằng read_file. Bàn giao thêm draft.tsv, final.tsv, review.txt, summary.txt không rỗng. JSON UTF-8 tối đa 1 MiB có đúng characters, relationships, glossary, uncertain (mảng) và summary_refs. Mỗi mục có refs, cùng dạng với summary_refs là danh sách [ID từ 1, start_ms, end_ms] tăng theo ID cục bộ. Tên và thuật ngữ phải xuất hiện trong dòng dẫn. Hợp đồng chi tiết đồng nhất với INSTRUCTIONS trong backend/autonomous_bible.py.

Project v2 thêm titles, e_history và e_summary tùy chọn. Ứng dụng cấp Project, job, vị trí đoạn và hash nguồn. Các trạng thái provisional, consistent, pending và uncertain do app gán. Digest checkpoint bao gồm bản cập nhật. Đồng bộ kiểm digest, Project, tập và dữ liệu dịch trước khi ghi. Giữ biên nhận để retry sau mất xác nhận.

App phát bible-read.json khi đã thấy read_file nguồn, hồ sơ cập nhật và chưa có draft. Đổi tệp sau đó bị chặn. Chuyển biến có transition_zh trích từ dòng đầu được giữ theo thứ tự trong relationship_history khi cặp gốc tự động chưa sửa hoặc khóa và policy cho phép. Kể cả khi quay lại quan hệ ban đầu, mỗi chuyển biến phải có mốc sau. Đề xuất mâu thuẫn ở e_history[].conflicts, không chuyển vào nút xử lý đồng âm cũ. Mục cùng căn cứ nghi vấn bị giữ riêng. Tóm tắt nối đoạn cần tên hoặc thuật ngữ ở các dòng dẫn, nếu không có thì dùng nguyên một câu dịch có ID dẫn. Đây là điều kiện cấu trúc, chưa xác minh được nghĩa bằng máy.

## AGY tự quyết quy trình dịch

Thay quy định thao tác ở trên cho E thường. Một job có một phiên. Dùng công cụ và thứ tự tùy chọn. Chỉ yêu cầu out/final.tsv sáu cột, out/bible-update.json và out/summary.txt. Cho phép refs và summary_refs là danh sách ID, app bổ sung mốc từ nguồn trước kiểm và lưu. Giữ kiểm mốc nếu nhận bộ ba. Không yêu cầu nháp, xác nhận đọc hoặc review.txt. Kết thúc bằng result thành công và mã thoát 0. Dừng khi STOP, lặp hoặc không có tiến triển. Không đưa ghi chú nghi vấn vào dữ kiện chỉ vì trùng dòng. Chat và QA khóa giữ hợp đồng riêng.

AGY có thể dùng phụ đề trong subtitles.json và ảnh tham chiếu cùng Project khi bật Vision và ảnh tham chiếu. App kiểm ID, mốc, bằng chứng, phiên, mã thoát, khóa và Project. Tệp translation.json giữ source_subtitles khi có chữ phụ đề trùng thời gian để kiểm lại lúc đồng bộ. Trường agent_led trong nhật ký do app đặt. Khi thiếu trường này, phát lại theo cách chia đoạn trước đây. Không tự dùng kết quả một phần khi phiên lỗi.

Giới hạn chờ mặc định 300 giây tính từ khi thấy bước mới hoặc trạng thái mới của bước, không cộng dồn thời gian làm việc của các bước trước. Sự kiện lặp nguyên trạng không gia hạn. Lệnh STOP và phát hiện lần gọi giống hệt thứ năm vẫn có hiệu lực.

## Vai trò biên dịch phim trong E

TASK.md của E thường bắt đầu bằng vai trò chuyên gia biên dịch và biên tập lời thoại phim Trung Quốc sang tiếng Việt. Không thay hợp đồng tệp hoặc prompt QA khóa.

Nếu không có đủ hai tên trực tiếp trong các câu dẫn, chỉ nhận quan hệ khi cả hai tên đều có dẫn chứng chữ ở characters trong bản cập nhật và có ít nhất một câu trong refs mang đúng hai vai, theo một trong hai chiều. Không nới mốc hay transition_zh.

E có Vision tách các mục thiếu chứng cứ chữ vào unverified_visual, không thêm vào danh mục có hiệu lực. Cách xưng hô chưa rõ có thể để trống cả hai ô của một chiều, chiều kia phải có dữ liệu.

Các trường văn bản mô tả role, meaning, relation và note không còn giới hạn độ dài cũ. Khi chỉ có một chiều xưng hô, nhãn vai thay tên phải khớp chiều đó. Nếu summary_refs trùng refs chưa xác minh hoặc tóm tắt nêu nguyên tên chưa xác minh, giữ bản này riêng ở unverified_visual.provisional_summary.

## QA Helium High 4×4

Đầu vào QA gồm lines.json khóa, inputs.json, manifest gốc của đoạn có SHA-256 clip và từng JPG, ảnh giữa câu. Workspace chỉ chứa hướng dẫn, thoại.tsv, frames theo khoảng ID và out. Nhận out/final.tsv UTF-8 hai cột ID và lời Việt. Ghép lại đúng thời gian nguồn, giữ offset trong manifest. Không đồng bộ Project.

## Mặc định E 4×4 cho job mới

Job E mới truyền DUB_GRID4=1. QA khóa giữ hợp đồng riêng. Workspace nhận thoại.tsv và khi bật Vision chỉ nhận bảng JPG 4×4 theo khoảng ID. out/final.tsv có hai cột ID và tiếng Việt. Kiểm đủ thứ tự rồi khôi phục mốc, giọng và xác nhận tay từ nguồn. Không tạo project-sync.json.

## Cố định phụ đề Việt khi xuất phim

Separate thu tọa độ OCR cho phim đầy đủ. Export dùng lời Việt của translation.json và tọa độ OCR, kể cả khi use_subtitles tắt. Trường burn_subtitles trong checkpoint chỉ phục vụ nhận biết bản trộn cũ khi phục hồi. Không dùng trường này để quyết định có gắn chữ hay không.

## Video độc lập từ 27/12/2026

Dịch chỉ nhận dữ liệu của job. Không đọc hay ghi Bible, không yêu cầu Project, không tạo delta hoặc đồng bộ sau dịch. E dùng thoại và bảng ảnh 4×4 khi bật Vision. Giữ checkpoint của các stage đã hoàn tất.

## E tự biên tập A + B + C từ 28/12/2026

E dùng một phiên AGY. Cấp thoại.tsv, confirmed.json khi có và bảng 4×4 trong frames khi bật Vision. Agent tự chọn ảnh, dịch và tự biên tập. Chỉ nhận out/final.tsv UTF-8 hai cột ID và lời Việt, đủ dòng theo thứ tự. Lưu usage.json của phiên đó. Báo lỗi khi phát hiện giao việc cho agent con. Không đòi draft.tsv, editor.json hay transcript ngoài job. Checkpoint grid4-abc-v5 tách khỏi các bản cũ.

## Giao diện dịch và phát hành 0.5.0 · 28/12/2026

Hiển thị cách dịch áp dụng cho video mới. Đổi nhãn không đổi giá trị autonomous, lựa chọn model, dữ liệu đã lưu hay giao thức dịch. Giữ nguyên giới hạn Chat khi chuyển chế độ.
