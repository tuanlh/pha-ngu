<!--
Sync Impact Report
Version 6.2.0 — 2026-12-28 Tuan chọn E một phiên A + B + C, bỏ biên tập viên riêng. Đồng bộ spec, plan, hợp đồng và QA.
Version 6.1.0 — 2026-12-27 Tuan chọn Helium High dịch chính và subagent Helium High biên tập chỉ bằng chữ.
Version 6.0.0 — 2026-12-27 chọn video trực tiếp, bỏ giao diện Project và xử lý Bible, giữ dữ liệu cũ.
Version 5.1.0 — Tuan quyết 2026-12-26 dùng Helium High, ảnh 4×4, dịch và biên tập trong một phiên E. Giữ job cũ và cấu hình riêng.
Version 5.0.0 — Tuan quyết 2026-12-23: bỏ hẳn phụ thuộc API DeepSeek/OpenAI/Anthropic; toàn bộ luồng lập Film Bible, nhận diện người nói từ khung hình (Vision), dịch, soát lại và sửa lỗi chạy qua Antigravity CLI (`agy`) chính chủ (mặc định `gemini-helium-medium`, cho người dùng chọn động từ `agy models` và lưu SQLite; mặc định 2 luồng song song, tối đa 4; tái sử dụng phiên `stream-json` và chỉ cắt phiên khi chạm ngưỡng 200K token ngữ cảnh).
Version 4.2.0 — Tuan quyết 2026-12-14 (T094): bỏ hẳn chức năng dùng tên tệp làm ngữ cảnh dịch (hộp tích GUI, bước LLM `check-title` và `DUB_SOURCE_TITLE`); giữ `DUB_SERIES_TITLE` cho kho tên riêng theo bộ phim.
Version 4.1.0 — Tuan quyết 2026-12-14 (T093): bật mặc định nhận vai người nói từ khung hình tĩnh 768px (`DUB_CLOUD_VISION=1`, `DUB_CLOUD_VISION_REASONING=none`); khi có video nguồn, các khung hình tĩnh của từng câu thoại được gửi kèm văn bản lên LLM cloud (`DUB_CLOUD_VISION=0` giữ toàn bộ khung hình trong máy).
Version 4.0.0 — người dùng chuyển dịch thuật sang LLM cloud (mặc định deepseek-v4.1-flash): dịch, mô tả video và đánh giá tên tệp gọi API OpenAI-compatible hoặc Anthropic Messages do người dùng cấu hình; chỉ văn bản lời thoại và tên tệp rời máy. Bỏ yêu cầu dịch chạy GPU và "dữ liệu chỉ ở trong máy" cho phần văn bản này.
Version 3.2.0 — bổ sung nhánh đọc phụ đề cục bộ trên CPU theo phương án người dùng duyệt, giữ CUDA/NVENC cho luồng kiểm chứng và xuất video.
Version 3.1.0 — bỏ yêu cầu điều phối nhiều agent và verifier riêng theo yêu cầu người dùng, giữ kiểm tra có bằng chứng.
Version 3.0.0 — user redefined product philosophy as intelligent Chinese-only voice-over narration (thuyết minh thông minh): removed Japanese/Korean scope, added male/female speaker gender classification with separate male and female Vietnamese narrator voices, and adopted Non-destructive 3-Stem Architecture (M&E at 0 dB, Original Vocals ducked -15 to -18 dB only during TTS, VN TTS Vocals loudness-matched to Original Vocals).
Version 2.0.0 — user accepted the preview and requested removing clipping from GUI. QA previews remain isolated and legacy checkpoints preserve their scope.
Version: template → 1.0.0 (initial ratification)
Added: five principles; Windows and privacy constraints; Spec Kit review gates.
Template alignment: plan, spec and task templates use live constitution; no changes.
Follow-up TODOs: none.
-->
# Constitution — Phá Ngữ

## Nguyên tắc cốt lõi

### I. Xử lý tệp đã chọn và kiểm thử bằng mẫu riêng

GUI xử lý toàn bộ tệp MP4 người dùng chủ động chọn và bắt đầu. Nguồn giữ nguyên. Kiểm thử với phim thật dùng tệp mẫu đã cắt riêng. Agent chỉ chạy trên toàn bộ phim gốc khi người dùng yêu cầu chạy tệp đó. Phiên preview đã tạo trước đó giữ phạm vi cũ.

### II. Rust điều phối, stage có hợp đồng độc lập

App Windows, giao diện, kiểm tra đầu vào, trạng thái và điều phối viết bằng Rust. Các runtime mô hình có thể chạy qua tiến trình riêng với dữ liệu và lỗi có hợp đồng được ghi. Từng stage phải gọi và kiểm thử độc lập, kiểm tra sản phẩm trước khi đánh dấu hoàn tất. Không nhúng khóa hoặc phim vào Git.

### III. GPU được kiểm chứng trên phần cứng đích

