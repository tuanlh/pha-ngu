# Toàn bộ tệp đã chọn trong GUI

- [x] T012 GUI nói rõ thuyết minh toàn bộ tệp đã chọn. Nút chính là **Thuyết minh video**.
- [x] T013 Luồng GUI chuẩn bị âm thanh từ tệp gốc và xuất toàn bộ video, giữ packet hình. Cắt 180 giây chỉ có ở lệnh QA và chế độ checkpoint preview cũ.
- [x] T014 Giới hạn RAM của phần tách thoại, nhận dạng và xuất theo cửa sổ thay vì độ dài cả tệp. WAV lớn dùng RF64 khi cần.
- [x] T015 Kiểm tra độc lập nguồn tổng hợp dài hơn 180 giây, checkpoint cũ, và kết quả trên tệp mẫu có sẵn. Giữ phim dài gốc ngoài lượt test.

T012 và T014 có thể làm song song; T013 chốt giao diện công đoạn trước khi tích hợp T014; T015 chạy sau khi có bản build. Mức kiểm thử tối thiểu gồm dữ liệu sau phút thứ ba, nguồn bất biến, không re-encode hình của job toàn tệp và việc phục hồi checkpoint.

## Kiểm tra độc lập

- **T012 đạt.** Mở GUI release và chọn `TaoHoaLinhHo-3min-1080p.mp4` qua hộp thoại Windows. Màn hình ghi `Thuyết minh toàn bộ video bằng một giọng tiếng Việt`, rồi hiển thị trạng thái `Sẵn sàng thuyết minh` và nút `Thuyết minh video`. Ảnh lưu tại `work/qa/11-full-input-start.jpg` và `work/qa/12-full-input-selected.jpg`.
- **T013 đạt.** Chạy pipeline release trên video tổng hợp 187,000 giây, 128 × 72 ở 4 fps, đường dẫn Unicode. Bản xuất đủ 187,000 giây và 748 khung. SHA-256 packet H.264 khớp nguồn và SHA-256 tệp nguồn giữ nguyên. Job ghi `full_source=true` và tạo trực tiếp âm thanh làm việc. Worker giả lập đưa một câu ở 183–184 giây vào ASR, TTS và bản phối. Kiểm tra track AAC xác nhận có tín hiệu 840 Hz của câu đó sau mốc ba phút. Cấu hình fixture dùng FFmpeg CPU và worker giả lập để kiểm tra luồng Rust độc lập với GPU.
- **T014 đạt.** Dùng dữ liệu số để so công thức tách âm dạng cửa sổ với công thức xử lý toàn mảng trên 24 cấu hình và so đọc PCM dạng cửa sổ với resample toàn mảng trên 40 ca. Kết quả trùng từng mẫu, gồm các ca sát ranh giới. Kiểm tra chọn định dạng WAV xác nhận RF64 được dùng khi dữ liệu vượt trần kích thước RIFF. Job tổng hợp 187 giây dùng PCM lời dạng luồng dài đúng 17.952.000 byte.
- **T015 đạt.** `qa preview` chạy trên cùng video 187 giây và xuất đúng 180,000 giây, 720 khung và một câu ASR. Một checkpoint `Paused/Asr` không có trường `full_source` được đọc theo scope preview. `qa resume` giữ nguyên SHA-256 của đoạn cắt và dữ liệu đã xác nhận, tiếp tục từ ASR, trả 180,000 giây và 720 khung.
- Lần kiểm tra GPU trên tệp đã cắt chạy trong scope toàn tệp. Job `00000000000001796196370298403900-6348` xuất đúng 180,000 giây, 5.400 khung ở 1920 × 1078 và 30 fps. SHA-256 packet hình trùng đầu vào, giải mã CUDA báo 0 lỗi, tệp mẫu giữ SHA-256 ban đầu. Phim dài gốc không được dùng trong các lần kiểm tra này.
