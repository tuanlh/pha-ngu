<div align="center">

# Phá Ngữ

**Phá rào ngôn ngữ, trọn vẹn thước phim.**

Ứng dụng Windows mã nguồn mở dịch và thuyết minh phim tiếng Trung sang tiếng Việt, hướng đến tiên hiệp, tu tiên, cổ trang, xuyên không và hiện đại. Phá Ngữ đọc lời Việt trên nền âm thanh gốc và ghi phụ đề Việt lên hình.

[Tải bản Windows v0.5.0](https://github.com/tuanlh/pha-ngu/releases/download/v0.5.0/PhaNgu-Setup-0.5.0.exe) · [Cài đặt](#cài-đặt) · [Thử với một đoạn ngắn](#thử-với-một-đoạn-ngắn) · [Antigravity](#antigravity) · [Xử lý lỗi](#xử-lý-lỗi)

<img src="docs/images/01-chon-phim.png" alt="Màn hình chọn video của Phá Ngữ" width="760">

</div>

**Mới trong v0.5.0** · Chọn trực tiếp từng MP4. Theo mặc định, Gemini Helium (High) dịch và tự biên tập trong cùng một phiên. Video xuất ra luôn có phụ đề Việt gắn trên hình. [Ghi chú phát hành](https://github.com/tuanlh/pha-ngu/releases/tag/v0.5.0)

## Cài đặt

1. Chuẩn bị Windows x64, card NVIDIA có driver hỗ trợ CUDA 12.8, kết nối Internet và khoảng 25 GB trống để cài. Video dài có thể cần thêm dung lượng làm việc và chỗ trống tại thư mục chứa MP4 đầu ra.
2. Tải [bộ cài Windows](https://github.com/tuanlh/pha-ngu/releases/download/v0.5.0/PhaNgu-Setup-0.5.0.exe) trực tiếp từ GitHub. Dùng `Get-FileHash .\PhaNgu-Setup-0.5.0.exe -Algorithm SHA256` trong PowerShell và đối chiếu với [tệp SHA-256](https://github.com/tuanlh/pha-ngu/releases/download/v0.5.0/PhaNgu-Setup-0.5.0.exe.sha256). Bộ cài có sẵn runtime Microsoft Visual C++ x64.
3. Mở Phá Ngữ và đợi lần đầu chuẩn bị Python, PyTorch và model. Bộ cài khoảng 150 MB, lần chuẩn bị tải thêm khoảng 11 GB.
4. Mở **Tệp → Cấu hình Antigravity (agy)…** và làm theo [hướng dẫn đăng nhập](#antigravity).

## Thử với một đoạn ngắn

1. Cắt sẵn một đoạn MP4 tiếng Trung có lời thoại, khoảng 1–2 phút, rồi dùng đoạn đó để thử. Nút **Bắt đầu thuyết minh** xử lý toàn bộ tệp đã chọn.
2. Bấm **Chọn video** hoặc kéo MP4 vào cửa sổ. Giữ **Ưu tiên phụ đề khi dịch** để đối chiếu chữ Trung trên hình với lời nhận dạng. Bỏ chọn mục này vẫn có phụ đề Việt trên video xuất ra. Nếu dùng Chat, có thể chọn thể loại cho video này.
3. Mở **Tệp → Cài đặt…** để nghe thử và chọn giọng Việt. Có 25 giọng, mặc định Hải Đăng. Phá Ngữ dùng một giọng thuyết minh đã chọn cho cả tập. Phá Ngữ tự làm mờ chữ Trung nhận dạng được và ghi phụ đề Việt trực tiếp lên hình.
4. Bấm **Bắt đầu thuyết minh**. Khi xong, bấm **Phát video** hoặc mở thư mục kết quả. MP4 thuyết minh nằm cạnh tệp nguồn, ví dụ `Phim_thuyetminh.mp4`. Nghe và xem thử tên riêng, xưng hô, âm lượng, nhịp đọc và phụ đề trước khi chạy tập dài. Dùng **Đổi giọng đọc** ở trang kết quả để tạo lại phần giọng và xuất từ bản dịch đã lưu.

| Chuẩn bị tập phim | Theo dõi tiến độ |
| --- | --- |
| ![Chọn MP4 để thuyết minh kèm phụ đề Việt](docs/images/03-san-sang.png) | ![Sáu bước xử lý và nút tạm dừng](docs/images/04-dang-xu-ly.png) |
| **Chọn giọng đọc** | **Xem kết quả** |
| ![Hộp thoại nghe thử giọng đọc](docs/images/02-giong-doc.png) | ![Video đã xuất với nút phát và đổi giọng đọc](docs/images/05-ket-qua.png) |

## Phá Ngữ xử lý một tập thế nào?

**Chuẩn bị → Tách âm và OCR → Nhận dạng lời thoại → Dịch và soát → Tạo giọng → Trộn âm và xuất MP4.**

- **Đọc lời thoại theo cảnh.** Phá Ngữ đối chiếu tiếng nói với phụ đề Trung khi có. Với Vision, ảnh từ video được ghép thành bảng 4×4 có đánh số câu. AGY tự chọn bảng cần xem để hiểu cảnh và cách xưng hô.
- **Dịch và tự biên tập.** AGY đọc trọn ý trước khi chia lời Việt theo từng dòng. Sau lượt dịch đầu, chính AGY đọc lại cả bản dịch, đối chiếu lời hỏi và đáp, thử cách hiểu khác và sửa những ý thêm thiếu căn cứ. Mỗi video được dịch độc lập nên tên riêng và cách xưng hô có thể khác nhau giữa các tập.
- **Âm thanh ba lớp.** BS-RoFormer tách nền và giọng gốc. Phá Ngữ hạ giọng gốc khi có lời Việt, rồi trộn nền, giọng gốc và giọng Việt vào MP4 mới. Tệp nguồn được giữ nguyên. [Thiết kế trộn âm](specs/001-dubbing-preview/mix.md)

## Antigravity

1. Bấm nút hình bánh răng cạnh **Giọng đọc** hoặc mở **Tệp → Cấu hình Antigravity (agy)…**. Nếu thiếu CLI, bấm **Cài Antigravity CLI** hoặc làm theo [hướng dẫn của Google](https://antigravity.google/docs/install/?tab=cli).
2. Bấm **Đăng nhập** và hoàn tất trong trình duyệt. Chọn **Model** và **Cách dịch**. Mặc định là **Gemini Helium (High)** (`gemini-helium-high`) với **Dịch và tự biên tập**. Khi nâng cấp, hãy kiểm tra model vì ứng dụng giữ lựa chọn đã lưu.
3. Bấm **Kiểm tra lại**. Khi hiện **Sẵn sàng**, bấm **Lưu cài đặt**. Nút hình bánh răng trên màn hình chọn video sẽ hiện tên cách dịch đã lưu.

| Cách dịch | Cách làm việc | Tùy chọn |
| --- | --- | --- |
| **Dịch và tự biên tập** | Một phiên AGY dịch và rà lại toàn bộ lời thoại. | AGY tự chọn bảng ảnh 4×4 khi bật Vision. |
| **Chat nhiều lượt** | Dịch và soát theo từng nhóm câu. | Chọn 1–4 luồng Chat, mặc định 2. Chọn thể loại sau khi mở MP4. |

> **Quyền truy cập** · Khi chọn **Dịch và tự biên tập**, AGY có toàn quyền của tài khoản Windows hiện tại, kể cả chạy lệnh và đọc hoặc ghi tệp ngoài thư mục video.

![Cài đặt dịch và tự biên tập với Gemini Helium High](docs/images/19-antigravity-agy.png)

**Khi tiếp tục video cũ**, Phá Ngữ dùng cách dịch và model đã lưu lúc bắt đầu. Nếu model đã hết hạn mức, chờ hạn mức được đặt lại để tiếp tục hoặc bắt đầu video mới để dùng model khác. Video cũ chưa lưu cách dịch tiếp tục bằng Chat. Bước dịch còn dở có thể phải chạy lại khi nâng cấp. Nếu dịch tự chủ gặp lỗi, ứng dụng dừng để bạn xử lý và giữ nguyên chế độ đã chọn.

[Ảnh cài đặt Chat nhiều lượt](docs/images/21-antigravity-chat.png) · [Hộp thoại khôi phục khi phiên hết hạn](docs/images/20-antigravity-khoi-phuc.png)

## Xử lý lỗi

| Triệu chứng | Cách xử lý |
| --- | --- |
| **Thiếu `VCRUNTIME140.dll` với bộ cài v0.3.1** | Cài **Microsoft Visual C++ Redistributable v14 x64** từ [Microsoft Learn](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist), rồi mở lại Phá Ngữ. |
| **Lần đầu tải runtime hoặc model thất bại** | Kiểm tra mạng và dung lượng trống, sau đó mở lại app để thử chuẩn bị. |
| **CUDA/NVENC không khả dụng** | Kiểm tra máy có card NVIDIA phù hợp và cài driver hỗ trợ CUDA 12.8. Các bước suy luận âm thanh yêu cầu CUDA. |
| **Dịch dừng trong Antigravity** | Kiểm tra kết nối, phiên đăng nhập, model và hạn mức theo trạng thái trong hộp khôi phục. Khi kiểm tra thành công, bấm **Lưu & tiếp tục**. |
| **Tạm dừng hoặc đã đóng app** | Vào **Lịch sử** và bấm **Tiếp tục** ở video còn dở. App dùng điểm lưu và có thể chạy lại phần chưa lưu. Giữ tệp nguồn ở vị trí cũ, nhất là khi cần dựng lại stem hoặc đổi giọng. |

## Dữ liệu, hạn mức và quyền riêng tư

- Video đầy đủ và âm thanh được xử lý tại máy. Antigravity CLI gửi lời thoại, phụ đề đã đọc và nội dung soát sửa cho dịch vụ dịch trực tuyến. Vision mặc định bật khi có video nguồn. Dịch vụ có thể nhận ảnh từ video.
- Có thể đặt biến môi trường `DUB_CLOUD_VISION=0` trước khi mở app để tắt Vision. Phần dịch văn bản vẫn cần dịch vụ trực tuyến. Chỉ dùng video và ảnh bạn được phép gửi cho dịch vụ đó.
- Phá Ngữ miễn phí. Tài khoản Antigravity có hạn mức và có thể phát sinh phí theo gói dịch vụ. Thời gian và chất lượng xử lý thay đổi theo video, phần cứng, tải dịch vụ và model.
- Bản cài giữ lịch sử, dữ liệu làm việc, runtime và model trong `%LOCALAPPDATA%\PhaNgu`. MP4 đầu ra ở cạnh tệp nguồn. Khi gỡ app, giữ dữ liệu nếu muốn dùng lại lịch sử và model đã tải.

## Mã nguồn & giấy phép

[GNU GPL v3](LICENSE) · [Thành phần bên thứ ba](THIRD_PARTY_NOTICES.md) · [Thay đổi qua các phiên bản](CHANGELOG.md) · [Build từ mã nguồn](docs/phat-trien.md)
