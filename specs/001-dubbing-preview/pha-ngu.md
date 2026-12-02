# Phá Ngữ, tùy chọn giọng và lịch sử

- [x] T016 Tạo logo, icon Windows, tên Phá Ngữ và slogan “Phá rào ngôn ngữ, trọn vẹn thước phim”.
- [x] T017 Cung cấp danh mục giọng Việt bằng ID bền vững, mẫu cùng câu đọc và hộp thoại nghe thử, đổi giọng. Mỗi job lưu giọng lúc bắt đầu, phiên cũ giữ Hải Đăng.
- [x] T018 Ghi MP4 cùng thư mục nguồn dạng <tên>_thuyetminh.<đuôi gốc>, giữ video nguồn. Dừng rõ ràng khi tên đã tồn tại. Xuất qua tệp tạm cùng thư mục rồi công bố không ghi đè.
- [x] T019 Lưu tùy chọn giọng và lịch sử job trong SQLite. Nhập các checkpoint JSON cũ, giữ chúng để phục hồi và đối chiếu. GUI mở được kết quả từ lịch sử.
- [x] T020 Kiểm tra độc lập giao diện Windows, mẫu giọng, cấu hình qua khởi động lại, kết quả cạnh nguồn, va chạm tên và tương thích dữ liệu.

T016, catalogue của T017 và T018 có thể triển khai song song. T019 cung cấp giao diện cấu hình và lịch sử cho GUI. T020 kiểm tra từng mục. QA phim dùng tệp 180 giây đã cắt hoặc video tổng hợp.

## Kiểm tra độc lập

- **T016 đạt.** Bản release có tiêu đề, logo và slogan đúng `Phá rào ngôn ngữ, trọn vẹn thước phim`. Tài nguyên `RT_GROUP_ICON` trong `pha-ngu.exe` có năm cỡ 16, 32, 48, 64 và 256 px. Metadata Windows ghi `Phá Ngữ` cho tên sản phẩm và mô tả tệp.
- **T017 đạt.** Chính xác 25 ID, 25 tên và 25 WAV khác SHA-256. Mỗi WAV khớp ID, giải đọc đầy đủ dưới dạng PCM 16-bit mono 48 kHz, có tín hiệu và dài 3,76–6,56 giây. GUI chuyển nút nghe thử của Trúc Ly sang `Dừng` sau khi WinMM nhận phát. Lưu, đóng và mở lại ứng dụng vẫn hiển thị Trúc Ly. SQLite của lượt thử lưu `truc-ly`. Các phiên cũ giữ Hải Đăng. Lượt dùng phim mẫu thật có 58 mục manifest cùng `voice_id=mai-anh`.
- **T018 đạt.** Video tổng hợp có tên dấu tiếng Việt và dấu chấm xuất thành tệp `_thuyetminh` ngay cạnh nguồn, giữ cả hash tệp nguồn và hash packet H.264. Lượt trùng tên ngay từ đầu báo lỗi và giữ nguyên tệp có sẵn. Lượt tạo đích sau khi FFmpeg đã kiểm tra bản tạm cũng từ chối ghi đè và giữ nguyên tệp đích. Di chuyển tệp va chạm sang tên khác rồi tiếp tục đã công bố bản tạm hợp lệ, giữ đuôi `.MP4`.
- **T019 đạt.** Trong workspace cô lập, tám checkpoint cũ nhập đúng ID, nguồn, đích và trạng thái vào SQLite, không đổi hash checkpoint. Tệp JSON lỗi giả lập được bỏ qua, `PRAGMA integrity_check` trả `ok`. GUI hiện cả lịch sử xuất thành công và tạm dừng. `Mở thư mục` mở đúng thư mục cũ, `Phát video` mở Windows Media Player.
- **T020 đạt.** Job GPU `00000000000001796214003096780100-11468` chạy trên bản sao 180 giây, xuất `Phá Ngữ thử_thuyetminh.MP4` cùng thư mục nguồn, đủ 180,000 giây và giữ packet hình. Phim dài gốc nằm ngoài các lượt QA. Ảnh giao diện lưu từ `work/qa/13-pha-ngu-start.jpg` đến `work/qa/16-pha-ngu-voice-persisted.jpg`.
