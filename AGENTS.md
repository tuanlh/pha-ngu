# Phá Ngữ

1. Mọi agent kể cả verifier bắt đầu bằng [Graphify cục bộ](.specify/memory/workflow.md#graphify) trước khi lập kế hoạch, sửa hay kết luận. Tra `query`, `affected`, kiểm HEAD và đối chiếu worktree. Báo từ khóa, bằng chứng và lý do tra trực tiếp nếu cần.
2. Trước mỗi lần giao, chạy, kiểm hoặc tiếp tục, đối chiếu kết quả, checkpoint, tiến trình, đầu vào, cấu hình, phạm vi và tiêu chí. Dùng lại điểm khóa khi đầu ra và tiêu chí giữ nguyên. Chỉ chấm mù phần mới, thay đổi và ảnh hưởng trực tiếp. Không dịch, QA hay chấm lại đối chứng để lập bảng hoặc đổi verifier. Muốn chấm lại phải nêu lý do, phạm vi tối thiểu, quota dự kiến và chờ Tuan duyệt rõ ràng. Chỉ làm trong phạm vi duyệt. Giao việc theo [mẫu](.specify/templates/handoff.md).
3. Giữ mọi quy tắc dự án. Cần ngoại lệ thì dừng, trình Tuan lý do, lợi hại và đánh đổi trước khi làm. Hỏi trước khi push main. Không xóa work/, job, đầu ra, JSON, log hay trung gian nếu Tuan chưa yêu cầu.

## Đọc theo việc

Chỉ đọc các mục áp dụng, cộng dồn khi giao nhau. Trong [feature](specs/001-dubbing-preview/), tra mục liên quan trong tasks.md và [constitution](.specify/memory/constitution.md). Trước mọi sửa đổi đọc toàn constitution, [quy trình sửa](.specify/memory/workflow.md#sửa-và-nghiệm-thu), các phần liên quan trong spec.md, Sổ quyết định và cập nhật research.md, plan.md, hợp đồng, tasks.md, qa.md và chuyên đề tương ứng (translate-loop, mix, tts-voice, de-xuat-*.md). Lịch sử không cấp phép chạy lại.

- Giao diện và dọn tệp xem [GUI](.specify/memory/workflow.md#gui) và [dữ liệu](.specify/memory/workflow.md#dữ-liệu) theo phạm vi.
- QA media chỉ dùng mẫu cắt sẵn, phim gốc đầy đủ chỉ khi Tuan yêu cầu rõ. Khớp ID Project đã xác nhận ở SQLite, Bible và job, không đoán theo tên. Giữ đúng đoạn, mốc gốc, ngữ cảnh và Bible được duyệt, tách thử nghiệm khỏi Project thật. Một lượt GPU trên toàn máy. Theo [T131](docs/phat-trien.md#đo-hiệu-năng-khi-qa-video) cho cả stage, retry, resume. Lưu CPU, RAM, GPU, VRAM, I/O và thời gian từng bước và toàn lượt kể cả lỗi. Chậm bất thường, sai hash hay lỗi đo phải dừng trước bước kế, giữ hồ sơ, sửa nguyên nhân, đo lại cùng tải và cache, kiểm chất lượng mới tiếp tục.
- Rà video phải sửa app trước, chỉ vá đầu ra cần Tuan duyệt. Đảo vai/ngôi, mất phủ định hay sai nghĩa nặng phải báo Tuan ngay, chặn hoàn tất và giao đến khi sửa gốc, không đổ cho model. Mỗi sửa OCR, ASR hay dịch phải tổng quát, không gắn riêng phim, thêm unit test và xác minh hồi quy các ca cũ trên các video đã thử theo quy tắc quota.
- Chấm mới chỉ bằng chữ theo [yêu cầu](specs/001-dubbing-preview/spec.md#bảng-chuẩn-codex) và [quy trình](specs/001-dubbing-preview/plan.md#bảng-chuẩn-codex), thay chỉ dẫn cũ. Lập từ nguồn chữ và khóa chuẩn độc lập trước khi xem ứng viên, giữ kín với bên dịch. Sai nguồn, thiếu ID hay lệch mốc phải dừng. Chỉ phát một ứng viên ẩn danh mới kèm chuẩn, cấm ảnh, audio, Vision và đối chứng cũ. Khóa điểm trước mở mã.

## AGY tự chủ trên Windows

Chỉ phiên AGY tự chủ dùng toàn quyền tài khoản hiện tại, không hạn chế shell, công cụ, scratch hay đường dẫn. Không nâng quyền, đổi chính sách chung hoặc ảnh hưởng ứng dụng khác. Không cấp đáp án, đường dẫn kho chuẩn hay đối chứng cho bên dịch. Cùng quyền không bảo đảm cách ly. Giữ hợp đồng đầu ra, đo đạc và dừng theo lệnh chủ, chậm bất thường hoặc lặp. Quy tắc này không tự cấp phép chạy.
