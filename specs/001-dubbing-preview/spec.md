# Feature Specification — Thuyết minh mẫu phim Trung

**Feature Branch**: `001-dubbing-preview`  
**Created**: 2026-12-02  
**Status**: Implemented for selected files

## User Scenarios & Testing

### US1 — Tạo và mở video thuyết minh (P1)

Người dùng chọn MP4 tiếng Trung, thuyết minh toàn bộ tệp, rồi mở MP4 tiếng Việt bằng trình phát Windows. Tệp thử 180 giây được chuẩn bị riêng. Kiểm tra phần sau phút thứ ba bằng video tổng hợp và probe đầu ra.

### US2 — Điều khiển và phục hồi (P1)

Người dùng nhìn thấy bước hiện hành, tiến độ và thông tin sức khỏe, có thể tạm dừng, tiếp tục hoặc mở lại ứng dụng để tiếp tục. Kiểm tra bằng pause giữa stage, restart ứng dụng, tiếp tục và xác nhận stage trước không chạy lại.

### US3 — Kiểm tra bằng từng module và qua GUI (P2)

Người duy trì gọi stage độc lập, đối chiếu bằng chứng GPU, rồi verifier chạy luồng GUI và kiểm tra đầu, giữa, cuối video.

### Edge Cases

Đường dẫn Unicode và khoảng trắng, video thiếu audio, đuôi sai, tệp biến mất, GPU thiếu hoặc hết bộ nhớ, model chưa được cài, đóng app đang chạy, video ngắn hơn 180 giây, khoảng lặng.

## Requirements

- **FR-001** — Nhận MP4 tiếng Trung, giữ nguồn và xử lý toàn bộ tệp người dùng chọn khi bấm bắt đầu. Chế độ cắt chỉ dùng trong CLI QA hoặc checkpoint preview cũ.
- **FR-002** — Stage cắt/chuẩn bị, tách lời, ASR, dịch, giọng, xuất có biên kiểm thử riêng. GPU dùng cho video và cả ba stage suy luận.
- **FR-003** — MP4 thành phẩm sử dụng một giọng Việt cố định, giữ khung hình/tốc độ, cân âm nguồn và canh lời theo thời gian.
- **FR-004** — GUI Windows tiếng Việt với ba màn hình tách biệt, icon, trạng thái từng stage và nút mở kết quả.
- **FR-005** — Điều phối nền, có pause/resume, trạng thái bền vững theo stage và checkpoint tối đa 120 giây. Phát hiện UI quá hạn và pipeline thiếu dấu sống.
- **FR-006** — Tác vụ dev song song có chủ sở hữu và verifier độc lập xác nhận từng task, tăng tốc, GUI và nội dung mẫu.

### Key Entities

Job, checkpoint, stage, phát ngôn nguồn/dịch/tổng hợp, MP4 thành phẩm.

## Success Criteria

- **SC-001** — Xuất MP4 phát và giải mã được, giữ chiều dài, kích thước và tốc độ khung hình của tệp đã chọn.
- **SC-002** — Telemetry cho thấy CUDA/NVENC và đích CUDA ở toàn bộ stage suy luận, lưu thời gian chạy.
- **SC-003** — Kiểm tra độc lập đầu, giữa, cuối đánh giá giọng, nghĩa, nhạc nền và đồng bộ, ghi rõ lỗi nghe được.
- **SC-004** — UI phản hồi khi chạy, pause dừng tiến trình, resume dùng checkpoint, và phép thử quan sát một mốc 120 giây.
- **SC-005** — Lần mở đầu có CTA chọn phim, khi chạy chỉ thấy thông tin xử lý, chỉ có kết quả khi xuất thành công.

## Assumptions

Cài một lần qua mạng nếu cache thiếu. Xử lý offline. GUI và orchestrator Rust, dùng runtime mô hình ngoài tiến trình. Tệp mẫu và dữ liệu xử lý nằm ngoài Git.
