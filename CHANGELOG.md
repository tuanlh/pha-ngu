# Lịch sử phát hành Phá Ngữ

Mỗi phiên bản mới cần có mục `## [<version>] - YYYY-MM-DD` tương ứng; workflow `.github/workflows/release.yml` tự động trích đúng mục này làm ghi chú phát hành trên GitHub Release.

## [0.2.1] - 2026-12-14

Bản vá cải thiện trải nghiệm giao diện tiến trình và kết quả:

- **Giới hạn tiến độ đang chạy tối đa 99%:** Khi bước cuối vẫn đang xử lý, thanh tiến độ và nhãn hiển thị dừng ở mức `99% hoàn thành` (`stage_progress` & `process_progress`) thay vì nhảy lên `100%` trước khi chuyển sang màn hình Kết quả (`T095`).
- **Biểu tượng loading quay mượt (60 fps):** Thêm vòng quay hổ phách cạnh tiêu đề `"Đang thuyết minh"` trong suốt quá trình xử lý (tự dừng khi tạm dừng hoặc gặp lỗi) (`T095`).
- **Biểu tượng tích xanh lớn khi hoàn thành:** Thay dấu tích nhỏ ở màn hình Kết quả bằng biểu tượng tròn xanh lớn, rõ nét cạnh `"Video đã sẵn sàng"` (`T095`).
- **Cập nhật ảnh chụp giao diện** cho `README.md` và trang giới thiệu GitHub Pages.

**Full Changelog**: https://github.com/tuanlh/pha-ngu/compare/v0.2.0...v0.2.1

## [0.2.0] - 2026-12-14

Bản nâng cấp lớn, tập trung giải quyết lỗi **xưng hô sai vai vế**, **tên riêng/thuật ngữ nhảy loạn**, **tốc độ dịch phim dài** và **chất lượng âm thanh 3 lớp**.

### Dịch thuật & Xưng hô (Cloud + Vision)
- **Nhận diện người nói bằng khung hình (Vision — bật mặc định khi có video nguồn):** Trích khung hình tĩnh 768px cho từng câu thoại để xác định đúng ai đang nói với ai (`[seen A>B]`), dùng `reasoning="none"` giúp không bị cắt request, tốc độ ngang bản không Vision và chi phí chỉ nhỉnh thêm ~0,02–0,08 USD/tập 20–30 phút (`T093`).
- **Xưng hô theo bậc vai vế:** Film Bible xếp bậc ai trên ai dưới và sinh bảng xưng hô hai chiều, bổ sung luật hậu kiểm bắt lỗi đảo vai vế (`T083`).
- **Chốt tên riêng một cách viết duy nhất:** Tự phát hiện và gộp các biến thể tên địa danh, tông môn, đan dược bị sai đồng âm 1 chữ từ phụ đề gốc để đồng bộ xuyên suốt tập phim và series (`T082`).
- **Lượt `review` có luật chống sửa lố (`REVIEW_RULES`, PROMPT v17):** Ngăn việc cắt mất phủ định, điều kiện, con số hoặc tự thêm họ tên khi rút gọn câu, kèm cổng kiểm duyệt tự động bằng code (`T087`).
- **Dịch song song theo nhóm khối cân bằng cho mọi độ dài phim:** Chia nhóm khối (trần 800 dòng/nhóm, gối 40 dòng có bản nháp ở ranh giới) giúp tăng tốc 1,5–2,3 lần mà không đứt mạch ngữ cảnh (`T081`, `T085b`), tự tách đôi khối nếu request bị cắt giữa chừng, nâng giới hạn request đồng thời lên tối đa 500 mỗi key (mặc định 8, `T084`).
- **Bỏ lấy tên tệp video làm ngữ cảnh dịch:** Tránh tên file chứa rác làm nhiễu Film Bible; giữ tên bộ phim (series) khi người dùng chủ động nhập (`T094`).

### Âm thanh & Giọng đọc
- **Trộn âm thanh 3 lớp thích ứng (`BS-RoFormer`):** Tách riêng nhạc nền/hiệu ứng và giọng gốc, hạ nền theo 3 dải tần với look-ahead trước 80 ms, cân từng câu thuyết minh về −18 LUFS và xuất master −16 LUFS (đỉnh −1 dBTP), giữ trọn tiếng cười/khóc của diễn viên mà giọng Việt vẫn rõ ràng (`T074`).
- **Một giọng đọc thống nhất (25 giọng Việt, mặc định Hải Đăng) & Đổi giọng sau khi xuất:** Nghe thử và chọn giọng ngay trong ứng dụng; có thể đọc lại video đã xuất bằng giọng khác mà không cần dịch lại (`T076`).

### Độ ổn định & Trải nghiệm
- **Tự động chạy tiếp khi gặp lỗi tạm thời (`Auto-resume`):** Chỉ chạy tiếp job bị lỗi mạng/API, không bao giờ tự chạy lại job người dùng đã bấm Tạm dừng (`T078`).
- **Sửa lỗi xuất phim ghép nhiều đoạn (`decode check`):** Chạy kiểm tra giải mã ngoài GPU để không lỗi trên các clip đổi tham số giữa luồng.
- **Nhật ký chi tiết mọi request cloud** (`work/cloud-requests.jsonl`) phục vụ chẩn đoán tốc độ, token và lỗi API (`T079`), tự sửa dòng bị vỡ ký tự `U+FFFD`.
- **Viết lại toàn bộ `README.md`** cùng ảnh chụp giao diện cập nhật mới nhất.

**Full Changelog**: https://github.com/tuanlh/pha-ngu/compare/v0.1.0...v0.2.0

## [0.1.0]

Phiên bản phát hành đầu tiên của Phá Ngữ (bộ cài mỏng Windows CUDA 12.8, OCR + ASR đối chiếu, dịch cloud DeepSeek, trộn âm thanh, xuất MP4).
