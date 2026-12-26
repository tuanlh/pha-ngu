# Checklist yêu cầu QA Vision Phần 01

**Phạm vi** kiểm độ rõ của yêu cầu QA Project Mang Siêu Thị Về Cổ Đại Xưng Bá trong [spec.md](../spec.md). Verifier đánh dấu mục đã rà.

## Phạm vi và nối đoạn

- [x] CHK001 Yêu cầu có xác định duy nhất Project, tệp nguồn và phần được phép chạy không? [Completeness]
- [x] CHK002 Yêu cầu có xác định mốc phim gốc, quyền sở hữu cue và cách truyền ngữ cảnh mà không xuất lặp không? [Clarity]

## Thí nghiệm và nghiệm thu

- [x] CHK003 Yêu cầu có xác định đầu vào khóa chung và khác biệt Vision của từng nhánh A/B/C không? [Consistency]
- [x] CHK004 Yêu cầu có xác định cách đếm input, cache, output gồm thinking, request, quota và tài nguyên mọi lượt không? [Measurability]
- [x] CHK005 Yêu cầu có đặt cổng trước đoạn sau cho lỗi nặng, chậm bất thường và chấm mù độc lập đủ cue không? [Coverage]
- [x] CHK006 Yêu cầu có xác định nơi B lưu kết quả thử và việc giữ nguyên mặc định sản xuất không? [Edge Cases]

## Phép thử D trên đúng mẫu đầu

- [ ] CHK007 Yêu cầu D có xác định 337 cue, cùng dữ liệu khóa trước A và điểm dừng riêng trước đoạn sau không? [Completeness, Spec §Phép thử D]
- [ ] CHK008 Yêu cầu có xác định thứ tự cờ dịch giả, rà chữ độc lập, khóa danh sách rồi mới đọc ảnh không? [Consistency, Spec §Phép thử D]
- [ ] CHK009 Yêu cầu có phân biệt số cue nghi vấn với số cue mở rộng và thời gian rà/sửa với thời gian Vision không? [Measurability, Spec §Phép thử D]
- [ ] CHK010 Yêu cầu có giữ kín mapping, nhãn của đối chứng và các ca lỗi đã biết tới đúng thời điểm không? [Coverage, Spec §Phép thử D]

## Phép thử E

- [ ] CHK011 Yêu cầu có xác định phạm vi đầu vào, quyền đọc/ghi và dữ liệu phải cách ly khỏi E không? [Completeness, Spec §Phép thử E]
- [ ] CHK012 Yêu cầu có phân biệt một mục tiêu tự chủ với các bước runner được phép điều khiển không? [Consistency, Spec §Phép thử E]
- [ ] CHK013 Yêu cầu có định nghĩa cổng thời gian, lặp thao tác và cách giữ partial khi dừng không? [Measurability, Plan §Kế hoạch QA riêng]
- [ ] CHK014 Yêu cầu có phân biệt công cụ được cấp với thao tác thực và cách báo usage không quan sát được không? [Coverage, Spec §Phép thử E]
- [ ] CHK015 Yêu cầu có giới hạn verifier chỉ chấm E và tái dùng điểm đối chứng khóa không? [Scope, Spec §Phép thử E]
- [ ] CHK016 Yêu cầu lượt E có shell có quy định ranh giới cần kiểm bằng tệp giả và tiến trình con trước khi dùng quota, cùng điều kiện dừng khi chưa xác minh được không? [Measurability, Spec §Phép thử E]
- [ ] CHK017 Ngoại lệ Windows có giới hạn tự duyệt công cụ trong một phiên, ghi rõ phần thay thế CHK016 và giữ phạm vi dữ liệu cùng điều kiện dừng không? [Consistency, Spec §Phép thử E]

## Bảng chuẩn Codex

- [ ] CHK018 Yêu cầu có tách người lập chuẩn trước ứng viên, kho riêng và người chấm chỉ nhận chữ không? [Spec §Bảng chuẩn Codex]
- [ ] CHK019 Có quy định đủ trường, khóa nguồn, phiên bản, mốc, ID và phạm vi nối thêm không? [Plan §Bảng chuẩn Codex]
- [ ] CHK020 Có phân biệt thiếu căn cứ, sai nguồn, tương đương nghĩa và tái dùng điểm không? [Spec §Bảng chuẩn Codex]
- [ ] CHK021 So sánh có phân biệt tập cùng kết luận và tập loại partial, giữ lỗi có chứng cứ và ghi khác biệt về phương pháp chấm không? [QA §E Low chấm chữ hồi cứu ngày 25/12]
- [ ] CHK022 Ngoại lệ Medium một lần có giữ nguyên điểm cũ, kiểm biên nhận Low và đối chiếu toàn bộ chuẩn theo ID, dùng cùng hướng dẫn, khóa trước ghép và đếm thắng, hòa, thua riêng theo độ đủ nguồn không? [Plan §Bảng chuẩn Codex]
- [ ] CHK023 Có phân biệt đọc skill, hành động rà vai đã quan sát, nháp phục hồi và bản bàn giao đủ điều kiện chấm không? [QA §E Low bổ sung rà vai ngày 26/12]
- [ ] CHK024 Lượt sạch có phân biệt kiểm TSV với tự rà vai, đối chiếu chuẩn chữ và tách lỗi đổi thành đạt khỏi lỗi chuyển sang chưa đủ nguồn không? [QA §E Low rà vai với runner Windows đã sửa 26/12]
- [ ] CHK025 Lượt biên tập có kiểm SHA nháp gốc, tách dòng đổi thật khỏi lệch điểm giữa verifier và phân biệt chi phí biên tập với phần lặp của hai phiên không? [QA §Medium biên tập nháp Low gốc ngày 26/12]
- [ ] CHK026 Đoạn 02 có khóa riêng 415 ID, cộng mốc phim đúng một lần và kiểm tám cue nối E Medium đoạn 01 nằm ngoài đầu ra không? [Spec §Phép thử E]
