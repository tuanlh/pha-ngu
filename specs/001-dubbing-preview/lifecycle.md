# Công việc đã hoàn tất, thời gian xử lý và khả năng mở rộng

- [x] T021 Bỏ nút mở kết quả gần nhất. Giữ luồng tiếp tục phiên đang dở và xem kết quả qua Lịch sử.
- [x] T022 Lưu thời gian thực sự xử lý qua các lần chạy trong SQLite. Khi log cũ đủ dữ liệu, tính gần đúng từ sáu công đoạn.
- [x] T023 *(Khóa cứng từ 2026-12-11, xem T075: không còn dọn tự động và không có biến môi trường nào bật lại được.)* Dọn tệp trung gian của công việc thông thường sau khi đã công bố MP4 và lưu trạng thái hoàn tất. *(Tạm tắt từ 2026-12-03 để debug; bật lại mặc định từ 2026-12-09 khi chuẩn bị phát hành: chỉ dọn khi mọi công đoạn đã xong và MP4 đã công bố, giữ nguyên khi tạm dừng hoặc lỗi. Đặt `DUB_CLEANUP_COMPLETED=0` để giữ tệp trung gian khi debug.)*
- [x] T024 Kiểm tra độc lập các thay đổi và đánh giá khả năng tách người nói, gán giọng. (Ghi chú 2026-12-03: Hỗ trợ phim Nhật/Hàn đã chính thức loại bỏ khỏi phạm vi sản phẩm; ứng dụng chỉ hỗ trợ phim Trung Quốc theo Constitution v3.0.0.)

T021 có thể thực hiện song song với lưu thời gian, dọn dữ liệu và nghiên cứu. Công đoạn thử nghiệm dùng dữ liệu tổng hợp hoặc mẫu đã cắt.

## Nghiên cứu mô hình

- BS-RoFormer hiện tách lời khỏi nền. Từ Constitution v3.0.0, ứng dụng chỉ hỗ trợ phim tiếng Trung Quốc (loại bỏ hoàn toàn phạm vi tiếng Nhật/Hàn) và sử dụng `prithivMLmods/Common-Voice-Geneder-Detection` (Wav2Vec2-base trên CUDA) để phân biệt giọng Nam/Nữ với độ chính xác thực nghiệm 57/58 (98,3%) trên đoạn mẫu phim Trung 180 giây.

## Kiểm tra độc lập

- **T021 đạt qua kiểm tra mã giao diện.** Màn hình chọn tệp giữ `Lịch sử` và chỉ hiển thị `Tiếp tục phiên trước` với phiên chưa hoàn tất. Nút `Mở kết quả gần nhất` đã bỏ. Lịch sử vẫn có nút phát video và mở thư mục kết quả.
- **T022 đạt.** Job tổng hợp được tạm dừng bằng `qa pause-run` ở 3.004 ms. Sau khoảng nghỉ trên bốn giây, checkpoint giữ nguyên 3.004 ms. Sau khi tiếp tục, JSON và SQLite cùng ghi 6.256 ms. Đồng hồ ngoài của riêng lần tiếp tục đo 3.620 ms, phù hợp với phần tăng 3.252 ms của thời gian làm việc. SQLite v1 nâng lên v2, giữ ba phiên cũ và tùy chọn giọng, `integrity_check` trả `ok`. Phiên có đủ sáu mốc được ước tính 23.150 ms, hai phiên thiếu dữ liệu giữ `NULL`.
- **T023 đạt.** Job hoàn tất xuất được MP4 tổng hợp 4,000 giây, giữ nguyên SHA-256 nguồn. Dọn được WAV, JSON trung gian, PCM và manifest giọng. Còn MP4, checkpoint, nhật ký, bằng chứng xuất, kết quả kiểm tra và các tệp ngoài danh sách dọn. Junction Windows và thư mục đích thử nghiệm giữ nguyên. Phiên tạm dừng giữ WAV đang làm việc. Phiên cố ý lỗi tại TTS vẫn giữ WAV, ASR, bản dịch và manifest để chạy lại. Khởi động lại dọn tệp của phiên hoàn tất xuất cạnh nguồn, giữ dữ liệu của phiên preview cũ và phiên đang dở. Một preview hoàn tất còn đủ tệp để chạy lại riêng công đoạn Export.
- **T024 đạt phạm vi đánh giá.** Đối chiếu trực tiếp bảy câu Nhật/Hàn với bản dịch mẫu và log xác nhận Hy-MT2 nạp 33/33 lớp CUDA. Mã hiện tại còn đặt `language="zh"` và lọc theo chữ Hán. Kết quả kiểm tra văn bản chưa xác nhận hỗ trợ phim Nhật/Hàn từ đầu đến cuối. Stage tách hiện tại tạo stem lời thoại và âm nền, chưa cung cấp ID người nói để gán giọng.

Lượt chạy thật trên bản sao mẫu 180 giây hoàn tất với 113510 ms. MP4 dài 180 giây, marker cleanup.done và log được giữ, các WAV và PCM trung gian đã dọn.
