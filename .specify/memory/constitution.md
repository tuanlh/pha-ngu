<!--
Sync Impact Report
Version 2.0.0 — user accepted the preview and requested removing clipping from GUI. QA previews remain isolated and legacy checkpoints preserve their scope.
Version: template → 1.0.0 (initial ratification)
Added: five principles; Windows and privacy constraints; Spec Kit review gates.
Template alignment: plan, spec and task templates use live constitution; no changes.
Follow-up TODOs: none.
-->
# Constitution — Phòng Thuyết Minh

## Nguyên tắc cốt lõi

### I. Xử lý tệp đã chọn và kiểm thử bằng mẫu riêng

GUI xử lý toàn bộ tệp MP4 người dùng chủ động chọn và bắt đầu. Nguồn giữ nguyên. Kiểm thử với phim thật dùng tệp mẫu đã cắt riêng. Agent chỉ chạy trên toàn bộ phim gốc khi người dùng yêu cầu chạy tệp đó. Phiên preview đã tạo trước đó giữ phạm vi cũ.

### II. Rust điều phối, stage có hợp đồng độc lập

App Windows, giao diện, kiểm tra đầu vào, trạng thái và điều phối viết bằng Rust. Các runtime mô hình có thể chạy qua tiến trình riêng với dữ liệu và lỗi có hợp đồng được ghi. Từng stage phải gọi và kiểm thử độc lập, kiểm tra sản phẩm trước khi đánh dấu hoàn tất. Không nhúng khóa hoặc phim vào Git.

### III. GPU được kiểm chứng trên phần cứng đích

Giải mã/mã hóa video dùng CUDA/NVENC. Các stage suy luận ASR, dịch, tổng hợp giọng phải chạy GPU và báo lỗi rõ ràng nếu thiếu GPU. Việc đọc đĩa, mux, giải mã/mã hóa AAC, trộn PCM và xác thực định dạng có thể chạy CPU. Ghi bằng chứng backend và đo theo từng stage. Mô hình cần có nguồn và căn cứ lựa chọn, rồi đối chiếu với ứng xử trên đoạn mẫu.

### IV. Giao diện phản hồi và trạng thái phục hồi được

UI tách chọn video, xử lý và kết quả. Mọi media, suy luận và chờ tiến trình chạy ngoài UI thread. Ghi trạng thái đồng bộ an toàn khi đổi stage và ít nhất mỗi 120 giây khi hoạt động. Kiểm tra heartbeat của UI và dấu tiến triển pipeline riêng, nêu rõ ưu tiên phục hồi khi phát hiện lỗi. Tạm dừng phải dừng tải xử lý, tiếp tục cần giữ toàn bộ stage đã xác nhận và ghi rõ phần phải chạy lại.

### V. Xác nhận bằng bằng chứng độc lập

Công việc song song chỉ khi không tranh chấp quyền sở hữu hoặc hợp đồng đã chốt. Agent kiểm tra riêng không triển khai phần đang duyệt. Mỗi task chỉ được tick khi verifier ghi bằng chứng riêng hoặc nêu rõ lý do còn mở. Bản mẫu cần kiểm tra luồng GUI, khả năng phục hồi và kiểm tra media/nội dung ít nhất đầu, giữa, cuối trước khi chuyển cho người dùng.

## Ràng buộc sản phẩm

Ứng dụng desktop Windows x64, giữ phim và dữ liệu trong máy. Cho phép tải dependency/mô hình công khai lúc cài. Bản MP4 có một giọng thuyết minh tiếng Việt ổn định. Giữ hình và nhạc nền trong khả năng pipeline, ghi nhận rõ phần thoại nguồn còn nghe được hoặc câu chưa đủ chất lượng.

## Quy trình thay đổi

Thứ tự bắt buộc là constitution, spec, nghiên cứu, plan/hợp đồng, tasks, phân tích nhất quán, triển khai và kiểm thử độc lập. Mỗi lỗi chặn cổng mẫu phải được sửa và kiểm tra lại hoặc được ghi rõ như điểm không đạt. QA giữ bằng chứng thời lượng, độ phân giải, audio, CUDA, pause/resume, heartbeat và đánh giá tiếng Việt.

## Governance

Constitution là nguồn chính cho quyết định triển khai và nghiệm thu. Sửa đổi cần ghi nguồn yêu cầu, tác động, phiên bản và ngày. Bỏ nguyên tắc hoặc đổi tiêu chí không tương thích tăng major, thêm nguyên tắc tăng minor, sửa câu chữ tăng patch.

**Version**: 2.0.0 | **Ratified**: 2026-12-02 | **Last Amended**: 2026-12-02
