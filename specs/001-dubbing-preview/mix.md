# Trộn âm bước xuất (3 stem)

Tài liệu mô tả cách `src/mix.rs` và `export()` trong `src/media.rs` trộn M&E (`backing.wav`), giọng gốc (`vocals.wav`) và giọng Việt (`voice/`) thành MP4. Nguồn đề xuất: tài liệu nghiên cứu "cải thiện trộn âm 3 stem" (TDS-AUDIO-3STEM-VO-VN v2.0). Bằng chứng đo nằm ở mục T074 trong [qa.md](qa.md).

## Vấn đề của bản cũ

- Giọng gốc chỉ hạ 16,5 dB mà `vocals.wav` thường rất to (khoảng -7 LUFS khi nói), nên giọng gốc vẫn nghe rõ dưới giọng Việt.
- M&E giữ 0 dB, chỉ có nén nhẹ, nên nhạc nền và tiếng đánh nhau lấn giọng Việt.
- Giọng Việt cân theo RMS của giọng gốc (dao động theo từng câu), tăng tốc `atempo` tới 4 lần.
- Đồ thị ffmpeg đổi mono sang stereo bằng `aformat`, làm giọng Việt và đường bao hạ nhỏ -3 dB mỗi kênh.
- Không chuẩn hóa loudness tổng, không kiểm tra true peak sau AAC.

Đo trên bản cũ, tỷ lệ giọng Việt trên nền (DBR, tính bằng LU trong các đoạn có thuyết minh): trung vị 5,2 đến 11,5 LU, có đoạn nhạc chiến đấu âm.

## Thiết kế mới

1. **Mức giọng Việt**: mỗi câu đo loudness K-weighted (BS.1770) có ngưỡng gate, đưa về mức neo -18 LUFS, hơi lệch theo giọng gốc quanh câu (30 %, kẹp -3 đến +2,5 dB). Fade 15 ms, peak tối đa 0,98.
2. **Tốc độ đọc**: `plan_fit` cho mượn tối đa 400 ms khe trống phía sau, mềm 1,25 lần, cứng 1,6 lần; vượt khe được phép tới 1500 ms trước khi cắt. Thống kê vượt ngưỡng được ghi vào `mix-report.json`.
3. **Đường bao hạ nền** tất định (cosine nâng) từ thời điểm đọc đã biết, thay cho `sidechaincompress`: hạ xong 80 ms trước âm tiết đầu (attack), giữ 250 ms sau câu, nhả 450 ms (giọng gốc) hoặc 550 ms (M&E).
   - Giọng gốc: hạ thích ứng để giọng Việt hơn giọng gốc khoảng 18 LU (kẹp 12 đến 34 dB). Mỗi đoạn đo loudness giọng gốc thật rồi mới tính độ hạ.
   - M&E: tách 3 dải (300 và 4500 Hz), nhân từng dải với đường bao riêng (T104 chỉnh lại để không gây cảm giác phập phồng nhạc nền):
     - Nối các câu cách nhau dưới **3,0 s** (`ME_GAP_MERGE_FRAMES`), vào mượt **200 ms** (`ME_ATTACK_FRAMES`), nhả mượt **1,2 s** (`ME_RELEASE_FRAMES`).
     - M&E giữa câu (300–4500 Hz) chỉ hạ nhẹ tạo khoảng trống cho giọng nói (**0 đến 7,5 dB**, hệ số `0,85` trên mức dư so với DBR mục tiêu `8,0 LU`); hai dải trầm (<300 Hz) và cao (>4500 Hz) gần như giữ nguyên (**0 đến 1,875 dB**, `ME_EDGE_SHARE = 0,25`) để nhạc nền không bị phập phồng.
   - Các câu cách nhau dưới 500 ms (giọng gốc) hoặc **3,0 s** (M&E) gộp thành một đoạn hạ liên tục.
   - Giọng gốc ở phần thoại còn lại đi qua nhánh "bed" (EQ giảm 2,2 kHz, lowpass 5,5 kHz) để bớt tranh formant.
4. **Chuỗi giọng Việt**: highpass 85 Hz, EQ nhẹ (250 Hz -1,5 dB, 3,2 kHz +1,5 dB), nén 2,5:1; đổi dual-mono bằng `pan=stereo|c0=c0|c1=c0` (không còn mất 3 dB).
5. **Master**: lượt 1 đo `ebur128` của bản trộn và của riêng giọng Việt; gain tuyến tính để bản trộn đạt khoảng -16 LUFS nhưng giọng Việt không dưới -18 LUFS và nền không quá -14 LUFS (khoảng gain -6 đến +8 dB). `alimiter` 0,794 (-2 dBFS) chạy ở 192 kHz để true peak thật nằm dưới -1 dBTP. Mã hóa AAC 224k 48 kHz stereo.
6. **QC sau AAC**: đo lại loudness và true peak trên bản nháp; nếu I ngoài [-18,5, -14,0] hoặc true peak trên -1 dB thì chỉnh gain hoặc limiter và mã hóa lại một lần. Đo thêm mono fold-down (năng lượng bảo toàn) và ghi vào báo cáo.
7. **Báo cáo**: `mix-report.json` cạnh `result.mp4` (fit, độ hạ, loudness, true peak, gain master) và một dòng tóm tắt trong log export.

## Chẩn đoán

- `DUB_MIX_DIAG=1` xuất thêm `bed.wav` và `vo.wav` (f32, có gain master, chưa limiter) để đo DBR theo từng đoạn.
- `qa/mix_verify.py <job-id>` chạy `qa stage <id> export` với `DUB_MIX_DIAG=1`, dựng lại đồ thị cũ chính xác trong `qa-mix-old/` rồi in DBR, loudness, true peak trước và sau. `qa/mix_spans.py` in bảng từng đoạn, `qa/mix_report.py` là thư viện đo.
- Dọn file trung gian đã bị khóa cứng (T075): chạy `qa` hay app không còn xóa gì trong `work/`.

## Chưa làm (có trong tài liệu nghiên cứu)

Nén sidechain đa dải theo thời gian thực, de-esser động, reverb `afir`, xử lý Mid/Side, bảo vệ OST/VAD, ngân sách âm tiết Hán-Việt trong vòng rút gọn câu. Đường bao tất định đã cho DBR đạt mục tiêu mà không cần các bước này.

## Giới hạn lời dịch ở mép cuối video

T119 truyền thời điểm kết thúc video từ bộ xuất sang worker dịch. Ngân sách âm tiết của câu cuối bị chặn ở mốc đó trước khi gọi model. Những lần chạy dịch riêng không có mốc kết thúc vẫn dùng cơ chế ngân sách cũ. Kết quả đo trước và sau nằm trong qa.md.

Khi câu cuối vẫn dài hơn chỗ còn lại ngay cả ở tốc độ tối đa, thử cho lời đọc bắt đầu sớm tối đa 400 ms. Ở cặp câu cuối, chỉ đặt lại ranh giới khi cả hai bản thu dự kiến lọt trong thời lượng với tốc độ tối đa hiện có và có phần dự phòng cho bộ lọc tốc độ. Giữ mốc phụ đề, độ dài phim và trần tốc độ. Nếu thiếu chỗ, báo số câu bị cắt trong báo cáo trộn.
