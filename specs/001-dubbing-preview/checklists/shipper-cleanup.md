# Checklist phạm vi dọn dữ liệu tạm Shipper

**Mục đích** Kiểm tra yêu cầu dọn dữ liệu của Project `proj-1798161411813012800-34728`.

**Ngày** 2026-12-25

**Tài liệu** [Kế hoạch](../plan.md) và [quyết định dọn nhóm 2A, 2B](../research.md).

Reviewer đánh dấu khi yêu cầu đủ rõ và kiểm chứng được. Dấu kiểm dành cho chất lượng yêu cầu.

## Phạm vi và ngoại lệ

- [ ] CHK001 Yêu cầu có gắn phạm vi với ID Project và yêu cầu xác minh job, đường dẫn tuyệt đối, nguồn gốc và khả năng tái tạo của từng tệp? [Completeness]
- [ ] CHK002 Yêu cầu có quy định giữ nguồn, cả bản xuất lưu trong hồ sơ, Film Bible, DB, báo cáo, mã, prototype TSV và dữ liệu của các phim khác, kể cả trong batch-evidence? [Clarity]
- [ ] CHK003 Yêu cầu có quy định bỏ qua đường dẫn qua junction/reparse point và tệp có liên kết hoặc quyền sở hữu chưa xác minh? [Edge Case]
- [ ] CHK004 Yêu cầu có cấm chạy lại video, QA và AGY, can thiệp desktop, sửa mã và đụng đến phim đang chạy song song? [Consistency]

## Nghiệm thu

- [ ] CHK005 Yêu cầu có quy định verifier độc lập duyệt danh sách đường dẫn tuyệt đối trước khi xóa và so sánh danh sách này với kết quả sau khi dọn? [Measurability]
- [ ] CHK006 Yêu cầu có quy định báo số tệp, số byte theo ổ và phân biệt tổng kích thước tệp với số đo dung lượng trống của ổ đang được dùng song song? [Measurability]
