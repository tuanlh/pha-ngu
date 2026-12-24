# Benchmark tăng tốc trên Windows

Phép đo ASR hiện hành cho Qwen3-ASR 1.7B nằm ở [T130](qa.md#t130--cô-lập-và-tối-ưu-thời-gian-asr). Các số bên dưới là phép đo T009–T011 của phiên bản trước.

- [x] T009 Lưu mẫu MP4 đúng 180 giây trong samples và cố định đầu vào.
- [x] T010 Đo lại từng công đoạn và lấy mẫu CPU toàn máy, GPU, bộ nhớ, NVENC/NVDEC.
- [x] T011 Thử mức đồng thời trong từng công đoạn trên cùng dữ liệu, đo lại thay đổi thắng và kiểm tra sản phẩm với agent độc lập.

## Đầu vào và phương pháp

- `samples/TaoHoaLinhHo-3min-1080p.mp4` là đoạn 180,000 giây, 1920 × 1078, 30 fps. SHA-256 `5EAFD89F018619088945C8EB2B772DB1DE758370DA444F63A43871547BA1126D`.
- Baseline dùng RTX 5060 Ti 16.311 MiB và Core i5-14600KF 14 nhân / 20 luồng. Dùng tiến trình mới và thư mục đầu ra mới. Bộ nhớ đệm đĩa, driver và CUDA giữa các lượt có thể còn nóng.
- Một lượt chạy tại một thời điểm. Lượt cô lập dùng cùng bộ đầu vào trung gian của job baseline `00000000000001796195176299992700-4452`. So sánh cỡ batch hoặc luồng ở đúng công đoạn, giữ nguyên mô hình và dữ liệu.
- `qa/benchmark.py` lấy mẫu 400 ms. GPU và VRAM là số liệu cả card, CPU là tỷ lệ của cả máy. Chuyển stage theo stdout nên số liệu gần ranh giới có sai số lấy mẫu. Thời lượng stage dùng đồng hồ monotonic của chương trình.
- Media prep 16,866 giây được báo riêng. Ứng dụng preview hiện còn chuẩn bị lại MP4 đầu vào, kể cả tệp đã cắt. Tổng xử lý chính được tính từ bước tách thoại.

## Baseline

| Stage | Giây | GPU trung bình | VRAM đỉnh MiB | CPU máy trung bình |
| --- | ---: | ---: | ---: | ---: |
| Tách thoại | 34,654 | 82,88% | 4.579 | 18,20% |
| Nhận dạng | 20,964 | 40,06% | 3.297 | 17,36% |
| Dịch | 14,097 | 68,09% | 9.821 | 28,30% |
| Tạo giọng | 11,967 | 16,00% | 1.813 | 17,53% |
| Xuất MP4 | 13,617 | 6,21% | 1.174 | 11,16% |
| **Tổng chính** | **95,299** | | | |

Giai đoạn chuẩn bị đạt NVENC trung bình 97,5%. Bước xuất có NVDEC đỉnh 98% trong phần giải mã kiểm tra. Số GPU tính toán thấp không phản ánh tải các phần cứng video này.

## Các lượt chạy cô lập

| Công đoạn | Cấu hình | Giây | VRAM đỉnh MiB |
| --- | --- | ---: | ---: |
| Tách thoại | Batch 2 / 4 / 6 | 34,621 / 34,138 / 34,190 | 4.560 / 6.787 / 8.982 |
| Nhận dạng | 1 / 2 / 4 CUDA worker | 20,485 / 21,303 / 24,458 | 3.334 / 3.674 / 4.974 |
| Dịch | 4 / 6 / 8 slot | 14,380 / 13,320 / 13,926 | 9.805 / 10.318 / 11.043 |
| Tạo giọng | Một tiến trình, batch 1 | 17,654 | 1.731 |
| Tạo giọng | Một tiến trình, batch 8 | 13,255 và 14,731 | 1.791–1.864 |
| Tạo giọng | Một tiến trình, batch 16 | 11,366 | 1.855 |
| Tạo giọng | Một tiến trình, batch 32 | 10,754 và 13,961 | 2.056–2.081 |
| Tạo giọng | Hai tiến trình, mỗi tiến trình batch 8 | 11,980 | 2.637 |
| Xuất MP4 | Poll sau khi pipe đóng 5 ms | 10,146 | 1.212 |

TTS đo đủ 58 câu cho các lượt thành công, bao gồm khởi tạo, suy luận và ghi WAV. Lượt dùng hai tiến trình chạy hai nửa cùng lúc, cộng cả thời gian sắp lại manifest. Baseline E2E với một tiến trình batch 8 là 11,967 giây. Một lượt cô lập batch 8 dừng giữa chừng vì Windows từ chối thao tác thay thế checkpoint. Lượt đó được loại khỏi bảng. Sau khi bổ sung retry có giới hạn cho thao tác thay thế nguyên tử, hai lượt batch 8 đều hoàn tất.

Giữ cấu hình 2 cửa sổ tách thoại, 1 worker nhận dạng, 4 slot dịch và batch 8 tạo giọng. Batch tách thoại lớn hơn dùng nhiều VRAM hơn cho mức cải thiện dưới 0,5 giây. Worker ASR nhiều hơn chậm hơn và trả cùng JSON. Dịch 6 slot nhanh hơn khoảng 1 giây ở lượt đo đơn và có biến thể câu chữ. Với tạo giọng, batch 32 và hai tiến trình chưa cho lợi ích ổn định so với batch 8. Đã áp dụng giảm chờ tiến trình FFmpeg khi xuất. Bản thử xuất riêng giữ cùng hash packet video và WAV thuyết minh. Sai khác PCM AAC sau giải mã có RMS thấp hơn bản gốc 55,37 dB và không đổi tại các mốc thoại đã kiểm tra.

## Kiểm tra độc lập

- **T009 đạt.** SHA-256 của tệp trong `samples/` khớp với đoạn cắt gốc đã lưu ở `work/source-preview-3min.mp4`. `ffprobe` xác nhận cả hai stream dài đúng 180,000 giây, video H.264 có 5.400 khung ở 1920 × 1078 và 30 fps. Nhật ký baseline ghi đúng đường dẫn mẫu này.
- **T010 đạt.** Tệp CSV baseline có 276 mẫu từ 0,040 đến 112,153 giây. Tổng sáu stage từ nhật ký là 112,165 giây, đối chiếu được với 112,267 giây đồng hồ của CLI. Số CPU thuộc toàn máy và số GPU thuộc cả card. Phép đo ghi nhận tải NVENC, NVDEC riêng với tải tính toán GPU. Hai mẫu `Idle` của bản thu đầu thể hiện thời gian khởi chạy tiến trình.
- **T011 đạt.** Hai tiến trình CUDA tạo 29 WAV mỗi bên, có khoảng ghi WAV giao nhau khoảng 1,29 giây. Manifest gộp giữ đủ 58 lời, đúng văn bản, thứ tự và mốc so với baseline. Toàn bộ WAV là mono PCM 16-bit 48 kHz. Một lượt chạy hai tiến trình chưa cho lợi ích ổn định để thay đổi mặc định.
- Job chạy lại `00000000000001796195627739042500-29840` có 58 dòng ASR giống hệt baseline. Ba trong 58 câu dịch có biến thể câu chữ, tám mốc đã đối chiếu với mẫu giữ ý và thời điểm. Toàn bộ WAV hợp lệ, tỷ lệ WAV trên thời gian dành cho câu nói có trung vị 0,796 và tối đa 2,4× ở cả hai lượt. Bản phối mới đo −17,6 LUFS và −3,1 dBTP.
- Cả hai MP4 dài 180,000 giây, H.264 1920 × 1078 30 fps với 5.400 khung, AAC stereo 48 kHz tag `vie`. SHA-256 packet video trùng nhau. CUDA giải mã bản mới với 0 lỗi và một lượt giải mã toàn bộ bằng `ffmpeg -xerror` cũng trả mã 0. Đây là phép đo trên một mẫu, với bộ nhớ đệm có thể còn nóng giữa các lượt.
- Kiểm tra lại mã nguồn đạt 17 bài kiểm thử Python, gồm giữ thứ tự các cửa sổ ASR chạy đồng thời và thử thay checkpoint khi handle Windows đang giữ tệp. Ba bài kiểm thử Rust, Clippy và kiểm tra cú pháp hai công cụ benchmark đều đạt.

## Xác nhận end-to-end sau chỉnh sửa

Job `00000000000001796195627739042500-29840` xử lý chính trong **87,847 giây** so với **95,299 giây** ở baseline cùng mẫu, giảm 7,452 giây trong hai lượt đo. Thời gian chuẩn bị media 16,529 giây được báo riêng. Xuất MP4 mất 7,595 giây ở lượt E2E này, so với 13,617 giây baseline và 10,146 giây ở lượt xuất lại cô lập với cùng WAV. Tốc độ từng lượt còn chịu ảnh hưởng của cache và tải Windows.

| Stage | Giây sau chỉnh sửa |
| --- | ---: |
| Tách thoại | 32,891 |
| Nhận dạng | 20,733 |
| Dịch | 14,799 |
| Tạo giọng | 11,829 |
| Xuất MP4 | 7,595 |

MP4 giữ 180,000 giây, 5.400 khung hình 1920 × 1078 ở 30 fps, AAC 48 kHz stereo có tag vie. Giải mã CUDA toàn bộ có 0 lỗi. SHA-256 thành phẩm là `993CD8FDE5C86612FA16E5442926266E88B23FE41F2FAD5B224D85558D7DA7E8`. Dữ liệu thô nằm trong `work/perf-*/telemetry.csv`, số liệu tổng hợp nằm trong `work/perf-*/summary.json`.

## T131 — Mốc so theo tải

Mẫu cắt p2t1-12min.mp4, 720 giây, OCR 295 cue, 296 dòng, job mới, nguồn và trọng số đã có trên máy. Dùng số T129 theo job và thay riêng ASR bằng số worker T130 có stem và OCR sẵn. Mốc ASR 39,243 giây chặt hơn tổng ba lệnh 39,714 giây gồm cả FFmpeg và ffprobe. So theo ngưỡng vận hành trong [hướng dẫn](../../docs/phat-trien.md#đo-hiệu-năng-khi-qa-video). Số liệu hiện tại trong [QA](qa.md#t131--đo-hiệu-năng-qa). Không coi lần chạy dừng giữa chừng là mốc hoàn thành.

### T132 — Cách đọc báo cáo AGY

Đơn vị giây. `calls` có mốc gốc và các khoảng rời nhau theo lần thử. `queue` chờ semaphore, `prepare` lấy phiên và chuẩn bị dữ liệu, `start_check` kiểm tra hoặc tạo tiến trình, `submit` đến lúc ghi xong stdin, `to_init` đến sự kiện init nếu có, `response` đến kết quả sau init hoặc sau khi ghi xong trên phiên ấm. `local` gồm dọn tệp và ghi log, `backoff` là thời gian ngủ thật, `incomplete` là khoảng chưa phân tách được khi lỗi. `cold_to_init_s` từ trước kiểm tra tiến trình tới lúc đọc init bao gồm cả ghi stdin, không cộng lần hai. CLI không cung cấp riêng thời gian máy chủ, mạng hoặc khởi động nội bộ. `first_step` là lúc đọc sự kiện đầu, không phải thời gian đến token đầu.

`request_windows` tính hợp các khoảng theo loại việc. `active` nhóm theo Bible, ảnh, Vision, main, review, fix và bỏ chờ semaphore cùng backoff. `wall` tính mỗi thời điểm một lần, `parallel` khi ít nhất hai việc cùng chạy, `exclusive` khi chỉ một loại hoạt động. `outside_active_s` còn gồm khởi động worker, ghép dữ liệu, thời gian chờ không chồng lấp và kết thúc. `last_dialogue_stream` tách luồng kết thúc cuối theo loại yêu cầu và phần còn lại trong pha thoại khi dùng lịch tuần tự giữa Vision và dịch. Đây là số đo theo lịch thực, không dự đoán thay đổi khi bỏ một bước. `front.parallel` đo phần giao giữa chuẩn bị Bible và cắt ảnh. Tổng thực và chốt dừng lấy từ hồ sơ T131.

Khi có mốc `prepared`, `prepare` kết thúc sau khi dựng văn bản và ghi ảnh cục bộ. `dispatch` là khoảng từ mốc đó tới lúc vào kiểm tra tiến trình. `submit` chỉ đo gửi văn bản qua stdin đến CLI. CLI đọc ảnh cục bộ và gửi lên dịch vụ trong cửa sổ phản hồi, chưa cung cấp mốc để trừ thời gian tải ảnh từ thời gian xử lý phía máy chủ.

`summary.json` theo dõi `cpu_core_pct` theo luồng logic do hệ điều hành báo, tính trung bình từ chênh lệch bộ đếm ở hai đầu cửa sổ. Đỉnh lấy theo các khoảng giữa hai mẫu liên tiếp. `samples.jsonl` giữ bộ đếm bận và rỗi để kiểm lại từng luồng.

Các sự kiện `*_model_device` và `voice_codec_device` ghi vị trí tham số sau khi nạp trọng số. Đối chiếu PID và khoảng thời gian với tải GPU toàn card. Thời gian nạp có thể gồm đọc đĩa, tạo mô hình và đưa trọng số vào VRAM. Chưa đo riêng thời gian truyền tensor hoặc gọi từng kernel.