Giải mã/mã hóa video dùng CUDA/NVENC. Các stage suy luận tách stem, ASR, phân biệt giới tính và tổng hợp giọng phải chạy GPU và báo lỗi rõ ràng nếu thiếu GPU. Dịch và hậu kiểm chạy qua **Antigravity CLI (`agy`)** chính chủ đã đăng nhập trên máy (mặc định `gemini-helium-high` với E dịch và tự biên tập A + B + C trong cùng phiên, tự chọn bảng 4×4 khi bật Vision, không dùng Bible, không yêu cầu phân vai, cho người dùng chọn từ `agy models`, riêng Chat giới hạn 1–4 luồng song song, mặc định 2; tái sử dụng phiên `stream-json` và tự cắt phiên khi chạm 200.000 token ngữ cảnh). App kiểm tra `agy` khả dụng trước khi lưu và trước mỗi job, báo lỗi rõ ràng khi chưa đăng nhập hoặc hết hạn mức. Không trích xuất hay proxy OAuth token. Việc đọc đĩa, mux, giải mã/mã hóa AAC, trộn PCM và xác thực định dạng có thể chạy CPU. Nhánh phụ đề tùy chọn được giải mã khung hình và chạy OCR trên CPU để không chiếm tải suy luận CUDA. Ghi bằng chứng backend và đo theo từng stage. Mô hình cần có nguồn và căn cứ lựa chọn, rồi đối chiếu với ứng xử trên đoạn mẫu.

### IV. Giao diện phản hồi và trạng thái phục hồi được

UI tách chọn video, xử lý và kết quả. Mọi media, suy luận và chờ tiến trình chạy ngoài UI thread. Ghi trạng thái đồng bộ an toàn khi đổi stage và ít nhất mỗi 120 giây khi hoạt động. Kiểm tra heartbeat của UI và dấu tiến triển pipeline riêng, nêu rõ ưu tiên phục hồi khi phát hiện lỗi. Tạm dừng phải dừng tải xử lý, tiếp tục cần giữ toàn bộ stage đã xác nhận và ghi rõ phần phải chạy lại.

### V. Xác nhận bằng bằng chứng

Mỗi task chỉ được tick sau khi ghi bằng chứng kiểm tra. Ghi rõ lý do nếu task còn mở. Bản mẫu cần kiểm tra luồng GUI, khả năng phục hồi và kiểm tra media/nội dung ít nhất đầu, giữa, cuối trước khi chuyển cho người dùng.

## Ràng buộc sản phẩm

Ứng dụng desktop Windows x64 xử lý tệp phim gốc và âm thanh tại máy, hỗ trợ phim tiếng Trung Quốc. Antigravity CLI nhận lời thoại, phụ đề đã đọc, nội dung soát/sửa. Khi bật Vision, mặc định nếu có video nguồn, CLI còn có thể nhận bảng ảnh tĩnh của video đang xử lý. Đặt `DUB_CLOUD_VISION=0` để tắt Vision. Antigravity CLI quản lý phiên đăng nhập. Cho phép tải dependency và mô hình công khai lúc cài. Sản phẩm theo triết lý **thuyết minh thông minh (Voice-over Narration)** thay vì lồng tiếng:
- **Phân biệt giọng Nam/Nữ**: Tự động nhận dạng giới tính người nói trên giọng gốc đã tách, dùng một giọng nam cố định cho nhân vật nam và một giọng nữ cố định cho nhân vật nữ xuyên suốt phim; người dùng chọn riêng giọng nam và giọng nữ trong Cài đặt nâng cao.
- **Kiến trúc 3-Stem không phá hủy (Non-destructive 3-Stem Architecture) và Vocal-Only Ducking**:
  - **Stem 1 — M&E (Nhạc nền + Hiệu ứng âm thanh)**: Giữ nguyên ở 0 dB xuyên suốt phim; không duck theo thoại, chỉ nén bảo vệ nhẹ 2–3 dB nếu M&E quá ồn vượt ngưỡng che lấp giọng nói.
  - **Stem 2 — Original Vocals (Giọng gốc đã tách)**: Hạ riêng stem này xuống khoảng -15 dB đến -18 dB khi TTS đang đọc và giữ nguyên 0 dB khi không có TTS, để khán giả vẫn nghe loáng thoáng cảm xúc gốc của diễn viên.
  - **Stem 3 — VN TTS Vocals (Giọng Việt mới sinh)**: Cân loudness ngang mức thoại gốc (Stem 2).

## Quy trình thay đổi

Thứ tự bắt buộc là constitution, spec, nghiên cứu, plan/hợp đồng, tasks, phân tích nhất quán, triển khai và kiểm thử. Mỗi lỗi chặn cổng mẫu phải được sửa và kiểm tra lại hoặc được ghi rõ như điểm không đạt. QA giữ bằng chứng thời lượng, độ phân giải, audio 3-stem, độ chính xác phân biệt Nam/Nữ, CUDA, pause/resume, heartbeat và đánh giá tiếng Việt.

## Governance

Constitution là nguồn chính cho quyết định triển khai và nghiệm thu. Sửa đổi cần ghi nguồn yêu cầu, tác động, phiên bản và ngày. Bỏ nguyên tắc hoặc đổi tiêu chí không tương thích tăng major, thêm nguyên tắc tăng minor, sửa câu chữ tăng patch.

**Version**: 6.2.0 | **Ratified**: 2026-12-02 | **Last Amended**: 2026-12-28
