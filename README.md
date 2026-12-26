<div align="center">

# Phá Ngữ

**Phá rào ngôn ngữ, trọn vẹn thước phim.**

Ứng dụng Windows mã nguồn mở dịch và thuyết minh phim tiếng Trung sang tiếng Việt, hướng đến tiên hiệp, tu tiên, cổ trang, xuyên không và hiện đại. Phá Ngữ đọc lời Việt trên nền âm thanh gốc và có thể ghi phụ đề Việt lên hình.

[Tải bản Windows v0.4.0](https://github.com/tuanlh/pha-ngu/releases/download/v0.4.0/PhaNgu-Setup-0.4.0.exe) · [Cài đặt](#cài-đặt) · [Thử với một đoạn ngắn](#thử-với-một-đoạn-ngắn) · [Antigravity](#antigravity) · [Xử lý lỗi](#xử-lý-lỗi)

<img src="docs/images/01-chon-phim.png" alt="Thư viện Project của Phá Ngữ với ảnh bìa từng bộ phim" width="760">

</div>

Từ **v0.4.0**, Phá Ngữ dùng Antigravity CLI (`agy`) của Google cho Film Bible, Vision, dịch và soát lỗi. Khi nâng cấp từ v0.3.1, đăng nhập Antigravity và kiểm tra model trong Phá Ngữ. Các trường Base URL và API key cũ đã được thay bằng cấu hình Antigravity. [Ghi chú phát hành](https://github.com/tuanlh/pha-ngu/releases/tag/v0.4.0)

## Cài đặt

1. Chuẩn bị Windows x64, card NVIDIA có driver hỗ trợ CUDA 12.8, kết nối Internet và khoảng 25 GB trống để cài. Video dài có thể cần thêm dung lượng làm việc và chỗ trống tại thư mục chứa MP4 đầu ra.
2. Tải [bộ cài Windows](https://github.com/tuanlh/pha-ngu/releases/download/v0.4.0/PhaNgu-Setup-0.4.0.exe) trực tiếp từ GitHub. Dùng `Get-FileHash .\PhaNgu-Setup-0.4.0.exe -Algorithm SHA256` trong PowerShell và đối chiếu với [tệp SHA-256](https://github.com/tuanlh/pha-ngu/releases/download/v0.4.0/PhaNgu-Setup-0.4.0.exe.sha256). Bộ cài có sẵn runtime Microsoft Visual C++ x64.
3. Mở Phá Ngữ và đợi lần đầu chuẩn bị Python, PyTorch và model. Bộ cài khoảng 150 MB, lần chuẩn bị tải thêm khoảng 11 GB.
4. Mở **Tệp → Cấu hình Antigravity (agy)…** và làm theo [hướng dẫn đăng nhập](#antigravity).

## Thử với một đoạn ngắn

1. Cắt sẵn một đoạn MP4 tiếng Trung có lời thoại, khoảng 1–2 phút, rồi dùng đoạn đó để thử. Nút **Bắt đầu thuyết minh** xử lý toàn bộ tệp đã chọn.
2. Tạo **Project** cho bộ phim và chọn thể loại. Giao diện yêu cầu tạo tập mới trong Project. Mở Project, vào **Tập phim** rồi chọn MP4. Giữ **Ưu tiên đọc phụ đề** trong cài đặt Project để OCR ưu tiên đọc chữ Trung trên hình và đối chiếu với nhận dạng giọng nói.
3. Mở **Tệp → Cài đặt…** để nghe thử và chọn giọng Việt. Có 25 giọng, mặc định Hải Đăng. Phá Ngữ dùng một giọng thuyết minh đã chọn cho cả tập. Giữ **Ghi phụ đề Việt lên MP4** nếu muốn làm mờ chữ Trung đã nhận ra và ghi chữ Việt trực tiếp lên khung hình. Tắt tùy chọn này trước khi chạy nếu muốn giữ hình gốc khi có thể sao chép luồng hình.
4. Bấm **Bắt đầu thuyết minh**. Khi xong, bấm **Phát video** hoặc mở thư mục kết quả. MP4 thuyết minh nằm cạnh tệp nguồn, ví dụ `Phim_thuyetminh.mp4`. Nghe và xem thử tên riêng, xưng hô, âm lượng, nhịp đọc và phụ đề trước khi chạy tập dài. Dùng **Đổi giọng đọc** ở trang kết quả để tạo lại phần giọng và xuất từ bản dịch đã lưu.

| Chuẩn bị tập phim | Theo dõi tiến độ |
| --- | --- |
| ![Chọn MP4 và tùy chọn ghi phụ đề trong Project](docs/images/03-san-sang.png) | ![Sáu bước xử lý và nút tạm dừng](docs/images/04-dang-xu-ly.png) |
| **Chọn giọng đọc** | **Xem kết quả** |
| ![Hộp thoại nghe thử giọng đọc](docs/images/02-giong-doc.png) | ![Video đã xuất với nút phát và đổi giọng đọc](docs/images/05-ket-qua.png) |

## Phá Ngữ xử lý một tập thế nào?

**Chuẩn bị → Tách âm và OCR → Nhận dạng lời thoại → Dịch và soát → Tạo giọng → Trộn âm và xuất MP4.**

- **Film Bible theo Project.** Các tập cùng bộ phim dùng chung hồ sơ nhân vật, quan hệ xưng hô, thuật ngữ và tóm tắt. Chat nhiều lượt dùng và cập nhật hồ sơ theo tập. E tự kiểm cho job mới dịch độc lập, không đọc hay cập nhật Film Bible. Prompt E không kèm ghi chú Project hoặc hồ sơ thể loại. Bạn có thể sửa hoặc khóa các mục đã duyệt trong **Nhân vật**, **Sơ đồ quan hệ** và **Film Bible**.
- **Dịch có ngữ cảnh.** OCR trên CPU đọc phụ đề trên hình, ASR nhận dạng giọng gốc và Vision dùng khung hình để hỗ trợ xác định ai đang nói với ai. Bản dịch được soát và sửa các lỗi phát hiện được. Chữ khó đọc, cảnh đông người hoặc lời thoại chồng nhau vẫn có thể gây lỗi.
- **Âm thanh ba lớp.** BS-RoFormer tách nền và giọng gốc. Phá Ngữ hạ giọng gốc khi có lời Việt, rồi trộn nền, giọng gốc và giọng Việt vào MP4 mới. Tệp nguồn được giữ nguyên. [Thiết kế trộn âm](specs/001-dubbing-preview/mix.md)

## Antigravity

1. Mở **Tệp → Cấu hình Antigravity (agy)…**. Nếu thiếu CLI, bấm **Cài Antigravity CLI** hoặc tự cài CLI cho Windows theo [hướng dẫn của Google](https://antigravity.google/docs/install/?tab=cli).
2. Bấm **Đăng nhập** và hoàn tất trong trình duyệt. Nếu cài thủ công, mở terminal mới rồi chạy `agy login` và `agy models` để kiểm tra CLI và xem model.
3. Job mới mặc định dùng **E tự kiểm** với `gemini-helium-high` nếu chưa chọn model riêng. Khi có video và bật Vision, AGY nhận bảng ảnh ghép 4×4 theo số câu. AGY dịch rồi đọc lại và biên tập toàn bộ trong một phiên, không cần gán vai. Phiên AGY tự chủ dùng toàn quyền tài khoản Windows hiện tại, kể cả shell và đường dẫn ngoài thư mục job. Có thể chọn **Chat nhiều lượt** hoặc model khác trước khi tạo job. E dịch tuần tự để giữ mạch, cài đặt 1–4 luồng dành cho chat. Bấm **Kiểm tra lại**, rồi lưu khi trạng thái là **Sẵn sàng**.
4. Khi phiên hết hạn, chọn **Đăng nhập lại** để thay phiên AGY hiện tại trên máy. Khi hết hạn mức, chờ hạn mức mở lại rồi tiếp tục từ điểm lưu. Job mới giữ model và cách dịch đã chọn lúc tạo. Job E cũ giữ quy trình Bible và phân vai. Job chưa lưu cách dịch tiếp tục bằng chat. Lỗi E không tự chuyển sang chat. Giới hạn model, hạn mức và chi phí phụ thuộc tài khoản và dịch vụ Google.

![Cài đặt Antigravity sau khi kiểm tra model thành công](docs/images/19-antigravity-agy.png)

[Xem hộp thoại khôi phục khi phiên hết hạn](docs/images/20-antigravity-khoi-phuc.png)

## Xử lý lỗi

| Triệu chứng | Cách xử lý |
| --- | --- |
| **Thiếu `VCRUNTIME140.dll` với bộ cài v0.3.1** | Cài **Microsoft Visual C++ Redistributable v14 x64** từ [Microsoft Learn](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist), rồi mở lại Phá Ngữ. |
| **Lần đầu tải runtime hoặc model thất bại** | Kiểm tra mạng và dung lượng trống, sau đó mở lại app để thử chuẩn bị. |
| **CUDA/NVENC không khả dụng** | Kiểm tra máy có card NVIDIA phù hợp và cài driver hỗ trợ CUDA 12.8. Các bước suy luận âm thanh yêu cầu CUDA. |
| **Dịch dừng trong Antigravity** | Kiểm tra kết nối, phiên đăng nhập, model và hạn mức theo trạng thái trong hộp khôi phục. Khi kiểm tra thành công, bấm **Lưu & tiếp tục**. |
| **Tạm dừng hoặc đã đóng app** | Mở lại đúng Project và bấm **Tiếp tục** trên tập còn dở. App dùng điểm lưu và có thể chạy lại phần chưa lưu. Giữ tệp nguồn ở vị trí cũ, nhất là khi cần dựng lại stem hoặc đổi giọng. |
| **Tập báo Chờ đồng bộ** | MP4 đã xuất vẫn có thể phát nếu tệp còn ở vị trí cũ. Bấm **Đồng bộ lại** để cập nhật Film Bible từ dữ liệu đã lưu. |

## Dữ liệu, hạn mức và quyền riêng tư

- Tệp video đầy đủ và âm thanh được xử lý trên máy. Dịch cần Internet và gửi lời thoại, văn bản phụ đề đã đọc và nội dung soát/sửa qua Antigravity CLI. Chat còn dùng ngữ cảnh Film Bible. Khi Vision bật, mặc định nếu có video nguồn, ứng dụng có thể gửi bảng ảnh ghép từ khung hình tĩnh và với Chat có thể gửi thêm ảnh tham chiếu nhân vật của Project.
- Người dùng nâng cao có thể đặt biến môi trường `DUB_CLOUD_VISION=0` trước khi mở app để tắt Vision. Phần dịch văn bản vẫn cần dịch vụ trực tuyến. Chỉ dùng video và ảnh bạn được phép gửi cho dịch vụ đó.
- Phá Ngữ miễn phí. Tài khoản Antigravity có hạn mức và có thể phát sinh phí theo gói dịch vụ. Thời gian và chất lượng xử lý thay đổi theo video, phần cứng, tải dịch vụ và model.
- Bản cài giữ lịch sử, dữ liệu làm việc, runtime và model trong `%LOCALAPPDATA%\PhaNgu`. MP4 đầu ra ở cạnh tệp nguồn. Khi gỡ app, giữ dữ liệu nếu muốn dùng lại lịch sử, Project và model đã tải.

## Mã nguồn & giấy phép

[GNU GPL v3](LICENSE) · [Thành phần bên thứ ba](THIRD_PARTY_NOTICES.md) · [Thay đổi qua các phiên bản](CHANGELOG.md) · [Build từ mã nguồn](docs/phat-trien.md)
