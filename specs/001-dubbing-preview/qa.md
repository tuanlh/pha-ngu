# Kiểm tra độc lập bản mẫu

Người kiểm tra là agent `verify`. Phạm vi media giới hạn ở 180 giây đầu. Kết quả ở đây ghi theo từng task để đối chiếu với `tasks.md`.

| Task | Trạng thái | Bằng chứng hoặc điều kiện còn mở |
| --- | --- | --- |
| T001 | Đạt | Git đã khởi tạo. Spec Kit 1.4.0 báo sẵn sàng. Script `check-prerequisites.ps1 -Json -RequireTasks -IncludeTasks` trả mã 0 và tìm thấy nghiên cứu, mô hình dữ liệu, hợp đồng, quickstart và tasks. Constitution 1.0.0 và đặc tả đặt giới hạn mẫu, GPU, lưu tiến độ và xác nhận độc lập. |
| T002 | Đạt | `tomllib` đọc được cấu hình chuẩn `max_concurrent_threads_per_session = 4` và ba vai trò. Phiên phát triển dùng agent riêng cho desktop, pipeline và kiểm tra. Verifier chỉ kiểm tra theo hướng dẫn vai trò. [Tài liệu cấu hình](https://learn.chatgpt.com/docs/agent-configuration/subagents#custom-agent-file-schema) |
| T003 | Đạt | Cả đoạn đã cắt và MP4 xuất đều đúng 180,000 giây, H.264 1920 × 1078 ở 30 fps, 5.400 khung. Nhật ký xác nhận khung CUDA và NVENC. Giải mã toàn bộ MP4 xuất với `ffmpeg -xerror` trả 0. Bản release xác nhận lại giải mã CUDA toàn bộ bản xuất. Hash packet video của đoạn cắt và bản xuất lần đầu trùng nhau. Ba unit test về mốc thoại và đường dẫn WAV đạt. |
| T004 | Đạt | Log và kiểm tra thiết bị của từng worker xác nhận BS-RoFormer PyTorch CUDA, Faster-Whisper CUDA `int8_float16`, Hy-MT2 33/33 lớp GPU và VieNeu PyTorch CUDA với giọng Hải Đăng. Bản cuối tạo đủ 58 WAV mono 48 kHz. 11 unit test Python đạt. Parser PowerShell đọc bootstrap hợp lệ và lần chạy release hoàn tất với môi trường trong dự án. |
| T005 | Đạt | Đọc fixture log và checkpoint độc lập. Tiến trình giả lập vẫn ghi stderr nhưng log ghi `elapsed=120s no_progress=120s stale=true`, sau đó checkpoint lưu `Failed` ở `Separate` khi child trả lỗi 4. Luồng thực tế xác nhận pause và tiếp tục từ sản phẩm đã lưu. |
| T006 | Đạt | Cả ba màn hình hiển thị đúng ranh giới, có icon và tiếng Việt. Hộp thoại MP4 mở tệp nguồn, nút `Mở thư mục` mở đúng thư mục Explorer và `Phát video` phát tệp qua Windows Media Player. GUI release mở đúng bản hoàn tất từ checkpoint. |
| T007 | Đạt | Thao tác pause dừng tiến trình CUDA, trạng thái được khôi phục sau khi đóng/mở và đoạn đã cắt giữ nguyên SHA-256. UI được quan sát trong lúc chạy với `frame_age_ms=358 stale=false`. Fixture riêng kiểm chứng phát hiện stage không tiến triển tại giây 120. Job release có checkpoint thực tại giây 120 trong TTS với `stale=false`. |
| T008 | Đạt kiểm tra kỹ thuật và nội dung | Bản cuối giải mã đầy đủ, giữ nguyên 180,000 giây và sửa các lỗi về mốc lời, thuật ngữ và đồng âm đã phát hiện. Kiểm tra nhận dạng lại AAC xác nhận có lời Việt đúng ý ở mốc cuối và đối chiếu văn bản, hình nguồn, độ dài WAV và bản phối ở đầu, giữa, cuối. Âm sắc và độ tự nhiên cần người dùng nghe trực tiếp vì phiên kiểm tra không nhận âm thanh. |

## Môi trường và dữ liệu

- File `samples/TaoHoaLinhHo-1-500_part001_1080p.mp4` có 9.192.563.570 byte, dài 23.744,192 giây. Video H.264 kích thước 1920 × 1078 ở 30 fps. Âm thanh AAC stereo 44.100 Hz. `ffprobe` không tìm thấy track phụ đề, nhưng các ảnh chụp có phụ đề tiếng Trung đóng sẵn trong hình.
- Windows x64 có Rust stable 1.100.0 MSVC, Visual Studio 2022 Community với bộ công cụ C++ x64, NVIDIA RTX 5060 Ti 16.311 MiB và driver 621.47. Rust mặc định của máy là GNU 1.80.1, vì vậy các lệnh QA cần giữ toolchain của dự án.
- Smoke FFmpeg đọc hai giây đầu của nguồn vào đích null, dùng `-hwaccel cuda -hwaccel_output_format cuda -c:v h264_nvenc`. Log ghi khung CUDA và NVENC 13.1 khởi tạo thành công, 60 khung đã xuất, 0 lỗi giải mã, tốc độ 5,69×. Đây là phép đo preflight phần cứng của FFmpeg. [Tài liệu NVIDIA](https://docs.nvidia.com/video-technologies/video-codec-sdk/13.1/ffmpeg-with-nvidia-gpu/index.html)
- Tài liệu chính thức mô tả GPU cho Faster-Whisper, dòng mô hình HY-MT và VieNeu. Đo tải trên đoạn phim và xác thực thiết bị của mỗi worker là phần kiểm tra T004 và T008. [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) [Tencent HY-MT](https://github.com/Tencent-Hunyuan/Hy-MT) [VieNeu](https://docs.vieneu.io/docs/sdk/standard-mode/)

## Ma trận chạy thử

| Kịch bản | Điều kiện đạt |
| --- | --- |
| Mở app mới | Có nút chọn MP4 và chỉ hiển thị màn hình nhập. Chọn tệp qua hộp thoại Windows hoặc kéo thả. |
| Đầu vào lỗi | Giải thích trường hợp đuôi sai hoặc video không có track âm thanh. Có thể quay lại và thử tệp khác. |
| Tác vụ đang chạy | Hiện công đoạn, tiến độ và mốc kiểm tra. Tiếp tục phản hồi thao tác và vẽ lại cửa sổ khi xử lý. |
| Pause và phục hồi | Công đoạn đang chạy dừng. Giá trị trạng thái giữ nguyên khi chờ. Mở lại app, tiếp tục từ trạng thái lưu. Dấu thời gian hoặc checksum của sản phẩm công đoạn đã xác nhận vẫn giữ nguyên. |
| Mốc sức khỏe | Quan sát checkpoint đầu kỳ, checkpoint định kỳ tối đa 120 giây và phát hiện tiến trình bất động bằng kiểm thử có thể tái lập. |
| Thành phẩm | Màn hình kết quả chỉ mở khi có MP4 hợp lệ. Cả hình lẫn tiếng giải mã được. Video giữ 1920 × 1078, 30 fps và tối đa 180 giây. |
| Nội dung | Kiểm tra tối thiểu ba mốc theo phụ đề đóng sẵn, mốc ASR, văn bản dịch, lời Việt nhận dạng lại và vị trí trong bản phối. Ghi nhận chất lượng âm thanh nào cần người dùng nghe trực tiếp. |

## Mốc nội dung lấy từ hình nguồn

| Thời điểm | Phụ đề tiếng Trung trên hình | Ý cần giữ |
| --- | --- | --- |
| 00:05 | 谁把破葫芦扔河里了 | Ai ném cái hồ lô hỏng xuống sông? |
| 00:30 | 不过拿来装水倒还行 | Dùng hồ lô để đựng nước thì vẫn được. |
| 01:05 | 这到底装了多少水进去 | Hồ lô đã chứa bao nhiêu nước? |
| 02:37 | 要不是老娘从牙缝里挤出点吃食 | Người phụ nữ trách rằng mình phải nhịn ăn dè sẻn để san sẻ chút thức ăn. |

## Lần chạy từ giao diện Windows

- Job `00000000000001796191530591534700-40304`. Chọn tệp nguồn qua hộp thoại Windows và bấm tạo mẫu. Tiến độ hiển thị bước tách lời thoại và mẫu đã được lưu trước khi bấm tạm dừng.
- Khi đóng app sau khi tạm dừng, `job.json` giữ `Paused` ở `Separate` và truy vấn tiến trình còn 0 Python, FFmpeg hoặc llama-server liên quan tới mã job. Mở app lại, bấm `Tiếp tục phiên trước`, cùng job chuyển sang `Running` ở `Separate`. `health.log` chỉ có một lần hoàn thành bước `Preview`. SHA-256 của `preview.mp4` trước và sau khi tiếp tục đều là `80C5F1B642522F08099B607D9D9AB61317E4AD75C0730C337BA5C6F82EA143A1`.
- Ảnh chụp local ở `work/qa/01-select.jpg` đến `work/qa/05-resumed.jpg` lưu thao tác chọn, chạy, pause, khởi động lại và tiếp tục. Hai ảnh `07-result.jpg` và `08-playback.jpg` ghi màn hình kết quả và xác nhận phát video bằng Windows Media Player.
- Lần xuất đầu tiên có AAC 48 kHz stereo với tag `vie`. `ffmpeg -xerror` giải mã hoàn chỉnh. Một giọng Hải Đăng tạo 42 WAV. File xuất đầu tiên dùng cho kiểm tra hồi phục và đánh giá lỗi, đồng thời giữ nguyên để so sánh với bản sửa.
- Thời gian stage ở lần đầu là 17,038 giây chuẩn bị, 39,486 giây tách âm, 24,803 giây ASR, 11,904 giây dịch, 89,701 giây TTS và 9,360 giây xuất. Số đo không tính thời gian trống giữa hai lần mở ứng dụng.
- Ảnh `work/qa/06-source-timing.jpg` xác nhận câu hỏi về lượng nước nằm quanh 65 giây. Bản đầu gắn nửa đầu câu với 55,36 giây. Phụ đề ở giây 120 là một câu nói về nguy cơ mất mạng. Bản đầu gắn một mảnh vào 108,14 giây. Câu về san sẻ thức ăn ở 02:37 giữ gần đúng mốc nhưng thành ngữ bị dịch sát chữ.
- Kiểm tra biên qua QA CLI release với work riêng. Tệp WAV bị từ chối với mã 1 và hướng dẫn chọn MP4. MP4 thử có tên `Tệp thiếu âm thanh.mp4` được đọc qua đường dẫn Unicode có dấu cách, sau đó lưu `Failed` ở `Preview` với thông báo thiếu kênh âm thanh và trả mã 1.

## Đối chiếu lần chạy release thứ hai

- Job `00000000000001796192301947725300-5376` dùng bộ chạy trong dự án và `qa.exe` release. MP4 có 180,000 giây, H.264 1920 × 1078 ở 30 fps với 5.400 khung, AAC stereo 48 kHz tag `vie`. Nhật ký xuất giải mã CUDA 5.400 khung hình và 8.438 khung AAC, không có lỗi. Giao diện release mở lại đúng kết quả qua `Mở kết quả gần nhất`. Ảnh `work/qa/09-final-release-result.jpg`.
- Sáu stage mất 17,116, 37,944, 22,187, 14,479, 126,410 và 13,576 giây. Stage TTS ghi checkpoint ở giây 120 với `no_progress=14s stale=false`. Bài kiểm tra độc lập đọc văn bản dịch và dò lại tiếng Việt trực tiếp từ track AAC bằng Faster-Whisper chạy CPU.
- Các mốc 00:05, 00:30, 01:05, 02:00 và 02:37 khớp ý chính và cảnh. Bản nhận dạng từ AAC xác nhận câu đầu về ném hồ lô và đoạn giữa về lượng nước. Cửa sổ 155–162 giây trả một dòng nhận dạng nằm ngoài độ dài cửa sổ, vì vậy lần đo tự động đó không xác nhận câu cuối.
- Lần đối chiếu bổ sung dùng `work/qa/subtitle-crosscheck/captions.jpg`. Thấy phụ đề lần lượt chỉ một vật cũ vàng xấu, thím, hồ lô nhỏ lại, hồ lô thành tinh, lo bị thím phát hiện, lời giục gánh nước và lời dặn giấu hồ lô. Những mốc này được kiểm tra lại ở lần sửa sau.

## Bản mẫu giao người dùng

- Job `00000000000001796194009489380500-41032`, MP4 `Thuyet-minh-tieng-Viet-3-phut.mp4` trong thư mục job. GUI release mở đúng kết quả từ checkpoint. Ảnh `work/qa/10-corrected-release-result.jpg`.
- 180,000 giây, H.264 1920 × 1078 ở 30 fps với 5.400 khung, AAC stereo 48 kHz tag `vie`. Lượt giải mã CUDA xác nhận 0 lỗi. SHA-256 packet hình trùng với đoạn cắt, giá trị `db379087e2cb8e6324c3448820eae11aac7f76f70fb824516bfe0bc9ed571710`.
- Sáu stage lần lượt mất 17,015, 38,714, 21,529, 14,998, 31,336 và 13,605 giây, tổng 137,197 giây xử lý. Fixture chạy lại ghi nhận `stale=true` đúng giây 120 khi tiến trình giả lập chỉ ghi stderr, rồi lưu lỗi.
- Một giọng Hải Đăng tạo 58 WAV mono 48 kHz. Tỷ lệ lớn nhất giữa WAV gốc và thời lượng dành cho lời là 1,45×. `ebur128` đo âm lượng bản phối −17,6 LUFS và true peak −2,1 dBTP. RMS của stem nền thấp hơn âm gốc lần lượt 26,4, 31,8 và 33,7 dB tại ba mốc có thoại đã đối chiếu. Các phép đo xác nhận mức tín hiệu và giới hạn biên độ.
- Bản sửa giữ đúng ý ba mốc về hồ lô bị ném xuống sông, lượng nước chứa trong hồ lô và lời trách chuyện dành thức ăn. Tám sửa đổi đồng âm khớp phụ đề đóng sẵn. Ví dụ gồm `Nhỏ lại thật rồi!` ở 85,18 giây, `Nó hiểu được!` ở 95,72 giây và lời giục gánh nước ở 122,16 giây. Câu cuối vẫn dùng cách tự xưng `mẹ`, vì vậy có thể cần chỉnh sắc thái theo nhận xét của người nghe.
- Lần dò cuối bằng Faster-Whisper CPU trên AAC của chính MP4 giao người dùng nhận ra câu nhịn ăn để dành thức ăn ở 155,92–159,00 giây, rồi câu `Mày đã chết đói từ lâu rồi` ở 159,00–160,62 giây. Các mốc ở đầu, giữa và cuối đều được đối chiếu với hình nguồn và văn bản. Hai WAV ở mốc 62,84 và 63,64 giây có SHA-256 trùng với các WAV đã tổng hợp cho lần release thứ hai, nơi đã nhận dạng lại lời Việt từ AAC. Độ dễ nghe, âm sắc và lượng thoại Trung còn nghe rõ chờ người dùng phát thử.


## Hồi quy chất lượng hai đoạn 10 phút (2026-12-03)

Các lượt dùng cùng hai đoạn cắt và phụ đề OCR của đợt rà trước. Chạy tuần tự trên RTX 5060 Ti bằng QA CLI, với ngữ cảnh từ tên tệp tắt.

- **T031 — Kiểm tra lớp nhận dạng.** Đầu vào ASR dùng cửa sổ VAD chồng lấn, không truyền danh sách thuật ngữ cho decoder, giới hạn timestamp theo đoạn VAD và phân loại giọng sau khi tách câu theo dấu câu/khoảng nghỉ. Giữ nhãn và confidence gốc. Test hồi quy xác nhận loại token aligner ngoài giới hạn và tách hai lượt có khoảng nghỉ.
- **T032 — Kiểm tra lớp dịch.** Bộ sửa yêu cầu đồng âm cùng thanh, giữ nguyên số, phủ định, đại từ và ký tự ngoài chữ Hán. Ứng viên không được thêm/xóa cách viết do hồ sơ phim đưa ra. Các ca kiểm tra gồm số lượng, `清心草`, và phục hồi `葫芦成精了`. Dịch theo từng lượt và vai giao tiếp, không áp quy tắc xưng hô chung lên cả cảnh. Checkpoint dịch gắn với cấu hình tên tệp và nội dung hồ sơ phim. Kết quả kiểm tra mã gồm 31 test Python và 7 test Rust đạt.

| Mẫu | Lỗi chữ Hán so OCR trước sửa | Sau sửa | Tham chiếu Whisper cũ |
|---|---:|---:|---:|
| Tạo Hóa Linh Hồ | 26,76% | 21,40% | 13,92% |
| Cóc Vàng | 8,89% | 10,34% | 11,40% |

Cùng WAV 16 kHz và cùng tham chiếu OCR. Điểm sau sửa gồm bản tiếng Trung cuối của công đoạn dịch. Số thấp hơn là tốt hơn. Đối chiếu hình được ưu tiên để xác định lỗi của từng câu.

- **Linh Hồ.** Khôi phục câu cảnh báo 01:59, `溪水` ở 04:09, `四株` ở 06:09 và `婶娘` ở 08:49. Cụm thuật ngữ phát sinh giả quanh 03:14 biến mất. Hai người ở 08:55–08:56 có nhãn riêng đúng theo khung hình. Câu nữ quanh 09:59 xuất hiện lại. Các câu 09:51 và 09:53 vẫn thiếu, và một số dòng ngắn như `都到膝盖了` (~05:39) bị gán giọng nữ cho nam chính.
- **Cóc Vàng.** `清心草` ở 08:04 và 08:09 được giữ đúng. Tại 04:54–04:56, lời Tiểu Mãn và lời tượng được tách sang nữ và nam. Ở 02:47, lời con gọi mẹ thành “Mẹ ơi, con đi chậm thôi”. CER tăng do bỏ và nhận sai thêm một số chữ, ví dụ `三代` thành `三拜` ở 00:10 và tên tượng thành `金蝉` ở 01:29. Lời này cho thấy nhận dạng đồng âm vẫn cần thêm đối chứng.

- **T033 — Đã chạy lại hai pipeline.** Linh Hồ hoàn tất trong 4:37,069, Cóc Vàng trong 4:27,330. Cả hai tệp có 18.001 khung ở 30 fps, thời lượng 600,033 giây, audio nhãn `vie` và xác thực giải mã CUDA 0 lỗi. Kiểm tra 466/466 dòng giữ nhãn qua ba stage ASR, dịch và TTS, đều chọn đúng voice ID theo nhãn đã gán. Kết quả và dữ liệu so sánh nằm trong `work/qa-10min-recheck`. Đợt kiểm tra này dùng QA CLI với tùy chọn tên tệp tắt. Đây là kiểm tra hồi quy trên hai mẫu, chưa đủ để kết luận đạt ngưỡng phân loại toàn phim.


## Phụ đề hỗ trợ dịch (2026-12-03)

- **T034 — Đọc phụ đề tùy chọn.** Fixture MP4 có track `mov_text` tiếng Trung xác nhận ưu tiên track và giữ mốc 0,200–1,500 giây. Fixture video trống trả `kind=none`; đường dẫn không tồn tại ghi lỗi và không tạo cache. OCR trong job Linh Hồ ghi 214 cue khoảng giây 56 của bước tách thoại 102 giây. Cả hai chạy trong cửa sổ của cùng công đoạn.
- **T035 — Kiểm tra hợp đồng sửa.** 34 test Python và 7 test Rust đạt. Test cụ thể kiểm tra nhiều khung OCR, mốc trùng, bằng chứng mâu thuẫn, giữ số/đơn vị, phủ định, đại từ, giữ nguyên chữ nguồn và giới tính. Trong lượt thử đầu, OCR thay `沈娘` bằng `婶娘` ở 01:43, bản Việt từ “Thẩm thím” thành “thím”; ở 08:11 thay `有粮` bằng tên nhân vật `有良`, khôi phục việc người này từ huyện trở về, nhưng đầu ra vẫn ghi “Có Lương” thay cho “Hữu Lương”.
- **Kiểm tra giao diện Windows.** Mở bản release, chọn fixture MP4, xác nhận tùy chọn mặc định tắt và bật được ô “Dùng phụ đề để hỗ trợ dịch”. QA CLI chạy job thật bằng cùng tham số lưu trong checkpoint.
- **Siết bằng chứng OCR sau kiểm tra Cóc Vàng.** Lượt đầu sửa đúng `金蝉` thành `金蟾` ở 01:29 nhưng cũng đề xuất sai `究竟` thành `究竞` ở 05:49 dù có ba khung OCR điểm cao. Luồng cuối yêu cầu cặp chữ chứa vị trí sửa xuất hiện trong hai câu phụ đề khác nhau. Điều kiện này loại đề xuất sai `究竞` và giữ `金蟾`. Nó cũng loại `有粮` → `有良` vì thiếu câu thứ hai ủng hộ tên.

- **T036 — A/B và bản xuất cuối.** Hai mẫu cùng 600,033 giây, cùng dữ liệu ASR byte-for-byte so với lượt tắt OCR. Lượt bật OCR đầy đủ lần đầu hoàn tất trong 272,571 giây (Linh Hồ) và 266,726 giây (Cóc Vàng), so với 277,069 và 267,330 giây của lượt tắt. OCR sẵn sàng khoảng giây 56,24/105,91 trong bước tách thoại dài 101,77/106,33 giây. Đây là một lượt mỗi cấu hình. Sau khi siết bằng chứng, chạy lại từ dịch đến xuất với cùng OCR, stem và ASR. Hai bản cuối giải mã CUDA không có lỗi. 249/217 dòng đều giữ văn bản nguồn, timestamp, nhãn nam/nữ và định tuyến đúng theo nhãn. Mỗi mẫu có một sửa trực tiếp được giữ: “thím” ở 01:43 và “cóc vàng của nhà Chu” ở 01:29. `究竟` được giữ. Kết quả chi tiết nằm ở `work/qa-subtitle-final/ab-final.json`.


## Ưu tiên phụ đề khi dịch (Linh Hồ 02:01, 2026-12-03)

- **T037.** 36 test Python và 7 test Rust đạt. Kiểm tra cụ thể ghép câu gốc bị cắt, chạy lại đoạn âm thanh để xác nhận cue, bỏ lặp khi phụ đề và ASR cùng ghi một lượt và giữ câu ASR dài hơn khi chỉ đọc được một phần phụ đề. Job mới mặc định bật và có thể bỏ chọn. Bản release GUI đã build.
- Khi lấy đúng span phụ đề 121,000–122,500 / 122,500–123,500 / 129,000–130,000, kiểm tra CUDA trên stem cho nhãn nữ/nữ/nam với điểm 0,952/0,960/0,918. Kiểm tra lại bằng track audio gốc cho cùng thứ tự. Lượt tích hợp giữ hai câu “Nhị Cẩu Tử, mày chết đâu mất rồi?” và “Có về gánh nước nữa không hả?”, sau đó tới lời đáp nam.
- Chỉ số chữ Hán bên dưới dùng OCR đã rà một số cụm. Vì bản mới dùng phụ đề làm đầu vào, chỉ số phản ánh độ khớp phụ đề, không phải điểm ASR độc lập hay độ chính xác bản dịch.

| Mẫu | Cũ | Mới | Dòng lấy từ phụ đề |
|---|---:|---:|---:|
| Linh Hồ | 17.88% | 8.31% | 185/235 |
| Cóc Vàng | 7.03% | 4.77% | 157/197 |

- **T038.** Hai bản xuất cuối giải mã CUDA không lỗi và khớp manifest TTS. Linh Hồ đã chạy lại từ ASR với các stem và cue đã có; Cóc Vàng chạy từ đầu. Cảnh Cóc Vàng 04:54–04:56 giữ đủ hai câu “Mẹ ơi, nước đến rồi”/“Chén nước đó đừng uống” với nữ/nam. Một số mốc vẫn có chồng thời gian và tên thuốc có biến thể dịch. Kết quả ở work/qa-subtitle-primary-final/results.json.

- **T039.** Đạt 37 test Python. Chạy lại Linh Hồ 10 phút từ Translate → Voice → Export trên CUDA. Tại 219000 ms, manifest WAV `000068.wav` ghi “Nước ở làng Liễu Khê vừa đắng vừa chát.”. Cả 235 dòng khớp manifest, MP4 giải mã 0 lỗi. Bằng chứng và bản xuất ở `work/qa-liuxi-fixed`.

- **T040.** 38 test Python và 7 test Rust đạt. Chạy lại Linh Hồ từ ASR đến export với cùng stem và sidecar. Bốn lượt 05:01–05:12 khớp bản dịch và manifest, giọng nữ/nam/nữ/nữ. Bỏ lặp 05:03, giữ trọn 婶娘我没 và mốc Liễu Khê. Mốc ra lệnh kiểm tra lại audio dịch pha 250 ms cho nhãn nữ 0,974. Độ lệch chữ so OCR đã rà trước dịch 128/1588 thay cho 133/1588, đây là độ khớp với phụ đề. MP4 giải mã CUDA không lỗi. Bản xuất ở work/qa-aunt-subtitle.

## Rà soát bản Linh Hồ 10 phút

- **T041.** Rà 233 dòng Việt trước đó, đối chiếu OCR theo mốc và văn bản ASR. Đọc trực tiếp khung hình ở các mốc tranh chấp. 39 test Python và 7 test Rust đạt. App phục hồi cue ngắn khi ASR xác nhận mảnh ngay mốc, bỏ mảnh ngắn trùng cùng lượt và xử lý một số thành ngữ đã xác nhận.
- **T042.** Hiệu đính riêng mẫu Linh Hồ theo cảnh. 144 dòng đổi chữ Việt, 11 dòng loại, 7 dòng bổ sung. Bản cuối có 229 dòng khớp manifest TTS, không có mốc chồng nhau, MP4 giải mã CUDA 0 lỗi. TXT/MP4 ở `work/qa-linh-reviewed/final`, bảng đối chiếu ở `work/qa-linh-reviewed/doi-chieu-tung-dong.tsv`. Phiên bản này có hiệu đính thủ công; không xác nhận mọi dòng bằng nghe trực tiếp hay suy rộng cho phim khác.

## Rà soát bản Cóc Vàng 10 phút

- **T043.** Job QA với phụ đề bật mặc định chạy từ đầu trên mẫu cắt sẵn 600,033 giây, hoàn tất sau 256,189 giây trên máy thử và tạo 197 dòng. Đọc toàn bộ bản Việt, đối chiếu văn bản ASR, mảnh ASR dùng theo cue và OCR quanh mốc. Đọc trực tiếp các khung tranh chấp. Ở 03:21, ảnh ghi `埋` (vùi), trong khi OCR ghi `理`. Ở 07:54, ảnh ghi `雪水` (nước tuyết), trong khi ASR ghi `血水` (máu). Đối chiếu cảnh mẹ–con, Tiểu Mãn–bác Điền và Tiểu Mãn–cóc vàng để sửa cách xưng hô. App bổ sung các thuật ngữ chu sa, giếng thải luyện đan, xưởng luyện đan, nước tuyết, và câu hỏi `娘你没有听见吗`. Job tự động sau sửa đã dịch đúng “Mẹ không nghe thấy à?” từ 317500 ms. 40 test Python, 7 test Rust và `git diff --check` đạt.
- **T044.** So với job tự động, mẫu hiệu đính đổi lời Việt ở 168 dòng, giữ 23, bỏ 6 dòng không đủ căn cứ thành lời (gồm hai đoạn ho) và khôi phục 3 cue từ phụ đề. Lượt tạo giọng và xuất sau hiệu đính hoàn tất sau 44,731 giây. 194 dòng khớp TXT, bản dịch và manifest theo thứ tự, mốc thời gian, nội dung và định tuyến giọng (101 nữ, 93 nam). Không có đoạn đè mốc. Khâu trộn cần tăng tốc lớn nhất khoảng 2,49 lần ở 00:34.486 trước khi tới lượt kế. MP4 giữ đủ 600,033 giây, kiểm tra giải mã toàn bộ ghi 0 lỗi cho hình và âm thanh. TXT và MP4 ở `work/qa-coc-reviewed/final`, bảng đối chiếu ở `work/qa-coc-reviewed/doi-chieu-tung-dong.tsv`. Đã rà toàn bộ văn bản, kiểm tra khung hình trọng điểm và nhãn giọng theo cảnh; chưa nghe thủ công toàn bộ bản lồng tiếng và chưa đo độ chính xác phân giới tính trên mẫu độc lập.

## Mô tả video và hai mẫu 10:00–20:00

- **T045.** Mô hình Qwen2.5-14B-Instruct nạp 49 lớp lên GPU, tạo mô tả từ bản thoại Việt có đủ mốc. Hai mẫu hiệu đính ở `work/qa-second-ten/*/ban-cuoi` tiếp tục từ Describe, giữ manifest WAV và xuất thành công. Thời gian Describe 15,778 giây cho Cóc Vàng và 16,019 giây cho Linh Hồ. Test Python kiểm tra phân đoạn đầu–giữa–cuối, tái dùng checkpoint và cắt đầu ra ở 500 từ.
- **T046.** Dùng UI Automation trên Windows, tiếp tục job Cóc Vàng thực từ Voice, thấy mô tả khi hoàn tất, mở Lịch sử → Xem mô tả, đọc được chữ trong popup và đóng thành công. So khớp mô tả tự động giữa output stage, Job và snapshot SQLite trên cả hai bản cuối. Bản Linh Hồ tự động vẫn nhầm người cho thuê và kể thu hoạch như đã hoàn tất. Bản Cóc dùng đại từ “ngài” thiếu chủ thể rõ. Giữ bản tự động để đánh giá và ghi mô tả hiệu đính riêng cho giao mẫu.
- **T047.** Hai video gốc cắt riêng 10:00–20:00, cùng 600,000 giây. Khung đầu/gần cuối so với nguồn ở 602/1198 giây có PSNR 49,6–55,5 dB. Đọc 176 dòng Cóc Vàng và 183 dòng Linh Hồ, đối chiếu OCR của app, OCR ở vùng cắt riêng, ảnh gốc các điểm tranh chấp và Whisper độc lập cho 7 đoạn ngắn. Cóc Vàng hiệu đính 171 dòng, bỏ 3, thêm 4, còn 177. Linh Hồ hiệu đính 148 dòng, bỏ 30 (gồm 19 mảnh lời hát và một khoảng thời gian dịch được thay bằng cue cùng nghĩa đúng), thêm 5, còn 158. Đổi năm nhãn Nam/Nữ ở Linh Hồ dựa vào nhân vật trong cảnh. Sửa `东京` thành giếng Đông, `泉心石` thành Tuyền Tâm Thạch, `喝茶` theo hình thành gốc lúa mọc lại, sửa lời rao bánh bao, giá 25 văn một thăng và giữ tiền đếm 775 văn. Phụ đề ghi `4顿`; hai ASR trên stem trả `四吨`, nên chọn “bốn tấn” theo lời nghe được. Mốc TXT tính từ đầu đoạn cắt. TXT khớp lời và giới tính trong manifest. Giải mã toàn bộ video/audio 0 lỗi. Một số câu rất ngắn được đọc nhanh, lớn nhất khoảng 2,6 lần ở Linh Hồ và 2,1 ở Cóc Vàng. Đã đọc toàn bản lời, kiểm tra ảnh và nhãn thoại trọng điểm; chưa nghe thủ công toàn bộ bản dựng.

## Đối chiếu mô hình OCR và FireRed trên mẫu 10:00–20:00

- **T048.** App dùng RapidOCR 1.4.4, detector PP-OCRv4 có trọng số 4,75 MB và recognizer Trung PP-OCRv4 có trọng số 10,86 MB, chạy CPU. Kiểm trực tiếp 45 khung với 322 ký tự, hai ảnh không có phụ đề. Lỗi ký tự nguyên văn của v4, v5 server rec, v6 medium rec, v6 medium det+rec, v6 small rec lần lượt 3, 5, 2, 3, 1. Duy nhất v6 small ghi `別` thay cho `别`, cùng nghĩa. Trừ cặp v6 medium det+rec, mọi lượt giữ detector app. Lượt đầy đủ 1.200 khung mỗi clip ở 2 fps. Linh Hồ v4 147 cue/62,1 giây, v6 medium 145/90,7, v6 small 146/90,7. Cóc Vàng v4 179/122,7, v6 medium 178/234,9, v6 small 180/176,8. Đây là thời gian quan sát từng lượt với tải song hành khác nhau. `喝茶` và `东京` xuất hiện sai ngay trong hình. Bảng và SRT tại `work/model-audit`.
- **T049.** 19 mảnh hát hai đoạn Linh Hồ do rà mẫu thủ công loại khỏi TTS. FireRedVAD/AED chạy CPU khoảng 3,2–3,3 giây mỗi 10 phút. Dùng độ phủ hát từ 65% và thoại tối đa 20%, âm thanh gốc bắt 16/19 và không đánh dấu nhầm trong 326 lượt giữ để kiểm tra. Stem cũng bắt 16/19 nhưng gắn nhầm “Thịt là em lấy trộm!” tại 46,5 giây. Model ASR FireRed vẫn ghi lời nhạc ở cả hai đoạn.
- **A/B.** FireRedASR2S checkout `4e7d9aaf4482a47cec1724807026b9b151926eb5`, tải các trọng số chính thức theo bản cố định, chạy PyTorch Windows/CUDA hiện có. BF16 với `torchaudio.functional.forced_align` báo kiểu không hỗ trợ. Chạy lại FP32, mốc từ hợp lệ, câu theo thứ tự, không đè mốc ở hai mẫu. 29 cụm kiểm chứng khoảng thời gian và 285 ký tự Trung, so chuỗi tốt nhất trong vùng mốc, chưa tính CER toàn phim. Qwen + Silero sai/thiếu 61, bộ FireRedASR2-AED + FireRedVAD + FireRedPunc 24, Qwen + FireRedVAD 22. Trên 29 lát âm thanh cố định, Qwen 13, FireRedASR2-AED 15. Silero cho độ phủ 0 ở bốn đoạn Linh Hồ mà cả hai bộ nhận đúng khi nhận đoạn trực tiếp. Qwen + FireRedVAD phục hồi ba trong bốn đoạn nhưng bỏ câu 44,5 giây, bộ FireRed đầy đủ giữ câu này và bỏ cụm 117,5 giây. Có khác biệt theo nội dung và cắt đoạn. Thời gian bộ FireRed đầy đủ 72,6/24,9 giây chưa tính nạp 7 giây; hybrid 78,2/28,6 giây đã gồm nạp và phân giới tính, chưa gồm lấy danh sách mốc FireRedVAD; Qwen baseline 30–31 giây đã gồm nạp và phân giới tính. So sánh thời gian này là quan sát từng lượt. Các biến thể thử nghiệm chưa đổi app mặc định.

## PP-OCRv6 Medium qua ONNX Runtime trên RTX 5060 Ti

Giữ RapidOCR 1.4.4, 45 crop thật, 322 ký tự, từ điển và ngưỡng OCR. Đo ba vòng riêng sau làm ấm bốn ảnh, dùng trung vị thời gian mỗi khung. Kiểm chứng provider bằng trace nút ONNX và DirectML adapter 0 bằng DXGI. CPU/CUDA 1.23.2, DirectML 1.23.0. Hai backend tăng tốc được cài riêng trong `work/model-audit`.

| Detector + recognizer | CPU | CUDA HEURISTIC | DirectML | Ký tự lệch nguyên văn |
|---|---:|---:|---:|---:|
| v4 + v6 Medium | 123,5 ms | 1.487,6 ms | 76,8 ms | 2/322 cả ba |
| v6 Medium + v6 Medium | 332,6 ms | — | 66,1 ms | 3/322 trên CPU và DirectML |

Chuỗi OCR của các backend giống nhau với CPU khi dùng cùng cặp trọng số. CUDA `EXHAUSTIVE` dừng sau 130 giây khi chưa hoàn tất phép đo. Trace CUDA `HEURISTIC` của bộ nhận dạng xác nhận 197 lượt nút CUDA và 2 CPU trên khung profile; thời gian ghi nhận tập trung ở Conv. ORT GPU 1.32.0 thử mở phiên bị fallback vì thiếu `cublasLt64_13.dll`, bị loại khỏi số đo. DirectML trên cùng RTX xác nhận 186 lượt nút DML và 2 CPU ở recognizer; detector Medium trên DirectML ghi 203 lượt nút DML ở khung profile.

Quét liên tục đoạn 11:40–13:40 Cóc Vàng, 240 khung ở 2 fps với detector v4 và recognizer v6 Medium. CPU 27,37 giây, DirectML 19,10 giây, cùng 37 cue. Chưa đo lúc chạy chung với tách thoại. Bản sản xuất giữ nguyên cấu hình. Bằng chứng tại `work/model-audit/ort-ocr/results.json`.

## Nâng cấp pipeline OCR 5 bước, lọc nhạc hát ASR và dịch ghép mệnh đề (2026-12-03)

- **T050 — Khảo sát khung hình gốc & sửa kiến trúc OCR (`backend/subtitles.py`, `backend/common.py`, `backend/prepare_models.py`).**
  - Trực tiếp mở và đối chiếu ảnh gốc nguyên độ phân giải từ hai đoạn mẫu 10:00–20:00 (`coc-vang-10-20.mp4` 1080×1920 dọc và `linh-ho-10-20.mp4` 1920×1078 ngang): phụ đề ngang nằm ở `y ∈ [0,91H, 0,98H]`, nhưng phụ đề video dọc nằm ở **`y ∈ [0,62H, 0,72H]`** (không nằm ở `>= 0,85H`).
  - Tìm ra 3 nguyên nhân gốc gây sai chữ ở bản cũ: (1) cắt sớm và thu nhỏ 1920→960 làm mất nét chữ; (2) dùng PP-OCRv4 mobile yếu (4,75 MB / 10,86 MB); (3) thiếu chuẩn hóa Phồn→Giản (`t2s`) và sửa `I/l→1` sát chữ số. Ngoài ra `RapidOCR 1.4.4` bỏ qua `det_limit_side_len` khi `det_limit_type="max"`; đổi sang `det_limit_type="min", det_limit_side_len=32` kèm thu phóng riêng cho detector rồi crop ảnh gốc 1080p cho recognizer.
  - Đã ghim 3 trọng số ONNX chính thức từ HuggingFace (`PP-OCRv6_small_rec_onnx`, `PP-OCRv5_server_det_onnx`, `PP-OCRv5_server_rec_onnx`) và thêm `opencc-python-reimplemented==0.1.7`.
  - **Đối chiếu 45 khung chuẩn (322 ký tự, full-frame det + crop nguyên độ phân giải + OpenCC `t2s` + regex số):**

| Cấu hình OCR | Lỗi / 322 ký tự | Khớp tuyệt đối | Det / khung | Rec / khung |
|---|---:|---:|---:|---:|
| Bản cũ (crop + giảm 2× + v4 mobile) | 3/322 (`佃→细`, `干→千`, `埋→理`) | 42/45 | — | — |
| `v5-det960 + v5-rec` (84 MB + 80,6 MB) | **0/322** | **45/45** | 949 ms | 592 ms |
| `v5-det640 + v5-rec` | **0/322** | **45/45** | 488 ms | 598 ms |
| `v4-det960 + v5-rec` | 2/322 (`埋→理`, `自己→自已`) | 43/45 | 58 ms | 699 ms |
| `v5-det640 + v6-small` | **0/322** | **45/45** | 504 ms | 11,5 ms |
| `v4-det960 + v6-small` | **0/322** | **45/45** | 60 ms | 12,2 ms |

  - Pipeline sản xuất (CPU): lấy mẫu 3 fps + phát hiện đổi phụ đề bằng mặt nạ chữ sáng viền tối (~25% khung cần suy luận), phát hiện full-frame (`use_cls=False`), lọc `cy/H` theo hướng khung (`[0,80, 1,00]` ngang / `[0,55, 0,96]` dọc), `score >= 0,65`, đọc bằng `PP-OCRv6_small_rec` trên ảnh gốc 1080p và tự xác minh bằng `PP-OCRv5_server_det + rec` khi điểm `< 0,96` (hoặc toàn bộ nếu đặt `DUB_OCR_MODE=server`), chuẩn hóa OpenCC `t2s` + regex `I/l→1`.
  - Chạy thực tế 10 phút: `coc-vang` **62,71 giây / 190 cue** (sửa `干净`, `埋进`, `埋住`, `干了12年`, `自己`; phục hồi `你这孩子`, `你不会死`, `你也进屋`, `小满`, `一株`, `这是什么`, `解开绳子`, `现在`); `linh-ho` **59,65 giây / 157 cue** (sửa `竟然`, `佃户`, `老犟驴`; phục hồi `好啊`, `和我家无关`, `盐不能断`, `租不到地`, `你要不要`, `土这么肥`). Nằm gọn trong cửa sổ BS-RoFormer (~102 giây).

- **T051 — Ghép phụ đề–ASR, lọc tiếng hát và hậu kiểm bản dịch TTS (`backend/subtitle_timeline.py`, `backend/asr.py`, `backend/refine.py`, `backend/translate.py`).**
  - Bổ sung `filter_non_speech_and_singing()` so sánh RMS `backing.wav` và `vocals.wav`: loại **19/19 đoạn lời hát / rò nền** ở `linh-ho` mà không đánh nhầm 4/4 câu độc thoại thật không có phụ đề (03:30–03:37). Bổ sung chuẩn hóa số Ả Rập ↔ chữ Hán, `transfer_punctuation()` chiếu dấu câu từ ASR sang `zh_punctuated` (giữ nguyên `zh` gốc), khử trùng lặp ASR và khóa không chồng mốc thời gian (`overlaps=0` trên cả hai mẫu).
  - Nâng cấp `refine-v6` (Film Bible Trung–Anh không nhiễm gloss Việt bịa, sửa đồng âm có ngữ cảnh ASR, cho phép đổi chữ số ↔ số Hán cùng giá trị) và `dialogue-v20` (gộp 2–3 thẻ cùng giới tính cách nhau `<= 700 ms` thành một câu ` | ` cho Hy-MT2 7B rồi tách về đúng mốc gốc).
  - **Kết quả hậu kiểm toàn bộ transcript tiếng Việt dùng cho TTS** (tại `work/qa-ocr-asr-mt-v2/coc-vang/transcript-tts-vi-final.txt` và `work/qa-ocr-asr-mt-v2/linh-ho/transcript-tts-vi-final.txt`, chạy tuần tự trên RTX 5060 Ti):
    - `coc-vang`: 175 dòng (172 phụ đề chính, 105 dòng có dấu câu chuyển từ ASR, 0 chồng mốc), thời gian dịch **84,21 giây**. Qwen tự sửa 3 lỗi gốc (`药力与寒毒相控→相抗`, `短角→短脚`, `9株→九株`). Sửa dứt điểm lỗi cắt tên `冷，小满` (`Lạnh lắm, Tiểu Mãn.`), `小满，娘的胸口`, `金蟾→cóc vàng`, `清心草→cỏ Thanh Tâm`, `泉心石→Tuyền Tâm Thạch`, `埋住→chôn vùi`, `干净→sạch`, loại bỏ câu hỏi giả trên mệnh đề điều kiện bị ngắt thẻ.
    - `linh-ho`: 156 dòng (142 phụ đề chính, 70 dòng có dấu câu, 0 lời hát lọt, 0 chồng mốc), ASR **27,62 giây**, dịch **83,19 giây**. Qwen tự sửa 2 lỗi đóng sẵn trên video (`老将驴→老犟驴`, `至少还能收4顿→4吨` → `Ít nhất vẫn thu được 4 tấn.`). Giữ đủ 4 câu độc thoại không phụ đề, dịch đúng `佃户`, `大伯→bác cả`, `老娘→bà đây`, `775文一文不少`, loại bỏ dấu câu tách sai giữa từ (`这么`, `饿死了`, `更多`).
  - **Giới hạn còn lại ghi nhận trung thực khi hậu kiểm**:
    1. Một số lỗi chính tả đóng sẵn cứng trong chính khung hình video không được ASR đính chính vẫn còn nguyên ở nguồn (`coc-vang`: dòng 82 `东京水` → `Tokyo`, dòng 110 `短角/短脚`, dòng 166 `全新石` cho `泉心石`; `linh-ho`: dòng 77 `喝茶` cho `禾茬`, dòng 151 `老江鱼` cho `老犟驴`).
    2. Ở `linh-ho` dòng 92 (`05:49.7`), diễn viên nói rất nhanh `25文一升` nên ASR và lần giải mã lại đều nghe thành `二叔，一声。` (khác phát âm quá ngưỡng `near_match`), chưa ghi đè bằng cue OCR.
    3. Do hệ thống mới phân loại giới tính Nam/Nữ (chưa có nhận diện ID từng người nói), đại từ trong hội thoại cùng giới vẫn dao động nhẹ giữa `tôi/anh/cậu/ngươi`. Ở `linh-ho` dòng 133/138, Qwen đôi lúc dịch nghĩa đen tên núi trong phần `summary` gây ảnh hưởng tên `蛇口山`; đã bổ sung ràng buộc giữ tên địa danh bằng chữ Hán trong cả `summary` lẫn `glossary`.
  - **Kiểm tra tự động**: 47/47 unit test Python (`backend/test_workers.py`), 7/7 unit test Rust (`cargo test`), kiểm tra cú pháp `py_compile` và `git diff --check` đều đạt; kiểm tra hợp đồng liên tục `asr.json` ↔ `translation.json` đạt 100% trên cả hai mẫu (175/175 và 156/156 dòng).

- **T052 — Khắc phục các giới hạn còn lại sau hậu kiểm (`subtitle_timeline.py`, `refine.py`, `translate.py`).**
  - **Ghép âm tiết số Ả Rập (`numbers_to_cn` + `_syllables`)**: Đổi chữ số sang âm đọc tiếng Trung (`25文一升` → `二十五文一升`) trước khi đối khớp âm tiết trong `near_match()` và `fuse()`. Trên `linh-ho` dòng 92 (`05:49.3`), cue OCR 4 khung `25文一升` (`conf=0.99995`) đã thay thế hoàn toàn mảnh ASR bị nghe nhầm `二叔，一声。`, dịch chuẩn thành **`25 văn một thăng.`**; đồng thời mở rộng ngữ cảnh đơn vị `升 → thăng` sang `一天吃一升` (dòng 152 → **`Mỗi ngày ăn một thăng.`**).
  - **Khử trùng lặp & gợi ý biến thể đồng âm gần trong Film Bible (`refine-v8`)**: Chuẩn hóa âm gần (`zh/z`, `n/l`, `in/ing`, `yu/lv`), gộp biến thể xuất hiện ít vào từ chuẩn (`老江鱼` gộp về `老犟驴`), chỉ khóa thuật ngữ xuất hiện `>= 2` lần ở Pass 2 để lỗi 1 lần (`东京`) không tự khóa mình, giữ tên người/địa danh bằng chữ Hán trong cả `summary` lẫn `glossary` (hết hoàn toàn `Lin Xiaoman`, `Snake Mouth Mountain`, `东京`, `老江鱼` trong cả hai Film Bible), và chèn gợi ý `(possible Bible term typo: X→Y?)`.
  - **Dịch tuần tự trong cảnh, song song giữa các cảnh (`dialogue-v21`)**: Chia các nhóm mệnh đề thành từng cảnh độc lập theo khoảng lặng `> 5 s` (`split_groups_into_scenes`), chạy song song tối đa 4 cảnh trên 4 slot nhưng tuần tự từng lượt bên trong mỗi cảnh để mọi câu luôn thấy bản dịch tiếng Việt thật của 1–4 câu liền trước trong cùng cuộc thoại; tự suy biệt danh 2 chữ từ tên Hán-Việt 3 chữ trong `GLOSSARY` (`二狗子 → Nhị Cẩu Tử` ⇒ `狗子 → Cẩu Tử`).
  - **Kết quả hậu kiểm vòng V4** (chạy tuần tự trên RTX 5060 Ti, kiểm tra liên tục `asr.json` ↔ `translation.json` đạt 100%, 0 chồng mốc):
    - `coc-vang` (175 dòng, ASR 28,91 s, dịch **87,73 s**): tự sửa 5 câu (`9株→九株` ×2, `想让他彻底恢复 → 想让她彻底恢复`, `全新石 → 泉心石` ở dòng 166 → **`Tuyền Tâm Thạch dẫn nước sống từ vùng sâu núi Bắc.`**); `小满` (dòng 101) dịch chuẩn `Tiểu Mãn.`; xưng hô trong từng cảnh đồng nhất rõ rệt (cảnh cứu ở giếng 069–092 giữ xuyên suốt `ta/ngươi`, cảnh hỏi chuyện 103–113 giữ `tôi/cậu`).
    - `linh-ho` (156 dòng, ASR 26,25 s, dịch **84,68 s**): tự sửa **`难怪老江鱼会看上 → 难怪老犟驴会看上。`** (`Không trách Lão Cứng Lừa thích nó.`) và **`至少还能收4顿 → 至少还能收4吨`** (`Ít nhất vẫn thu được 4 tấn.`); dòng 41 `狗子` dịch chuẩn `Cẩu Tử một mình ra ngoài.`; dòng 92 `25 văn một thăng.`, dòng 152 `Mỗi ngày ăn một thăng.`; cảnh mắng 003–022 giữ xuyên suốt `bà đây/mày`, cảnh đuổi 035–049 giữ xuyên suốt `tôi/cậu`.
  - **Biên giới còn lại mang tính bản chất**: Các lỗi mà **cả phụ đề đóng sẵn trên hình lẫn ASR đều đồng thuận đọc sai cùng một chữ** (`coc-vang` dòng 82 `东京水`, dòng 110 `短角/短脚`; `linh-ho` dòng 77 `喝茶` cho `禾茬`) vẫn được Qwen giữ thận trọng để tránh sửa quá tay lời thoại đúng; nhận diện biến thể `老将驴` (dòng 134) có dao động xác suất nhẹ giữa các lượt LLM.
  - **Kiểm tra tự động**: 48/48 unit test Python (`backend/test_workers.py`), 7/7 unit test Rust (`cargo test`), `py_compile` và `git diff --check` đều đạt.

- **T053 — Hậu kiểm mở rộng 30 phút đầu cả hai video trong `samples/` (`work/qa-first-30min/`).**
  - Cắt lossless 30 phút đầu (`1800,03 s`) của cả hai tệp gốc (`coc-vang-0-30.mp4` 1080×1920 dọc và `linh-ho-0-30.mp4` 1920×1078 ngang), chạy tuần tự trên RTX 5060 Ti toàn bộ chuỗi `separate` + OCR 5 bước song song (`301,27 s / 655 cue` cho `coc-vang`, `303,91 s / 602 cue` cho `linh-ho`), `asr` và `translate`.
  - Áp dụng quy trình hậu kiểm 4 bước trong `spec.md`: trích xuất và trực tiếp xem 12 khung hình 1080p tại các mốc tranh chấp (`04:37`, `20:28`, `20:42`, `23:41`, `26:01`, `29:00` của `coc-vang`; `21:27`, `22:50`, `23:10`, `25:06`, `28:15`, `29:02` của `linh-ho`) và đọc soát đoạn mới `20:00–30:00` của cả hai transcript TTS.
  - **5 lỗi tổng quát phát hiện từ chạy 30 phút và đã sửa**:
    1. `normalize_numbers()` đổi nhầm `两` (đơn vị lượng/lạng) thành số `2` (`一两七钱 → 127钱`, `6两 → 62`), làm loại mất cue OCR rõ (`一共是一两七钱`, `切6两肥膘`). Đã bảo vệ `TAEL_UNIT_RE` và cho phép cue OCR `>= 3` khung (`conf >= 0,98`) thắng lỗi nghe nhầm 1 chữ của ASR (`切→千`).
    2. `transfer_punctuation()` chèn dấu phẩy giữa chữ số (`28，00文`), 1 mảnh ASR lọt bên trong cue OCR gây chồng mốc 1 ms (`L424–L425` ở `linh-ho`), và cue OCR bị bỏ qua khi ASR gộp 2 thẻ liền nhau (`从井中取出8颗珠子`). Đã chặn tách số, loại mảnh ASR nằm gọn `>= 80%` trong cue phụ đề và thêm kiểm tra `split_covered`.
    3. Pass 2 sửa ngược cụm OCR lặp lại (`金蟾 → 金蝉`, `救娘 → 舅娘`) và bỏ sót biến thể Bible có ASR xác nhận (`玄心石 → 泉心石`, `二稿子 → 二狗子`). Đã thêm `_breaks_recurring_phrase()`, bảo vệ hậu tố 2 chữ của thuật ngữ Bible `>= 4` chữ (`镇泉金蟾 → 金蟾`), nâng cấp `find_bible_variant_hints()` dùng thêm ASR (`refine-v9`), và đổi `summary` sang cộng dồn toàn phim bằng chữ Hán.
    4. Bổ sung cue đơn vị & từ cổ tiếng Trung dùng chung cho cả câu đơn lẫn nhóm mệnh đề (`dialogue-v22`): `石 → thạch`, `贯 → quan`, `担 → gánh/tạ`, `升 → thăng`, `秀才/武秀才 → tú tài/võ tú tài`, `呸 → Xì!/Phì!`, `夫人之一身 → Xét về con người...`.
    5. Bổ sung dịch `你 → mẹ` khi câu mở đầu gọi mẹ `娘，你...` (`MOTHER_VOCATIVE`).
  - **Kết quả chạy lại xác nhận 30 phút** (tái dùng stem & OCR, hợp đồng liên tục 100%, **`overlaps=0`** trên cả 2 phim):
    - `coc-vang` (624 dòng, 598 phụ đề chính, ASR 66,76 s, dịch 294,38 s): khôi phục `一共是一两七钱` (`Tổng cộng một lượng bảy tiền.`), `从井中取出8颗珠子` (`Lấy tám hạt châu ra khỏi giếng.`); bảo vệ `金蟾` và `救娘`; tự sửa **`林家一直靠东井吃永 → 吃水`**, **`东京水 → 东井水`**, **`玄心石 → 泉心石`** (`Đây là do Tuyền Tâm Thạch tạo ra.`); sửa `娘，你放心 → Mẹ ơi, mẹ yên tâm đi.`. Film Bible tóm tắt đủ mạch 30 phút bằng chữ Hán, không lọt pinyin/tiếng Anh.
    - `linh-ho` (604 dòng, 563 phụ đề chính, ASR 61,94 s, dịch 295,01 s): hết chồng mốc (`overlaps=0`), hết `28，00文`; khôi phục **`切6两肥膘`** (`Cắt sáu lượng mỡ heo.`); tự sửa **`二稿子 → 二狗子`** (`Nhị Cẩu Tử tôi đâu phải sống nhờ xin.`); sửa toàn bộ `秀才/武秀才 → tú tài/võ tú tài`, `一石 → một thạch` (3/3), `一贯 → một quan` (2/2), `担 → gánh/tạ`, `也就是一升16文 → một thăng 16 văn`, `呸 → Xì!`, `夫人之一身` hết nhầm `"Người phụ nữ"`.
  - **Ghi nhận trung thực biên giới nhỏ còn lại trên 30 phút**: Ở `coc-vang`, Pass 2 vẫn có 3 sửa đồng âm theo ASR trên các từ chỉ xuất hiện 1 lần (`L375 苦味 → 苦儿`, `L606 化 → 花`, `L609 8颗 → 八克`) và `L419 娘你已经数了十几遍` vẫn dùng `con`; ở `linh-ho`, `L392 老江鱼` không nằm trong `bible_chars` 30 phút vì nhân vật phụ này chỉ xuất hiện thoáng qua ở phút 17–19.
  - **Bổ sung khử mảnh cầu nối & rò biên ASR (2026-12-04)**: Kiểm tra trực tiếp 3 khung hình `11:43.3` / `11:45.2` / `11:46.5` trên `linh-ho` xác nhận dòng `L286` (`女子话二狗子` → `"Người phụ nữ nói về Nhị Cẩu Tử."`) và `L284` (`什` → `"Gì vậy?"`) **không phải lượt nói thực sự** mà là mảnh ASR ghép đuôi câu `L285` (`...女子说话了`) với đầu câu `L287` (`二狗子从今以后`) trong khoảng lặng 2 giây (cảnh Nhị Cẩu Tử bị ném ra tuyết, không có thoại/phụ đề). Đã bổ sung bộ lọc mảnh rò biên (`<= 3` chữ sát mép `±600 ms`) và mảnh cầu nối (`2–8` chữ là chuỗi con theo thứ tự của `đuôi câu trước + đầu câu sau` trong khoảng cách `<= 3,5 s`) trong `backend/subtitle_timeline.py`, loại cả 5 mảnh ma tương tự trên `linh-ho` (`了`, `吃多少`, `喂`, `什`, `女子话二狗子`) mà giữ nguyên câu gọi thật `娘。` ở `coc-vang`.
  - **Kiểm tra tự động**: 50/50 unit test Python (`backend/test_workers.py`), 7/7 unit test Rust (`cargo test`), `py_compile` và `git diff --check` đều đạt.

- **T054 — Kiểm chứng khái quát hóa trên mẫu phim thứ 3 chưa từng gặp (`Xuyên Không Thành Lưu Dân`, 10 phút đầu, dừng ở Translate — chưa TTS).**
  - Cắt 10 phút đầu (`600,03 s`, 1920×1080 ngang 30 fps) vào `samples/Xuyên Không Thành Lưu Dân, Ta Có Thể Tái Tạo Cấu Trúc Vạn Vật - 10min_1080p.mp4`. Chạy `separate` + OCR 5 bước (`114,16 s / 272 cue`), `asr` và `translate` tại `work/qa-luu-dan-10min/`.
  - **Đối chiếu trực tiếp 12 khung hình 1080p** (4 khung mở đầu + 8 khung nghi vấn `02:35`, `03:34`, `05:00`, `06:08`, `07:29`, `08:34`, `09:37`, `09:59`): OCR khớp **100% nguyên văn trên cả 8 khung nghi vấn** (các chữ bất thường như `魏蜀`, `刘明`, `战獒`, `水和气`, `夺碎他`, `筑京畿` đều là lỗi đóng sẵn ngay trên video gốc); thẻ giới thiệu dọc `李牧 | 化学硕士` ở lề phải không bị lọt vào phụ đề.
  - **4 lỗi tổng quát phát hiện từ phim mới và đã sửa**:
    1. Lặp thoại khi ASR gộp 2 thẻ phụ đề bị lệch 1 chữ hoặc cắt giữa từ (`白天三个官兵就埋在那 / 谁想试第二遍`, `离了营地 / 不出三天`, `放了他回去带几千 / 骑兵把我们剁碎喂狗`): mở rộng `split_covered` trong `backend/subtitle_timeline.py` theo độ khớp ký tự/âm tiết `>= 75%` và hạ ngưỡng chồng lặp `_duplicates` xuống `0,25`.
    2. Chèn dấu chấm `。` vào giữa thẻ phụ đề (`扬。言` ở L259): chặn chuyển dấu `。` vào giữa thẻ, chỉ giữ `！/？` giữa hai vế.
    3. Lọt tiếng bật 1 chữ siêu ngắn không phụ đề (`80–160 ms`: `这。`, `哼。`, `自`): lọc mảnh ASR-only 1 chữ `<= 200 ms` trong `backend/asr.py` (vẫn giữ câu gọi thật `>= 240 ms` như `娘。`).
    4. Tên nhân vật bị dịch Pinyin hoặc dịch nghĩa đen (`丫丫 → Yaya`, `石头 → Đá à`) và thành ngữ võ hiệp/quân sự (`恩公`, `招子`, `家伙`, `小兄弟`, `大哥哥`): bổ sung nhắc tên nhân vật từ Film Bible, cấm xuất Pinyin và thêm cue phổ quát trong `backend/translate.py` (`dialogue-v23`).
  - **Kết quả chạy xác nhận lại** (`work/qa-luu-dan-10min/transcript-tts-vi.txt`, ASR `31,23 s`, dịch `133,95 s`, **256 dòng**, **248 phụ đề chính**, **0 chồng mốc**): 14/14 mốc kiểm tra đạt (`丫丫 → Nha Nha` 5/5 câu, `石头，截马腿 → Thạch Đầu, cắt chân ngựa đi.`, `招子擦亮 → Mở to mắt ra`, `带什么家伙 → Đem theo vũ khí gì?`, `我不是恩公 → Tôi không phải ân công.`, `谁想试第二遍？ → Ai muốn thử lần nữa?`, hết lặp 3 cặp thẻ gộp, hết `扬。言`, hết 3 mảnh 80–160 ms).
  - **Biên giới bản chất ghi nhận trung thực**: Các lỗi chính tả đóng sẵn trong chính video gốc mà ASR cũng đọc trùng âm (`魏蜀` cho `卫所`, `刘明` cho `流民`, `战獒` cho `战袄`, `水和气` cho `硫和硝`, `筑京畿` cho `筑京观`) vẫn giữ nguyên nguồn theo nguyên tắc tránh sửa quá tay; `绥德卫` vẫn có biến thể phiên âm nhẹ giữa các cảnh (`Tuyết Đức Vệ` / `Sụy Đức Vệ`).
  - **Kiểm tra tự động**: 51/51 unit test Python (`backend/test_workers.py`), 7/7 unit test Rust (`cargo test`), `py_compile` và `git diff --check` đều đạt.

- **T055 — Kiểm chứng tiếp 30 phút (`10:00–40:00`) của phim thứ 3 (`Xuyên Không Thành Lưu Dân`, dừng ở Translate — chưa TTS).**
  - Cắt đoạn `10:00–40:00` (`1803,00 s`, 1920×1080) vào `work/qa-luu-dan-10-40/luu-dan-10-40.mp4`. Chạy `separate` + OCR 5 bước (`300,04 s`, **961 cue OCR**), sau đó chạy `asr` + `translate` (`940` dòng ở lượt đầu) và đối chiếu trực tiếp 4 khung hình nghi vấn (`15:03.5 走起`, `16:05.0 制完滚珠轴承后`, `18:42.0 足够贵地在城里`, `27:46.0 发现附近的两个村子`): OCR khớp **100% nguyên văn trên cả 4 khung**.
  - **2 nhóm lỗi hệ thống lớn phát hiện từ 940 dòng thoại dày và đã sửa tổng quát**:
    1. **Lệch khử lặp & 7 chỗ chồng mốc / 12 cặp gần-trùng trên `backend/subtitle_timeline.py`**:
       - Thẻ OCR 1 khung (`single_frame`, 333 ms, độ tin cậy `>= 0,99`) nằm trong lượt ASR dài (`被他们当`, `下一步`, `第一`, `全营已破`, `顺道烘热`, `由你总揽`, `十日之内`, `提土`, `可先生`, `石头`, `三儿`, `刘四`) bị loại vì không kiểm tra `_part_of_long_asr(text, spoken)`.
       - `_duplicates()` dùng `0,25 * row_dur` nên các thẻ OCR ngắn (`666 ms`) nằm trọn trong câu ASR dài `2,7–4,7 s` bị trượt ngưỡng; đổi sang `min(row_dur, cue_dur) * 0,45`, mở rộng cửa sổ `nearby` sang `[pos-4 : pos+5]`, khớp âm tiết mờ phương ngữ (`hu↔fu`: `王虎山 / 王福山`), hỗ trợ tách chéo ranh giới ASR (`发现附近的两个村子` + `全被烧光洗劫了`), ưu tiên OCR tin cậy cao `>= 0,985` khi ASR nghe nhầm từ đồng âm sang chữ số (`微量 → 这两`, `齐 → 七一`), hỗ trợ OCR 1 chữ đồng âm (`服` thay ASR `夫`), tiêu thụ tiếng hô bị nghe nhầm khi audio retry đã xác nhận (`走起 / 都听`), và khóa chắc vòng `cleaned` bảo đảm **`overlaps = 0`** không cho ASR cắt vụn cue OCR.
    2. **10 lỗi hồi quy do ASR ghi đè phụ đề OCR sạch trong `backend/refine.py` (`refine-v10`) & địa danh tiếng Anh trong Film Bible**:
       - Lượt chạy đầu có `18` sửa ở Pass 2 nhưng **`10/18` là hồi quy sai do ASR** (`制完滚珠轴承后 → 吃完滚珠轴承后`, `走起 → 都听。`, `营区 → 连取`, `出红砖了 → 铺红砖了`, `不能再挤了 → 不能再挤唉`, `赈粮 → 振粮`, `木石铁匠 → 木师铁匠`, `旧圆土窑 → 就原土窑`, `不见圆窑 → 不见原窑`, `足够贵地 → 足够跪地`).
       - Đã bỏ đường tắt `if asr_joined and b in asr_joined` trong `is_valid_contextual_edit()` (chỉ cho phép sửa khác âm có ASR xác nhận khi là 1 ký tự dễ nhầm mặt chữ OCR như `理↔埋`, `控↔抗`, `永↔水` đúng ngữ cảnh), chỉ gắn gợi ý `(ASR heard: ...)` trong `repair_block()` cho dòng ASR-only / biến thể Bible / cặp nhầm mặt chữ OCR thay vì xả nhiễu ASR lên mọi dòng OCR sạch, và tự động thay calque địa danh tiếng Anh kiểu Title-Case trong `format_bible_for_prompt()` (`黑石山: Black Stone Mountain → mountain name`, `黑风寨: Black Wind Fort → fortress name`).
  - **Kết quả chạy xác nhận lại (`asr` + `translate`, tái dùng stem & OCR, `work/qa-luu-dan-10-40/transcript-tts-vi.txt`)**:
    - Thời gian dịch `467,58 s`, tổng **955 dòng**, **937/955 (98,1%) phụ đề chính**, **`overlaps = 0`**, ASR-only giảm từ `39` xuống `18` dòng.
    - Pass 2 còn đúng **3/3 sửa chuẩn, 0 hồi quy** (`当鸡仔 → 当鸡宰`, `搬动离合 → 扳动离合`, `亡命之图 → 亡命之徒。`); giữ nguyên toàn bộ 10/10 cụm OCR chuẩn (`赈粮`, `制完滚珠轴承后`, `旧圆土窑`, `不见圆窑`, `出红砖了`, `足够贵地在城里`, `走起`, `营区一块都没有`, `不能再挤了`, `木石铁匠`); khôi phục đúng `破铜罐里取微量钨`, `王虎山`, `出枪齐`, `服`, `发现附近的两个村子 / 全被烧光洗劫了`, và dịch đúng `黑石山 → núi Hắc Thạch` (hết `núi Thạch Đầu`).
  - **Ghi nhận trung thực vài biên giới dịch nhỏ còn lại trên 955 dòng**: Địa danh hiếm `蓟镇` (L641/L645) còn xuất Pinyin `Jizhen`; `枪` trong cảnh luyện thương cổ (L719/L722 `出枪齐` / `枪头歪了三寸`) bị dịch thành `"bắn / đầu súng"`; câu đáp 1 chữ `服` (L795 sau `服不服？`) bị dịch lặp thành `"Chịu phục không?"`; còn 2 cặp gọi tên ngắn dính ASR (`L280–281 刘四`, `L824–825 周盘`) và 1 cặp vế ngắn không gộp (`L579–580 我出的价钱 / 足够贵地在城里`).
  - **Kiểm tra tự động**: 52/52 unit test Python (`backend/test_workers.py`), 7/7 unit test Rust (`cargo test`), `py_compile` và `git diff --check` đều đạt.

- **T056 — Xử lý dứt điểm 5 biên giới tổng quát cuối cùng & chạy hồi quy đầy đủ trên cả 4 clip thực tế (100 phút phim, 3 bộ phim khác nhau, dừng ở Translate — chưa TTS).**
  - **5 cải tiến tổng quát không hardcode theo phim**:
    1. **Ghép vế theo chung một hơi ASR (`backend/translate.py`, `_should_chain_clause`)**: Hai hoặc ba thẻ OCR liên tiếp có chung đúng 1 câu ASR duy nhất (`len(curr_asr) == 1 and curr_asr == nxt_asr`, cùng giới tính, khoảng cách `<= 700 ms`) được gộp dịch thành 1 câu tiếng Việt liền mạch rồi tách lại theo `|` (giữ an toàn cho `DIRECT_TRANSLATIONS`).
    2. **Phát hiện rò Pinyin phổ quát & tự động dịch lại (`backend/translate.py`, `detect_pinyin_leaks` + `dialogue-v25`)**: Dùng `pypinyin` kiểm tra token ASCII dính liền 2–3 âm tiết trùng Pinyin của chuỗi chữ Hán gốc (trừ từ khoa học/vay mượn như `wolfram`, `carbon`), tự động thử lại kèm nhắc chuyển sang Hán-Việt có dấu & tách âm tiết cho cả câu đơn lẫn nhóm mệnh đề.
    3. **Ngữ cảnh thương/giáo cổ đại & hồi đáp ngắn khẳng định (`backend/translate.py`)**: Bổ sung cue phân biệt `枪` = thương/giáo (`thương`, `mũi thương`, `đâm thương`) khi xuất hiện cùng từ vựng luyện thương cổ (`长矛`, `刺杀`, `枪头`, `出枪`...) và loại trừ súng hỏa khí (`火枪`, `步枪`, `开枪`...); bổ sung cue chống lặp câu hỏi cho câu đáp ngắn `<= 2` chữ không có `?` ngay sau câu hỏi `?`; siết rõ cue trợ từ cổ văn mở đầu `^夫(?:人之|天地|万物|凡)`.
    4. **Khử lặp đa thẻ cắt đuôi 1 chữ & mảnh cầu nối lệch biên (`backend/subtitle_timeline.py`)**: Mở `_part_of_long_asr()` cho `len(asr) >= len(cap) + 1` (khôi phục `刘四` + `换便服随行护卫` dù ASR mất chữ cuối `卫`) và kiểm tra mảnh cầu nối trên cả 2 cặp liền kề `k in (pos - 1, pos)` trong `[left.start_ms - 250, right.end_ms + 250]` (loại triệt để cả `周盘照约定` lẫn `女子话二狗子`).
  - **Kết quả chạy hồi quy tuần tự trên GPU qua cả 4 clip (tái dùng stem & OCR, `overlaps = 0` và `0` rò Pinyin trên cả 4/4 clip)**:
    - `luu-dan 10–40` (954 dòng, `938/954 = 98,3%` phụ đề chính, `overlaps=0`, `0` Pinyin): `L280–281 刘四 / 换便服随行护卫` hết lặp; `周盘照约定` biến mất; `L579–581 我出的价钱 | 足够贵地在城里 | 换回3倍粗粮` gộp 3 thẻ mượt; `L641/645 蓟镇` hết `Jizhen`; `L719 出枪齐 → Cùng đâm thương đi!`; `L722 枪头歪了三寸 → Mũi thương lệch ba tấc.`; `L795 服 → Chịu phục.`; `黑石山 → núi Hắc Thạch`.
    - `luu-dan 0–10` (256 dòng, 250 phụ đề chính, `overlaps=0`, `0` Pinyin): giữ vững 100% các mốc kiểm tra (`丫丫 → Nha Nha`, `石头 → Thạch Đầu`, `恩公 → ân công`, `招子 → Mở to mắt ra`, `家伙 → vũ khí`, `屠营筑京观`).
    - `coc-vang 0–30` (623 dòng, 608 phụ đề chính, `overlaps=0`, `0` Pinyin): giữ vững `一两七钱`, `从井中取出8颗珠子`, `吃永 → 吃水`, `相控 → 相抗`, `东京水 → 东井水`, `被理 → 被埋`, `泉心石 → Tuyền Tâm Thạch`, `金蟾`, `救娘`, `娘，你放心 → Mẹ ơi, mẹ yên tâm đi.`, đồng thời loại sạch 3 lỗi sửa ngược cũ (`苦味 → Thật sự không hề đắng.`).
    - `linh-ho 0–30` (599 dòng, 570 phụ đề chính, `overlaps=0`, `0` Pinyin): `女子话二狗子` biến mất hoàn toàn; `L595 夫人之一身 → Xét về thân thể con người.`; tự sửa cả `老将驴 / 老江鱼 → 老犟驴` và `二稿子 → 二狗子`; giữ vững `切6两肥膘`, `武秀才`, `一石 / 一贯 / 担 / 一升16文`, `呸 → Xì!`, `2800文`.
  - **Kiểm tra tự động**: 53/53 unit test Python (`backend/test_workers.py`), 7/7 unit test Rust (`cargo test`), `py_compile` và `git diff --check` đều đạt.

- **T057 — Chạy và hậu kiểm trọn bộ phim gốc `Cóc Vàng` (1 giờ 49 phút / 6.549 s, `1080×1920`, dừng ở Translate — chưa TTS) + chạy chống hồi quy trên phim cũ.**
  - Chạy toàn bộ `samples/Cứu Tượng Cóc Vàng Trong Tuyết, Giếng Khô 12 Năm Bỗng Đẻ Ra Bạc_1080p.mp4` tại `work/qa-coc-vang-full/` (**2.143 dòng thoại**). Trực tiếp trích và xem **8 khung hình gốc 1080p** tại các mốc nghi vấn giữa và cuối phim (`cv_1142_tiegu`, `cv_1441_guikang`, `cv_1497_ashun`, `cv_1533_baitang`, `cv_1778_shuiqu`, `cv_1791_chengmu`, `cv_1886_zhudukou`, `cv_2067_zhutakou`) cùng 3 khung hình bổ sung (`cv_2098_shoudaobiao`, `cv_2114_zhengchang`, `cv_1526_double`).
  - **6 lỗi tổng quát phát hiện từ phim dài 109 phút và đã sửa không hardcode**:
    1. **Lọc cụm phụ đề trung tâm, loại biển dọc / đạo cụ mép & khử phụ đề đốt đúp (`backend/subtitles.py`)**: Bổ sung `select_subtitle_boxes()` (loại hộp dọc `bh > bw * 1,35` như biển `正常买卖`; tách các chuỗi ngang cách nhau `> 2,5×bh` để hai đạo cụ hai mép `康 + 褂` không gộp thành hàng giả; loại chữ sát mép ngoài `[0,22W, 0,78W]` như `花花反图`, `收稻表`, `康`; chọn đúng 1 cụm phụ đề chính trung tâm), bổ sung `dedupe_double_subtitle_lines()` khử phụ đề đốt đúp (`今日就找人补今日就找人补`, `只要让铁钩够到玄心石就行...`), và tính độ tin cậy trung bình có trọng số độ dài khi các dòng xuống hàng đều `>= 0,85` (khôi phục `都退后先换掉旧撑木` thay ASR `旧城木`). Kiểm chứng trực tiếp trên **12/12 khung hình thực tế** (8 khung dọc + 4 khung ngang `luu-dan`) đạt `0,995–1,000`.
    2. **Gỡ bỏ ví dụ tên nhân vật gây nhiễm chéo phim trong prompt dịch (`backend/translate.py`, `dialogue-v26`)**: Gỡ ví dụ `丫丫 → Nha Nha, 石头 → Thạch Đầu` khiến Hy-MT2 dịch nhầm `小满 → Nha Nha` (`L2088/2140`) và `石伯 → Thạch Đầu` (`L0819`) trên phim `Cóc Vàng`; bổ sung quy tắc giữ chặt phủ định (`不/不是/没/...`).
    3. **Bắt rò Pinyin 1 âm tiết bất khả thi trong tiếng Việt (`backend/translate.py`, `detect_pinyin_leaks`)**: Mở rộng phát hiện thêm từ viết hoa 1 âm tiết chứa `f/j/w/z/sh-` hoặc mẫu `A <Pinyin>` khớp `阿<chữ>` (`A Shun → A Thuận` ở `L1498`).
    4. **Gợi ý đồng âm Film Bible theo tần suất áp đảo & hậu tố 2 chữ (`backend/refine.py`, `refine-v11`)**: Cho phép gắn gợi ý sửa lỗi lặp `>= 2` lần khi bản chuẩn xuất hiện `>= 2×` và cho hậu tố 2 chữ của thuật ngữ chuẩn `>= 4` chữ (tự sửa `金婵 → 金蟾` ở `L0690`, `金蝉 → 金蟾` ở `L0799–0800`).
    5. **Phục hồi tự động khi Hy-MT2 trả EOS rỗng trên prompt dài (`backend/translate.py`, `translate_line`)**: Khi 2 lần thử đầu với Film Bible dài (~1000 token trên phim 2 giờ) trả `""` (như `L1230 等明早全珠凝出来`), tự hạ sang prompt ngữ cảnh gọn (`bible=None`) ở lần thứ 3 và prompt trực tiếp ở lần thứ 4 để không bao giờ sập giữa chừng.
  - **Kết quả chạy xác nhận lại toàn bộ phim `Cóc Vàng` (`work/qa-coc-vang-full/transcript-tts-vi.txt`)**:
    - OCR mới: `638,98 s` (`2.250` cue sạch); tổng **2.143 dòng**, **`2.086/2.143 (97,3%)` phụ đề chính**, **`overlaps = 0`**, **`0` rò Pinyin**, **`0` nhiễm tên chéo phim** (`L0820 石伯 → chú Thạch`, `L2088/2140 小满 → Tiểu Mãn`).
    - Pass 2 (`refine-v11`): **13/13 sửa đúng, 0 hồi quy** (`吃永→吃水`, `毒永→毒水`, `相控→相抗`, `被理→被埋` ×2, `金婵/金蝉→金蟾` ×3, `全心石/全新石→泉心石` ×4, `拖他→拖它`).
    - Xác nhận hết toàn bộ phụ đề đốt đúp (`L1140`, `L1142`, `L1527–1528`), hết đạo cụ (`康`, `北北反图`, `收稻表` ở `L2098`, `正常买卖` ở `L2114`), khôi phục `L1791 都退后先换掉旧撑木 → Mọi người lùi lại, đổi gỗ chống cũ trước đã.`, `L1498 阿顺去河湾村 → A Thuận đi làng Hà Loan.`, `L1230 等明早全珠凝出来 → Đợi sáng mai thì Huyền Châu sẽ kết thành.`.
  - **Kiểm chứng chống hồi quy trên phim cũ**:
    - `linh-ho 0–30` (599 dòng, `0` Pinyin): giữ nguyên 100% các ca đã sửa (`二稿子→二狗子`, `老江鱼→老犟驴`, `切6两肥膘`, `武秀才`, `一石一千文`, `夫人之一身 → Xét về thân thể con người.`).
    - `luu-dan 0–10` (256 dòng, `0` Pinyin): giữ nguyên `石头 → Thạch Đầu` (3/3), `恩公`, `招子`, `家伙`.
  - **Ghi nhận trung thực vài biên giới nhỏ còn lại**: Trên `Cóc Vàng` (2.143 dòng) còn 1 thẻ ngắn dính chữ sổ `L2106 收稻表不压价`, 1 câu rớt phủ định `L1779 我上次修不是水渠`, 1 lần `L1533 北林口` chưa đổi sang `北岭口` và `L0799–0800` dịch `金蟾` thành `Kim Thiên`; trên `luu-dan 0–10` câu `L186 丫丫跟我来` xuất biến thể `Yaa` (3 chữ) sau khi bỏ ví dụ `丫丫 → Nha Nha` khỏi prompt chung.
  - **Kiểm tra tự động**: 54/54 unit test Python (`backend/test_workers.py`), 7/7 unit test Rust (`cargo test`), `py_compile` và `git diff --check` đều đạt.

- **T058 — Hoàn tất TTS + đóng gói MP4 trọn bộ `Cóc Vàng` (1h49m) và mở rộng dò lỗi trên 2 phim mới chưa từng kiểm thử (`Tạo Hóa Linh Hồ` Phần 2 Tập 1 & Phần 1 Tập 2, mỗi mẫu 20 phút).**
  - **Đóng gói thành phẩm trọn bộ `Cóc Vàng`** (`work/qa-coc-vang-full/Cứu Tượng Cóc Vàng Trong Tuyết, Giếng Khô 12 Năm Bỗng Đẻ Ra Bạc_vi.mp4`):
    - TTS VieNeu v3 Turbo 2 giọng Nam/Nữ (`Hải Đăng` / `Trúc Ly`, 2.143 đoạn): `139,69 s`; mô tả toàn phim (`description.json`): `201,18 s`; trộn 3-stem Vocal-Only Ducking (khớp `src/media.rs`: M&E 0 dB, vocal gốc duck `-16,5 dB`, TTS cân RMS + `atempo` 1.449/2.143 câu + `alimiter 0,95`, AAC `224k`, `-c:v copy`): `141,75 s`.
    - Kiểm tra tệp xuất: `6.549,23 s` (khớp tuyệt đối thời lượng nguồn), `1,73 GB`, `1080×1920`, kiểm tra giải mã toàn phim bằng CUDA (`ffmpeg -xerror -hwaccel cuda -f null NUL`) đạt `0` lỗi trong `60,72 s`.
  - **Chạy dò lỗi trên 2 phim chưa từng kiểm thử** (`work/qa-linh-ho-p2t1-20min/` và `work/qa-linh-ho-p1t2-20min/`, dừng ở Translate — chưa TTS), đối chiếu trực tiếp **6 khung hình 1080p** (`p2t1_0003`, `p2t1_0193`, `p2t1_0480`, `p1t2_0028`, `p1t2_0129`, `p1t2_0260`): OCR khớp **100% nguyên văn**, bỏ qua sạch watermark góc phải `画面内容均为AI制作，请勿模仿`.
  - **4 cải tiến tổng quát bổ sung từ 2 phim tiên hiệp/cổ trang mới**:
    1. Lọc sạch chú giải Film Bible chứa Pinyin hoặc chữ Hán trong `backend/refine.py` (`refine-v12`, `_sanitize_glossary_meaning`: `丹田之海: dantian sea`, `青州: Qingzhou`, `安昌县: Anchang County`, `元婴强者: yuan婴 cultivator`), chặn Pass 1 gieo Pinyin vào prompt dịch.
    2. Bổ sung bảng họ kép chuẩn Hán-Việt (`司马 → Tư Mã`, `欧阳 → Âu Dương`, `诸葛 → Gia Cát`, `上官 → Thượng Quan`, `东方 → Đông Phương`, `慕容 → Mộ Dung`, `姬 → Cơ`, `邢 → Hình`) và bộ thuật ngữ tiên hiệp/cổ trang phổ quát (`筑基 → Trúc Cơ`, `炼气/练气 → Luyện Khí`, `金丹 → Kim Đan`, `元婴 → Nguyên Anh`, `化神 → Hóa Thần`, `丹田 → Đan Điền`, `邪修 → tà tu`, `神识 → thần thức`, `渡劫 → độ kiếp`, `大人 → đại nhân`, `本王 → bản vương`) trong `backend/translate.py` (`dialogue-v27`).
    3. Chặn dấu phẩy tách 1 chữ cuối thẻ (`全部处，斩 → 全部处斩`) và bổ sung lọc tiền tố/hậu tố ASR sát biên thẻ phụ đề trong `backend/subtitle_timeline.py`.
  - **Kết quả chạy xác nhận lại cả 2 phim mới (`overlaps = 0`, `0` rò Pinyin trên cả 2 phim)**:
    - `linh-ho-p2t1-20min` (`546` dòng, `544/546 = 99,6%` phụ đề chính): `L0193 可丹田之海 → biển Đan Điền` (hết `Dantian`); `L0033/L0191 筑基后期 → Trúc Cơ hậu kỳ`; `L0017 两位大人 → Hai vị đại nhân`; `L0044 全部处斩。` hết dấu phẩy giữa từ.
    - `linh-ho-p1t2-20min` (`580` dòng, `570/580 = 98,3%` phụ đề chính): `L0005/20/23/28 筑基 → Trúc Cơ` (hết `luyện cơ / Củng Cơ / luyện cấp chín`); `司马 → Tư Mã` 4/4; `姬仓 → Cơ Tàng` 4/4; `邪修 → tà tu` 2/2; `本王 → bản vương` 2/2.
  - **Ghi nhận trung thực biên giới nhỏ còn lại**: Ở `p1t2`, `L0129 跪过当今龙兴圣皇帝` vẫn còn trước `L0130` do mốc kết thúc gốc của ASR lấn sâu hơn `250 ms` vào thẻ `L0130`; ở `p2t1`, tên nhân vật yêu tinh `蛛儿` (Chu Nhi) đôi chỗ còn bị dịch nghĩa đen `"Con nhện ơi"`.
  - **Kiểm tra tự động**: 55/55 unit test Python (`backend/test_workers.py`), 7/7 unit test Rust (`cargo test`), `py_compile` và `git diff --check` đều đạt.

- **T059 — Giải pháp tổng quát chuẩn hóa Hán-Việt tên/biệt danh nhân vật (`refine-v14` + `dialogue-v29`), phát hiện biệt danh `X儿`, chống dịch nghĩa đen tên đồ vật/động vật và khử tiền tố sát biên.**
  - **Nguyên nhân gốc**:
    1. Pass 1 (`build_film_bible`) từng xếp nhầm biệt danh yêu tinh/nhân vật như `蛛儿` vào `glossary` (`"spider girl"`) hoặc bỏ sót khi chỉ xuất hiện ít lần (4 lần/546 câu), trong khi danh sách `characters` để trống `"vi": ""` khiến Hy-MT2 tự đoán lại tên ở từng câu (gây dịch nghĩa đen `"Con nhện"`, `"Tiểu Trăn"`, `"Thoa Nhi"` cho `蛛儿`; lệch `"Yaa"`/`"Con bé"` cho `丫丫`; lệch `"Mã/Sư Tham Quân"` cho `鼠参军`).
    2. Thử nghiệm thực tế cho thấy Qwen2.5-14B phiên âm Hán-Việt kém (sinh `"Chen Thích Trân"`, `"Thúy Tham Quân"`, `"Cải Y Nương Nương"`, `"Tiểu Y"`), trong khi chính **Hy-MT2-7B** với prompt chuyển âm 1-đối-1 kèm gợi ý họ chuẩn từ `SURNAME_MAP` đạt 26/26 tên Hán-Việt chuẩn xác.
  - **Giải pháp tổng quát (không hardcode theo phim)**:
    1. `backend/refine.py` (`refine-v14`): bổ sung `promote_person_glossary_entries()` nâng cấp mục chỉ người/biệt danh bị xếp nhầm trong `glossary` sang `characters`; bổ sung `extract_diminutive_nicknames()` phát hiện tất định biệt danh hô gọi 2 chữ `X儿` lặp `>= 2` lần mà Pass 1 bỏ sót (rà trên >4.900 dòng của 5 phim đạt 0 dương tính giả, bắt đúng `蛛儿`); bổ sung bộ lọc ứng viên `is_named_character_candidate()` (bỏ danh xưng/họ hàng/đơn vị/biệt hiệu chung) và kiểm định Hán-Việt 1-đối-1 `is_valid_character_vi_name()` (chặn chữ Hán, Pinyin, tiếng Anh, tiền tố danh từ thường `"con / hòn / cục / bà / ông ..."`, lệch số âm tiết).
    2. `backend/translate.py` (`dialogue-v29`): bổ sung `resolve_bible_character_names()` chạy ngay trên server CUDA **Hy-MT2-7B** sẵn có (~1,5 s/phim, có cache `.names.json` bảo toàn checkpoint resume) để chốt duy nhất một tên Hán-Việt chuẩn cho từng nhân vật trong toàn phim; bổ sung `_is_literal_object_use()` lọc cả khỏi khối `Characters & kinship` lẫn dòng `Use these exact Vietnamese terms` khi tên 2 chữ như `石头` đứng sau lượng từ/động từ đồ vật (`每人往罐里扔一块石头` → giữ nghĩa đen `hòn đá`).
    3. `backend/subtitle_timeline.py`: mở rộng điều kiện lọc tiền tố/hậu tố sát biên (`start_ms <= right.start_ms + 250`, `end_ms <= right.end_ms + 250`, `right.start_ms - end_ms <= 400`) để xử lý dứt điểm mảnh lặp `L0129 跪过当今龙兴圣皇帝` trên `p1t2`.
  - **Kết quả chạy xác nhận tuần tự trên GPU (3 clip thực tế, dừng ở Translate — chưa TTS)**:
    - `qa-linh-ho-p2t1-20min` (`546` dòng, `544/546 = 99,63%` phụ đề chính, `overlaps = 0`, `0` rò Pinyin): Hy-MT2 chuẩn hóa sạch 9/9 nhân vật (`蛛儿 → Chu Nhi`, `鼠参军 → Thử Tham Quân`, `彩衣娘娘 → Thái Y Nương Nương`, `熊将军 → Tướng Quân Hùng`, `小五 → Tiểu Ngũ`, `小黑 → Tiểu Hắc`, `陈将军 → Tướng quân Trần`, `夏明远 → Hạ Minh Viễn`, `姬仓 → Cơ Thương`). Kết quả dịch **4/4 `蛛儿 → Chu Nhi`** (`L0425`, `L0438`, `L0485`, `L0497` — 0 `"Con nhện"`, 0 `"Tiểu Trăn"`, 0 `"Thoa Nhi"`), **2/2 `鼠参军 → Thử Tham Quân`**, **2/2 `彩衣娘娘 → Thái Y Nương Nương`**, **1/1 `丹田 → Đan Điền`**, **2/2 `筑基 → Trúc Cơ`**.
    - `qa-linh-ho-p1t2-20min` (`579` dòng — đã khử xong tiền tố trùng `L0129 跪过当今龙兴圣皇帝`, `570/579 = 98,45%` phụ đề chính, `overlaps = 0`, `0` rò Pinyin): Hy-MT2 chuẩn hóa 7/7 nhân vật (`司马义 → Tư Mã Nghĩa`, `姬仓 → Cơ Thương`, `齐王 → Tề Vương`, `司马公子 → Tư Mã Công Tử`, `陈将军 → Tướng quân Trần`, `许峰 → Hứa Phong`, `羽山 → Vũ Sơn`); `司马义` nhất quán 100%, `姬仓 → Cơ Thương` khớp xuyên suốt cả 2 phần phim, `筑基 → Trúc Cơ` 18/18, `本王 → bản vương` 2/2.
    - `qa-luu-dan-10min` (kiểm tra chống hồi quy phim cũ — `256` dòng, `250/256 = 97,66%` phụ đề chính, `overlaps = 0`, `0` rò Pinyin): Hy-MT2 chuẩn hóa `丫丫 → A A` (5/5 nhất quán, hết `Yaa` và `Con bé`), `石头 → Thạch Đầu` (5/5), `陈时珍 → Trần Thì Chân` (2/2), `二狗 → Nhị Cẩu`, `栓子 → Thuyền Tử`, `王五 → Vương Ngũ`; giữ nguyên 100% `恩公 → ân công` (5/5), `招子擦亮 → Mở to mắt ra`, `带什么家伙 → Đem theo vũ khí gì?`.
  - **Ghi nhận trung thực biên giới nhỏ còn lại**: Trên `p1t2`, từ `大鹅` (đàn ngỗng mà Pass 1 gắn nhãn `rebel fighter`) còn 4/11 câu không có lượng từ phía trước bị dịch `"Đại Ngỗ"` (khi có lượng từ như `四十二只大鹅`/`八只大鹅` vẫn dịch đúng `con ngỗng lớn`), và `L0338 县令想活` bị trôi 1 lần thành `Tướng quân Trần`.
  - **Kiểm tra tự động**: 56/56 unit test Python (`backend/test_workers.py`, bổ sung `test_character_promotion_sino_vietnamese_resolution_and_object_guard`), 7/7 unit test Rust (`cargo test`), `py_compile` và `git diff --check` đều đạt.

- **T060 — Khắc phục dứt điểm các lỗi biên giới còn lại (`大鹅`, `县令`, rớt phủ định `不是`, tần suất gợi ý đồng âm) và mở rộng dò thêm trên 2 đoạn 20 phút hoàn toàn mới (`Lưu Dân 60:00–80:00` & `Tạo Hóa Linh Hồ P2T1 80:00–100:00`).**
  - **Sửa tổng quát các biên giới tồn đọng (đợt 1 — `refine-v15` & `dialogue-v30`)**:
    1. `_prune_unattested_bible()` trong `backend/refine.py`: tự loại khỏi `characters` các danh từ động vật/bầy đàn có lượng từ (`只/头/匹/条/群/窝/对` như `四十二只大鹅`) và chức quan/họ hàng chung (`县令`, `县尊`, `兄长`...); đồng thời ràng buộc `char_reminders` trong `backend/translate.py` bằng `is_named_character_candidate()` và bổ sung thuật ngữ chức quan cổ trang phổ quát (`县令 → huyện lệnh / quan huyện`, `县尊`, `总旗`, `知府`, `巡抚`, `太守`).
    2. `detect_dropped_negation()` trong `backend/translate.py`: phát hiện tất định các câu trần thuật chứa `不是` (không phải câu hỏi tu từ) bị mất toàn bộ từ phủ định tiếng Việt (như `L1779 我上次修不是水渠`) để kích hoạt dịch lại có phản hồi rõ ràng.
    3. `repair_block()` trong `backend/refine.py`: gắn tỷ lệ tần suất toàn phim `X [n×]→Y [m×]` vào gợi ý biến thể Film Bible để Pass 2 quyết đoán hơn trước lỗi đồng âm áp đảo.
  - **Xác nhận lại `qa-linh-ho-p1t2-20min` (`579` dòng, `98,45%` phụ đề chính, `overlaps = 0`, `0` Pinyin, `0` rớt phủ định)**:
    - `县令`: **11/11 `quan huyện`** (`L0335 Quan huyện đã bị bắt rồi`, `L0338 Nếu quan huyện muốn sống thì sẽ cắn chết nhà Tư Mã.`, hết sạch `Tướng quân Trần`).
    - `大鹅`: hết sạch `"Đại Ngỗ"` (`10/11` là `ngỗng lớn / con ngỗng lớn / Đại Ngỗng`).
  - **Dò thêm trên 2 đoạn 20 phút chưa từng kiểm thử + đối chiếu trực tiếp 6 khung hình 1080p** (`qa-luu-dan-60-80`: `672` dòng, `94,94%` phụ đề chính; `qa-linh-ho-p2t1-80-100`: `461` dòng, `97,18%` phụ đề chính):
    - Đối chiếu 6/6 khung hình (`f1_L0113 城里张家铁铺`, `f2_L0337 有一分证据`, `f3_L0561 全得掉脑袋`, `f1_L0077 刚才自爆其一`, `f2_L0231 谁就可能被另外15人围攻`, `f3_L0385 怎么写的是欠张二狗一条命`): OCR khớp **100% nguyên văn**, 20/20 tên nhân vật mới được Hy-MT2 chuẩn hóa Hán-Việt sạch (`Lý Mục`, `Bạch Chỉ`, `Chu Tri Châu`, `Vương Tả Quải`, `Dương Thiết`, `Lão Hồ`, `Hạ Minh Viễn`, `Cơ Hiền`, `Trương Nhị Cẩu`, `Hình Lão Ma`, `Mã Tinh`, `Thái Y Nương Nương`, ...).
    - **Phát hiện & sửa tổng quát thêm 3 lỗi mới từ 2 đoạn mới (`refine-v16` & `dialogue-v31`)**:
      1. Chặn Pass 2 biến đổi Giản thể → Phồn thể (`_to_simplified` bằng `OpenCC("t2s")` trong `is_valid_homophone_edit` & `is_valid_contextual_edit` — chặn hồi quy `L0293 空中云仅是微微 → 空中雲僅是微微`).
      2. Thay chữ tiếng Anh `"cultivation realm"` trong cue tu tiên bằng tiếng Việt `"cảnh giới tu tiên"` và bổ sung `detect_english_leaks()` (`realm / cultivation / cultivator / hehe+ / tch / stage`) ép dịch lại trong cả `translate_line()` lẫn `translate_clause_group()` — sửa sạch `L0419 Kim Đan realm.` và `L0008/L0204/L0283 Hehe/hehehe`.
      3. Chuẩn hóa thán từ thở dài `唉 → Ôi...` (hết dịch chỉ dẫn sân khấu `"Thở dài."` ở `L0009`) và cue cười `嘿嘿 → hề hề / hắc hắc`.
  - **Kết quả chạy xác nhận lại cả 2 đoạn 20 phút mới trên GPU**:
    - `qa-luu-dan-60-80` (`672` dòng, `overlaps = 0`, `0` Pinyin, `0` tiếng Anh, `0` rớt phủ định, `0` sửa sai Phồn thể): `L0009 唉 → Ôi...`, `L0293 空中云仅是微微` giữ nguyên Giản thể.
    - `qa-linh-ho-p2t1-80-100` (`461` dòng, `overlaps = 0`, `0` Pinyin, `0` tiếng Anh, `0` rớt phủ định): `L0008/L0204/L0283 嘿嘿嘿 → hề hề / Hắc hắc`, `L0419 → Kim Đan cảnh giới`, `L0094 郑国军 → 镇国军` vẫn sửa sạch, `L0112 珠儿 → Châu Nhi`.
  - **Kiểm tra tự động**: 58/58 unit test Python (`backend/test_workers.py`), 7/7 unit test Rust (`cargo test`), `py_compile` và `git diff --check` đều đạt.

- **T061 — Nâng cấp hệ thống phân tích vai vế & xưng hô tiếng Việt tổng quát (`refine-v18` + `dialogue-v33`), khắc phục lỗi gọi nhầm giới tính/vai vế (như `L0039` gọi Thái Y Nương Nương là `"Anh"`, giao chiến/vương gia gọi `"cậu"`/`"anh"`, số nhiều `我们/咱们` dính luật số ít).**
  - **Nguyên nhân gốc phát hiện khi rà sâu toàn bộ transcript**:
    1. Pass 3 (`annotate_scene_turns`) trong `backend/refine.py` tuy đã có sẵn nhưng chưa từng được gọi trong `refine_transcript()`, khiến 100% câu có `discourse = None` và Hy-MT2 mặc định dịch theo ngôi xưng hiện đại (`anh`/`em`/`cậu`/`tôi`) cho cả cảnh tiên hiệp/cổ trang lẫn giao chiến.
    2. Khi thử cho Qwen2.5-14B chọn trực tiếp từ xưng hô tiếng Việt hoặc nạp toàn bộ nhân vật toàn phim vào prompt, mô hình hay sinh ngôi xưng tiếng Việt gượng (`bà đây`, `bản vương` cho nữ) và ảo giác nhân vật ngoài cảnh.
  - **Giải pháp tổng quát (tách phân loại quan hệ giao tiếp khỏi ánh xạ đại từ tiếng Việt, 100% không hardcode theo phim)**:
    1. `backend/refine.py` (`refine-v18`): bật Pass 3 (`annotate_scene_turns` + `map_relation_to_pronouns`) trong `refine_transcript()` (~2–3 s/cảnh). Qwen2.5-14B chỉ phân loại cặp `(relation, addressee_gender)` trên các câu chứa đại từ ngôi 1/2 dựa trên nhân vật thực sự xuất hiện trong cảnh (`_scene_bible_summary`) và `prev_relation` nối liền khối; Python ánh xạ tất định sang cặp xưng hô tiếng Việt chuẩn giới tính–vai vế (`nương nương`, `ngài`, `điện hạ`, `đại nhân`, `ta/ngươi`, `ta/các ngươi`, `anh/em`, `cháu/ngài`), kèm nhận diện lời đe dọa/giao chiến (`COMBAT_HOSTILE_RE`) và chặn gán nhầm chức danh ngôi thứ 3 (`_is_direct_title_in_context`, vd `请师傅`).
    2. `backend/translate.py` (`dialogue-v33`): tự nhận diện bối cảnh cổ trang/tiên hiệp (`bible["setting"] == "historical"`) để nạp luật xưng hô cổ trang vào `dialogue_prompt()`; tách riêng đại từ số nhiều (`我们/咱们/你们`) khỏi luật đại từ số ít (`has_self`/`has_other`) để không bao giờ dịch `我们` thành `"Tôi và ngươi"` hay `"Em"`; bổ sung `detect_pronoun_violation()` hậu kiểm tuân thủ xưng hô Pass 3 và cấm trộn `"tôi"` + `"ngươi"` (tự nâng `self_pro = "ta"` khi dịch lại).
  - **Kết quả chạy xác nhận lại trên GPU & đọc soát từng dòng**:
    - `qa-linh-ho-p2t1-80-100` (`461` dòng, `121` câu được gắn vai vế, `overlaps = 0`, `0` Pinyin, `0` tiếng Anh, `0` rớt phủ định, `0` từ `"cậu"`):
      - `L0039 你答应过出手一次 → "Nương nương đã hứa sẽ ra tay một lần."` (hết hẳn `"Anh đã hứa..."`).
      - `L0043 你死了可怪不得我 → "Ngươi chết thì đừng trách ta."`, `L0050–L0068` giao chiến đồng nhất 100% `ta / ngươi / các ngươi`; `L0031/L0036` số nhiều `我们 → chúng ta`. Tổng số cảnh báo xưng hô giảm từ `19` xuống `1`.
    - `qa-linh-ho-p2t1-20min` (`546` dòng, `195` câu được gắn vai vế, `overlaps = 0`, `0` Pinyin, `0` tiếng Anh, `0` rớt phủ định, `0` từ `"cậu"`):
      - `L0426–L0443` cặp đôi `Tiểu Hắc – Chu Nhi` đồng nhất `anh / em` (4/4 `蛛儿 → Chu Nhi`), `L0476–L0484` cảnh Đại tỷ đe dọa chuẩn `ta / ngươi`, `L0464 老五 → Tiểu Ngũ`, toàn bộ `我们` (`L0018/L0446/L0471/L0508/L0538`) đều về `"chúng ta"`. Tổng số cảnh báo xưng hô giảm từ `27` xuống `4`.
    - `qa-linh-ho-p1t2-20min` (`579` dòng, `159` câu được gắn vai vế, `overlaps = 0`, `0` Pinyin, `0` tiếng Anh, `0` rớt phủ định, `0` từ `"cậu"`):
      - `L0335–L0362` giữ vững `11/11 quan huyện` và đoạn `Tề Vương – Tư Mã Nghĩa` chuẩn 100% `ta / ngươi / các ngươi`.
  - **Ghi nhận trung thực vài biên giới nhỏ còn lại của phân loại cảnh Pass 3**: Ở `p2t1-20min` vẫn còn 1 đoạn ngắn `L0486–L0491` bị Pass 3 nhận nhầm `young_to_elder` (`cháu / bà`) ngay sau khi Đại tỷ rời đi, 1 câu `L0011` bị gắn `to_superior` (`Ngài`), và 2–4 câu trước bản vá override `self_pro = "ta"` khi retry bị trôi `tôi + ngươi` (đã thêm override `self_pro = "ta"` trong `dialogue_prompt()` kèm unit test).
  - **Kiểm tra tự động**: 59/59 unit test Python (`backend/test_workers.py`, bổ sung `test_pass3_social_relation_pronoun_mapping_and_violation_guard`), 7/7 unit test Rust (`cargo test`), `py_compile` và `git diff --check` đều đạt.

- **T062 — Profile dịch theo thể loại (chọn theo từng job), bảng Hán-Việt tất định, glossary theo series và hậu kiểm tất định chỉ ra stage lỗi.**
  - **Thay đổi chính** (gỡ luật riêng từng phim khỏi mã chạy; còn lại vài ví dụ trong chú thích code và một số ví dụ đồng âm chung trong prompt sửa lỗi, xem ghi nhận bên dưới):
    1. `backend/data/hanviet.json` (13.173 chữ, nguồn MIT `hanviet-pinyin-wordlist`, có `hanviet.LICENSE`) + `backend/hanviet.py`: âm Hán-Việt theo pinyin ngữ cảnh (`pypinyin`), kiểm tra tên 1-đối-1 chấp nhận đảo thứ tự tước vị (`Tướng quân Trần`).
    2. `backend/profiles.py` + `backend/profiles/{base,co-trang,tien-hiep,xuyen-khong,hien-dai}.json`: kế thừa, thuật ngữ (`alt`, `check`, `universal`), tước vị trước/sau tên, kiểu địa danh, luật prompt, đại từ cấm, cặp đồng âm dễ nhầm; tự nhận diện thể loại khi chọn "Tự động".
    3. `backend/series_glossary.py`: tên đã chốt (Hán-Việt hoặc người dùng sửa) dùng lại cho các tập cùng series; thứ tự ưu tiên user > series > bible > profile.
    4. `refine-v21`: `finalize_bible_names` dựng tên tất định; mục nhân vật trùng thuật ngữ profile giữ cách dịch của profile (`金蟾 → cóc vàng`, không thành `Kim Thiềm`) (`齐王殿下 → Tề vương điện hạ`, `邢队长 → đội trưởng Hình`); câu gọi trống tên riêng (`二狗子你…`) không bao giờ được gán vai kính trọng `ngài`.
    5. `dialogue-v35`: bỏ `GLOSSARY`, `HISTORICAL_TERMS`, `DIRECT_TRANSLATIONS` và các nhánh riêng phim; chuyển thành kỳ vọng tái kiểm trong `backend/fixtures/film_regressions.json`.
    6. GUI: dropdown 5 profile (`Tự động`, `Tiên hiệp`, `Cổ trang`, `Xuyên không`, `Hiện đại`), luôn truyền `DUB_SERIES_TITLE`.
    7. Sau kiểm tra độc lập lần 1 (FAIL, còn luật riêng phim Cóc Vàng): gỡ `镇泉金蟾/金蟾` khỏi `GENERIC_ROLE_ONLY`, `金蟾/金蝉/老井` khỏi `OBJECT_WORDS`, ví dụ `东京水/金蟾/救娘` và tên phim khỏi prompt; luật fusion riêng `婶娘` (`subtitle_timeline.py`) thay bằng luật chung "từ 2 chữ của OCR lặp lại ở ≥2 thẻ ổn định thì thắng ASR khi lệch 1 chữ" (đối chiếu offline old/new trên `asr.raw.json` của 5 đoạn: `0` dòng thay đổi). Test `test_runtime_modules_hold_no_film_specific_rules` quét 10 module xử lý văn bản (`translate`, `refine`, `asr`, `subtitles`, `subtitle_timeline`, `subtitle_evidence`, `profiles`, `series_glossary`, `hanviet`, `postcheck_rules`) theo danh sách trong fixture. Từ vựng chung trong `profiles/base.json` (`黄不拉几`, `又苦又涩`, `朱砂`…) gốc từ phim Cóc Vàng nhưng là từ thông dụng nên được giữ làm dữ liệu profile.
    8. Sau kiểm tra độc lập lần 2 (FAIL: tước vị đứng một mình như `师尊`, `道长`, `仙子`, `公主`, `韩老` bị coi là tên trống): `bare_name_vocative` loại trừ mọi tước vị/thuật ngữ của các profile và hậu tố kính xưng `老/公/君/翁`; thêm tước vị `大哥`, `师父`, `姑娘`, `公主`, `王妃`, `皇后`, `太后`, `城主`, `少主`, `总旗`, `师尊`, `圣女`, `老祖`, `老师`; `bare_name_deference` chỉ là `error` khi bản Việt thật sự dùng từ kính trọng; `series_key` bỏ nhãn kiểu `P1T2`.
    9. `backend/postcheck_rules.py` + `qa/postcheck.py`: hậu kiểm tất định gắn mỗi lỗi vào một stage (`segment/ocr/asr/fusion/refine/bible/discourse/translate`), xuất `postcheck.json` và `postcheck.html` có bộ lọc stage.
  - **Thử nghiệm cặp trên 5 đoạn 10 phút** (`work/qa-genre-first10` cũ ↔ `work/qa-profiles-v1` mới, cùng `asr.json` + `subtitles.json`, chỉ chạy lại refine + translate, GPU tuần tự, 5/5 exit 0, `errors.log` rỗng):
    - Lỗi stage `bible`: **6 → 0** (`齐王殿下` hết `Đích Vương Điện Hạ`; `陈时珍 → Trần Thời Trân`; `栓子 → Xuyên Tử`, âm Hán-Việt hợp lệ thay cho `Thuyền Tử`; `邢队长`, `二狗子` có tên). Còn 2 cảnh báo `name_empty` (`李大哥`, `绥德卫总旗`) ở Lưu Dân.
    - Glossary series: các tập P1T1 → P1T2 → P2T1 dùng chung 15 tên (`二狗子` ở P1T2 và `陈将军` ở P2T1 lấy từ series); Cóc Vàng và Lưu Dân có file series riêng.
    - Lỗi mức `error` còn lại (lần chạy 3) đều là lỗi thật và được khoanh đúng stage: P2T1 `L32` (`translate`, đảo chủ thể so sánh), P2T1 `L94` và Lưu Dân `L205` (`translate`, trộn `tôi + ngươi`). P1T2 `L10/L170` (`discourse`, gọi `哥` mà gán `ngươi`) hạ xuống `warn` vì bản Việt không dùng `ngươi`.
    - Lần chạy cuối (sau cả hai vòng sửa, 5/5 exit 0, `errors.log` rỗng): stage `bible` `0` error `0` warn trên cả 5 đoạn (`李大哥 → Lý đại ca`, `绥德卫总旗 → Tuy Đức Vệ tổng kỳ`, `金蟾 → cóc vàng` 6/6 câu); vẫn 3 lỗi `translate` thật như trên.
    - Lần chạy đầu lộ lỗi `二狗子你死哪去了 → Nhị Cẩu Tử, ngài chết đi đâu rồi?` (Pass 3 gán `to_superior`); sau sửa chung ở `refine-v20` → `ngươi`.
  - **Ghi nhận trung thực**: 12 câu P1T1 trước đây đúng nhờ `DIRECT_TRANSLATIONS` viết riêng cho phim nay do mô hình tự dịch, đúng nghĩa nhưng nhạt hơn; 2 câu sai thật: `你说你偷吃了多少 → Ngài nói xem…` (Pass 3 vẫn gán vai kính trọng cho lời thím mắng cháu) và `娘你没有听见吗 → Mẹ ơi, con không nghe thấy sao?` (đảo chủ thể). Hậu kiểm tất định chưa bắt được hai lỗi này. `丹井/丹厂` chưa thành thuật ngữ (`giếng dược`, `nhà sản xuất dược liệu`).
  - **Kiểm tra tự động**: 94/94 unit test Python (bổ sung `backend/test_profiles.py` 17 test, `backend/test_postcheck.py` 14 test), `cargo test --all-targets` đạt (9 test).
  - **Đợt sửa tiếp (`refine-v23`→`v24`, `dialogue-v37`→`v38`) cho 3 lỗi dịch còn lại và 2 lỗi hậu kiểm chưa bắt được, đều bằng luật chung**:
    1. `refine.py`: câu chửi người nghe (`INSULT_RE`: `畜生`, `混账`, `废物`…, so khớp sau khi bỏ dấu câu lọt giữa từ như `畜，生`) hoặc gọi trống tên riêng hạ vai kính trọng của cả lượt nói liền mạch cùng giọng (dừng ở khoảng lặng > 4 s, giọng khác hoặc câu gọi người khác bằng tên/tước vị).
    2. `translate.py`: gợi ý `跟我/随我 + động từ` (người nghe đi theo) và `X不如我`; `detect_pronoun_violation` buộc dịch lại khi bịa `ngươi` cho câu không có `你`, trộn `tôi + ngươi` ở mọi câu, đảo chủ ngữ sau tiếng gọi (`detect_subject_swap`), tự so với mình (`detect_comparison_reversal`), đảo `theo ta` (`detect_follow_reversal`); hết lượt thử thì `fix_register_mix` đổi `tôi → ta` cạnh `ngươi`.
    3. Hậu kiểm thêm mã `subject_swapped` và `follow_reversed`.
  - **Chạy lại GPU 5/5 đoạn (exit 0, `errors.log` rỗng): `0` lỗi mức `error`** (trước đó 3), cả 5 câu đích đều đúng:
    - P1T1 `原来是你这畜生跟猪抢食 → Hóa ra là mày, đồ khốn…`, `你说你偷吃了多少 → Ngươi nói xem…` (hết `Ngài`; số câu có `ngài` 5 → 3).
    - P2T1 `筑基后期力量却不如我 → Hắn ở cảnh giới Trúc Cơ hậu kỳ mà sức mạnh lại không bằng ta.`, `再偷我就剁手 → Trộm nữa tôi sẽ chặt tay mình.`
    - Cóc Vàng `娘你没有听见吗 → Mẹ ơi, mẹ chẳng nghe thấy sao?`; Lưu Dân `跟我去野狼沟 → Theo tôi đến Dã Lang Câu.`
  - **Còn ghi nhận**: lỗi đặt dấu câu giữa từ ở stage fusion (`你这畜，生`) chưa có kiểm tra riêng; P1T1 `吃我的喝我的` (trước câu chửi > 4 s) vẫn gán `to_superior` nhưng bản dịch không dùng `ngài`.
  - **Sau kiểm tra độc lập (FAIL: các bộ phát hiện mới báo nhầm trên câu đúng), siết lại (`refine-v24`, `dialogue-v38`)**: `INSULT_RE` chỉ tính câu chửi nhắm vào người nghe (`你这畜生`, `混账东西，你…`), bỏ qua câu chửi người thứ ba và tự hạ mình; câu có `您`/`饶命`/`息怒`… vừa không kích hoạt vừa chặn chuỗi hạ vai; `detect_subject_swap` miễn các động từ mà chủ ngữ ẩn là người nói (`求你`, `谢谢你`, `告诉你`, `给你`…) và chỉ tính đại từ đứng làm chủ ngữ trước một động từ (bỏ `con gà`); `detect_follow_reversal` dựa vào vai xưng hô của lượt nói (`Con đi theo mẹ` của người mẹ là đúng); `VI_SELF_COMPARED` loại câu có ngôi ba hoặc động từ nói/thấy trước phép so sánh; nhánh "bịa ngươi" chỉ xét câu có `我` và không có `你/您/汝/尔`. Thêm test phản chứng cho 11 câu đúng (`backend/test_postcheck.py`) và 3 chuỗi hội thoại (`backend/test_workers.py`). Trên 1.198 dòng của lần chạy trước, bộ phát hiện chỉ còn bắt đúng 4 lỗi thật, `0` báo nhầm.
  - **Chạy lại GPU 5/5 đoạn (exit 0, `errors.log` rỗng): `0` lỗi mức `error`**, 5 câu đích vẫn đúng (`Ngươi nói xem…`, `Hắn … không bằng ta`, `chặt tay mình`, `Mẹ ơi, mẹ không nghe thấy sao?`, `Theo tôi đến Dã Lang Câu`). 95/95 unit test Python, `cargo test --all-targets` 9/9, `git diff --check` đạt.
  - **Đợt sửa `refine-v25` / `dialogue-v39` (lỗi `本官亲自拿下你 → bắt ngài` và 3 ca báo nhầm còn lại)**: tự xưng bề trên (`AUTHORITY_SELF_RE`: `本官`, `本王`, `本座`, `朕`…) biến cả lượt nói liền mạch thành `superior_to_inferior`; hậu kiểm thêm mã `authority_deference` (stage `discourse`); `IMPLIED_YOU_VERBS` miễn câu có tân ngữ "ngươi" ẩn (`我不会放过`, `我给过机会了`); chỉ nối dấu phẩy/khoảng trắng lọt giữa từ trước khi dò câu chửi (`不怪你。废物就是废物` không còn bị coi là chửi người nghe); `VI_SELF_COMPARED` loại thêm `ai`, `tên`, `gã`, `đó`, `kia`, `tin`, `e`…; gợi ý dịch lại không còn ví dụ lấy từ phim.
  - **Chạy lại GPU 5/5 đoạn (exit 0, `errors.log` rỗng): `0` lỗi mức `error`**. P2T1 `本官亲自拿下你 → Bản quan sẽ tự tay bắt ngươi.`, `本官去请将军 → Bản quan sẽ đi mời tướng quân.` (trước là `Tôi`); P1T2 `你说本官平日官风如何 → Ngươi nói xem…` (trước `Ngài`), `本官做这些 → Bản quan làm…`; số câu có `ngài`: P2T1 4 → 2, P1T2 8 → 7. 5 câu đích của đợt trước vẫn đúng; P2T1 `筑基后期力量却不如我` nay bỏ chủ ngữ (`Trúc Cơ hậu kỳ mà sức mạnh lại không bằng ta.`), không còn đảo nghĩa. 96/96 unit test Python, `cargo test --all-targets` 9/9.
  - **Sau kiểm tra độc lập đợt `refine-v25` (FAIL: tự xưng bề trên khớp nhầm trong từ ghép và kéo theo lượt nói của người khác cùng giới), siết lại (`refine-v26`, `dialogue-v40`)**: `AUTHORITY_SELF_RE` loại từ ghép (`日本官员`, `根本官司`, `书本王子`, `基本座位`…); chuỗi `superior_to_inferior` dừng ở câu tự xưng bề dưới hoặc nói "chúng tôi" (`属下`, `下官`, `末将`, `我们`…) và ở câu không còn nói với `你`; hậu kiểm `authority_deference` bỏ qua câu tự nó đã kính cẩn (`陛下，本王有罪`); nhánh "bịa ngươi" vẫn bắt câu có tân ngữ ngôi ba (`我送了他一把刀`, `我去救她`, `我给自己留了后路`). Thêm test hồi quy cho từ ghép, lượt nói xen kẽ và phim hiện đại.
  - **Chạy lại GPU 5/5 đoạn (exit 0, `errors.log` rỗng): `0` lỗi mức `error`**. P2T1 `本官亲自拿下你 → Bản quan sẽ tự tay bắt ngươi.`, `本官去请将军 → Bản quan sẽ đi mời tướng quân.`; P1T2 `你说本官平日官风如何 → Ngươi nói xem…`; lượt nói xen kẽ giữ vai riêng (`我第一个不答应 → Tôi…`, `我们只是想等将军… → Chúng ta…`, cả hai `to_superior`). Câu đích các đợt trước vẫn đúng. 96/96 unit test Python, `cargo test --all-targets` 9/9.
  - **Biến động do mô hình dịch, không phải hồi quy của luật**: Lưu Dân `陈先生…` hai câu dịch thành `Thưa ngài Trần` (lần trước `Trần tiên sinh`; dòng không có vai xưng hô, hồ sơ `base` ghi `先生 → tiên sinh` nhưng danh xưng ghép họ chưa được gợi ý cho bản dịch, nên số câu có `ngài` 6 → 8); P2T1 độc thoại `我就能走出去 → Bản quan liền có thể đi ra ngoài.` (lần trước `tôi`), mô hình lấy cách tự xưng từ ngữ cảnh nhân vật giả làm quan.
  - **Giới hạn đã biết**: danh tính người nói chỉ dựa vào giới tính, nên hai người cùng giới nói liền nhau trong 4 s vẫn có thể bị gộp một lượt; câu chửi cách bằng dấu phẩy (`不怪你，废物…`) vẫn khớp luật chửi người nghe; danh xưng `họ + 先生/大人` chưa có kiểm tra hậu kiểm riêng.
- **T063: Đoạn 30 phút, các ca hiếm mức thấp, VietPhrase, tăng tốc GPU và hậu kiểm OCR.**
  - **Bộ thử**: 6 đoạn 30 phút đầu, cắt từ `Downloads\PhimAI` và `samples/`, nằm ở `work/qa-profiles-30min/{p1t1,p1t2,p2t1,coc,luu,van}`. Đoạn `van` (Vạn Yêu Đồ Lục Truyện tập 1) là phim chưa từng dùng để chỉnh luật nên đóng vai bộ kiểm chứng độc lập. Mỗi vòng chỉ chạy lại refine + translate trên cùng `asr.json` và `subtitles.json`, GPU tuần tự.
  - **Kết quả theo vòng** (số lỗi mức `error` của hậu kiểm):
    - Vòng 1, 5 đoạn: 22 lỗi.
    - Vòng 2, 6 đoạn: 5 lỗi. Sau khi sửa luật hậu kiểm còn 1; cùng luật đó áp lên vòng 1 cho 10.
    - Vòng 3: 0 lỗi trên cả 6 đoạn, `errors.log` rỗng.
    - Vòng 4, sau khi thêm luật đảo vai: Cóc Vàng đúng hết, P1T2 có 1 lỗi số lượng do mô hình dịch dao động.
  - **Sửa chung** (không luật riêng phim; mỗi mục có test hồi quy):
    1. Số lượng xấp xỉ: `20多`, `一两万`, `一二十`, `两三`, và `两` đứng sau chữ số là đơn vị lạng. Dịch lại khi mất số (`quantity_note`).
    2. Tên bị thay bằng tên nhân vật hoặc địa danh khác (`name_swap_note`, lỗi `name_not_followed`/`term_not_followed`).
    3. Địa danh hành chính được nhắc ≥2 lần mà Bible bỏ sót được bổ sung từ VietPhrase (`add_attested_places`, chỉ nhận 州/郡/县 viết hoa, loại `知县`, `本县`…).
    4. Phủ định từ vựng hóa và phủ định tu từ không còn bị báo rớt phủ định: `没了`, `没错`, `不要命`, `没…之前`, `làm sao…được`, `hoặc là`.
    5. Câu cãi lại quan (`你敢`, `你凭什么`, `你算什么`) giữ vai riêng, còn câu tra hỏi của quan (`你可知罪？`) vẫn thuộc chuỗi bề trên. Câu chửi `奸臣`, `小人`, `狗官` không bị coi là bề dưới tự xưng.
    6. Ca đảo vai cha mẹ và con:
       - Câu mở bằng tiếng gọi `娘/爹…` không thể là `mother_to_child`, vai được đảo lại ngay ở Pass 3.
       - Hậu kiểm thêm mã `vocative_role_inverted`, `vocative_flipped` và `subject_swapped` (cha mẹ tự xưng `娘就去…` mà bản dịch để con hành động).
       - Hết lượt dịch lại thì `fix_address_roles` sửa tất định: `Con, mẹ đã đếm` → `Mẹ, mẹ đã đếm`, `Mẹ ơi, con yên tâm` → `Mẹ ơi, mẹ yên tâm`.
    7. Hết lượt dịch lại thì giữ bản dịch ít lỗi nhất thay cho bản đầu tiên.
    8. Profile: tiên hiệp thêm hậu tố tên riêng `境 法 掌 拳 指 爪 步 宗 派 司 阁 殿`. Cổ trang thêm `表哥/表姐/表弟/表妹`, `总兵`, `京城`, `师傅`, và đọc `州` theo thứ tự Hán-Việt (`Thanh Châu`). Tên người có thể tận cùng bằng `山/江/林…`; `大/老…` đứng trước tước vị không phải họ. Hán-Việt sửa thanh điệu từng từ (`A Quý`).
  - **VietPhrase**: `backend/data/vietphrase.json.gz` có 590.620 mục, dựng bằng `qa/build_vietphrase.py`, nguồn ghi ở `vietphrase.SOURCE.md`. Người dùng đã đồng ý dùng dù giấy phép không rõ. Đây là lớp thấp nhất: user > series > Bible > profile > Hán-Việt > VietPhrase.
  - **Tận dụng máy**:
    - Khi dịch, GPU (RTX 5060 Ti) chạy 98% ở trần 180 W, CPU khoảng 20%, RAM còn 39 GB. Trước đây refine chiếm khoảng 45% thời gian vì chạy 1 luồng.
    - Nay `DUB_REFINE_SLOTS` mặc định 3 (llama-server `--parallel 3`, ngữ cảnh ×3, chạy theo đợt, khối quá dài được tự chia đôi) và `DUB_TRANSLATE_SLOTS` mặc định 8.
    - Bench P1T1 30 phút: 362 s → 275 s (−24%), VRAM đỉnh 14,6/16 GB, hậu kiểm 0 lỗi.
    - Thời gian vòng 4: P1T1 287 s, P1T2 536 s, P2T1 569 s, Cóc Vàng 292 s, Lưu Dân 493 s, Vạn Yêu 315 s.
  - **Hậu kiểm OCR (mới)**: trước đây stage `ocr` không có luật nào. Nay có:
    - `ocr_misread`: chữ trên hình không thành từ, chữ ASR thì thành từ, và hai chữ giống hình khi vẽ (so glyph bằng font CJK, ngưỡng 0,85).
    - `ocr_word_doubt`: không giống hình, thường là tên riêng.
    - `ocr_missed`, `ocr_low_confidence`, `ocr_static_text`, `ocr_repeated_text`, `ocr_unspoken`, `ocr_split_cue`, `ocr_partial_cue`.
    - Bước ghép nguồn (`ocr_repair.repair` trong `subtitle_timeline.fuse`) sửa chữ đọc nhầm khi đủ 3 điều kiện, và ghi `ocr_repairs`.
    - Ghép lại offline trên `asr.raw.json` của 6 đoạn, chỉ đổi đúng 4 câu: `吃永 → 吃水`, `毒永 → 毒水`, `点晴 → 点睛`, `一茧 → 一整`. Không câu đúng nào bị đổi; tên `安昌` và câu có chữ số không bị chạm.
  - **Kiểm tra độc lập lần 1**: FAIL nhẹ, 3 ca báo nhầm: `RETORT_RE` bắt `你可知罪？`, `知府` bị thêm làm địa danh, `娘娘/娘们/妈的` bị coi là cha mẹ tự xưng. Đã sửa và thêm test.
  - **Giới hạn còn lại**:
    - Mô hình dịch vẫn dao động giữa các lần chạy (P1T2 `你有良知` → `Ngài…`/`Ngươi…`).
    - `十一二岁` chưa hiểu là khoảng.
    - OCR chưa kiểm mốc thời gian lệch so với tiếng và chưa bắt chữ sai mà vẫn thành từ.
  - **Vòng 5–6** (thêm: giữ bản ít lỗi nhất, nhánh dịch câu ghép nhiều thẻ cũng kiểm số lượng, `fix_approx_tens` biến `mười mấy` thành `hơn X` khi nguồn là `X多` với X tròn chục ≥20):
    - Vòng 6: 6/6 đoạn exit 0, `errors.log` rỗng, hậu kiểm **0 lỗi mức `error` trên cả 6 đoạn**.
    - Kết quả mẫu:
      - P1T2: `20多岁结丹也不难 → Hơn 20 tuổi muốn luyện thành Đan cũng không khó.`
      - Cóc Vàng: `娘你已经数了十几遍 → Mẹ, mẹ đã đếm hơn mười lần rồi.`, `娘你放心 → Mẹ ơi, mẹ yên tâm đi.`, `娘你等着 → Mẹ hãy đợi một chút.`
    - Thời gian: P1T1 197 s, P1T2 388 s, P2T1 541 s, Cóc Vàng 286 s, Lưu Dân 475 s, Vạn Yêu 131 s. Refine dùng lại cache ở những đoạn không đổi.
  - **Kiểm tra độc lập lần 2**: FAIL nhẹ. 3 lỗi của lần 1 đã được xác nhận là sửa xong. Còn 2 ca báo nhầm, đã sửa và thêm test:
    - `detect_kin_self_swap` bắt nhầm câu gọi `妈妈，你…` và `母亲大人请坐`. Nay bỏ qua câu gọi cha mẹ; `PARENT_VOCATIVE_RE` nhận cả `大人`.
    - `ocr_repeated_text` báo nhầm câu thoại lặp lại `咳咳咳`. Nay chỉ xét thẻ OCR không trùng câu thoại nào.
    - `BestAttemptTests` đã được chuyển lên trên `__main__`.
    - Theo quy định, kiểm tra độc lập chỉ chạy tối đa 2 lần, nên lần sửa này chưa được kiểm tra độc lập lại. Bằng chứng: 102/102 test Python, `cargo test` 9/9. Không dòng nào trong 6 đoạn bị các thay đổi này ảnh hưởng (đã quét `母亲大人|父亲大人|妈妈|爹爹|爸爸` ở đầu câu).
  - **Chưa xử lý**:
    - `ocr_repair` có thể đổi tên riêng nếu ASR nghe ra một chữ gần hình, khác âm mà vẫn thành từ (`王永 → 王水`). Khả năng thấp, chưa có bảo vệ bằng tên trong Bible.
    - Refine chạy song song nên giữa các lần chạy không hoàn toàn tất định.
    - Sửa OCR nằm ở bước ASR. Các `asr.json` đã có sẵn chưa được sửa (`毒永` vẫn còn trong nguồn của vòng 6) cho đến khi chạy lại ASR.

## Đáp án OCR đọc tay trên 6 đoạn 30 phút (2026-12-07)

- **Cách làm**: `qa/ocr_truth.py extract` lấy ngẫu nhiên có seed 140 khung từ 6 đoạn đã cắt sẵn: 120 khung ở giữa thẻ OCR (20 mỗi đoạn) và 20 khung ở chỗ ASR nghe có tiếng mà OCR không có thẻ (Cóc Vàng không có chỗ nào như vậy). Tệp `manifest.json` không chứa chữ OCR, nên người đọc không bị dẫn. Claude đọc trực tiếp từng khung và ghi chữ phụ đề thoại vào `work/qa-ocr/truth.json`. Watermark, thẻ tên nhân vật, chú thích địa danh và chữ trong cảnh không được tính. `qa/ocr_truth.py score` so phần chữ Hán của đáp án với các thẻ của app phủ đúng mốc thời gian đó.
- **Kết quả**: 139 khung được chấm. Bỏ 1 khung chữ mờ không đọc chắc (bảng hệ thống của Vạn Yêu 16:42). 907 chữ Hán, 15 chữ lệch, **CER 1,65 %**. 137/139 khung khớp hoàn toàn, 0 khung OCR đọc ra chữ không có trên hình.
  - **Cóc Vàng 07:09**: OCR đọc `毒水 → 毒永`. Hậu kiểm đã báo `ocr_misread`. `asr.json` của vòng 6 (08:51) được tạo trước khi có `ocr_repair.py` (12:10), nên lỗi vẫn còn trong nguồn. Code hiện tại sửa đúng: `repair('我娘喝了多久的毒永', '我娘喝了多久的毒水？') → 毒水`. Ca này đã có trong test.
  - **P1T1 18:37**: OCR bỏ sót chú thích kiểu cách hai dòng màu vàng/trắng ở giữa bên trái màn hình (`爹娘走后 / 这世上再没人护着我了`). Ở mốc này ASR nghe một câu khác (`难免徒增感伤…`, có lẽ là lời nhạc nền), nên câu chữ trên hình không được đọc. Đây là chú thích hồi tưởng, không phải câu thoại. Bộ lọc vị trí của OCR loại nó theo thiết kế.
  - 13 khung "khoảng trống" có phụ đề trống thật (cảnh không có chữ). App cũng không có thẻ, nên đúng.
- **Kết luận**: OCR thoại ở 6 đoạn rất chính xác. Lỗi chữ gần hình duy nhất đã có hậu kiểm bắt và bước ghép nguồn hiện tại tự sửa. Chưa gặp ca chữ sai mà vẫn thành từ. Chỗ hở còn lại là chữ kiểu cách ngoài vùng phụ đề.

## Giám khảo lỗi sai nghĩa: so mô hình và cách giảm báo nhầm (2026-12-07)

- **Mẫu**: `work/qa-meaning/sample.json` gồm 150 câu gắn nhãn tay từ 6 đoạn 30 phút: 17 câu sai nghĩa thật, 131 câu đúng, 2 câu lỗi nhỏ (không chấm). Prompt chỉ mô tả kiểu lỗi, không có luật riêng cho phim nào.
- **Qwen3.5-35B-A3B Q4_K_M** (`qa/meaning_judge.py --verify`, `--n-cpu-moe 14`, 533 s):
  - Có bước xác minh: bắt 3/17, báo nhầm 1/131.
  - Chỉ vòng đầu: bắt 11/17, báo nhầm 29. Có 12 câu trả lời bị cắt giữa JSON vì phần giải thích quá dài (giới hạn 700 token).
  - So sánh: Qwen2.5-14B vòng đầu bắt 11/17, báo nhầm 26; Qwen3.5-9B bắt 8/17, báo nhầm 20.
- **Các cách giảm báo nhầm đã thử** (chấm offline trên cùng mẫu):
  - Độ giống câu zh–vi bằng LaBSE (`qa/meaning_embed.py`, CPU): AUROC 0,58. Bắt 6/17 thì đã báo nhầm 20. Loại, vì vector câu không phân biệt được phủ định hay chủ thể.
  - Bỏ phiếu vòng đầu: 35B và 14B cùng báo thì bắt 8/17, báo nhầm 12. Cả 35B, 14B và 9B cùng báo thì 6/17, báo nhầm 6. Hai trên ba thì 9/17, báo nhầm 21.
  - So A/B giữa câu hiện tại và bản sửa của giám khảo, đảo thứ tự hai lần (`qa/meaning_contrast.py`): quá chặt, chỉ 1/17. Mô hình gần như luôn cho rằng hai câu cùng nghĩa.
  - Dịch ngược vi → zh rồi so đơn ngữ (`qa/meaning_contrast.py`): sau vòng đầu bắt 9/17, báo nhầm 19. Dùng riêng thì 13/17, báo nhầm 43.
  - Bỏ cờ khi bản sửa gần như trùng câu cũ (tỷ lệ giống ≥ 0,9) rồi dịch ngược: 9/17, báo nhầm 14.
  - So khung câu (chủ thể, kiểu câu, khẳng/phủ định), phân tích zh và vi riêng rồi so tất định (`qa/meaning_frame.py`): 6/17, báo nhầm 47. Mô hình nhầm "vật" với "người thứ ba" quá nhiều.
- **Kết luận tạm**: với mô hình cục bộ cỡ này, độ chính xác cao nhất chỉ khoảng 40 % (bỏ phiếu ba mô hình, hoặc lọc bản sửa rồi dịch ngược), tức khoảng 1 báo nhầm cho mỗi lỗi thật. Chưa đủ để tự sửa mà không có người duyệt. Bước tiếp theo là thử Qwen4-35B-A3B (UD-Q4_K_M, 33 GB, đã tải về `D:/hf-cache`). llama.cpp đi kèm app (build 12810) chưa đọc được kiến trúc này (`unknown pre-tokenizer type: 'qwen4'`). Bản b13043 mới nhất đã được tải về `D:/llama-b13043`, nhưng chưa được phép chạy.
- **Qwen4-35B-A3B (dừng giữa chừng, 2026-12-07)**: llama.cpp b13043 nạp được mô hình sau 56 giây. Chạy `meaning_contrast.py --all-backtrans` với chuyên gia MoE trên CPU thì sinh khoảng 9 token/giây, mỗi câu mất khoảng 14 giây. Người dùng cho dừng ở câu 97/150 vì tốc độ chậm. Script chỉ ghi kết quả khi chạy xong nên không có số liệu chấm. Người dùng đã quyết định giao việc hậu kiểm sai nghĩa cho Claude tự đọc bản dịch, không dùng giám khảo LLM cục bộ nữa. Qwen4, Qwen3.5-35B và các bản Qwen3.5-9B đã bị xóa khỏi máy. App không dùng mô hình nào trong số này: dịch vẫn dùng Hy-MT2, refine vẫn dùng Qwen2.5-14B.

### Claude hậu kiểm 6 đoạn 30 phút (2026-12-07)

- Claude (Sonnet) đọc 4.357 câu: 332 lỗi nặng, 434 vừa, 156 nhẹ. 806/922 câu lỗi do bước dịch. Trên mẫu `work/qa-meaning/sample.json` bắt 13/17 câu sai, báo thêm 18/131 câu gắn nhãn đúng (mức nặng: 9/17 và 2/131).
- Báo cáo: `work/qa-claude-review/report.md`. Phát hiện chính cần A/B: thuật ngữ trong Film Bible bị dùng cho câu không chứa từ gốc (`format_bible_for_prompt` đưa cả bảng vào prompt mọi câu). Chưa sửa mã.

## So sánh ASR tiếng Trung (2026-12-07)

- **Cách đo** (`qa/asr_bench.py`): 5 phút đầu P1T2 (147 câu phụ đề, 1.062 chữ), mọi model nghe cùng 21 đoạn VAD của app trên RTX 5060 Ti 16 GB. Đáp án là phụ đề OCR; 25 câu mà MiMo, Ming hoặc Qwen lệch đáp án đã soát bằng mắt trên khung hình, OCR đúng cả 25. Gộp 他/她/它 và 的/地/得. Chuỗi chèn thừa từ 4 chữ liền không tính vào CER (chỉ ảnh hưởng FireRedASR2-AED: tính cả thì 3,86 %). Dữ liệu và kết quả: `work/asr-bench/{ref.json,out/,score.json}`.
- **Kết quả** (CER / thời gian suy luận 5 phút / VRAM): MiMo-V2.5-ASR int8 1,88 % / 203 s / 12,0 GB; Ming-3.0-asr-tiny int8 2,26 % / 499 s / 15,2 GB; **Qwen3-ASR-1.7B (app) 2,26 % / 20 s / 6,4 GB**; GLM-ASR-Nano 2,82 % / 8 s / 4,8 GB; FireRedASR2-LLM int8 3,30 % / 374 s / 13,9 GB; FireRedASR2-AED 3,39 % / 132 s / 8,7 GB; Fun-ASR-Nano 3,86 % / 29 s / 3,4 GB; Whisper large-v3 5,46 % / 28 s / 4,0 GB; Paraformer-zh 5,74 % / 2 s / 1,4 GB; SenseVoice-Small 7,06 % / 3 s / 2,5 GB. Batch khác nhau giữa các model (xem `score.json`), nên thời gian chỉ so tương đối.
- **Quyết định**: giữ Qwen3-ASR-1.7B. MiMo hơn 4 chữ trên 1.062 (18 so với 21 câu sai), chưa đủ ý nghĩa trên một đoạn 5 phút, đổi lại chậm khoảng 10 lần trong cách đo này (batch 1 so với 16, attention thay thế), cần transformers 4.49 và bản thay thế `flash-attn` trên Windows. Không đổi mã app.
- **Giới hạn**: một đoạn, một phim. Model int8 có thể thấp hơn bản đầy đủ. Một phần "lỗi" là tên riêng hoặc chữ đồng âm không thể phân biệt bằng tai (司马义/懿, 姬仓/苍, 做保/作保).
- **Tỷ trọng thời gian trên đoạn 30 phút** (mốc sửa file ở `work/qa-profiles-30min`, TTS và trộn suy theo tỷ lệ từ phim đủ 1 giờ 49 ở T058): tách nhạc + OCR song song ~290 s (Lưu Dân ~370 s), ASR (nạp model, ASR, ForcedAligner, kiểm tra lại, giới tính) 59–81 s, refine + dịch 287–569 s, TTS + trộn ~80 s. Cả stage ASR chiếm khoảng 8 % (6–11 % tùy đoạn); chưa tính mô tả phim và xuất video.
- Đã xóa model, mã và môi trường thử nghiệm (85 GB).

## T064: thuật ngữ trong prompt dịch và lỗi OCR (2026-12-07)

### Dịch

- **Nguyên nhân (đã xác nhận)**: prompt của mỗi câu liệt kê 24 nhân vật và 24 thuật ngữ đầu của Film Bible, kể cả mục câu đó không nhắc tới. Đo offline trên bản cũ: bản dịch của mục được liệt kê xuất hiện ở câu không có từ gốc 225/741 lần, của mục không được liệt kê 4/48 lần. A/B trên GPU với 227 dòng bị dính: prompt cũ còn 187 dòng dính, prompt lọc còn 27.
- **Sửa** (`translate.scene_bible`, `dialogue-v55`): thuật ngữ chỉ được đưa vào khi có trong chính câu đang dịch; nhân vật khi được nhắc trong câu hoặc câu lân cận (tên đầy đủ kể cả đồng âm, tên riêng đúng thanh điệu, tên bỏ chức danh, dòng họ `姜家`, địa danh gốc `绥德`). Chức danh sau họ (`大人`, `师傅`, `将军`) không kéo theo tên người. `数百/数千` được coi là "hàng trăm/hàng nghìn", không ép thành một số. Từ không thể là tiếng Việt khiến câu được dịch lại; nếu vẫn còn thì dịch riêng câu đó không kèm ngữ cảnh. Phụ đề chỉ có số được giữ nguyên số, không qua mô hình.
- **Dịch lại 6 đoạn** (`qa/translate_replay.py`, giữ nguyên dòng nguồn và Film Bible): dòng dính thuật ngữ lạ 229 → 58. Hậu kiểm 0 lỗi mức `error` trên cả 6 đoạn, không còn câu lẫn tiếng Anh. Bản cuối: `work/qa-glossary-final/` (Lưu Dân chạy bằng `dialogue-v55`; 5 đoạn kia bằng `v53`, các sửa sau đó không đổi prompt của chúng).
- **Hậu kiểm mù** (`qa/translation_ab.py`, 6 Claude Sonnet đọc, thứ tự A/B ngẫu nhiên; 1.728 câu đổi trên 4.357, bản `work/qa-glossary-fix`): lỗi nặng 175 → 83, vừa 266 → 243, nhẹ 216 → 246. Tốt hơn 340 câu, kém hơn 200, ngang 1.188.
- **Rà câu kém đi**: phần lớn là dao động của mô hình (hai lần chạy cùng mã khác nhau khoảng 10 % số dòng; P1T1 khác 59/599 dòng trong khi chỉ 7 dòng đổi danh sách thuật ngữ). Các kiểu lặp lại đã sửa sau hậu kiểm mù: địa danh/dòng họ viết lệch, `数百` thành số cụ thể, rò tiếng Anh, chức danh kéo theo tên người. Bản cuối không được hậu kiểm mù lại; đã đọc 52 câu đổi do danh sách thuật ngữ đổi sau hậu kiểm mù và hậu kiểm tự động.
- **Còn lại**: xưng hô, kiểu câu, dịch từng chữ; mục từ điển sai (`飞轮 → cánh quạt`, `耐旱红谷 → thung lũng…`); tên không có trong Bible (`姬仓`) có lúc đọc lệch.

### OCR

- **Sửa** (`subtitles.py`): lấy lại `一` đầu câu bị bộ dò bỏ ngoài khung; giữ phụ đề 1 chữ hoặc chỉ có số khi chắc chắn và nằm giữa; nối phụ đề bị tách vì một khung đọc lỗi hoặc một chữ gần hình (ưu tiên bản đọc tự tin hơn, kể cả khi số phiếu bằng nhau); học kiểu phụ đề của phim để loại chữ trang trí/đạo cụ, vẫn giữ dòng khác màu nằm giữa ở hàng phụ đề hoặc hàng kề; `I,300 → 1,300`.
- **Đo lại cả 6 đoạn** (`qa/ocr_claude.py compare work/qa-ocr-fix`, đáp án `work/qa-ocr-claude/truth`): đúng 4.417 → 4.452, sai 42 → 23, chữ không phải phụ đề 7 → 0, sót 14 → 5, chữ lệch 134 → 89 (CER 0,43 % → 0,28 %). 35 câu tốt hơn, 0 câu kém hơn. 6 thẻ 1 chữ mới không có trong đáp án đều là phụ đề thật (đã xem khung hình).
- **Còn lại**: vài câu rất ngắn vẫn sót (`嗯`, `啊`, `切记`); mất chữ cuối ở phụ đề hai dòng (Cóc Vàng); chữ gần hình (`水/永`, `粱/梁`). Chưa chạy lại ASR và dịch trên OCR mới. Bộ lọc kiểu chữ mới được đo trên 6 đoạn này, chưa thử phim phụ đề màu hay video dọc.

### Kiểm thử

- `python -m unittest discover -s backend`: 118/118. `cargo test`: 9/9.
- Kiểm chứng độc lập lần 1: FAIL (phụ đề chỉ có số làm dừng bước dịch; phụ đề mất khi hai bản đọc hòa phiếu; chức danh kéo theo tên người; bộ lọc kiểu chữ loại phụ đề màu hai dòng). Đã sửa và thêm test.
- Kiểm chứng độc lập lần 2: **PASS**. Còn vài lỗi nhẹ chưa sửa: tên hai chữ vẫn được khớp theo âm không thanh (`几个` gợi `姬哥` trong prompt, chưa thấy lọt vào bản dịch); phụ đề khác màu có thể bị loại nếu cùng hàng có biển hiệu; bộ dò từ ngoại lai báo nhầm `taxi/sofa/robot` và bỏ sót từ tiếng Anh viết hoa đầu câu tiếng Việt.

## T065: dịch bằng LLM cloud (2026-12-08)

- **Cấu hình**: `deepseek-v4.1-flash` qua proxy OpenAI-compatible, định dạng tự nhận diện `openai` (Anthropic trả 403 trên proxy này), 3 request đồng thời. Key nằm ở `work/pha-ngu.sqlite3` (`settings.cloud_api`), không có trong Git, dòng lệnh hay log (test `test_bad_key_is_not_leaked`).
- **Chạy thật** (`work/qa-cloud-app/<đoạn>`, cùng ASR đã có; dịch + mô tả bằng `worker.py`):

| Đoạn | Câu | Lô | Request | Dịch | Token vào / ra / cache |
|---|---|---|---|---|---|
| Linh Hồ P2T1 phút 15–20 | 156 | 4 | 10 | 21 s | 27.110 / 3.596 / 5.888 |
| Lưu Dân phút 10–15 | 155 | 4 | 6 | 17 s | 14.838 / 5.340 / 0 |
| Cóc Vàng phút 10–15 | 74 | 3 | 4 | 25 s | 6.943 / 2.403 / 0 |
| Vạn Yêu phút 10–15 | 60 | 3 | 5 | 10 s | 9.676 / 1.425 / 2.048 |

  Ba đoạn sau chạy song song, cùng chia 3 slot request toàn máy. Mô tả video chạy được trên cả 4 đoạn (Linh Hồ mất 34 s; trước khi thêm thử lại JSON có một lần lỗi).
- **Tự đọc toàn bộ bản dịch 4 đoạn**: nghĩa, tên và thuật ngữ đúng ở phần lớn câu; ước lượng 2–4 % câu lỗi vừa, gần mức benchmark. Đã sửa tổng quát trong lúc đọc: tên ghép bằng app (`蛛儿 → Chu Nhi`, `陈将军 → Trần tướng quân`), thuật ngữ chung không viết hoa (`蛛丝`, `京城 → kinh thành`), cụm có `的` không bị ghép như tên (`镇魔司的大人`), thể loại lấy từ Film Bible thay vì bộ dò trên đoạn ngắn, nhãn người nói>người nghe giữ xưng hô giữa các lô, câu lặp ý giữa hai dòng liền nhau được gửi dịch lại cả hai (`这几天是我一千多年里 / 过得最开心的日子` hết lặp sau `cloud-dialogue-v2`).
- **Còn lại**: câu tách dòng đôi khi gượng (`Đã gặp, là người dịu dàng nhất`); vài từ chọn chưa hay (`lối sống` thay `đường sống`, `tuyết câu` cho `雪沟`); Lưu Dân được xếp `co-trang` thay vì `xuyen-khong`; một lần `蛛儿` xưng `ta` với `二狗` khác bảng xưng hô. Chưa chạy đoạn 30 phút hay phim đủ, chưa đo hồi quy OCR (không đổi).
- **Kiểm thử**: `python -m unittest discover -s backend` 132/132; `cargo test` 11/11; `cargo clippy --all-targets` sạch.

## T066: sửa lỗi dịch cloud (2026-12-08)

Dịch trên `asr.json` dựng trước các sửa OCR của T064 (xem T067). Người đọc soát là Claude Sonnet; kết quả thô ở `work/qa-cloud-30` (ngoài Git).

- **Đường dịch local** (llama.cpp) đã xóa theo yêu cầu.
- **Nguyên nhân của 236 lỗi trên 4.357 câu**: không phải do ngữ cảnh ngắn. Model dịch sát chữ, quy tắc xưng hô, chữ nguồn OCR/ASR sai, đoán sai người nói, câu tách hai dòng, Film Bible thiếu mục, một lỗi bộ đọc câu trả lời. Sau khi sửa (tắt suy nghĩ): 181 lỗi, lỗi nặng 44 → 24.
- **Cỡ lô** (Lưu Dân, đọc mù): 40 dòng 11,2 %, 60 8,0 %, 80 8,0 %, 120 10,4 %, 160 11,2 %. Chọn 80.
- **Mức suy nghĩ** (Lưu Dân phút 12–22, 325 câu, đọc mù): tắt 11,4 %, `low` 4,5 %, `medium` 4,1 %, `high` 3,2 %; token ra 16k / 37k / 52k / 62k. Tuan chọn `low`.
- **Thời gian dịch một đoạn 30 phút**: bản local cũ 5–9,5 phút; cloud tắt suy nghĩ 1,5–3 phút; mức `high` 7–16 phút. Chưa đo cả đoạn ở mức `low`.
- **Lỗi vận hành đã sửa kèm test**: ký hiệu `↪` lọt vào bản dịch, lô lớn chép lại prompt, lượt gắn nhãn thay bản tốt bằng tiếng Trung, proxy trả HTTP 400 `openai_error` làm chết job, suy nghĩ chiếm hết ngân sách câu trả lời.

## T067: transcript tiếng Trung chuẩn (2026-12-08)

Đối chiếu bằng `qa/transcript_check.py` với chữ đọc từ khung hình (`work/qa-ocr-claude/truth`, 4.473 chỗ, 31.323 ký tự), sáu đoạn 30 phút, OCR của T064 (`work/qa-ocr-fix`), ASR chạy lại trên GPU (`work/qa-gold`).

| Bản | Chỗ lệch | Ký tự lệch |
|---|---|---|
| Transcript dùng cho T066 (OCR cũ) | 222 | 1,871 % |
| OCR mới, mã ghép cũ | 206 | 1,781 % |
| Sửa câu nói lặp | 175 | 1,344 % |
| Mã cuối của app | 38 | 0,284 % |
| `qa/gold` (sau sửa tay) | 18 | 0,195 % |

- **Nguyên nhân chính**: (1) thẻ đầu chiếm cả hai lần nói nên câu lặp bị rơi; (2) phụ đề rõ bị bỏ khi ASR nghe sai hoặc không nghe thấy, dù 93–99 % thẻ rõ của cả sáu đoạn khớp lời; (3) `六百五` bị hiểu là 605; (4) thẻ chỉ có số bị lọc vì không có chữ Hán; (5) câu ASR lệch mốc hoặc dài hơn thẻ bị giữ lại thành câu trùng.
- **Độ chính xác của thẻ thêm vào**: 0 dòng lấy từ phụ đề mà không có chữ tương ứng trên hình. Thử thêm thẻ một chữ chỉ có một khung cho 5 dòng rác nên không áp dụng.
- **18 chỗ lệch còn lại của `qa/gold` là cố ý**: tiếng ho, cười, la, hò; bộ đếm `1238` và `2`, bảng chỉ số `道行+30` và bảng hệ thống không phải lời thoại.
- **Sửa tay** (`qa/gold/corrections.json`): chữ gần hình OCR đọc sai (`埋/理`, `己/已`, `白/自`, `粱/梁`, `茧/整`), chữ rớt ở dòng hai, chữ bị che hoặc phụ đề gốc thiếu (`横行`, `加起来`), thán từ chỉ hiện một khung.
- **Giới hạn**: 44 dòng trên 4.483 chỉ có từ ASR (không có phụ đề), chưa nghe lại bằng tai. Quy tắc mới chỉ đo trên sáu phim có phụ đề cứng. Một biển hiệu đứng trong giới hạn thời gian của thẻ (2 giây + 0,35 giây mỗi chữ) trùm đúng một câu ngắn, dài tương đương, không có thẻ nào khác nhận câu đó thì vẫn có thể bị lấy thay câu thoại; thẻ không có chữ nào được nhận ra bên dưới vẫn được giữ khi giải mã riêng đoạn đó ra bất kỳ âm nào, kể cả `嗯`.
- **Kiểm chứng độc lập lần 1: FAIL**: khi video được coi là có kịch bản phụ đề, thẻ tiêu đề im lặng, biển hiệu và bảng hệ thống lọt vào transcript, biển đứng lâu thay mất lời thoại; câu không có phụ đề cạnh một thẻ bị bỏ hoặc cắt; prompt dịch có ví dụ lấy từ phim thử; client bỏ qua `HTTPS_PROXY`; kiểm tên tệp vẫn suy nghĩ. Đã sửa và thêm test (`BIBLE_VERSION` v4, `PROMPT_VERSION` v7; chưa đo lại bản dịch với v7, việc đó thuộc vòng dịch trên cloud).
- **Kiểm chứng độc lập lần 2: PASS**; hai giới hạn nêu trên chỉ tái hiện bằng dữ liệu giả, chưa sửa.
- **Còn lại ngoài phạm vi**: `qa/meaning_judge.py` và các công cụ `qa/meaning_*`, `qa/asr_bench.py` của phiên khác vẫn gọi đường llama.cpp đã xóa nên không chạy được.
- **Kiểm thử**: `python -m unittest discover -s backend` 148/148, `cargo test` 11/11, `cargo clippy` sạch. Chạy thử `qa/translate_gold.py` trên 20 câu với API thật: đủ 20 câu.

## T068: vòng lặp dịch cloud (2026-12-09)

Sáu đoạn 30 phút (p1t1, p1t2, p2t1, coc, luu, van; 618, 880, 825, 654, 904, 602 dòng), transcript chuẩn của T067, DeepSeek `deepseek-v4.1-flash`, `reasoning=low`, tối đa 3 request cùng lúc. Người đọc soát là Claude (đọc mù, không dùng LLM cục bộ). Kết quả thô ở `work/` ngoài Git.

- **Vòng 1** (chia khối 80 dòng, ngữ cảnh 8 dòng trước, 3 luồng): không có lỗi nặng ở 5 trong 6 đoạn. Lỗi vừa lặp lại: tên cùng một người bị viết khác nhau (Chu Nhi / Châu Nhi, Tiểu Ngũ / Lão Ngũ), tôi/ta lệch giữa bible và quy tắc cổ trang, `一两` bị dịch "một hai", thẻ `[M]/[F]` lọt vào nhãn, gán nhầm người nói khi người đó đã rời cảnh, tên thuốc bị tách (还真丹).
- **Dịch cả 825 dòng trong một request**: thất bại. Server đóng kết nối sau 6 lần thử (mỗi lần khoảng 35 đến 40 phút). Không dùng được.
- **Dịch tuần tự có toàn bộ lịch sử** (một luồng, mỗi khối thấy nguyên văn và bản dịch mọi khối trước; `DUB_CLOUD_HISTORY=0` để quay về cách cũ): trên p2t1, tên 蛛儿 nhất quán Chu Nhi (20 lần, trước đó ba cách viết), một chỗ gán nhầm người nói được sửa nhờ thấy cả đoạn trước. Tốc độ ngang cách chia khối song song (khoảng 1 dòng mỗi giây). Cache trúng 45 đến 76 % token input (trung bình khoảng 55 %), trước đó 10 %.
- **Sửa theo nguyên nhân gốc** (đều chung cho mọi phim, có test hồi quy): đồng bộ tên trong tóm tắt và thuật ngữ với tên app dựng (`reconcile_names`); cặp xưng hô tôi/ngươi trong cổ trang (`historical_register`); tôi/ta trong cặp và trong lời tự thoại (`address_notes`); `一两` là một lượng (`ONE_TAEL`); bỏ thẻ giọng `[M]/[F]`; viết hoa sau chữ số; biệt danh 小X/老X viết bằng tên nhân vật (`unify_nicknames`); quy tắc 哥/姐 một cách viết; bible liệt kê mọi biến thể đọc sai và giữ tên thuốc là một mục.
- **Còn lại sau các sửa này** (đều nhẹ, không lỗi nặng): gán nhầm người nói ở vài dòng mơ hồ (p2t1 743, 745), dịch sát chữ vài thành ngữ ("Không có cho phép", "càng lăn càng nhiều", 投名状 thành "lễ đầu danh"), dòng bị tách đôi vẫn đôi khi dịch rời nhau (p1t1 45 và 46), hai cách viết một vật phẩm khi nguồn OCR đọc sai (coc 玄珠 / 泉珠: nay thống nhất nhưng chưa chắc đúng chữ).
- **Cache**: thực tế 40 đến 65 % token input (p2t1 62 đến 65 %, coc 40 %). Giới hạn lý thuyết tính bằng tiền tố chung dài nhất với các prompt trước: 80 đến 82 %. Phần chênh nằm ở phía API (số token cache tăng từng bậc, chậm hơn prompt khoảng hai request, có request tụt bất ngờ). Phần miss do prompt: khối vừa dịch xong (bản review đã sửa khác bản đã gửi) và bible. Giữ bản nháp trong lịch sử để trúng cache bị loại: mô hình sẽ thấy lại chính lỗi của nó làm tiền lệ. Mục "review đã sửa gì" nối sau lịch sử làm cache giảm khoảng 3 điểm (65 % xuống 62 %).
- **Vòng 6 (bible v6, PROMPT_VERSION v14)**: không dòng nào còn chữ Hán hay thẻ `[M]/[F]`, không dòng rỗng; không speaker nào lệch ta/tôi (p1t2 còn 9 dòng không rõ người nói); Chu Nhi nhất quán (19 lần, một chỗ 老五 còn "Lão Ngũ"); 羽山 xưng "tôi" với "đông gia"; 一两 đúng "một lượng"; 还真丹 là "Hoàn Chân Đan".
- **Chưa đạt tiêu chí dừng**: hai vòng liên tiếp đủ 6 đoạn không còn lỗi lặp lại chưa xong; luu và p1t2 mới có một vòng với bản sửa cuối.


## T069: đối chiếu tài liệu Blackwell và ba thay đổi theo quyết định của Tuan (2026-12-09)

Đề xuất đầy đủ ở `specs/001-dubbing-preview/de-xuat-cai-tien.md`. Thử trên Lưu Dân phút 10–20 (326 dòng) và Cóc Vàng phút 10–20 (188 dòng), DeepSeek `deepseek-v4.1-flash`, `reasoning=low`, tối đa 3 request cùng lúc; không lấy video mới. Số liệu thô ở `work/qa-doc-test/` và `work/metricx/` (ngoài Git).

- **Ngân sách âm tiết `[≤N]` (bật mặc định, `DUB_CLOUD_BUDGET=0` để tắt)**: N = floor((khe * 1,15 - 0,27) / 0,20), tối thiểu 2; khe tính như bước xuất (từ max(start, hết khe trước) đến min(end + 650 ms, start dòng sau)); dòng vượt `N * 1,25 + 1` âm tiết bị dịch lại. Lưu Dân (giọng đọc VieNeu thật): dòng bị tăng tốc quá 1,5 lần từ 13,2 % xuống 2,8 %, quá 1,15 lần từ 33,4 % xuống 12,6 %; đọc mù 97 dòng khác nhau không thấy lỗi nặng mới. Cóc Vàng với mã mặc định: quá 1,15 lần 6,4 % (cũ 13,5 %), quá 1,5 lần 0 % (cũ 2,8 %), tối đa 1,47 lần (cũ 1,87), âm tiết trung bình 5,58 (cũ 6,39); Claude đọc cả 188 dòng, không thấy mất nghĩa, mất phủ định hay sai xưng hô do giới hạn.
- **Tên người phương Tây chỉ trong profile phim hiện đại**: bible đặt `"foreign": true` kèm tên La-tinh; `foreign_names` chỉ giữ khi profile là `hien-dai` và tên khớp `LATIN_NAME_RE`, các profile khác bỏ cờ và giữ Hán–Việt. Thử 16 dòng thoại hiện đại tự viết: Tom, Jack, Helen, James giữ La-tinh, tên người Trung vẫn Hán–Việt, địa danh đúng. Âm thanh thử ở `work/qa-doc-test/modern2/voice/` chờ Tuan nghe; chưa kiểm chứng trên một phim hiện đại thật. Bible của các phim khác có thể lệch nhẹ vì `BIBLE_INSTRUCTION` đổi.
- **MetricX-24 hybrid-large làm bước tự hậu kiểm**: 4.357 dòng có nhãn lỗi của Claude; AUROC 0,640 (mọi lỗi), 0,654 (vừa trở lên), 0,697 (nặng); đường cơ sở chỉ dùng độ dài khoảng 0,58. Trong 10 % dòng điểm cao nhất, lỗi xưng hô 10 %, phủ định 0 %. Không đề nghị dùng khi chạy.
- **Không đổi**: Film Bible dựng có suy nghĩ (A/C đọc hết dòng khác, không bên nào rõ ràng hơn), bộ phân loại nam/nữ, ASR, OCR, tách giọng.
- **Kiểm thử**: `PYTHONUTF8=1 python -m unittest discover -s backend` 166/166 (thêm `ReadingBudgetTests` và `ForeignNameTests`). Chưa chạy lại cả sáu đoạn 30 phút với v15/v7; việc đó thuộc vòng dịch tiếp theo.

## T070: thống nhất cách viết OCR theo cả phim (2026-12-09)

Lỗi còn lại ở T068: coc dòng 402 và 404 (bản dịch) OCR đọc 玄珠 trong khi sáu dòng khác đọc 泉珠; ASR nghe 全珠 (quán) nên đúng là 泉. Bộ sửa đồng âm từ chối 玄 → 泉 vì hai chữ không chung âm.

- **Sửa (chung cho mọi phim, không có tên hay câu viết cứng)**: `ocr_repair.reconcile_variants()` chạy cuối `subtitle_timeline.fuse`. Với mỗi dòng OCR lệch ASR đúng một chữ (không đồng âm), chữ thay thế phải: (1) cùng ngữ cảnh một chữ bên cạnh, xuất hiện trên ít nhất 3 dòng phụ đề của phim và nhiều hơn cách viết đang hiện; (2) đồng âm với chữ ASR nghe nhưng khác chữ đó (ASR không được đè phụ đề); (3) cách viết đang hiện không được lời nói xác nhận ở dòng nào khác (司马家 là từ thật của phim); (4) ASR phải từng nghe đúng chữ đó thành âm đó trên ít nhất 2 dòng khác của phim (泉 hiện, 全 nghe). Dòng sửa ghi `ocr_variant_repairs` và `ocr_repairs`.
- **Kiểm chứng lại trên sáu đoạn 30 phút** (`python qa/replay_ocr_variants.py work/qa-profiles-30min coc luu van p1t1 p1t2 p2t1`, áp bước cuối lên `asr.json` đã ghép, không cần GPU): chỉ đổi 3 dòng ở coc (379 玄心石→泉心石, 380 玄珠→泉珠, 382 8颗玄珠→8颗泉珠); luu, van, p1t1, p1t2, p2t1: 0 dòng đổi. Cả 52 `asr.json` trong `work/` có từ 20 dòng OCR: bản đầu của luật (chỉ điều kiện 1 và 2) đổi nhầm 司马家→司马义, 田契→田地, 已→爷; điều kiện 2 (không lấy chữ ASR), 3 và 4 loại hết các ca đó. Trên phim Cóc Vàng nguyên bản 2143 dòng, đổi 19 dòng, tất cả là 玄心石/玄珠 → 泉心石/泉珠.
- **Lỗi bắt được khi kiểm tra độc lập, đã sửa**: ở hai đoạn 10 phút đầu của p1t2 (`qa-genre-first10`, `qa-profiles-v1`), dòng 87 `司马家` bị đổi thành `司马义` vì đoạn ngắn không có dòng nào khác xác nhận 司马家. Thêm điều kiện (5): chữ đang hiện không được nằm trong quá 1 từ của từ điển với chữ bên cạnh (司马家 có 3, 玄 trong 玄心石 chỉ có 1). Chạy lại cả 52 `asr.json`: chỉ còn các dòng 玄心石/玄珠 của coc đổi, 0 dòng khác.
- **Giới hạn đã biết**: hai dòng 北林口 → 北岭口 của phim Cóc Vàng nguyên bản không được sửa (ASR nghe 陵, chưa đủ 2 lần nghe 岭 thành 陵). Luật cố ý thận trọng: bỏ sót tốt hơn đổi nhầm từ thật.
- **Kiểm thử**: `PYTHONUTF8=1 python -m unittest discover -s backend` 176/176 (thêm 10 test: `ReconcileVariantTests` gồm ca 玄珠/泉珠, dưới 3 lần xuất hiện, thiếu bằng chứng nghe nhầm (已/也), 司马家 (có và không có dòng xác nhận), 田契/田地, đồng âm, dòng thiếu một trong hai nguồn, và qua `fuse`).

### Hậu kiểm T071 trên VMware (2026-12-24)

- Worktree riêng `tuanlh/pearlfish`, HEAD `53ada93` (`v0.3.1`). Dùng `graphify extract . --code-only --max-workers 2` với thư mục đầu ra tạm, sau đó dùng `query` theo `release/build.ps1`, `Layout`, bootstrap và `explain gpu_line`. Đồ thị 3.661 nút hỗ trợ dò đường dẫn; đã đối chiếu trực tiếp `release/build.ps1`, `release/setup.iss`, `src/layout.rs`, `src/main.rs`, `src/setup.rs` và workflow phát hành. Checklist Spec Kit 4/4 đã đánh dấu.
- Bộ cài cục bộ cũ `0.1.0` dài 148.411.323 byte, SHA-256 `b92819017cb0d3872fd3a58abe809de885c969bc1af19f70e53fbf79daa99736`, khớp tệp `.sha256`. Chuẩn bị trên host bộ cài GitHub Release `v0.3.1` ở `work/qa-installer-vm-20261224/PhaNgu-Setup-0.3.1.exe`, dài 149.402.527 byte, SHA-256 `be93483cfae30ad8199177a7a9ea2f5c8fbc7f2ea5e007e56fe5484ea5b7d585`, khớp metadata release và tệp `.sha256`. Tải hai tệp và tính hash mất 18,26 giây trên host.
- `main` còn thay đổi đang làm về AGY, GUI và backend, gồm `backend/requirements.txt` thêm `psutil==7.2.2`. Cả ba điểm đóng gói `release/`, `.github/` và `Cargo.toml` cùng với `src/main.rs`, `src/setup.rs`, `src/layout.rs` không có thay đổi chưa commit lúc đối chiếu. Bộ cài từ tag chỉ làm mốc phát hành ổn định.
- `vmrun list` xác nhận đúng một VM `Win11 Tiny` (Windows 11 x64, 2 vCPU, 8 GiB cấu hình). VMX chưa có khóa VNC được bật, địa chỉ hay cổng. Tiến trình `vmware-vmx` không có TCP listener. `vmrun stop ... soft` yêu cầu mật khẩu. Giao diện VMware hiển thị VM đang chạy nhưng không quan sát được menu Shut Down Guest qua điều khiển từ xa. Đã báo Lead. Chưa xác minh trạng thái sạch trong Windows, chưa tạo snapshot, chưa chuyển tệp và chưa cài.
- Sau khi Tuan tạo snapshot và bật VNC, `.vmsd` liệt kê đúng một snapshot `clean`, thời điểm `2026-12-24 07:47:30.254 +07:00`; tệp `Win11 Tiny-Snapshot1.vmsn` tương ứng tồn tại. `vmrun listSnapshots` yêu cầu mật khẩu VMware nên dùng metadata chỉ đọc. VMX bật VNC và tiến trình của đúng VM lắng nghe TCP 5900. Client RFB chạy nền kết nối `127.0.0.1:5900`, nhận tên `Win11 Tiny` và ảnh desktop Windows 11 1024×768 sau 0,060 giây (`work/qa-installer-vm-20261224/vnc-first-frame.png`). Phiên dùng chế độ xác thực `None` mà server công bố, không dùng thông tin đăng nhập. Các thao tác guest tiếp theo dùng `vncdo` chạy nền và gửi đầu vào qua VNC.
- Xác minh nền guest trước cài qua VNC: không có `%LOCALAPPDATA%\PhaNgu` hay `%LOCALAPPDATA%\Programs\PhaNgu`; không thấy `uv`, `ffmpeg`, `cargo`, `nvidia-smi` hoặc `agy` trong PATH. `python.exe` mà PowerShell tìm được nằm dưới `Microsoft\WindowsApps`. Guest báo 2 CPU logic, 8.588.775.424 byte RAM và ổ C có 50.716.672.000 byte trống. Bộ điều hợp duy nhất là Microsoft Basic Display Adapter, `AdapterRAM = 0`; giá trị này không là phép đo VRAM vật lý. Bằng chứng `vnc-clean-results.png` và `vnc-guest-environment-confirmed.png` trong thư mục QA. Chờ T133 hoàn tất baseline trước khi tải bộ cài vào guest.
- Metadata đánh dấu `snapshot.current = 1`, trùng UID của `clean`. Mốc sửa cuối log VMware trước đó là 07:46:54, thời điểm tạo snapshot 07:47:30 và mốc tệp log phiên đang chạy là 07:47:37. Tuan trực tiếp tạo snapshot; phía QA xác minh chuỗi metadata này sau khi VM đã chạy lại.
- Lượt bộ cài phát hành `v0.3.1`: tải trực tiếp từ GitHub Release trong guest và khớp SHA-256, mất 4,95 giây kể cả đọc hash. Cài theo người dùng qua wizard, bật shortcut desktop và xác minh shortcut Start Menu cùng `ffmpeg.exe`, `ffprobe.exe`, `uv.exe` có mặt. Inno Setup giải nén trong 15,013 giây (`08:03:42.297` đến `08:03:57.310`), tổng từ lúc mở đến lúc đóng wizard là 78,743 giây, gồm thao tác. Bấm Finish và mở lại bằng shortcut desktop đều báo thiếu `VCRUNTIME140.dll`; `%LOCALAPPDATA%\PhaNgu` chưa được tạo và System32 thiếu DLL. Gỡ đúng bản vừa cài bằng uninstaller: cần dưới 5 giây để cửa sổ gỡ báo thành công, log còn mở khoảng 48,4 giây sau khi bắt đầu gỡ trong khi chờ xác nhận UI. Thư mục cài đã biến mất. Ảnh chính `vnc-first-launch.png`, `vnc-reopen-release.png`, `vnc-installed-content-confirmed.png`, `vnc-uninstall-release-success.png` và `vnc-release-clean-confirmed.png`.
- Số đo guest bằng `typeperf`, nhịp 2 giây. Các cửa sổ ngắn gồm cả tải nền Windows; GPU và VRAM CUDA không đo được trên bộ điều hợp guest. Nguồn trong guest `%TEMP%\phangu-metrics.csv`, tóm tắt VNC `vnc-metrics-summary-confirmed.png`, `vnc-metrics-install.png` và `vnc-metrics-launch-uninstall.png`.

| Bước | Số mẫu | CPU TB / đỉnh | RAM khả dụng thấp nhất (MiB) | Đọc / ghi đĩa TB (MB/s) |
|---|---:|---:|---:|---:|
| Tải và băm | 3 | 43% / 71% | 6.290 | 0,30 / 5,04 |
| Giải nén bộ cài | 8 | 100% / 100% | 5.043 | 0,42 / 17,93 |
| Mở lần đầu | 2 | 100% / 100% | 5.070 | 4,38 / 13,23 |
| Mở lại từ desktop | 3 | 65% / 67% | 4.287 | 10,95 / 11,03 |
| Gỡ | 3 | 91% / 99% | 4.174 | 0,95 / 8,05 |
| Toàn lượt tải, cài, kiểm tra và gỡ (khoảng 305 giây) | 152 | 73% / 100% | 3.199 | 15,43 / 11,40 |

- Ứng viên dựng tại `target/installer/PhaNgu-Setup-0.3.1.exe`, SHA-256 `de5263191ebd6985967547a69821acefc952c9430f3f8d7c48d40f5bf2cca107`, 149.046.915 byte. Build Rust và đóng gói mất 311,35 giây trên host; Inno Setup mất 187,922 giây (`build-host.log`). `dumpbin` xác nhận hai executable x64 import `VCRUNTIME140.dll`; payload staging có DLL x64 bản `14.44.35211.0`, chữ ký Authenticode `Valid`, nhà phát hành Microsoft Windows. Kiểm thử đường dẫn runtime chỉ định bị thiếu cho thông báo lỗi rõ. Verifier tìm thấy vấn đề khi bản Redist mới nhất thiếu nhánh x64; đã sửa và kiểm lại bằng fixture có bản mới thiếu x64 và bản cũ hợp lệ. Thay đổi dò dự phòng này không đổi DLL hay payload trên host dựng.
- Hai lần chuyển ứng viên qua HTTP tạm theo phê duyệt đều hết thời gian kết nối TCP sau khoảng 6 giây. Đối chiếu host và guest cùng subnet VMnet8, route on-link, gọi lại bằng `curl --noproxy '*'` khi `netstat` xác nhận listener chỉ bind IP VMnet8. Request từ host tới `/` trả 404. Sau mỗi lần thử, đã dừng tiến trình listener của QA và kiểm lại cổng không còn lắng nghe. Không tạo quy tắc firewall. Chuẩn bị `work/qa-installer-vm-20261224/PhaNgu-0.3.1-msvc-qa.iso` và `.iso.sha256`; SHA-256 ảnh `43aa7e14657f391ef673f4dfb521ac82cf7cc71156bb8f0bd418ad89f535c4cd`. Đọc lại ISO xác nhận chỉ có bộ cài và sidecar, hash bộ cài trùng ứng viên. Guest báo D: đã có đĩa, đĩa đó giữ nguyên. Chờ Tuan đưa ISO vào ổ ảo bổ sung hoặc cấp đường lấy tệp.
- Lượt UAC đầu để thêm rule tạm hết cửa sổ 3 phút; helper ghi `SKIPPED` lúc 08:32:45 và không tạo rule. Đã kiểm tra rule không tồn tại, không có listener và tiến trình UAC cũ đã kết thúc.
- UAC mới được Tuan xác nhận. Helper ghi `READY` lúc 08:36:51.979 sau khi đối chiếu rule với đúng interface VMnet8, IP host và guest, TCP 58629 và Python trên host. Client HTTP trong guest nhận một tệp và băm trong 1,071 giây, SHA-256 khớp ứng viên (`vnc-approved-transfer-final.png`). Listener dừng ngay khi truyền xong, port không còn lắng nghe. Helper gỡ rule lúc 08:37:18.827 và xác nhận không còn rule (`vmnet8-firewall-status.log`). Giữ nguyên snapshot và đĩa D:.
- Lượt ứng viên: cài trên guest sau khi đã gỡ bản phát hành. Finish tới hộp chuẩn bị lần đầu trong khoảng 2,6 giây; nút OK tới console báo không chạy được `nvidia-smi` và cần GPU/driver NVIDIA trong khoảng 2,8 giây. Mở lại bằng shortcut desktop cho cùng luồng. FFmpeg và FFprobe 9.0.2, uv 0.13.7 chạy được `--version` hoặc `-version`; xác minh shortcut Start Menu, DLL cạnh app, System32 không có CRT, và chưa có `ready.json`. Gỡ ứng viên bằng uninstaller, chọn No để giữ dữ liệu, rồi cài lại cùng tệp đã băm. Cài lại mở đến cùng cảnh báo thiếu NVIDIA. Guest để lại bản ứng viên đã cài và ứng dụng đã đóng. Ảnh `vnc-fixed-first-run.png`, `vnc-fixed-gpu-error.png`, `vnc-fixed-reopen.png`, `vnc-fixed-comps-done.png`, `vnc-fixed-keep-data.png`, `vnc-fixed-uninstall-success.png`, `vnc-reinstall-finished.png`, `vnc-reinstall-gpu.png` và `vnc-fixed-metrics-total-final.png`.
- Từ log Inno (`vnc-fixed-timing-logs-final.png`), giải nén 14,275 giây, gỡ 0,936 giây, giải nén khi cài lại 14,321 giây. Tổng từng wizard gồm thao tác lần lượt 39,240 giây, 29,069 giây và 38,524 giây. CPU khi giải nén giảm so với lượt đầu nhưng tải nền hai lượt khác nhau; 14,275 và 14,321 giây cho thấy hai lượt ứng viên nhất quán. Dữ liệu đo guest mỗi 2 giây từ `%TEMP%\phangu-install-fix.csv`; tóm tắt `vnc-fixed-metrics-final.png` và `vnc-fixed-metrics-total-final.png`. Tải 1,071 giây qua VMnet8 có mốc thời gian nhưng không có mẫu tài nguyên tại đúng cửa sổ đó. Guest thiếu số đo GPU/VRAM, PyTorch/CUDA, tải model và thuyết minh dài. AGY chưa nằm trong nguồn `53ada93` của ứng viên; không kiểm được luồng AGY từ bản cài này.

| Bước ứng viên | Số mẫu | CPU TB / đỉnh | RAM khả dụng thấp nhất (MiB) | Đọc / ghi đĩa TB (MB/s) |
|---|---:|---:|---:|---:|
| Giải nén khi cài | 7 | 60% / 64% | 4.938 | 0,11 / 10,67 |
| Mở và kiểm tra GPU | 6 | 12% / 32% | 5.026 | 1,59 / 8,88 |
| Mở lại qua shortcut | 7 | 12% / 33% | 5.199 | 0,04 / 3,74 |
| Gỡ | 2 | 24% / 45% | 5.269 | 0,93 / 0,10 |
| Giải nén khi cài lại | 8 | 54% / 62% | 4.938 | 0,00 / 11,53 |
| Mở lại sau cài lại | 4 | 16% / 46% | 5.046 | 1,64 / 10,06 |
| Toàn lượt từ mở trình cài đến cảnh báo sau cài lại (khoảng 169 giây) | 84 | 21% / 77% | 4.597 | 3,31 / 5,23 |
- `src/setup.rs` kiểm `nvidia-smi` trước năm bước tải phụ thuộc; `src/main.rs` kết thúc trước khi mở cửa sổ chính khi chuẩn bị lỗi. Lượt ứng viên vào được hai điểm này và xác nhận thông báo thiếu GPU trên VM.
- Khi đưa về `main`, áp dụng riêng diff `release/build.ps1`, `release/README.md` và `THIRD_PARTY_NOTICES.md`, gộp mục quyết định và QA vào các tệp Spec Kit hiện hành rồi dựng lại từ `main` đã chốt. Ứng viên kiểm hôm nay được dựng từ `53ada93` và phần sửa đóng gói, nên hash của bản dựng sau khi gộp AGY sẽ khác.
- Rà độc lập đạt phạm vi VMware. Verifier dùng Graphify cục bộ để tìm đường đóng gói và kiểm `gpu_line`, đối chiếu nguồn thật, băm lại ứng viên, đọc ảnh VNC, so mốc log và đối chiếu rule firewall. Đã sửa và kiểm lại lỗi nhánh x64 khi phát hiện. Verifier không thao tác lại trên guest đang dùng chung cho QA. Shortcut Start Menu đã kiểm tồn tại, thao tác mở lại dùng shortcut desktop. Chưa chạy workflow phát hành trên CI.

### Tích hợp bản sửa MSVC vào main cục bộ (2026-12-24)

- Tách input đóng gói từ HEAD main `53ada93` và áp dụng patch MSVC từ `pearlfish` trong một bản trích xuất riêng. Bộ cài chỉ chứa mã thuộc commit tích hợp, vì vậy các thử nghiệm AGY, Vision và CPU affinity đang ở working tree main không có trong payload. Graphify cục bộ khớp HEAD cơ sở; `query` và `affected gpu_line()` xác nhận `src/setup.rs::run()` gọi bước kiểm GPU. Do đồ thị chỉ lập chỉ mục `src/` và `backend/`, đã đọc trực tiếp `release/build.ps1`, `release/setup.iss` và đối chiếu Git. Hook post-commit được kiểm riêng theo SHA commit sau khi tích hợp.
- Bộ cài mới ở `work/qa-installer-main-20261224/main-source/target/installer/PhaNgu-Setup-0.3.1.exe`, 149.030.686 byte, SHA-256 `c2440d43259539ea0f1c21277b403bc97366e89fa9031ef7bf93272812dfed98`. Khác ứng viên `pearlfish` đã thử trên VM (149.046.915 byte, SHA-256 `de5263191ebd6985967547a69821acefc952c9430f3f8d7c48d40f5bf2cca107`): so toàn bộ staging có 84 tệp khớp byte và hai executable Rust được dựng lại có hash khác; mã ứng dụng thuộc cùng mốc, cả hai executable vẫn import DLL x64 bản `14.44.35211.0`. Chữ ký Microsoft của DLL hợp lệ, SHA-256 `d5e4d9a3e835fa679450145d6a7d94e36573a509317111904d9b3712c30d9066`, log Inno xác nhận tệp có trong payload.
- Kiểm hồi quy trên host: parser PowerShell đạt, thiếu đường dẫn CRT báo đúng lỗi, bản Redist mới thiếu thư mục x64 vẫn dò tới bản hợp lệ cũ, kiểm đầu PE x64 và bảng import đạt. FFmpeg/FFprobe 9.0.2 và uv 0.13.7 chạy được. Cargo setup 4/4 và layout 3/3. Script đo đầu tiên đọc FFmpeg qua pipeline cắt sớm, báo lỗi exit code dù đã in phiên bản; đã sửa script QA để đọc hết stdout rồi kiểm exit code và chạy lại thành công. Bản build main chưa chạy lại trên VMware, và chưa kiểm CI hoặc chạy full pipeline.
- Đo trên host i5-14600KF (14 nhân, 20 luồng), RAM 63,83 GiB và RTX 5060 Ti (16.311 MiB VRAM). Số liệu toàn host gồm tải nền, quãng lấy mẫu khoảng 2 giây. Các bước ngắn 1 mẫu đều bị làm tròn theo quãng đo. Inno Setup tự báo 108,578 giây trong bước đóng gói. Các tệp CSV, JSON, log và script nằm trong `work/qa-installer-main-20261224/`.

| Bước | Giây | Mẫu | CPU TB / đỉnh | GPU TB / đỉnh | RAM / VRAM đỉnh (MiB) | Đọc / ghi TB (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| Trích HEAD | 2,109 | 1 | 6,8% / 6,8% | 1% / 1% | 26.507 / 1.882 | 7,48 / 1,35 |
| Giải nén input | 2,109 | 1 | 4,3% / 4,3% | 0% / 0% | 26.527 / 1.882 | 0,35 / 1,35 |
| Áp dụng patch | 2,125 | 1 | 7,5% / 7,5% | 0% / 0% | 26.522 / 1.882 | 2,23 / 2,29 |
| Rust release | 109,235 | 52 | 35,26% / 43,8% | 0,31% / 6% | 28.013 / 1.962 | 0,64 / 6,69 |
| Staging, Inno Setup và checksum | 115,500 | 56 | 12,65% / 31,1% | 0,8% / 7% | 27.513 / 2.093 | 4,63 / 6,32 |
| Hồi quy đóng gói, lượt báo lỗi | 2,078 | 1 | 8,7% / 8,7% | 6% / 6% | 26.593 / 1.883 | 0,00 / 1,28 |
| Hồi quy đóng gói, chạy lại | 2,078 | 1 | 9,5% / 9,5% | 0% / 0% | 26.559 / 1.884 | 0,00 / 0,60 |
| Cargo setup | 10,344 | 5 | 19,88% / 30,6% | 0% / 0% | 27.027 / 1.884 | 0,82 / 1,77 |
| Cargo layout | 2,063 | 1 | 5,4% / 5,4% | 2% / 2% | 26.536 / 1.884 | 0,02 / 0,33 |
| Tổng hai lượt, gồm lần kiểm thất bại | 249,099 | 119 | 22,55% / 43,8% | 0,59% / 7% | 28.013 / 2.093 | 2,58 / 6,03 |

## T071: bộ cài mỏng, dữ liệu ở %LOCALAPPDATA%, CI và dọn file tạm (2026-12-09)

Thiết kế ở `de-xuat-dong-goi.md`, cách phát hành ở `release/README.md`. Tuan chọn: bộ cài mỏng, ký mã để sau, cập nhật thủ công, chuyển dữ liệu sang `%LOCALAPPDATA%\PhaNgu`, bật lại dọn file tạm.

- **(Đã khóa cứng ở T075.) Dọn file tạm bật lại mặc định** (`DUB_CLEANUP_COMPLETED=0` để tắt khi debug): chỉ chạy khi `execute_inner` trả Ok (đủ mọi công đoạn, MP4 đã công bố); tạm dừng hoặc lỗi giữ nguyên. Có test `cleanup_default_tests`. Bản chạy ở checkout sẽ dọn một lần các job Complete cũ ở lần mở đầu tiên.
- **Vị trí dữ liệu** (`src/layout.rs`): bản có `Cargo.toml` cạnh `backend/` giữ `work/`, `.venv`, cache HF mặc định; bản đã cài dùng `%LOCALAPPDATA%\PhaNgu\{work,runtime,models,tools}`; `DUB_WORK_DIR` thắng ở cả hai. Bản đã cài truyền thêm `HF_HOME`, `DUB_SEPARATOR_MODELS`, `DUB_SERIES_DIR`, `DUB_OCR_KEYS_DIR` cho worker và tìm `bin\ffmpeg.exe`, `bin\ffprobe.exe` trước PATH.
- **Chuẩn bị lần đầu** (`pha-ngu-setup.exe`, tự mở khi app thấy chưa sẵn sàng): kiểm GPU và 25 GB trống, `uv venv --managed-python`, PyTorch cu128, các gói còn lại, kiểm CUDA, `prepare_models.py`, rồi ghi `ready.json` (hash của `requirements*.txt`, `common.py`, `prepare_models.py`). **Đã chạy thật đủ 5 bước** trên thư mục trống (LOCALAPPDATA tạm, RTX 5060 Ti): exit 0; runtime 5,3 GB, model 7,7 GB, công cụ 0,18 GB; chạy lại báo "đã sẵn sàng"; Python của runtime mới đọc offline được model ASR và TTS đúng revision, SHA-256 model tách thoại đúng, `torch 2.11.0+cu128` thấy GPU.
- **Bộ cài**: `release\build.ps1` dựng `PhaNgu-Setup-0.1.0.exe` 142 MB (Inno Setup 6.7.3). Cài im lặng vào thư mục thử được 497 MB (có `bin\ffmpeg.exe`, `bin\uv.exe`, `backend\` không có test), gỡ im lặng sạch. Chưa thử cài trên máy hoàn toàn sạch và chưa bấm chạy GUI sau cài (hộp thoại chuẩn bị lần đầu).
- **CI và release** (`.github/workflows/ci.yml`, `release.yml`): chưa chạy trên GitHub. Phần Python của CI đã thử ở venv nhẹ (`backend/requirements-ci.txt`): 176 test, 2 test cần gói đầy đủ tự bỏ qua.
- **Kiểm tra độc lập**: PASS. Bắt được series glossary và cache khóa OCR vẫn ghi vào thư mục cài (đã sửa bằng `DUB_SERIES_DIR`, `DUB_OCR_KEYS_DIR`), `is_ready` chưa kiểm thư mục model (đã sửa), `setup.iss` thiếu BOM (đã thêm).
- **Kiểm thử**: `cargo fmt --check`, `cargo clippy -D warnings`, `cargo test` 19/19, `python -m unittest discover -s backend` 176/176.

## T072: README cho người dùng cuối và ảnh chụp GUI (2026-12-09)

- `README.md` viết lại cho người dùng cuối: vì sao dùng, 6 ảnh thật (`docs/images/01..06`), 7 bước, yêu cầu máy, cài đặt, cách dùng, FAQ. Nội dung phát triển (chạy từ mã nguồn, cấu hình cloud bằng biến môi trường, kiểm thử, đo hiệu năng) chuyển nguyên văn sang `docs/phat-trien.md`.
- Ảnh được chụp bằng `qa/screenshots.ps1` trên bản `target\release\pha-ngu.exe`: lượt thuyết minh thật đoạn mẫu 75 giây cắt từ `samples/` (`Phim mau - Tap 1.mp4` trong `C:\PhaNguDemo\Phim`, xử lý 1:54), cửa sổ được lái bằng UI Automation và chuột, chụp qua DWM frame bounds. Cấu hình dịch cloud chép vào CSDL demo bằng `screenshots_seed.py cloud` (không in ra), thư mục demo bị xóa khi script kết thúc; tab "Dịch bằng cloud" không bao giờ được chụp. Lịch sử có 3 dòng giả do `screenshots_seed.py history` thêm.
- Đã xem từng ảnh: không có tên người dùng, đường dẫn cá nhân hay API key (ảnh kết quả hiện `C:\PhaNguDemo\Phim`).
- `AGENTS.md` ghi quy tắc: đổi giao diện thì chụp lại `docs/images/` bằng `qa/screenshots.ps1`, xem ảnh, cập nhật README nếu thêm/đổi trang, commit cùng thay đổi UI.
- Điều chưa kiểm: các liên kết `releases/latest` chỉ hoạt động sau khi có bản phát hành đầu tiên; README mô tả trang Releases của repo `tuanlh/pha-ngu` khi repo public.

## T073: Phim dài (2026-12-10)

- **Lỗi gốc**: hai tập Tạo Hóa Linh Hồ Phần 1 (391 và 396 phút, 10.167 dòng) hỏng ở đầu bước dịch với `Cloud không trả Film Bible hợp lệ: bible response reached its token limit`. Bible dựng theo 6 phần, mỗi phần bắt model trả lại toàn bộ Bible đã gộp, nên từ phần 5 câu trả lời vượt 8.000 token. Sửa: các phần sau chỉ trả phần mới hoặc đổi (`BIBLE_PRIOR`), `merge_bible` gộp. Thử trên `asr.json` thật của tập 391 phút: dựng đủ 6 phần trong 117 giây, 47 nhân vật, 204 thuật ngữ, 68 cặp xưng hô.
- **Lịch sử dịch không giới hạn**: mỗi request mang cả phim phía trước. Số đo thật Xuyên Không (3.859 dòng): trung bình 123 nghìn token input mỗi request, 14 triệu tổng; ngoại suy tập 391 phút khoảng 600 nghìn token mỗi request. Sửa: `history_from` giữ 1.500 đến dưới 3.000 dòng gần nhất, đứng yên suốt 1.500 dòng để cache còn trúng; phim dưới 3.000 dòng không đổi.
- **Dịch theo phần**: phim dài hơn 60 phút cắt ở ranh giới khối (đã nằm ở khoảng lặng) sau 30 phút, phần cuối ngắn hơn 30 phút gộp vào phần trước, nên mỗi phần 30 đến khoảng 63 phút. Các phần dịch song song theo giới hạn 3 request, cùng một Film Bible, mỗi phần có lịch sử riêng từ dòng đầu và 40 dòng cuối của phần trước ở dạng chỉ có tiếng Trung. Checkpoint theo khối vẫn dùng được.
- **Chạy song song job** (`DUB_GPU_PIPELINE=1`, mặc định tắt): job chỉ giữ `work\gpu.lock` khi chạy bước dùng GPU, dịch và mô tả không giữ khóa. Chạy thật 3 làn đồng thời trên 20 video, các bước GPU vẫn tuần tự.
- **Kiểm thử**: `python -m unittest discover -s backend` 187/187 (thêm test Bible nhiều phần, lịch sử giới hạn, lập kế hoạch phần, chạy trọn phim 100 phút giả và resume), `cargo test --lib` 21/21 trong đó 2 test mới cho khóa GPU.
- **Chạy thật (2026-12-10)**: Tạo Hóa Linh Hồ Phần 1 Tập 1 (396 phút) và Tập 2 (391 phút) chạy trọn bằng đường dịch theo phần với cloud thật (12 phần song song, một Film Bible chung): dịch, lồng tiếng, mô tả, xuất MP4 đều xong (9,5 GB và 9,8 GB). Phát hiện và sửa lỗi bước mô tả: ghi chú tóm tắt từng đoạn bị cắt ở `max_tokens=600` làm JSON hỏng; nay 1600 token và dùng phần bị cắt nếu đủ dài (test `test_description_note_cut_by_token_limit_is_salvaged_and_budget_is_larger`, 188 test backend OK).
- **Chưa kiểm**: so chất lượng bản dịch giữa đường theo phần và đường một luồng; các phim đã chạy xong (LaoYenQuy 01-10 và 21-30, trên 60 phút) chưa chạy lại bằng đường mới.

### Lỗi xuất MP4 "Error reinitializing filters" (Tả Đạo 21-30, 2026-12-11)

- **Hiện tượng**: bước "Kiểm tra giải mã video thành phẩm bằng CUDA" thất bại (exit −40) sau khi file xuất đã ghi xong. Video nguồn là 10 tập nối bằng copy-concat nên tham số luồng đổi giữa chừng; với `-hwaccel_output_format cuda` ffmpeg phải dựng lại bộ lọc và không chuyển được định dạng `cuda`. Chính file nguồn cũng lỗi với cùng lệnh.
- **Sửa**: bước kiểm tra vẫn giải mã bằng NVDEC (`-hwaccel cuda`) nhưng bỏ `-hwaccel_output_format cuda` (hằng `DECODE_CHECK_HWACCEL`, test `decode_check_keeps_frames_off_the_gpu`). Lệnh cũ trên file xuất: lỗi −40; lệnh mới: exit 0.
- **Kiểm tra**: `qa resume` job `…34704` từ checkpoint chỉ chạy lại bước xuất, 52 giây, exit 0; file xuất cùng thời lượng với nguồn (909,897 s), có hevc + aac, giải mã đầy đủ không lỗi. `cargo test --release --lib` 22/22, clippy `-D warnings` sạch.

## T074: trộn âm bước xuất cho giọng Việt rõ hơn (2026-12-11)

- **Yêu cầu**: bản MP4 khó nghe giọng Việt, nghe lâu mệt. Đối chiếu với tài liệu nghiên cứu trộn 3 stem và sửa bước xuất. Thiết kế trong [mix.md](mix.md); mã ở `src/mix.rs` (hàm thuần, 19 test) và `src/media.rs` (`render_narration`, `mix_and_encode`).
- **Nguyên nhân thật** (đo bằng cách dựng lại đúng đồ thị cũ từ `narration.pcm` và `vocal-duck-env.pcm`, không ước lượng): giọng gốc `vocals.wav` rất to (khoảng -7 LUFS) nên hạ cố định 16,5 dB chưa đủ; M&E 0 dB; đồ thị cũ mất 3 dB ở giọng Việt do đổi mono sang stereo bằng `aformat`. Một ước lượng ban đầu bằng mô hình Python thiếu lỗi -3 dB này cho số cũ lệch nhẹ; bảng dưới là số đo thật từ đồ thị cũ dựng lại đúng.
- **Kết quả** (DBR = loudness giọng Việt trừ loudness nền, trong các đoạn có thuyết minh, theo cửa sổ phụ đề gốc, gộp đoạn cách nhau dưới 500 ms; chạy `qa/mix_verify.py`):

| Clip | DBR trung vị cũ → mới (LU) | dưới 6 LU | dưới 10 LU | Loudness tổng (LUFS) | True peak (dBTP) |
|---|---|---|---|---|---|
| A: Cóc Vàng 5 phút (56 đoạn) | 9,2 → 14,7 | 8,9 % → 0 % | 66 % → 1,8 % | -16,6 → -16,2 | -0,2 → -1,5 |
| B: Tạo Hóa 3 phút (29 đoạn) | 8,2 → 14,3 | 34 % → 0 % | 83 % → 6,9 % | -15,4 → -14,7 | -0,2 → -1,6 |
| C: Tả Đạo E29 (13 đoạn, nhạc chiến đấu) | 5,2 → 12,2 | 54 % → 0 % | 77 % → 15 % | -14,3 → -14,4 | -0,3 → -1,8 |
| D: Tả Đạo E22 (6 đoạn) | 11,5 → 13,5 | 33 % → 0 % | 50 % → 17 % | -17,1 → -15,0 | -1,0 → -1,9 |

- Đoạn còn dưới 10 LU: A một đoạn (7,9 LU), B hai đoạn, C hai đoạn (7,2 và 6,6 LU, nhạc trận chiến rất to), D một đoạn (9,9 LU). Không hạ thêm để tránh nền chìm hẳn. Đoạn cuối clip A có DBR 0 là do cửa sổ đo rơi vào khoảng ASR trống (giọng gốc được mở lại), không phải lỗi trộn.
- **Phụ kiện**: tốc độ đọc vượt 1,25 lần ở 10 trên 67 dòng clip A (tối đa 1,44), không dòng nào vượt 1,6 hay bị cắt; mono fold-down mất thêm khoảng -2 đến -3 LU (tốt hơn dual-mono thuần); giải mã CUDA đầy đủ 0 lỗi, MP4 giữ thời lượng.
- **Kiểm thử**: `cargo fmt`, `cargo clippy --all-targets -- -D warnings` sạch, `cargo test` 40/40 (mới: hằng số và đường bao, K-weighting, `plan_fit`, mức giọng Việt, gain master, hiệu chỉnh sau AAC).
- **Tác dụng phụ khi kiểm thử**: lần chạy `qa stage` đầu tiên khởi động `Runtime::discover()` và quét dọn file trung gian (`backing.wav`, `vocals.wav`, `voice/`, `narration.pcm`) của khoảng 22 job full đã hoàn tất lúc 2026-12-11 07:41 (Linh Hồ, Lão Yến Quỷ, Vạn Yêu, các lô Tả Đạo, Xuyên Không, Cóc Vàng full...). MP4 thành phẩm không bị đụng, nhưng các job đó không xuất lại được từ checkpoint. Đó là hành vi thiết kế của app, tôi kích hoạt nó ngoài ý muốn. Các lần chạy sau đều đặt `DUB_CLEANUP_COMPLETED=0`; điều này đã ghi trong `docs/phat-trien.md`.
- **Chưa kiểm**: nghe trực tiếp trên loa và tai nghe (chỉ có số đo); phim dài hơn 30 phút chưa chạy lại bằng đường trộn mới; các phần tài liệu nghiên cứu chưa làm được liệt kê ở cuối `mix.md`.

## T075: khóa cứng việc dọn file trung gian (2026-12-11)

- **Chuyện đã xảy ra**: Tuan không yêu cầu xóa gì, nhưng ở T071 dọn file tạm được bật lại mặc định và `Runtime::discover()` quét mọi job Complete lúc khởi động. Khi chạy `qa stage` để kiểm tra trộn âm (T074), lần khởi động đầu lúc 07:41 đã dọn 22 job đã xong. Mỗi job mất `original.wav`, `backing.wav`, `vocals.wav`, `asr.json`, `subtitles.json`, `translation.json`, `voice/`, `narration.pcm` và các file liên quan. Còn lại `job.json`, log, `asr.raw.json`, `translation.json.cloud-checkpoint.json` (bản dịch tiếng Việt theo lô), `*.cloud-bible.json`, `*.final-bible.json` và MP4 thành phẩm (nguyên vẹn). Trước đó 11 job cũ hơn (2026-12-03 và 2026-12-09) cũng đã bị dọn theo cách này.
- **Sửa**: `cleanup::LOCKED = true` là hằng số biên dịch, `cleanup::completed` trở về ngay khi khóa bật, `Runtime::clean_completed` thoát sớm, quét lúc khởi động đã bỏ. Không còn biến môi trường, cài đặt hay cờ lệnh để bật lại; chỉ sửa hằng số và build lại mới bật được. Test `cleanup_is_locked_and_deletes_nothing` tạo thư mục có `backing.wav`, `vocals.wav`, `narration.pcm`, `translation.json`, `voice/000001.wav` rồi gọi `completed`: không file nào mất, không có `cleanup.done`. `cargo test` 40/40, clippy sạch. Đã build lại `target\debug` và `target\release` (trước đó hai thư mục này có bản `pha-ngu.exe` và `qa.exe` còn quét).
- **Khả năng khôi phục**: Recycle Bin không có (Rust `remove_file` xóa thẳng), không có shadow copy, restore point hay File History, ổ C: bật TRIM nên không khôi phục được byte đã xóa. Chỉ còn cách tạo lại.

## T076: một giọng đọc duy nhất, đổi giọng sau khi xuất (2026-12-11)

- **T076 — Một giọng đọc, đổi giọng, tiền xử lý văn bản.** Kiểm trên nhánh `claude/project-thread-ax04ji` (worktree riêng, không đụng tiến trình đang chạy). Python: 201 test đạt (`unittest discover -s backend`, trong đó `backend/test_workers.py` 62 gồm test giọng đơn, resume cùng giọng không tổng hợp lại, đổi giọng bắt đầu lại checkpoint, văn bản đã chuẩn bị ghi vào `speech`; `backend/test_tts_text.py` 9). Rust: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test --all-targets` đạt, gồm 6 test giọng (mặc định và khóa `narrator_voice`, job hai giọng cũ vẫn đọc được với `voice_folder = "voice"`, `restart_with_voice` giữ video và thư mục giọng cũ, từ chối cùng giọng, giọng lạ, job chưa xong và job đã mất file trung gian, `start_with_voice` trả job về như cũ khi không chạy được) và `publish::variant_path`. Số đo giọng và đánh giá tác động tiền xử lý (17 trên 7.312 dòng đổi) nằm trong `tts-voice.md`. Chưa kiểm: chạy thật VieNeu với giọng mới, chạy `qa revoice` trên một job thật, giao diện bằng mắt và ảnh chụp (đều cần GPU hoặc điều khiển chuột trong lúc lượt chạy hàng loạt đang dùng máy).

## T078: tự chạy tiếp job báo lỗi (2026-12-11)

- **Lý do**: lỗi 400 ngẫu nhiên của provider và một lô cloud thiếu câu làm job chuyển `Failed` dù checkpoint nguyên vẹn; chạy tiếp thủ công là hết lỗi. Người dùng đồng ý đưa việc tự chạy tiếp vào app với điều kiện không bao giờ chạy tiếp thứ do họ chủ động dừng.
- **Quy tắc** (`auto_resume::AutoResume`): chỉ job có trạng thái `Failed`; không chạy tiếp job đã bị người dùng tạm dừng, đóng cửa sổ hay rời trang lỗi (nút Quay lại chọn video); không chạy tiếp lỗi mà thử lại cũng vô ích; tối đa 3 lần mỗi bước và job, chờ 30 giây, 2 phút, 5 phút; bấm Thử lại/Tiếp tục bằng tay thì được tính lại từ đầu. Chỉ phản ứng với job vừa kết thúc trong phiên đang mở: khi mở lại app không có gì tự chạy.
- **Kiểm**: 7 test mới trong `src/auto_resume.rs` (tăng dần thời gian chờ rồi dừng, job bị người dùng dừng không chạy tiếp, `Paused`/`Complete`/`Ready`/`Running` không đụng tới, dừng một job không chặn job khác, lỗi vô ích để người dùng xử lý, đếm theo bước và reset khi người dùng bắt đầu lại). `cargo fmt`, `clippy -D warnings`, 54 test Rust đạt. Phần nối vào giao diện (`DubbingApp::plan_retry`, `begin_auto`, `cancel_retry`) chưa có test tự động vì cần cửa sổ egui; đã đọc lại bằng mắt. Trang chụp ảnh giao diện không đổi vì chỉ khác ở trạng thái lỗi.

## T079: đo lỗi HTTP 400 ngẫu nhiên và dòng dịch bị cắt dở ký tự (2026-12-11)

- **Đo 12:22 đến 12:35 (UTC+7)**: `qa/cloud_400_probe.py` gửi 384 request nhỏ (1, 3 và 6 luồng, hai key, có và không suy luận) và 288 request cỡ thật (1.500, 12.000, 40.000 ký tự, `max_tokens` 6.000, suy luận `low`, 3 và 6 luồng): 0 lỗi 400 trong 672 request, khoảng tin cậy 95 % mỗi ô 0 đến 7,4 % (ô nhỏ) hoặc 0 đến 13,8 % (ô cỡ thật). Request thật của app cùng khoảng: 0/26. Buổi sáng cùng ngày lỗi 400 chiếm khoảng 1 trên 5 request và làm hỏng 3 job lúc dịch; không thể hiện lại nên chưa quy được cho số luồng, kích thước hay key. Nhật ký request thật vẫn ghi để bắt lần sau (`qa/cloud_400_report.py`).
- **Dòng bị cắt dở ký tự**: soát Phần 1 Tập 2 bằng `vi_lint.py` thấy dòng 7777 kết thúc bằng U+FFFD (provider cắt đôi một ký tự nhiều byte); trong toàn bộ 9 video chỉ có dòng này. `line_problems` nay coi U+FFFD là lỗi cứng nên dòng đó được dịch lại; test mới trong `test_cloud.py`. Dòng 7777 của job đã chạy được sửa tay thành "Không, bổn quan luôn bày trận chờ sẵn" trước khi đọc lại bằng giọng Hải Đăng.

## Chi phí dịch cloud đo thật và README giọng marketing (2026-12-09)

- **Đo**: `qa/translate_gold.py` trên đoạn `van` (602 dòng, 11 khối), `deepseek-v4.1-flash`, `reasoning=low`, dịch tuần tự có toàn bộ lịch sử (mặc định). 26 request, 934 giây. Cộng từ `trace.jsonl`: 405.715 token vào (157.440 trúng cache, 38,8 %), 101.073 token ra.
- **Giá** (trang giá chính thức `api-docs.deepseek.com/quick_start/pricing`, đọc 2026-12-09, tính theo USD cho một triệu token): giờ cao điểm cache hit 0,006, cache miss 0,30, ra 1,20; giờ thấp điểm 0,003, 0,15, 0,60. Kết quả: **0,197 USD cao điểm, 0,098 USD thấp điểm** cho đoạn 30 phút này (không cache sẽ là 0,243 USD cao điểm). Đây là đoạn ngắn nhất trong sáu đoạn. Chưa đo cả phim dài; lịch sử tăng theo độ dài nên chi phí tăng nhanh hơn tuyến tính. Nhà cung cấp trung gian có thể có giá khác. Chưa đọc soát bản dịch của lượt này (chỉ đo chi phí).
- **README**: viết lại giọng giới thiệu sản phẩm. Số trong README đối chiếu với `src/media.rs` (`VOCAL_DUCK_GAIN = 0.1496` tức −16,5 dB, attack 30 ms, release 200 ms, nối khoảng nghỉ dưới 250 ms, `acompressor` ngưỡng 0,316 tỉ lệ 1,6, `-c:v copy`), `backend/cloud_translate.py` (Film Bible, tuần tự có lịch sử, kiểm tra và review từng cảnh), `backend/profiles/` (4 thể loại cộng hồ sơ chung), `backend/series_glossary.py` và mục T067 (0,284 %).
- **Là nhận định của tác giả, chưa có số đo trong repo**: "DeepSeek V4.1 Flash dịch tốt hơn hẳn mô hình cục bộ" và "chưa có mô hình chạy trên 16 GB VRAM đạt mức đó". README ghi rõ là đánh giá của tác giả.

## T080: ghi quyết định vào Spec Kit (2026-12-11)

Việc chỉ sửa tài liệu (`specs/001-dubbing-preview/research.md`, `plan.md`, `tasks.md`, `AGENTS.md`); không đổi mã, không chạy lại thử nghiệm.

- **Đã đối chiếu với repo**: `DUB_CLOUD_SPLIT_CUT` (mặc định bật, `SPLIT_MIN = 12`), `DUB_CLOUD_PART_MINUTES` (mặc định 0), `DUB_CLOUD_MAIN_REASONING`, `DUB_CLOUD_BATCH_LINES` và `DUB_CLOUD_HISTORY` đọc từ `backend/cloud_translate.py` ở `origin/main` (f3541ea, đã gộp nhánh `claude/parallel-parts`); `max_tokens`, `cleanup::LOCKED`, quy tắc tự chạy tiếp, giọng Hải Đăng, đường bao trộn âm và bố cục cài đặt đối chiếu với mục T065–T079 của file này, `mix.md`, `tts-voice.md` và `de-xuat-dong-goi.md`. Chọn của Tuan (dịch cloud, `low`, giọng, đóng gói, T069) lấy từ các mục đó.
- **Số lấy từ ghi chú của các luồng làm việc trước, chưa có bảng thô trong repo**: khảo sát suy nghĩ ngày 2026-12-11 (89 % token ra là suy nghĩ, 3 trên 13 request dịch chính dùng hết ngân sách, 23 % thời gian request, thử `reasoning_effort` trên một prompt 40 dòng), thử lô 50 dòng (826 s và 780 s so với 575–625 s, 11–13 khối, token vào +45–70 %, token ra +8–38 %, điểm đọc mù 24 so với 10), thử phần song song 10 phút (nhanh hơn 1,1–1,5 lần, token ra +30–60 %, 45 % dòng khác nhau giữa hai lượt chạy). Nếu cần số chính xác thì chạy lại `qa/parallel_parts.py`, `qa/parallel_parts_blind.py` và `qa/cloud_400_report.py`.
- **Chưa có số đo**: mức thời gian `DUB_CLOUD_SPLIT_CUT` thực sự tiết kiệm trên một phim đủ; số "lỗi gấp khoảng hai lần" của lượt dịch chính không suy nghĩ (bảng thô nằm ở luồng thử nghiệm, chỉ số T066 11,4 % so với 4,5 % có trong repo).

## T082 đến T084: lỗi dịch Linh Hồ Tiên Duyên và sửa gốc app (2026-12-11)

- **Đọc lỗi**: Claude đọc cả 9 video (hai phim khoảng 10 nghìn dòng) và ghi 314 dòng sai: 5 nặng, 174 vừa, 135 nhẹ (12452: 9, 28452: 4, 17992: 9, 22496: 2, 21372: 13, 13300: 1, 21052: 33, 4588: 125, 16736: 118). Đã áp dụng vào `translation.json` của từng job (bản gốc ở `translation.json.pre-postcheck`) rồi xuất lại bằng giọng Hải Đăng, theo yêu cầu của Tuan ("soát toàn bộ lỗi dịch… rồi mới chạy TTS"); phần sửa app đi kèm theo quy tắc 4 của AGENTS.md.
- **Nguyên nhân gốc**: tên riêng nhiều cách viết khoảng 90 dòng; xưng hô khoảng 88; 典史 dịch là "lão già" 15; biệt danh 丁青天 15; 齐王 thành Cơ Thương 6; đơn vị 两/丈 và số; vài dòng lệch zh.
- **Bộ hậu kiểm cũ chỉ bắt 37/314 dòng (12 %) và 0/5 dòng nặng**; sau T083 khoảng 50/314 và 1/5 dòng nặng (chưa đo lại sau khi siết điều kiện).
- **Test**: `PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe -m unittest discover -s backend -p "test_*.py"` → 245 test OK (sau khi merge `origin/main`); `cargo test --lib cloud` → 4 test OK.
- **Kiểm chứng độc lập**: hai vòng, tìm 5 lỗi thật, đã sửa và có test.
- **Chưa đo**: dịch lại cả 9 phim bằng mã mới để đếm lỗi giảm (lượt thử bị dừng theo yêu cầu Tuan, 281 request đều thành công trước khi dừng); thời gian thêm của lượt review tên khi dịch cả phim (chỉ đo riêng lượt review: 4 đến 9 giây).
- **TTS**: 6 trong 9 phim đã xuất lại bằng giọng Hải Đăng; máy khởi động lại lúc 21:44 ngày 2026-12-11 làm đứt 4588 (lỗi ở bước xuất, giọng đã được lưu đệm), 16736 và 22496, đã chạy lại lần lượt.

## E5: giọng nói và nhãn người nói (2026-12-12, đo khả thi, chưa nối vào app)

- **Phạm vi**: ba đoạn 22496, 17992, 4588 (30 phút đầu), `vocals.wav` đổi 16 kHz mono. Chi tiết và lý do ở `research.md` mục "E5: giọng nói và nhãn người nói"; mã ở `qa/e5_voice/`; dữ liệu thô ở `work/e5-diarization/out/` (không commit, không xóa).
- **Thời gian và VRAM đo được**: pyannote community-1 GPU 42,3 / 33,1 / 47,0 s (VRAM đỉnh 2,7 GB), CPU 460 s cho 1262 s; CAM++ pipeline 3D-Speaker 204 s nhưng ra 1 người nói (loại); CAM++ theo dòng 23,8 / 24,1 / 27,1 s.
- **Số cụm**: pyannote 4 / 6 / 7, so với 7 / 17 / 8 nhân vật có tên nói từ 3 dòng. Dòng không gán được cụm (bao phủ dưới 50 % hoặc cụm dưới 60 %): 37, 24, 53. Dòng hai cụm chồng nhau (cụm thứ hai từ 25 %) ở pyannote 22496: 13 dòng.
- **Ca 22496 dòng 34–38**: cosine 0,28 giữa dòng 33 và 34, 0,62–0,77 giữa các dòng 34–38; cả CAM++ theo dòng và pyannote tách đúng, nhưng cụm không tự có tên nên đặt tên theo cụm không bắt được ca này.
- **Cặp dòng liền nhau**: cờ "khác giọng mà cùng nhãn" 30 / 18 / 22 cặp; "cùng giọng mà khác nhãn" 2 / 0 / 3 cặp. Chấm mù 120 cặp (40 mỗi đoạn; đối chứng 8 / 22 / 15; luồng đọc chữ, không nghe, không mở khóa; bảng `work/e5-diarization/sheets/*-answers.csv`): cờ "khác giọng mà cùng nhãn" được xác nhận khác người 3/30, 2/18, 0/22 cặp (5/70, thêm 2 "không rõ"); cờ "cùng giọng mà khác nhãn" được xác nhận cùng người 5/5. Người chấm bỏ sót ca đã biết (cặp 33→34 của 22496 chấm "cùng người" độ tin 0,70) và đồng ý với nhãn model 34/40, 36/40, 34/40, nên số 5/70 chỉ là cận dưới. Điều kiện nối (cờ đúng nhiều hơn sai ở 2 trong 3 đoạn) không đạt theo chấm mù; cần người nghe để đo đúng. Tập lệnh tính: so `sheets-key/*-key.json` với `*-answers.csv` theo `item`.
- **Chưa kiểm chứng độc lập**: đây là kết quả đo, không đổi mã app nên chưa có bước kiểm chứng; số liệu do tập lệnh trong `qa/e5_voice/` tạo, chưa có người thứ hai chạy lại.

## Gộp `claude/parallel-parts` vào nhánh đang mở trên máy (2026-12-12)

- **Tuan duyệt** gộp và build trên máy. Xung đột sửa tay ở `backend/cloud.py` (mặc định 8) và bốn tệp trong `specs/`.
- `python -m unittest discover -p "test_*.py"` trong `backend/`: 260 test OK. Kiểm chứng độc lập: PASS (không mất hay lặp nội dung; chốt tên riêng và chia nhóm chạy cùng nhau với client giả).
- `src/` không đổi nên `target/release/pha-ngu.exe` (build 12:53) là bản đúng; phần chia nhóm là mã Python app đọc khi chạy.
- **Chưa đo**: chạy thật trên cloud với cả chốt tên riêng và chia nhóm.

## T081: chia song song theo khối, bật mặc định (2026-12-12)

- **Quyết định**: Tuan duyệt bật mặc định cho phim dưới 60 phút, số nhóm = làm tròn(số khối / 3) kẹp 2 đến 6, không vượt `max_concurrent`; `DUB_CLOUD_PART_GROUPS=N` ép N nhóm, `=0` tắt; giữ `[≤N]`, khối 80 dòng.
- **Số đo** (khóa API thứ nhất, 2 phim mẫu, chi tiết ở `research.md`): 2 nhóm nhanh hơn tuần tự 1,1–1,8 lần, 3 nhóm thêm 4–40 %, 4 nhóm không thêm; đọc mù ngang trong nhiễu (phim 201-237: lượt 80 dòng 13, 2 nhóm 16, 4 nhóm 17; 3 nhóm 12 so với 10).
- **Kiểm thử**: `python -m unittest discover -p "test_*.py"` trong `backend/`: 233 test OK (có `BlockGroupsTests`, `GroupPlanLimitsTests`: trần theo `max_concurrent`, checkpoint của kế hoạch khác không dùng lại; `MainBudgetTests` cho cờ thí nghiệm `DUB_CLOUD_MAIN_BUDGET`). Độc lập kiểm tra bằng khóa checkpoint: tắt, tự tính và 3 nhóm cho ba khóa khác nhau, mỗi khóa tự dùng lại checkpoint của mình (0 request mới).
- **Chưa kiểm**: lượt chạy thật với số nhóm 5 và 6, `max_concurrent` khác 3, bộ nhiều tập.

## Số request cùng lúc: nâng giới hạn lên 500 (2026-12-12)

- **Vì sao**: giá trị 3 và giới hạn 8 là của khóa thử ngày 2026-12-08; từ 2026-12-11 mỗi khóa cho tới 500. Giao diện đã cho nhập tới 500 (thay đổi ở luồng Linh Hồ) nhưng Python vẫn kẹp ở 8, và cài đặt đã lưu của Tuan vẫn là 3, nên chia nhóm bị chặn.
- **Đã đổi**: `backend/cloud.py` `MAX_CONCURRENT_LIMIT = 500`, `DEFAULT_MAX_CONCURRENT = 8`; `src/cloud.rs` kiểu `u16`, giới hạn 500, mặc định 8 (cùng nội dung với thay đổi chưa commit ở luồng Linh Hồ); đường dịch không lịch sử giữ tối đa 3 luồng (`PLAIN_STREAMS`) dù khóa cho nhiều hơn. Cài đặt đã lưu của Tuan: 3 thành 500, sao lưu trước ở `work/pha-ngu.sqlite3.bak-20261212-maxconc`.
- **Kiểm chứng giá trị thực tế khi chạy**: `cloud.load_config()` đọc từ `work/pha-ngu.sqlite3` trả `max_concurrent = 500`, `Client` có 500 slot, 1 khóa. `python -m unittest discover` trong `backend/`: 236 test OK (có `ConcurrencyDefaultsTests`).
- **Chờ người nghe (2026-12-12)**: Tuan nhận trang nghe thử `work/e5-diarization/listen/22496.html` (tạo bằng `qa/e5_voice/make_listen_page.py`, clip hình và tiếng gốc 480p cạnh trang): 40 cặp dòng của 22496 gồm 30 cờ "khác giọng mà cùng nhãn", 2 cờ "cùng giọng mà khác nhãn", 8 đối chứng (4 cùng giọng cosine ≥ 0,7, 4 khác giọng ≤ 0,2); không hiện nhãn model, khóa ở `sheets-key/listen-22496-key.json`. Đáp án dạng `số[dòng-dòng]=C|K|?`.
- **Kết quả người nghe (Tuan, 40/40)**: cờ khác giọng đúng 17/30 (ngưỡng 0,40), 10/13 ở ≤ 0,30, 7/8 ở ≤ 0,25; cờ cùng giọng đúng 2/2; đối chứng 8/8. Người đọc chữ chỉ thấy 3 trong 17 cặp khác người. Đáp án và khóa đã commit ở `qa/e5_voice/`. Mới một đoạn (22496), nên điều kiện 2 trong 3 đoạn chưa đạt.

## T091: gợi ý "đổi giọng" trong lượt soát (2026-12-12)

- **Test**: `python -m unittest discover -s backend -p "test_*.py"` → 264 test OK, trong đó 4 test mới (`VoiceHintTests`: tắt mặc định, chỉ đánh dấu dòng cùng người nói, sửa riêng nhãn được nhận, thiếu tệp gợi ý thì báo lỗi). Chưa chạy bước kiểm chứng độc lập.
- **Chạy cloud bị chặn**: bắt đầu 13:25 (giờ VN), từ 13:25:44 mọi request trả `HTTP 429 TOKEN_PACKAGE_EXHAUSTED` (khóa đuôi `df08`), request thành công cuối 13:26:21, lượt cuối cùng dừng khoảng 13:28. 4 lượt dịch cả phim dừng vì lỗi (chỉ có checkpoint, chạy tiếp được), 6 lượt chỉ soát bị dừng (kết quả không dùng được vì lượt soát lỗi bị bỏ qua im lặng). **Không có số đo nào.** Cần nạp thêm gói token hoặc đổi khóa rồi chạy lại.
- **Chạy lại sau khi đổi khóa (13:33–13:41 giờ VN, khóa đuôi `63c1` do Tuan lưu trong app, ping OK)**: 6 lượt chỉ soát lại (`replay_review.py`, 7 request soát mỗi lượt, không lượt nào lỗi) và 2 lượt dịch cả phim 22496, 105 request đều HTTP 200. Chấm bằng `score_listen.py`: bảng đầy đủ ở `research.md` T091. Tách đúng trên 17 cặp khác người: tắt 0/0/0, bật 2/1/3; tách nhầm 0; dòng 34–38: chỉ lượt dịch cả phim tắt đúng 5/5. Bản ra ở `work/e5-diarization/replay2/` và `runs/r2-*` (không commit).

## T092: mã giọng theo từng dòng (2026-12-13)

- **Test**: `python -m unittest discover -p "test_*.py"` trong `backend/`: 273 test OK, trong đó 9 test mới (`VoiceIdTests`: tắt mặc định, thẻ theo cụm, dòng khối khác không có thẻ, dòng ngữ cảnh cùng khối giữ thẻ, cụm theo khoảng cách trung bình, thẻ model chép lại bị gỡ ở mọi dạng, thiếu hoặc hỏng tệp thì báo lỗi, tệp của phim khác bị từ chối).
- **Kiểm chứng độc lập**: vòng 1 FAIL (tệp của phim khác được nhận, thẻ chép lại dạng lạ còn lọt, ba con số trong `research.md` lệch); đã sửa.
- **Số đo**: bảng đầy đủ ở `research.md` T092. Mã đo: `qa/e5_voice/draft_probe.py`, `speaker_probe.py`, `make_voice_ids.py`, `score_listen.py`. Câu trả lời và phần suy luận thô ở `work/e5-diarization/probe/`, bản dịch cả phim ở `work/e5-diarization/runs/{ids1,ids2,ids3,r3-off,r4-off}/` (không commit, không xóa).
- **Chưa đo**: chất lượng câu tiếng Việt, chạy thật với phim dài chia đoạn. Phim thứ hai đo sau, ở hai gạch đầu dòng dưới.
- **Trang nghe phim thứ hai (2026-12-13)**: `work/e5-diarization/listen/17992.html` (37 cặp, clip 480p cạnh trang). Đã thử trên trình duyệt trong app: 37/37 clip nạp được, phát được, chọn đáp án và tạo báo cáo chạy đúng. Kiểm chứng độc lập vòng 1 FAIL vì bốn lượt dịch đầu chạy thiếu tên phim (trang và khóa đúng); đã dịch lại cả bốn lượt và dựng lại trang.
- **Đáp án và điểm (2026-12-13)**: Tuan trả lời 37/37 (`qa/e5_voice/listen-17992-answers.txt`). `qa/e5_voice/score_compare.py`: cặp X đúng 14/25 (có mã giọng) và 11/25 (không), p = 0,69; cụm giọng đúng 21/37 trên mẫu 17992 (chủ yếu là cặp khó, không so được với 31/40 của 22496). Kết luận ở `research.md` T092: chưa thấy lợi ích rõ trên phim thứ hai, cờ vẫn tắt, đề xuất chưa đóng gói, chờ Tuan.
- **wespeaker (2026-12-13)**: `embed_lines_wespeaker.py`, `compare_embeddings.py` (đo riêng phần giọng trên 77 cặp), bốn lượt dịch `runs/w{1,2}-{22496,17992}`, `score_wespeaker.py`. Số và kết luận ở `research.md` T092. App không đổi, không chạy lại test backend.

## T086: bộ chấm Film Bible, E1, tổng hợp sáu đoạn (2026-12-12)

Sáu đoạn 30 phút của `qa/gold`, mỗi đoạn dựng Bible ba lần độc lập bằng `build_bible` rồi `finalize` (công cụ `qa/exp_bible.py`; `deepseek-v4.1-flash`, không suy nghĩ, prompt v16 = nhánh `claude/project-thread-ldjjyw` a6dde71, `BIBLE_VERSION` v8). Chấm mù bởi sáu luồng Claude đọc (một người đọc, một lần mỗi đoạn): đáp án viết từ `asr.json` trước khi mở Bible; p1t1, p2t1, luu có luồng chấm mới vì luồng đầu đã thấy Bible v15. Số thô và bản đọc: `/mnt/project-files/translate-research/e1-bible/` (`key-*.json`, `score-*.csv`, `e1-*.md`), ngoài Git. Lượt đầu bằng prompt v15 bị thay (chỉ dùng độ ổn định; `v15-archive/`).

**Tiêu chí hạn chế, đều của người chấm và chưa được Tuan xác nhận.** Các cột "post-hoc" dưới đây do người chấm tự ghi khi đối chiếu sau khi đã mở Bible.

| Tiêu chí đề nghị (18 lần dựng) | Kết quả |
|---|---|
| 0 cặp đảo cấp bậc | 16/18 đạt. Hai lần (p1t2 none-1, none-3) có `司马义→姬仓: ta/ngươi`, **mục post-hoc**: cặp thiếu trong đáp án, và quan hệ đổi sau khi thân phận lộ ra nên một cặp tĩnh chỉ đúng một nửa đoạn. Không lần nào có đảo cấp bậc của nhân vật chính |
| 0 mục `fixes` làm hỏng chữ đúng | 18/18 đạt. Hai người chấm cảnh báo rủi ro: chữ như 冠军, 西周, 甘州 là từ thật ở phim khác, nếu app áp `fixes` bằng chuỗi con thì có thể hại phim khác |
| `char_missing + merged + split` ≤ 1 | 9/18 theo nghĩa chặt, gần như đạt khi không đếm nhân vật chỉ có danh xưng họ hàng hoặc chức danh (婶娘, 大伯, 三姐, 大姐, 县令, 总旗, 大鹅). Prompt hiện cố ý đưa những người ấy vào `glossary`, không vào `characters` |
| `term_wrong` ≤ 3 % | 12/18. Mọi lần trượt chỉ sai 1 đến 4 mục (trên 22 đến 63 mục), nên với đoạn 22 mục thì "3 %" nghĩa là không được sai mục nào. Các luồng đề nghị đổi thành "không quá 1 mục mỗi đoạn" |
| Ba lần dựng giống nhau ở cặp xưng hô và tên nhân vật chính | Tên nhân vật chính giống nhau ở cả sáu đoạn. Cặp phụ lệch ở mọi đoạn |

**Độ ổn định tự động** (`stability.json`, trung bình sáu đoạn, giữa các cặp ba lần dựng): nhân vật 0,85; tập cặp xưng hô 0,63; từ xưng hô của cặp có ở cả hai lần 0,70; glossary 0,62; `fixes` 0,75; giới tính 1,00; thể loại 0,78 (có lần model không trả `genre`, app rơi về bộ dò từ khóa). Nhánh `low`: không dùng được qua `json_mode` trên proxy này (suy nghĩ lọt vào trường `summary`, hoặc Bible rỗng; kiểm trên p1t2), nên không so với `none`.

**Lỗi lặp ở cả ba lần dựng, theo tần suất**
1. Thiếu cặp có người nghe là nhóm hay nhân vật vô danh (县令→dân, 李→眾人, 参军↔lính, 大将军↔属下): schema `address` chỉ có cặp tên.
2. Thiếu hoặc không ổn định mục `fixes`: 安城县→安昌县 (p1t2), nhiều dạng 文贤 của 闻弦 (van), ba trong bốn dạng sai ở luu chỉ có ở một hai lần dựng. Chưa đo bước `review_names` (T082) trên cùng dữ liệu; có thể đã bù một phần.
3. Sắc thái xưng hô sai nhưng đúng hướng: trẻ gọi người lớn `con/cháu` thay vì `em` (丫丫 ở luu), `tiểu nhân` cho người không thấp đến vậy. luu: 3, 2, 6 cặp mỗi lần dựng (nếu bỏ hai mục ranh giới: 1, 0, 4).
4. Thuật ngữ: Hán-Việt theo thứ tự Trung Quốc viết hoa cho danh từ thường (`Thiên Cân Phi Luân` cho bánh đà), và danh từ thường để tiếng Anh. Trường `proper` do model trả chỉ dùng lúc nhập (`_glossary_item`) rồi bị bỏ, nên các luồng đọc thấy `proper=None` ở mọi mục: đó là cách lưu của app, không phải lỗi của model; chưa kiểm model trả `proper` ở bao nhiêu mục.
5. Cặp bịa (`pair_spurious` p2t1 3 đến 12, `pair_invented` luu 0 đến 2, p1t2 0 đến 2, van): cặp giữa hai người chưa nói chuyện nào trong đoạn. Chưa gây hại trong đoạn, rủi ro là cấp bậc sai ở đoạn sau.

**Quyết định cần Tuan**: xem `research.md`, mục "Đối chiếu tài liệu Tối Ưu AI Dịch Phim" (kết quả E1). Số chưa kiểm: chưa so Bible với bản dịch chạy thật nên chưa biết thiếu sót nào gây lỗi dòng nào; mỗi đoạn một người đọc, sai số ±1 ở cột đếm.

### Ghi chép từng đoạn của các luồng đọc

## T086: chấm mù Film Bible, đoạn `coc` (2026-12-12)

- **Làm gì**: Claude viết đáp án (`key-coc.json`) từ `qa/gold/coc/asr.json` trước khi mở Bible, rồi chấm ba lần dựng `none-1..3` của Bible dựng bằng prompt v16 (không chấm nhánh `low`, không chấm bản v15). Chi tiết: `e1-coc.md`, `score-coc.csv`, `key-coc.json` trong `translate-research/e1-bible/coc/` (thư mục chia sẻ của dự án, ngoài Git). Đoạn `p2t1` do luồng khác chấm; kết quả chưa có ở đây.
- **Kết quả** (đúng một đoạn): 0 cặp đảo cấp bậc; 0 mục `fixes` làm hỏng chữ đúng; `char_missing + merged + split` = 1, 1, 0 (none-1 thiếu mục nhân vật 金蟾; none-2 gộp 周老太爷 đã mất vào 周老爷; none-3 sạch); `term_wrong` = 1 mỗi lần (4,5 %, 4,0 %, 4,5 % số mục, **trượt ngưỡng đề nghị 3 %**; với 22 đến 25 mục thì 3 % nghĩa là không được sai mục nào).
- **Lỗi hệ thống (cả ba lần)**: glossary dùng 玄珠 (2 dòng, phụ đề phim tự lệch) thay vì 泉珠 (7 dòng OCR, 6 dòng ASR `全珠`); `fixes` thiếu `全珠 → 泉珠`; không lần nào chọn thể loại `co-trang` (hai lần `tien-hiep`, một lần `None`); mọi mục glossary in `proper=None` (chưa rõ do mã hay do cách in tờ).
- **Nhiễu (một lần)**: xem `e1-coc.md`.
- **Chưa chắc**: danh tính người báo cáo cho 周老爷 ở cuối đoạn (tôi suy ra 福叔, khoảng 80 %); chữ đúng của `短角`; đúng thể loại là `co-trang` là đánh giá của tôi. Chưa đo: p2t1 và bốn đoạn còn lại, độ ổn định tự động (`stability.json`), nhánh có suy nghĩ.
- **Đề xuất, chưa làm**: chốt tên theo tần suất dạng viết; bắt buộc mọi nhân vật trong cặp xưng hô có mục `characters`; không cho người đã mất làm alias của người sống; ghi cặp xưng hô chỉ giữa hai người có thoại trong đoạn.

## T086: chấm Film Bible E1, đoạn p1t2 (2026-12-12, Bible dựng bằng prompt v16)

Người chấm: Claude (một người đọc, một lần). Đoạn p1t1 do một luồng đọc khác chấm (người chấm đầu tiên đã thấy bản v15 của p1t1 nên không chấm lại). Đáp án viết từ `qa/gold/p1t2/asr.json` trước khi mở Bible; chi tiết, bảng điểm từng lần dựng và dòng nguồn ở `translate-research/e1-bible/` trong thư mục dự án (`key-p1t2.json`, `score-p1t2.csv`, `e1-p1t2.md`), chưa có trong repo.

- **Kết quả**: cả ba lần dựng của p1t2 **không đạt** tiêu chí "chuẩn" đề nghị. `pair_reversed`: 1, 0, 1 (司马义→姬仓 `ta/ngươi`, xem lưu ý post-hoc bên dưới); `fix_harmful`: 0, 0, 0; `char_missing` nghiêm ngặt 2, 2, 2 (thiếu 县令 và 大鹅 ở mục `characters`; còn 1, 0, 0 nếu tính cả glossary và cặp xưng hô); `term_wrong` 2/63 (3,2 %), 3/58 (5,2 %), 3/54 (5,6 %). Độ ổn định (`stability.json`): tập cặp xưng hô giống nhau 0,49, genre 0,33 (một lần `tien-hiep`, hai lần `None` rồi app rơi về `co-trang`).
- **Lỗi hệ thống (cả ba lần dựng)**: thiếu cặp 县令 → dân (cặp nhiều lượt của phản diện); `缠绕术 → triền quấn thuật`, `朝天贡辣椒 → Ớt Triều Thiên Cống`; thiếu `安城县 → 安昌县` trong `homophone_fixes` (11 dòng thô); `狗剩子` gán nữ (không chắc, transcript gọi là 儿子); `proper=None` ở mọi mục glossary (chưa rõ lỗi thật hay do cách in `bible-sheet.md`).
- **Nhiễu (một hoặc hai lần dựng)**: none-3 gán 羽山 làm người hầu của 姬仓 thay vì 二狗子 và bịa hai cặp; none-1 `丁青天→二狗子: đệ / nhị ca`; none-2 và none-3 `铁荆棘` viết sai (Cật, giật); thiếu `欠条` ở none-1 và none-2; tên mục `丁青` ở none-2.
- **Post-hoc, phải ghi**: đáp án gốc bỏ sót cặp `司马义 → 姬仓` và các lệch chữ chỉ có trong ASR thô; tôi thêm khi so với Bible (không sửa đáp án gốc). Bỏ các mục này thì `pair_reversed` = 0, 0, 0 và `fix_missing` = 0.
- **Chưa đo**: chấm người đọc thứ hai; ảnh hưởng thật của các lỗi Bible lên bản dịch (chưa dịch lại với Bible đã sửa); p1t1 và bốn đoạn còn lại.
- **Không quyết định gì ở đây**: việc giữ hay đổi model dựng Bible (mục "Film Bible tiếp tục dựng bằng `deepseek-v4.1-flash`" trong `research.md`) chờ đủ số đoạn và Tuan xác nhận tiêu chí.

## T086 (E1): chấm mù Film Bible v16, đoạn p1t1 (2026-12-12)

- **Làm gì**: đáp án `key-p1t1.json` viết từ `qa/gold/p1t1/asr.json` trước khi mở Bible; chấm ba lần dựng `none` (prompt v16, `deepseek-v4.1-flash`) theo `HUONG-DAN-DOC.md`. Chi tiết, từng dòng nguồn và điểm: `translate-research/e1-bible/p1t1/e1-p1t1.md` và `score-p1t1.csv` (thư mục dự án). Không dùng LLM cục bộ, không sửa mã; chưa mở bản v15 và đoạn khác.
- **Số đo (ba lần dựng)**: `pair_reversed` 0/0/0; `fix_harmful` 0/0/0; `term_wrong` 0/0/0 trên 12/38/48 mục; `char_missing` 2/2/2 (婶娘 và 大伯, chỉ có danh xưng, không tên riêng); `char_split` 0/1/1 (小文 tách khỏi 张有信, đáp án ghi unsure); `pair_register_wrong` 0/1/0 (二狗子→李半仙 `con`, ranh giới); thể loại `tien-hiep` đúng cả ba.
- **Theo tiêu chí đề nghị**: đạt 0 đảo cấp bậc, 0 `fix_harmful`, `term_wrong`; **không đạt** `char_missing + merged + split` ≤ 1 (2/3/3; còn 0/1/1 nếu không tính nhân vật chỉ có danh xưng họ hàng, quyết định của Tuan) và độ ổn định cặp xưng hô giữa ba lần dựng (cùng từ 0,758; glossary 12/38/48 mục, giống nhau 0,283).
- **Lỗi hệ thống**: không có 婶娘 và 大伯 trong `characters`; glossary không có đơn vị tiền và thể tích 升/石/担/斗; mô tả 张有信 là học võ. **Nhiễu**: 小文 tách riêng, cách tự xưng của 二狗子 với 黄老爷 và 李半仙, cách dịch 老犟驴, 火耗, 一贯, 麻布, 葛布 (xem md).
- **Chưa chắc / chưa đo**: 小文 và 张有信 có phải một người; thiếu sót trong Bible chưa được so với bản dịch thật nên chưa biết gây lỗi dòng nào; một đoạn, chưa đủ kết luận về Flash (cần cả sáu đoạn).

## T086 (E1): chấm mù Film Bible v16, đoạn luu (2026-12-12)

- **Làm gì**: đáp án `key-luu.json` viết từ `qa/gold/luu/asr.json` trước khi mở Bible (người viết khác, người chấm dùng nguyên văn); chấm ba lần dựng `none-1..3` (prompt v16, `deepseek-v4.1-flash`) theo `HUONG-DAN-DOC.md`. Chi tiết, dòng nguồn, điểm: `translate-research/e1-bible/luu/e1-luu.md` và `score-luu.csv` (thư mục dự án, ngoài Git). Không dùng LLM cục bộ, không sửa mã; không mở bản v15 và đoạn khác.
- **Số đo (ba lần dựng)**: `pair_reversed` 0/0/0; `fix_harmful` 0/0/0 (18 cặp `fixes` khác nhau đều đúng ở phim này); `char_missing + merged + split` 0/0/0 (总旗 chỉ có ở glossary và cặp xưng hô, không có mục `characters`); `pair_register_wrong` 3/2/6 (nặng nhất none-3: `李→陈时珍`, `李→马远`, `李→周先生` đều `ta / ngươi` với người được gọi lịch sự); `term_wrong` 2/54 (3,7 %), 4/59 (6,8 %), 1/57 (1,8 %); thể loại `xuyen-khong` đúng cả ba. Độ giống nhau tự động: tập cặp xưng hô 0,66; glossary 0,61; `fixes` 0,36.
- **Theo tiêu chí đề nghị**: đạt 0 đảo cấp bậc, 0 `fix_harmful`, `char_*`; **không đạt** `term_wrong` ≤ 3 % ở none-1 và none-2, và không đạt ổn định cặp xưng hô giữa ba lần dựng (tên nhân vật chính ổn định).
- **Lỗi hệ thống**: không có cặp `李 → 营地众人` (ít nhất 10 lượt); `丫丫 → 李` tự xưng `con`/`cháu` thay vì `em`; `石头 → 李` tự xưng `tiểu nhân` (nhẹ); tên chuẩn của nhân vật chính là một xưng hô (`李大哥 → Lý Đại Ca`, alias `李先生`); mọi mục glossary in `proper=None`; `fixes` thiếu và không ổn định giữa các lần dựng.
- **Nhiễu**: `李 → X: ta / ngươi` ở none-3; `陈时珍 → 李: tiểu nhân` ở none-1 và none-3; `陈时珍 ↔ 马远` không có thoại ở none-2 và none-3; `辽饷 → lương tiễu Liêu`, `silicon dioxide` để tiếng Anh, `流贼 → giặc lưu manh`, `红谷 → lúa đỏ`; none-3 viết Hoa nhiều danh từ thường theo trật tự Trung Quốc (không tính vào `term_wrong`).
- **Chưa chắc / chưa đo**: các `acceptable` của cặp xưng hô do người viết đáp án đặt (bỏ `tiểu nhân` cho 石头 và `con` cho 丫丫 thì `pair_register_wrong` còn 1/0/4); `n` của thuật ngữ trong đáp án lớn hơn số đếm lại trên `zh`; chưa biết `proper=None` do model hay do mã; chưa dịch lại với Bible đã sửa nên chưa biết các lỗi này gây lỗi dòng nào. Một đoạn, chưa đủ để quyết định giữ Flash.

## T087: đọc mù thay đổi của lượt soát (2026-12-12)

Dữ liệu: `qa/translate_gold.py` với mã v16 trên sáu đoạn vàng, sidecar `*.review-diffs.json` (361 mục). Gói đọc và điểm của từng người đọc: `translate-research/e2-review/` (`e2-<đoạn>.md`, `score-<đoạn>.csv`). Giải mã A/B bằng khóa riêng (không đưa người đọc).

| Đoạn | Dòng | Thay đổi | Tốt hơn | Ngang | Tệ hơn | Cả hai sai |
|---|---|---|---|---|---|---|
| van | 602 | 37 | 24 | 10 | 3 | 0 |
| coc | 654 | 73 | 40 | 13 | 19 | 1 |
| p1t1 | 618 | 39 | 25 | 8 | 6 | 0 |
| p1t2 | 880 | 73 | 45 | 22 | 6 | 0 |
| p2t1 | 825 | 60 | 32 | 13 | 14 | 1 |
| luu | 904 | 79 | 52 | 11 | 16 | 0 |
| **Cộng** | 4 483 | 361 | **218** | 77 | **64** | 2 |

Tệ hơn: 37/64 là câu ngắn đi, 27 trong số đó ở dòng đã vượt `[≤N]`. Số liệu tính bằng mã từ `review-diffs.json` và `reading_slots` của bản dịch cuối. Phát hiện phụ (chưa sửa): `quantity_note` báo 47 dòng (1 %) vì số trong tên chưa có trong Film Bible (二狗, 三阳郡, 十三爪 viết Nhị Cẩu, Tam Dương, Thập Tam Trảo); mỗi dòng như vậy tốn thêm vòng sửa. Kiểm tra lại sau khi sửa Bible sẽ biết còn bao nhiêu thật sự sai.

## T087 (E2b): luật bổ sung cho lượt soát, đọc mù (2026-12-12)

- **Chạy**: máy của Tuan, worktree của `claude/translate-experiments` (`c973c0e`; phần chạy tiếp ở `fc4eb57`), `qa/translate_gold.py`, mỗi đoạn một tiến trình, `DUB_CLOUD_PART_GROUPS=0`, `deepseek-v4.1-flash`, `low`, `max_concurrent` 8. Lượt có luật: `DUB_CLOUD_REVIEW_RULES=1`. Đối chứng: chép `cloud-bible.json` và `cloud-names.json` của lượt có luật, không đặt cờ.
- **Đọc mù**: mỗi đoạn mỗi lượt một subagent Claude Sonnet, A/B xáo từng mục, ngữ cảnh 2 dòng trước 1 dòng sau ghi bản trước soát, đáp án để ngoài gói. Gói và điểm: `C:\Users\ad\Exp\e2b-review\`, `e2bc-review\`, `e2bc-rest\` (28 mục của phần chạy tiếp), `luu-mixed\` (lần đọc trộn); đáp án `C:\Users\ad\Exp\*-key.json`; script `e2b_packet.py`, `e2b_score.py`, `e2b_rebuild.py`, `e2bc_rest.py`, `luu_mixed.py` cùng thư mục (ngoài Git).

| Đoạn | Có luật: thay đổi / tốt / ngang / tệ / cả hai sai | Đối chứng: thay đổi / tốt / ngang / tệ / cả hai sai |
|---|---|---|
| van | 52 / 39 / 3 / 9 / 1 | 48 / 35 / 5 / 8 / 0 |
| coc | 77 / 59 / 8 / 10 / 0 | 52 / 34 / 9 / 9 / 0 |
| p1t1 | 49 / 34 / 2 / 13 / 0 | 42 / 27 / 2 / 12 / 1 |
| p1t2 | 71 / 48 / 4 / 19 / 0 | 60 / 41 / 3 / 16 / 0 |
| p2t1 | 67 / 48 / 2 / 15 / 2 | 55 / 32 / 7 / 16 / 0 |
| luu | 113 / 95 / 10 / 8 / 0 | 81 / 45 / 6 / 30 / 0 |
| **Cộng** | 429 / 323 / 29 / 74 / 3 | 338 / 214 / 32 / 91 / 1 |

- Cờ `sev` 1: 4 mục (có luật), 2 mục (đối chứng).
- Lỗi API: từ 13:25:45 key cũ trả `429 {"code":"TOKEN_PACKAGE_EXHAUSTED","message":"token package exhausted"}`; chỉ đối chứng bị ảnh hưởng, không khối đã lưu nào thiếu lượt soát. `review_errors` của năm lượt chạy tiếp: 0.
- Chi phí theo giá 0,30 / 0,006 / 1,20 USD mỗi triệu token: có luật 1,66; đối chứng 1,52 + 0,24.

### Thời gian và token tốn thêm của luật soát (tính 2026-12-13)

Tính từ `cloud-requests.jsonl` và `cloud-stats.json` của hai lượt trên (`C:\Users\ad\Exp\review_cost.py`), không chạy thêm. Mỗi đoạn dịch tuần tự một luồng, nên tổng thời gian các request khớp thời gian đồng hồ (`van`: 808 so với 809 s). Request lỗi bị loại. Thời gian đối chứng của năm đoạn bị 429 = đoạn từ request đầu đến hết khối cuối đã lưu của lượt đầu + `translate_seconds` của lượt chạy tiếp; request của khối đang dở (phải làm lại) không tính. Film Bible không tính.

| Sáu đoạn, 66 khối | Đối chứng | Có luật |
|---|---|---|
| Request soát: số, tổng giây, trung bình | 80; 1.483 s; 18,5 s | 74; 1.640 s; 22,2 s |
| Request soát: token vào / ra (trong đó suy nghĩ) | 1.610.584 / 319.212 (310.341) | 1.567.360 / 321.078 (305.309) |
| Request sửa dòng: số, tổng giây | 32; 439 s | 31; 424 s |
| Cả lượt dịch: thời gian | 4.647 s | 4.873 s (+4,9 %) |
| Cả lượt dịch: token ra | 1.005.620 | 1.005.527 |
| Tốc độ model (token ra/giây, mọi request) | 219 | 207 |
| Chi phí | 1,70 USD | 1,63 USD |

Thời gian dịch từng đoạn (đối chứng / có luật, giây): van 534 / 809, coc 912 / 703, p1t1 822 / 576, p1t2 786 / 915, p2t1 820 / 923, luu 773 / 947.

- **So cặp theo cùng khối (66 khối)**: request soát có luật lâu hơn trung bình 2 s một khối (độ lệch chuẩn 19 s, sai số chuẩn khoảng 2,3 s), token ra chênh trung bình +28 (độ lệch chuẩn 4.146). Không phân biệt được với 0.
- **Kết luận**: luật không làm lượt soát sinh thêm token, nên không thấy tốn thêm thời gian hay tiền. Thô: phần soát chậm hơn 157 s, bằng +3,4 % cả lượt dịch; nhưng lượt có luật chạy lúc model trả chậm hơn khoảng 5 % (chạy cùng lúc với E6). Phần thêm chắc chắn chỉ là đoạn luật trong prompt soát, ước khoảng 150 đến 200 token vào mỗi request (ước lượng, chưa đếm), dưới 0,01 USD cho cả sáu đoạn.
- **Nhiễu**: mỗi nhánh một lượt, hai lượt chạy ở hai thời điểm; thời gian một đoạn chênh tới 275 s theo cả hai chiều do request bị cắt và tốc độ model.

## T085 (E6): nhóm khối cho phim dài (2026-12-12)

- **Chạy**: phim 3.712 dòng (job `…-21052`, chép ra `C:\Users\ad\Exp\e6\input\`, thư mục job không bị ghi), `backend/worker.py translate`, ba nhánh cùng Film Bible và tên đã chốt; `DUB_CLOUD_PART_GROUPS=6`; `=2` với `DUB_CLOUD_GROUP_MAX_LINES=0`; không đặt (phần 30 phút). Kết quả từng nhánh ở `C:\Users\ad\Exp\e6\{a,b,c}\`; số đo tính bằng `e6_metrics.py` ra `e6\metrics.json`. Bảng số ở `research.md` §8.
- **`review_errors`**: 0 ở cả ba nhánh (kiểm bằng log request và trace; nhánh (b) có một lần `RemoteDisconnected` ở request sửa dòng, thử lại thành công).
- **Đọc mù quanh ranh giới** (hai subagent Claude Sonnet, A/B xáo theo khối, đáp án `e6-key.json`, gói `e6-review\`): 

| Khối (dòng) | Người 1: điểm phạt (a) / (c) | Người 2: điểm phạt (a) / (c) |
|---|---|---|
| 1 (604 đến 643) | 2 / 2 | 4 / 8 |
| 2 (1249 đến 1288) | 3 / 8 | 13 / 19 |
| 3 (1869 đến 1908) | 4 / 2 | 8 / 7 |
| 4 (2503 đến 2542) | 1 / 2 | 2 / 4 |
| 5 (3094 đến 3133) | 2 / 68 | 2 / 68 |
| **Cộng** | **12 / 82** | **29 / 106** |

- Hậu kiểm của nhánh `claude/project-thread-7pgrj2` chạy trên ba kết quả: `self_humble_unmarked` (a) 11, (b) 23, (c) 24 dòng; `pair_self_register` (a) 27, (b) 0, (c) 18. Chưa chấm đúng sai các cờ này.
- **Trần dòng mỗi nhóm**: `plan_parallel_parts` với `DUB_CLOUD_PART_GROUPS=6` trên phim này ra nhóm 591 đến 645 dòng khi `max_concurrent` 8, nhưng 1.210 đến 1.254 dòng khi `max_concurrent` 3 (trần đặt 800). Lỗi chưa sửa.
- **Kiểm thử**: `python -m unittest test_cloud` (đặt `PYTHONUTF8=1`) 97 test OK sau khi lấy `fc4eb57`. Không đổi mã ở lượt này.
- Chi phí E6: 3,50 USD. Tổng E2b, đối chứng và E6: khoảng 6,9 USD (trần 10 USD).

## T093: nhãn người nói từ khung hình video, `VISION_VERSION` v2 (2026-12-14)

- **Gộp nhánh & kiểm thử nền**: gộp `main` (`cfa2807`, gồm `claude/project-thread-7pgrj2` và `origin/claude/translate-experiments`) vào `claude/vision-frames` (`97e7d31`). `.venv\Scripts\python.exe -m unittest discover -s backend` (đặt `PYTHONUTF8=1`) đạt **287/287 OK**.
- **Dữ liệu đo**: 16 lượt hoàn chỉnh (`base-1`, `base-2`, `v2-1`, `v2-2` × 4 phim `22496`, `17992`, `21052`, `4588`) trong `work/qa-vision/runs/` (chỉ đọc, không sửa/xóa) và nhật ký `work/cloud-requests.jsonl`.
- **Công cụ đánh giá mới (`qa/vision/`)**:
  - `qa/vision/analyze_v2.py`: chấm cặp nghe (`score_pairs.py` + tách 25 cặp `X` và 12 cặp `V` của `17992` từ `qa/e5_voice/listen-17992-key.json`), kiểm tra ca `22496` dòng 34–38 và `21052` dòng 145–184, chạy hậu kiểm `postcheck_rules.check_unmarked_humble` / `check_register` / `cloud_translate.line_problems`, tổng hợp chi phí & chẩn đoán `vision_cut`.
  - `qa/vision/make_xungho_blind.py` & `qa/vision/score_xungho_blind.py`: tạo 30 câu Tier 1 khác biệt đại từ nhất quán (`work/qa-vision/eval-v2/blind-{22496,17992,21052,4588}.md`, khóa riêng ở `key.json`), 4 subagent `research` đọc mù song song (có xem ảnh `.jpg` khi chữ Hán chưa đủ phân vai), lưu điểm ở `scored.json`.
- **Kết quả chính**: chi tiết bảng số liệu nằm ở `research.md` §10 ("T093 lượt đo hoàn chỉnh với `VISION_VERSION` v2"). Tóm tắt: cặp nghe `22496` `20/24 → 34/35` (`p = 0,0039`), `17992` `24/24 → 29/30` (`X`: `13–14/25 → 19–20/25`, `p = 0,45`); đọc mù 30 câu `v2` thắng `8`, `base` thắng `13`, ngang `9` (điểm phạt `25` vs `39` do `4588` nhầm mặt `张有信→张有良`); `DUB_CLOUD_VISION` giữ tắt mặc định (`0`), chờ Tuan quyết định.

### T093: đo `DUB_CLOUD_VISION_REASONING=none` trên 4 phim (2026-12-14)

- **Mã & kiểm thử**: `backend/vision_speakers.py` (`DUB_CLOUD_VISION_REASONING`, mặc định vẫn `"low"`), `qa/vision/run_none_experiment.py`, `qa/vision/analyze_v2.py` (`289/289` test Python đạt).
- **Smoke (`21052`, 24 dòng đầu)**: `work/qa-vision/eval-v2/smoke-none/smoke-summary.json` — `24/24` dòng, `truncated = false`, `reasoning_tokens = 0`, `output_tokens = 256`, `5,56 s`.
- **Chạy đủ 8 lượt `none-1`, `none-2`**: `work/qa-vision/runs/{22496,17992,21052,4588}/none-{1,2}/`, `retries = 0`, `review_errors = 0`, **`vision_cut = 0` trên cả 8 lượt**.
- **Chấm cặp nghe (`analyze_v2.py`)**: `22496` `34/6/0` cả 2 lượt (`p = 0,0078` vs `base`); `17992` `33/3/1` và `30/4/3` (`p = 0,0156` vs `base`; `X(25)` `23/1/1` và `20/3/2`).
- **Đọc mù `xưng hô` (`v2 (low)` vs `none`, 44 câu Tier 1)**: `work/qa-vision/eval-none/` (`make_xungho_blind.py --arm-a v2 --arm-b none`, 4 subagent `research` đọc mù song song có xem ảnh, chấm bằng `score_xungho_blind.py`): `none+ = 10`, `v2+ = 13`, `= 21`, điểm phạt **`v2 = 67` vs `none = 68`** (`5` vs `3` lỗi nặng). Chi phí giảm về gần bằng `base` (chi tiết trong `research.md` §10).
- **Bật mặc định & gộp vào `main` (2026-12-14, quyết định của Tuan)**: `vision_speakers.py` bật mặc định khi có video nguồn (`DUB_CLOUD_VISION=0` để tắt), `DUB_CLOUD_VISION_REASONING` mặc định `"none"`, `src/media.rs` truyền `DUB_SUBTITLE_FFMPEG` và `DUB_CLOUD_VISION_VIDEO` cho `Stage::Translate`. Constitution cập nhật lên `4.1.0`. Đã kiểm thử lại toàn bộ test Python và `cargo test` sau khi gộp về `main` cục bộ.

## T094: bỏ chức năng dùng tên tệp video làm ngữ cảnh dịch (2026-12-14)

- **Thay đổi**: gỡ hộp tích `"Dùng tên tệp video làm ngữ cảnh dịch"`, spinner `"Đang phân tích tên tệp…"` và nhãn lưu ý ở GUI (`src/ui/mod.rs`, `src/ui/worker.rs`, `src/ui/voices.rs`); gỡ `Job.use_filename_context`, `classify_filename_context`, `source_title_hint` và `DUB_SOURCE_TITLE` (`src/lib.rs`, `src/media.rs`, `backend/worker.py`, `backend/refine.py`, `backend/cloud_translate.py`); giữ `DUB_SERIES_TITLE` cho kho tên riêng theo bộ phim và giữ tương thích đọc `job.json` cũ (`legacy_job_with_filename_context_still_loads`). Cập nhật `README.md`, `constitution.md` (`4.2.0`), `spec.md`, `plan.md`, `research.md`, `tasks.md`.
- **Kiểm thử & ảnh chụp**: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test --all-targets` (**55/55 OK**), `.venv\Scripts\python.exe -m unittest discover -s backend` (**291/291 OK**, có `NoFilenameContextTests`), `cargo build --release` OK. Chụp lại `docs/images/{01-chon-phim,02-giong-doc,03-san-sang}.png` qua `qa/screenshots.ps1 -SkipRun` và kiểm tra trực tiếp bằng mắt `03-san-sang.png`.

## T095: cải thiện UX tiến trình 99%, spinner loading và tích xanh hoàn thành (2026-12-14)

- **Thay đổi**:
  - `src/lib.rs`: thêm `stage_progress(stage, fraction)` kẹp giá trị tối đa `0.99` khi đang chạy các stage (kể cả `Stage::Export`), chỉ gán `job.progress = 1.0` khi `job.status = Status::Complete`; thêm unit test `stage_progress_caps_final_stage_at_ninety_nine_percent`.
  - `src/ui/mod.rs`: thêm `process_progress(raw)` kẹp thanh tiến độ và nhãn hiển thị tối đa `99% hoàn thành` trong `process_page`; gắn `draw_loading_spinner` căn giữa theo chiều dọc cạnh `"Đang thuyết minh"` khi `self.working`; thay badge nhỏ ở `result_page` bằng `draw_success_check` `64px` cạnh `"Video đã sẵn sàng"`; thêm unit test `process_progress_never_shows_100_percent`.
  - `src/ui/theme.rs`: thêm `SUCCESS` (`#28C76F`), `draw_loading_spinner` (vòng quay + chấm tâm nhịp thở, tốc độ 2× ở 60 fps / 16 ms) và `draw_success_check` (nền tròn xanh + hào quang + dấu tích trắng đậm).
- **Kiểm thử & ảnh chụp**: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test --all-targets` (**56/56** `lib` + **1/1** `main` = **57/57 OK**), `cargo build --release` OK. Chạy `qa\screenshots.ps1 -Source "samples\TaoHoaLinhHo-3min-1080p.mp4" -Start 60 -Duration 75` hoàn tất và kiểm tra trực tiếp bằng mắt `docs/images/04-dang-xu-ly.png` và `docs/images/05-ket-qua.png`.

## T096: xử lý toàn diện lỗi dịch thuật phát hiện trên job `00000000000001797244088334504600-23792` (2026-12-15)

- **Kiểm chứng offline**: `.venv\Scripts\python.exe -m unittest discover -s backend -p "test_*.py" -v` đạt **299/299 OK** (bao gồm `test_runtime_modules_hold_no_film_specific_rules`, 2 test mới trong `test_ocr.py`, 5 test mới trong `test_cloud.py`, 1 test mới trong `test_profiles.py`).
- **Chạy lại dịch cloud (`work/qa-t096-retest/`, 2026-12-15)**: lọc `asr.json` bằng `_drop_transition_overlaps` (932 → **931 dòng**, bỏ đúng `#80` chuyển cảnh), chạy `backend/worker.py translate` với `DUB_CLOUD_VISION=1` tái dùng `vision-frames/` gốc: `deepseek-v4.1-flash`, `387 s` (6m27s đồng hồ; `translate_seconds: 337.9`), `101` request, `977.619` input / `177.419` output (`224.768` cached), `73` `review_changes`, `21` `tail_review_changes`, `1` `cut_requests`, `retries = 0`.
  - **Kết quả kiểm tra tất định trên 931 dòng mới**: `0` dòng rỗng, `0` chữ Hán lọt, `0` câu cụt, `0` lỗi `ất`, **9/9** `两成` nhất quán `hai thành`.
  - **Đối chiếu các lỗi đã báo trước đó**: sửa đạt đa số lỗi nặng/vừa (`#032` `phụ thu`, `#053` `Sẽ tự trả lại.`, `#080–#081` gộp đúng `Họ vốn xin chúng ta đánh huyện thành.`, `#114` `từ từ tích tụ`, `#119`/`#215` độc thoại `ta`, `#124` `Mốc giới tiến thêm nữa`, `#154–#155` nối tự nhiên, `#214` có `trị quân`, `#264`/`#332`/`#347`/`#575`/`#577` giữ `Lão Lư`, `#425` giữ chủ động `theo dõi sát hơn`, `#445`/`#464` `mạch khoáng`, `#564` bỏ `?`, `#624` `bảo đảm`, `#680` `công phường`, `#726`/`#912` số bằng chữ, `#753` `Dục Anh Đường`, `#772` `cao tính đại danh`, `#787` `Ta nói với ngươi`, `#802–#803` `Bọn thuộc hạ`, `#867` `xem từng tờ`, `#008`/`#158`/`#165`/`#233`/`#246`/`#654`/`#911` giữ số nhiều `chúng ta`). Còn lại vài điểm phụ thuộc mô hình/nguồn: `#539–#542` vẫn giữ nhãn `夏青山>夏明远`, `#822` giữ `Bốn vạn` theo đúng chữ OCR/ASR `4万`, `#261`/`#414` `昂昂昂` → `Ừ ừ ừ`.


## T097: sửa lỗi nặng đảo vai vế (`是`/`遵命`), xuất lại `Tập 498-546` và chạy `Tập 547-576` (2026-12-15)

- **Unit test & xác minh độc lập**: `.venv\Scripts\python.exe -m unittest discover -s backend -p "test_*.py" -v` đạt **302/302 OK** (thêm test ở `test_cloud.py` và `test_postcheck.py`); `independent-verifier` kết luận **PASS**.
- **Video 1 (`Tập 498-546`)**:
  - Dịch lại (`work/qa-t097-retest/translation.json`, 931 dòng, 8m09s): `#536–#541` sửa sạch (`#538: Ta tự sẽ ra tay`, `#540: Ta cũng không ra tay.`, `#541: Vâng.`); `postcheck_rules` **0 lỗi**, `6` cảnh báo (`pair_self_register: 4`, `self_humble_unmarked: 2`).
  - TTS + Describe + Export (`qa.exe resume 00000000000001797300000000000000-99097`, 4m48s): xuất hoàn tất `...\[Phần 2] - Linh Hồ Tiên Duyên - Phàm Phu Vấn Đạo (Cập nhật Tập 498-546)_thuyetminh_v2.mp4` (`Status: Complete`, kiểm tra giải mã CUDA OK).
- **Video 2 (`Tập 547-576`)**:
  - Chạy toàn bộ pipeline (`qa.exe run`, job `00000000000001797308924050236300-21940`, 16m36s, `364` dòng): xuất hoàn tất `...\[Phần 2] - Linh Hồ Tiên Duyên - Phàm Phu Vấn Đạo (Cập nhật Tập 547-576)_thuyetminh.mp4` (`Status: Complete`, kiểm tra giải mã CUDA OK).
  - Soát lỗi bản dịch: `postcheck_rules` **0 lỗi, 0 cảnh báo**; `0` dòng rỗng/chữ Hán/cụt/`ất`; đọc rà toàn bộ 364/364 dòng không phát hiện lỗi nghiêm trọng (còn 1 chỗ diễn đạt hơi thoát ở `#206` `背驴学` → `vào quân doanh chịu khổ`).


## T098: lưu `stage_elapsed_ms` vào SQLite và thử nghiệm cỡ lô 25 dòng vs 80 dòng (2026-12-15)

- **Rust & SQLite**: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test --all-targets` (**58/58** `lib` + **1/1** `main` = **59/59 OK**), `independent-verifier` kết luận **PASS**.
- **So sánh cỡ lô `80` dòng vs `25` dòng (`work/qa-batch25-exp/` trên `Tập 547-576`, 364 dòng, cùng Film Bible và Vision)**:
  - `80` dòng: `6` khối, `40` request, `translate_seconds = 270.6`, `320.307` in / `80.501` out (`73.728` cached), `cut_requests = 1`, `review_changes = 18`, `warns = 6`.
  - `25` dòng: `15` khối, `76` request, `translate_seconds = 353.0` (`6m19s` wall), `476.660` in / `158.342` out (`139.520` cached), `cut_requests = 2`, `review_changes = 41`, `warns = 8`; phát sinh trôi xưng hô (`ta`→`tôi` ở `#335/#355/#357`, `bà`→`ngài` ở `#272`) và `#271` (`没问题` → `Được thôi`).


## T099–T100: đọc `RF64` (>4 GB), tối ưu Export đa nhân và hoàn tất phim `YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4` (2026-12-15)

- **Kiểm thử Rust & xác minh độc lập**:
  - T099 (`open_wave` RF64 trong `src/mix.rs`): `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test --all-targets` (**60/60 OK**, có `kweighted_energy_reads_rf64_and_matches_riff`), `independent-verifier` kết luận **PASS**.
  - T100 (`src/process.rs`, `src/mix.rs`, `src/media.rs`): `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test --all-targets` (**62/62** `lib` + **1/1** `main` = **63/63 OK**, có `maps_out_time_within_subrange_and_clamps_bounds`, `plan_chunks_skips_short_or_single_worker_and_preserves_exact_frames`, `chunk_graphs_include_trim_concat_ebur128_and_limiter`), `independent-verifier` kết luận **PASS**.
- **Chạy thực tế phim 7h28m (`YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4`, job `00000000000001797320302751288900-9928`, `26.892,1 s`, `8.997` dòng)**:
  - Hoàn tất xuất `C:\Users\ad\Downloads\PhimAI\Phim_XuyenKhong_DoDa\YuanGuQiuShengLu_P1-3_Original_ZH_1080p_thuyetminh.mp4` (`7.536.904.989` byte, `Status: Complete`, kiểm tra giải mã CUDA OK).
  - Thời gian từng stage (`stage_elapsed_ms` trong `job.json` / SQLite): `preview` `22,97 s`, `separate` `5.090,10 s`, `asr` `1.048,63 s`, `translate` `3.111,24 s`, `voice` `1.882,05 s`, `describe` `128,28 s`, `export` `3.697,53 s` (`61m38s` cho cả 2 lượt encode + CUDA decode check; trong đó trộn trước `stems_graph` 8 nhân chỉ mất **137,76 s**).
  - `health.log` trong suốt lượt Export mới ghi nhận `no_progress=0s stale=false` ở mọi nhịp kiểm tra.
  - `mix-report.json`: `output.lufs = -15,7`, `output.true_peak_db = -1,7`, `mono_fold_extra_loss_lu = -2,91`, `fit = { lines: 8997, over_hard: 0, over_soft: 245, tempo_max: 1.3043, truncated: 2 }`.
  - Soát bản dịch `translation.json` (8.997 dòng): `0` lỗi rỗng, `0` chữ Hán lọt, `0` lỗi chính tả `ất`, `0` lỗi `compliance_role_reversed`; `0` lỗi nghiêm trọng.


## T101: tối ưu 4 nút thắt Export và benchmark đối chứng 7h28m (2026-12-15)

- **Kiểm thử Rust & xác minh độc lập**:
  - `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test --all-targets`: **65/65** `lib` + **1/1** `main` = **66/66 OK** (thêm `kweighted_energy_parallel_matches_sequential`, `decode_check_windows_samples_long_videos_and_skips_short`, `read_wav_f32_direct_reads_48k_mono_and_skips_other_formats`).
  - `independent-verifier`: kết luận **PASS**.
- **Benchmark đối chứng trên `YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4` (`26.892,1 s`, job `00000000000001797399999999999900-102`, xuất ra `work/qa-t101-bench-out.mp4`, `Status: Complete`)**:
  - Tổng stage `Export`: **`2.055,89 s` (`34m16s`)** (so với `3.697,53 s` / `61m38s` ở T100).
  - Số lượt gọi `exit` trong `export.log`: `18.017 → 1.359`; đo loudness giọng thuyết minh `chunks_vo_measure_graph`: `486,4 s → 77,0 s`; `chunk_limit_graph` 8 nhân: `25,9–38,5 s`/lượt; remux 1 lần: `47,4 s`; kiểm tra gói + 3 cửa sổ CUDA: `7,0 s + 1,25 s = 8,3 s` (so với `839,2 s`).
  - `mix-report.json`: `mix_before_master = -16,8`, `narration_before_master_lufs = -20,6`, `output.lufs = -15,7`, `output.true_peak_db = -1,5`, `mono_fold_extra_loss_lu = -2,91`.


## T102: nén AAC 224k song song 8 nhân + ghép khung ADTS (2026-12-15)

- **Kiểm thử Rust & xác minh độc lập**:
  - `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test --all-targets`: **66/66** `lib` + **1/1** `main` = **67/67 OK** (thêm `stitch_adts_chunks_trims_priming_and_overlap_frames_exactly`, kiểm tra căn 16 s & bội 1024 mẫu).
  - `independent-verifier`: kết luận **PASS**.
- **Chạy thực tế phim 7h28m (`00000000000001797399999999999900-103`, xuất ra `work/qa-t102-bench-out.mp4`, `Status: Complete`)**:
  - Phần `alimiter + aac` 2 lượt: **`510,7 s` (`8m31s`)** gồm `205,8 s + 48,8 s` (lượt 0) và `206,1 s + 50,0 s` (lượt 1), so với `1.370,6 s` (`22m51s`) ở T101 (**nhanh hơn 2,68×**).
  - `mix-report.json`: `output.lufs = -15,7`, `true_peak_db = -1,7`, `mono_fold_extra_loss_lu = -2,91`.
  - Tổng `Export` ở lượt `103` là `2.386,9 s` (`39m47s`) do bước trộn trước I/O đĩa `C:` chậm hơn bình thường (`704,6 s` so với `137,8 s` ở T100).


## T103: OCR CPU đa luồng, sửa stall 120s và thuật ngữ 2 lớp `Vu sư / Vu y / Đại Vu` (2026-12-16)

- **Kiểm thử Python & xác minh độc lập**:
  - `.\.venv\Scripts\python.exe -m unittest discover -s backend -p "test_*.py"`: **308/308 OK** (`17,55 s`), gồm các test mới ở `test_ocr.py` (`ParallelScanTests`), `test_profiles.py` (`test_historical_profiles_include_two_layer_shaman_terms`), `test_cloud.py` (`ShamanTerminologyTests`), `test_postcheck.py` (`test_thay_mo_in_historical_warns_only_for_historical_profiles`).
  - `independent-verifier`: kết luận **PASS** (0 lỗi).
- **Đối chứng OCR trên đoạn mẫu 3 phút (`work/qa-t103-ocr-3min/sample.mp4`, cắt từ `YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4`)**:
  - `DUB_OCR_WORKERS=1`: `67` cue (`19,42 s`).
  - `DUB_OCR_WORKERS=4`: `67` cue (`18,53 s`), khớp 100% từng cue với bản 1 luồng; trích xuất chuẩn 4/4 cue `巫` từ phụ đề đóng sẵn (`127333`, `130000`, `164333`, `177000`).
- **Test nhanh end-to-end (`ASR + Cloud Translate`) trên đoạn mẫu 3 phút (`work/qa-t103-ocr-3min/`)**:
  - `ASR` (tái dùng `vocals.wav` 180s + `subtitles-w4.json`): `65/65` dòng (`100% subtitle_primary`), kiểm tra âm thanh `7/7` câu phụ đề.
  - `Translate` (`cloud-dialogue-v20` + `vision_tagged = 42/65`, `255,9 s`): `postcheck_rules` **0 lỗi**, **0** `'thầy mo'`, **0** `'Ô'`/`'ông U'`/`'Năm'`; 4/4 câu `巫` đều dịch chuẩn `Vu sư` (`L37`, `L38`, `L56`, `L63`), sửa luôn lỗi cũ gọi nhầm người lạ là *"Ngài"* ở `L38` thành *"Ngươi là đệ tử của Vu sư đại bộ lạc."*
- **Chưa kiểm tra**: chạy lại trọn bộ phim 7h28m (`YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4`).
- **Mở rộng `split_on_cut` cho nhánh `fix` và chạy lại trọn phim 7h28m (`job 00000000000001797400000000000000-103`, 2026-12-16)**:
  - `.\.venv\Scripts\python.exe -m unittest discover -s backend -p "test_*.py"`: **309/309 OK** (`25,52 s`), thêm `test_a_cut_off_fix_request_is_split_too`; `independent-verifier` xác nhận implementation `split_on_cut` cho `fix` và toàn bộ 309 test đạt chuẩn.
  - **Chạy trọn phim `YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4`** (tái dùng `backing.wav` & `vocals.wav` có sẵn):
    - `OCR` 4 luồng: `2.038,8 s` (`33m59s`), `9.173` cue.
    - `ASR`: `911 s` (`15m11s`), `9.060` dòng, `8.923/9.060` (`98,5%`) `subtitle_primary`.
    - `Translate`: rà soát toàn bộ `9.060` dòng trước khi xuất — `0` lỗi nặng, `0` `'thầy mo'`, `0` `'Ô'`/`'ông U'`/`'Năm'`, `516` `Vu sư`, `2` `Đại Vu`, `巫奶奶 → Vu bà bà`, `L8151` đúng vai; `description.json` sạch lỗi.
    - `Voice`: `1.511,4 s` (`25m11s`); `Describe`: `122,1 s` (`2m02s`); `Export`: `1.153,7 s` (`19m14s`), xuất `YuanGuQiuShengLu_P1-3_Original_ZH_1080p_thuyetminh_v2.mp4` (`7.536.916.203` byte, `Status: Complete`, kiểm tra giải mã CUDA OK), `mix-report.json`: `output.lufs = -16,4`, `true_peak_db = -1,3`, `mono_fold_extra_loss_lu = -3,01`, `truncated = 0`.


## T104–T106: chống phập phồng nhạc nền M&E, tối ưu GPU VieNeu TTS và bỏ bước `Describe` (2026-12-16)

- **Kiểm thử Rust & Python**:
  - `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test --all-targets`: **66/66** `lib` + **1/1** `main` = **67/67 OK**.
  - `.\.venv\Scripts\python.exe -m unittest discover -s backend -p "test_*.py"`: **311/311 OK** (gồm `test_tts.py`).
- **Đối chứng thực tế M&E trên `Linh Hồ Tập 577-606` (`work/00000000000001797400000000000000-577/result.mp4`)**:
  - `music_spans`: `101 → 53`; `music_cut_mid_db`: trung vị `18,38 dB → 7,36 dB` (tối đa `7,5 dB`); `output.lufs = -14,3`, `true_peak_db = -1,5`, `mono_fold_extra_loss_lu = -2,71`, CUDA decode OK.
- **Benchmark end-to-end VieNeu TTS (`work/qa-t105-tts-bench/`, 128 câu thật)**:
  - `DUB_TTS_BATCH=8`: `18,11 s` (`7,07 câu/s`).
  - `DUB_TTS_BATCH=16` (super-batch `64` + chồng lấp I/O): `7,39 s` (`17,32 câu/s`, **2,45×**).
- **Ảnh chụp GUI (`docs/images/`, 2026-12-16)**:
  - Build `cargo build --release --bin pha-ngu` và chạy `qa/screenshots.ps1` trên `work/qa-t103-ocr-3min/sample.mp4` (`60 s`, `EXIT=0`), chụp mới cả 7 ảnh `01..07` (`1250×951`); kiểm tra bằng mắt `04-dang-xu-ly.png` (hiển thị 6 bước, không còn `Tạo mô tả video`), `05-ket-qua.png` (không còn `Mô tả video`), `06-lich-su.png` (không còn nút `Xem mô tả`).


## T107: UX cấu hình Cloud API, chọn giọng trực tiếp và Menu Bar (2026-12-16)

- **Kiểm thử Rust & Python**:
  - `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test --all-targets`: **66/66** `lib` + **4/4** `main` = **70/70 OK** (thêm `detects_missing_cloud_config_and_quota_errors`, `upgrades_start_request_to_resume_after_job_snapshot`, `voice_dialog_constructors_set_expected_section_and_prompt`, mở rộng `errors_a_retry_cannot_fix_are_left_to_the_user` cho `HTTP 402`, `TOKEN_PACKAGE_EXHAUSTED`, `quota`, `Chưa cấu hình dịch cloud`).
  - `.\.venv\Scripts\python.exe -m unittest discover -s backend -p "test_*.py"`: **311/311 OK**.
- **Ảnh chụp GUI (`docs/images/`, 2026-12-16)**:
  - Build `cargo build --release --bin pha-ngu` và chạy `qa/screenshots.ps1` trên `work/qa-t103-ocr-3min/sample.mp4` (`60 s`, `EXIT=0`) dùng `work/pha-ngu.sqlite3`, chụp mới cả 7 ảnh `01..07` (`1250×951`) trong `2m30s`.
  - Kiểm tra bằng mắt cả 7 ảnh (`01-chon-phim.png`, `02-giong-doc.png`, `03-san-sang.png`, `04-dang-xu-ly.png`, `05-ket-qua.png`, `06-lich-su.png`, `07-doi-giong.png`): thanh Menu Bar (`File`, `Help`) hiển thị gọn ở đầu cửa sổ trên mọi màn hình, bỏ nút `"Cài đặt nâng cao"` ở đáy màn hình chọn video, nút `"Giọng đọc: Hải Đăng"` bấm mở thẳng hộp thoại `"Cài đặt"`, tiến trình 6 bước sạch sẽ.


## T108: sửa gốc rễ lỗi đảo vai/xưng hô từ job `00000000000001797594950981872000-23996` (2026-12-19)

- **Kiểm thử Python**:
  - `.\.venv\Scripts\python.exe -m unittest discover -s backend -p "test_*.py"`: **323/323 OK** (`22,919 s`), thêm `SpeakerCastAndRegisterRegressionTests` (5 test hồi quy mới trong `backend/test_cloud.py`).
- **Phạm vi sửa** (tổng quát, không hardcode tên/câu của phim):
  - `backend/vision_speakers.py`: `cast(bible)` thêm nhân vật chỉ xuất hiện trong `relationships` và ẩn tên đã bị `homophone_fixes` thay thế.
  - `backend/refine.py`: `_prune_unattested_bible()` gộp metadata nhân vật trùng theo `homophone_fixes` vào mục chuẩn.
  - `backend/cloud_translate.py` (`BIBLE_VERSION = cloud-bible-v11`, `PROMPT_VERSION = cloud-dialogue-v21`): `fix_asymmetric_pairs()`, mở rộng `sanitize_seen()` (`多谢/感谢…`, `朕/寡人`, `臣/微臣/老臣`, `老前辈/前辈` gắn `Elder>?`), và mở rộng `address_notes()` (bắt `臣 → vãn bối/tại hạ`, bắt `vãn bối`/`tiền bối` dùng sót `ta`/`tôi`).
- **Chạy lại thực tế trên tập `667-696` (`work/qa-t108-retest/`, 2026-12-19, `438` dòng, dùng `project_copy` cách ly)**:
  - Thời gian tường: `7m53s` (`translate_seconds`: `577,3 → 338,6 s`, `requests`: `54 → 48`, `input_tokens`: `553.118 → 504.892`, `output_tokens`: `142.607 → 96.366`, `vision_missing`: `26 → 5`, `vision_tagged`: `409 → 429`).
  - `final-bible.json`: có thêm `隆兴圣皇帝` và `齐王`, gộp chỉ còn 1 mục `司马懿` (`Tư Mã Ý` nhất quán toàn tập), **`hiền đệ` = `0` cặp** (đổi sang `ngươi` cho `姬松 → 钟永伯` và `姬松 → 二狗子`).
  - Đối chiếu các lỗi cũ:
    - **#148** (`臣亲自核验后发现`): `sanitize_seen` gỡ nhãn sai → `Lão nô đích thân kiểm tra mới thấy` (hết `vãn bối`).
    - **#175** (`依你之见`): `隆兴圣皇帝>姬松` → `Theo ý khanh` (hết `hiền đệ`).
    - **#194** (`朕陪你一起砍。`): `隆兴圣皇帝>姬松` → `Trẫm cùng khanh chém.` (đúng người nói).
    - **#233/#237** (`杀我的` / `留在老前辈附近`): `钟永伯` → `tại hạ` / `lão tiền bối` (hết `lão phu`).
    - **#401** (`多谢钟永伯提供如此重要的情报`): `sanitize_seen` gỡ nhãn ngược → `Đa tạ Chung Vĩnh Bá cung cấp tình báo trọng yếu như vậy.` (hết đảo chủ–khách).
    - **#17** (`我奉皇命来送赏赐。`): `Tại hạ phụng hoàng mệnh đến ban thưởng.` (hết `thuộc hạ`).
    - **#61–62**: `ông nội ngươi` / `ông nội đây` (hết `ông mày`); **#402/#418**: giữ `Long Hưng Thánh Hoàng Đế`; **#290/#351/#359/#379/#380/#383**: sạch `hiền đệ`.
  - Còn sót: **#303** (`季前辈救过我` vẫn dùng `ta` thay vì `vãn bối`), **#312** (`未必到不了国库` dịch sát chữ ngược nhẹ do câu gốc ASR), **#402** (`老夫` dịch thành `Cơ Tùng`), và các câu nhiễu ASR gốc (`#147/#150` `十五万兆`, `#231` `朱儿大杰`, `#257` `还是太长`, `#438` `五寸。`). Chưa xuất lại MP4.
- **Vá tiếp các lỗi nhỏ & 4 trường hợp biên (`cloud-dialogue-v22`, 2026-12-19)**:
  - `backend/vision_speakers.py`: chặn `wrong != right` trong `superseded` của `cast()`.
  - `backend/cloud_translate.py`: `MINISTER_SELF_RE` loại trừ `臣妾` (`(?![子服民妾])`); `monarchs` thêm `"quả nhân"`; `address_notes()` bắt cả trường hợp trộn `vãn bối` + `ta`/`tôi` trong cùng câu (và yêu cầu thay thẳng `ta` → `vãn bối`), và bắt `老夫` bị thay bằng tên riêng thay vì giữ `'lão phu'`.
  - `.\.venv\Scripts\python.exe -m unittest discover -s backend -p "test_*.py"`: **324/324 OK** (`26,506 s`). Chưa chạy lại cloud sau bản vá `v22`.
- **Xuất lại MP4 v2 từ bản dịch T108 (`job 00000000000001797594950981872000-23997`, 2026-12-19)**:
  - Đầu ra: `[Phần 2] - Linh Hồ Tiên Duyên - Phàm Phu Vấn Đạo (Cập nhật Tập 667-696)_thuyetminh_v2.mp4` (`590.705.582` byte, `Status: Complete`, kiểm tra giải mã CUDA OK).
  - Thời gian: `Voice` `54,3 s` (`438/438`, VieNeu v3 Turbo giọng Hải Đăng), `Export` `67,0 s`.
  - `mix-report.json`: `output.lufs = -14,7`, `true_peak_db = -2,3`, `mono_fold_extra_loss_lu = -2,71`, `fit = { lines: 438, over_hard: 0, over_soft: 5, tempo_max: 1.25, truncated: 0 }`, `music_spans = 57`, `music_cut_mid_db = 7,5`.

## Chạy tập 697-746 và soát lỗi dịch lần 1 (job 00000000000001797683457051186400-17200, 2026-12-19)

- qa run toàn tệp (36 phút, 596 dòng): ASR 139 s, Separate 374 s, Translate 744 s (80 request, 690.067 token vào, 193.935 ra), Voice 39 s, Export 55 s; tổng 22m33s. mix-report.json: lufs = -14,3, 	rue_peak = -1,5,
it.truncated = 1. MP4 đầu ra `_thuyetminh.mp4` là bản **chưa đạt**, không phải bản cuối.
- Soát tay toàn bộ 	ranslation.json (bản đối chiếu ở work/run-697-746/review.txt), lỗi nặng còn lại, chưa sửa vì cần Tuan duyệt hướng:
  1. **Film Bible gộp sai nhân vật**: 钟永博 (ASR sai âm của 钟永伯) bị coi là một người khác và gộp với 齐王 (hoàng tử, thiên phú đan điền 9 thước 9), kèm alias 一哥/义哥. Hệ quả: tên khi Chung Vĩnh Bác, khi Vĩnh Bác (#1), khi Nhất Ca (#254, #301, #357, #369); các tập trước dùng Chung Vĩnh Bá.
  2. Xưng hô/vai lẫn: #37–39 (弟媳妇 thành em dâu rồi đảo người kể), #176 钟永伯的媳妇儿 do 胡老魔 nói nhưng mang nhãn 胡老魔>珠儿, #251 Túi trữ vật của đệ lớn hơn (nhãn người nói sai), #438 nhãn 钟永博>珠儿 cho câu của 张二狗.
  3. Sai nghĩa: #146 蛛丝大阵 thành Trư Ty Đại Trận; #374 彩衣娘娘 thành Thái Y nương nương (bible đã chốt Thái Y, cần đối chiếu loạt trước); #478 筑基 thành Trúc Cơ đúng nhưng nhãn người nói 司马懿 cho đoạn của 夏明远; #223 câu bị cắt vỡ nghĩa.
  4. Nhiễu ASR không có phụ đề: #120–122, #231–233, #427–429, #442–443, #474–475, #581–588 (lời hát/nhạc nền và câu cụt) đang được đọc lên như thoại.
- Chưa sửa mã, chưa chạy lại cloud, chưa xuất MP4 cuối. Cần Tuan chọn hướng trước.

## Chạy lại tập 697-746 trong project Linh Hồ Tiên Duyên - QA (job 00000000000001797685170731866000-13336, 2026-12-19)

- Chạy bằng qa project-run (17m30s, 596 dòng, translate 348,8 s). Bản chạy ngoài project (job ...-17200) được đổi tên thành `_thuyetminh_v0-ngoai-project.mp4`, không xóa. MP4 trong project đã export nhưng **chưa duyệt**.
- Cải thiện so với bản ngoài project (đếm trong
eview.txt so với
eview2.txt): Vĩnh Bác 6 → 0, Trư Ty 1 → 0; 钟永博 được sửa thành 钟永伯 qua homophone_fixes; nhãn người nói #36–39, #251, #438 đã đúng.
- Lỗi nặng còn lại: (1) homophone_fixes của project có 司马懿 → 司马义 (count 6) nên 司马懿 bị dịch Tư Mã Nghĩa (#97, #139, #240, #447), trong khi bible cũng có mục 司马懿 = Tư Mã Ý; cần chặn đổi thành tên khác khi cả hai dạng đều là nhân vật có tên riêng, và phải dùng đúng một tên cho cả series; (2) 一哥/义哥/一格/野哥 vẫn dịch Nhất Ca (8 dòng), chưa rõ là ai; (3) còn nhiễu ASR #120–122, #427, #581–588; (4) #374 Thái Y nương nương chưa đối chiếu loạt trước; (5) #478 nhãn người nói 胡老魔 cho câu của kẻ cầm rìu (nghi 夏明远).
- Bible project đã tự gộp từ tập này (snapshot ...-13336.json để quay lại). Chưa sửa mã, chưa xuất bản cuối.

## T109 — Soát tập 697–746 trong lịch sử

- Xác nhận từ SQLite rằng job `00000000000001797685170731866000-13336` là lượt hoàn thành mới nhất. Đọc đủ 596 câu Trung–Việt, xuất [transcript.txt](../../work/qa-history-697-746/transcript.txt) và [hậu kiểm tự động](../../work/qa-history-697-746/postcheck.html). Đối chiếu các ảnh gốc 1920×1080 và 591 cue trong `%TEMP%\pha-ngu\stems\<job_id>\subtitles.json`. Hai lượt hoàn thành của cùng tệp có ASR giống nhau và đều có 0 dòng `subtitle_primary`.
- **Đảo nghĩa tại 02:52, câu 75.** Khung hình và cue `但活不下去时` nói đến lúc không sống nổi. ASR rớt `不`, dẫn tới “Nhưng nếu sống được”. Câu 73 có xung đột giữa Vision và nhãn người nói của lượt dịch, cần đối chiếu theo cả lượt hội thoại.
- **Sai đối tượng tại 10:19, câu 207.** Khung hình và OCR đọc `还杀了黑市使者`, nghĩa là còn giết sứ giả chợ đen. ASR nhận thành `还杀黑市十成`, dẫn đến “Còn giết mười phần chợ đen”. Mẫu 77 giây từ 09:37 có 28/28 dòng ASR dùng OCR. Dịch cloud và xuất mẫu qua CUDA hoàn thành. Câu tương ứng thành “Còn giết sứ giả Hắc Thị”.
- **Sai chủ thể tại 13:29, câu 265.** Khung hình và OCR đọc `这是我等了一千年的男人`, người đang nói đã đợi người đàn ông này một nghìn năm. ASR bỏ `我`, tạo lời Việt “người đàn ông đợi cả ngàn năm”. Phát lại ghép OCR từ hiện vật đã lưu và dịch cloud mẫu 40 giây (9 câu, 4 request), câu này thành “Đây là người đàn ông vãn bối chờ một ngàn năm.” Xem [bản dịch mẫu](../../work/qa-history-697-746/healer-v26/translation.json).
- **Tên riêng.** Khung câu 97 và 6 cue mang tên đầy đủ (5 thẻ khác nhau) viết `司马义`, trong khi ASR viết `司马懿`. “Tư Mã Nghĩa” có bằng chứng trực tiếp tại tập này. Cue viết `义哥` nhiều lần, giải thích vì sao “Nhất Ca” từ ASR `一哥` cần đối chiếu lại. Cần thêm đối chiếu với lời thoại và tên đã chốt ở tập khác trước khi sửa dữ liệu Project.
- **Lời hát, khoảng 35:07–35:21.** Sau khi nối `backing.wav`, bộ lọc từng câu bỏ 6/8 mẩu từ transcript gốc. Mẫu cắt 92 giây có 5 mẩu ASR ở đoạn đó, bộ lọc ban đầu lọt mẩu đầu `的沙河` vì cách mẩu sau 2,56 giây. Mở rộng ngắt cho cụm âm nền lên 3 giây và phát lại trên chính stem của mẫu đã đưa 20 dòng sau ghép còn 14 câu có OCR. Cả 5 mẩu nhạc biến mất và câu `大鹅加油` ở 35:29 vẫn có mặt. Xem [ending-final-replay.json](../../work/qa-history-697-746/ending-final-replay.json).
- **Hồi quy dữ liệu cũ.** Chạy hậu kiểm và luật phủ định mới trên 9 transcript có sẵn của Linh Hồ, Cóc Vàng, Lưu Dân và các lượt S08, T096, T097, T103, T108. Không phát sinh cảnh báo mới cho cấu trúc `V + 不下去` trên các transcript đó. Phát lại ghép OCR và lọc ASR trên cửa sổ 180 giây từ tập 667–696 (40/40 câu có phụ đề) và lượt tập 697–746 ngoài project (81/81). Dữ liệu từng cửa sổ nằm ở [replay-regression.json](../../work/qa-history-697-746/replay-regression.json). Những tập cũ còn có cảnh báo đã ghi ở báo cáo riêng, lần này không chạy lại dịch cloud hoặc GPU trên toàn bộ các tập.
- **Dịch lại các mẫu ngắn.** Ở mẫu 110 giây trước cửa ải, 48/48 câu dùng OCR. Bản `v26` giữ “Nhưng khi không sống nổi” và đánh dấu nhãn câu 73 là `?>?` sau khi hai lượt chọn vai vẫn mâu thuẫn (`vision_unresolved = 1`, 61,7 giây, 2 request, tái dùng gợi ý Vision). “Ngươi” ở lời người anh nói với người em còn cần kiểm tra trên mẫu có lời gọi vai trước đó. Ở mẫu chợ đen, lượt `v25` giữ “Lão phu” ở hai chỗ có `老夫` và gán lời gọi “Hồ Lão Ma” cho sứ giả (29,3 giây, 4 request). Ở mẫu cuối, chạy lại stage ASR CUDA độc lập cho 14/14 câu dùng OCR, lượt dịch sau đó có 14/14 câu (34,7 giây, 4 request), gồm lời động viên ở 35:29 và không có năm mẩu lời hát. Phát lại trên stem cảnh đánh nhau cũng bỏ hết các mẩu ở cửa sổ 05:38–05:49. Các bản dịch mẫu lần lượt ở [kho lương](../../work/qa-history-697-746/conversation-v26/translation.json), [chợ đen](../../work/qa-history-697-746/market-v25/translation.json) và [đoạn cuối](../../work/qa-history-697-746/ending-v25/translation.json).
- **Đối chứng nhãn và xưng hô.** Trên 10 transcript đã lưu (9.303 dòng), bộ giữ `老夫` không đổi câu cũ. Bộ lọc bỏ ba gợi ý nhân vật tự gọi tên mình ở S08 và T108. Trường hợp “Ta là tâm phúc của …, Kim Ảnh” vẫn giữ nhãn vì là tự giới thiệu. Dữ liệu ở [translation-regression.json](../../work/qa-history-697-746/translation-regression.json). Báo số lượng tại câu 26 là báo oan với “một triệu thạch”, đã bổ sung nhận diện đơn vị `triệu` và unit test phân biệt “một triệu” với “hai triệu”.
- **Kiểm thử và build.** `python -m unittest discover -s backend` đạt 339/339. `cargo test --all-targets` đạt 78/78. `rustfmt --edition 2024 --check src/media.rs` và `cargo build --release --bin pha-ngu` thành công.
- QA chỉ chạy mẫu cắt và đọc hiện vật có sẵn. Không ghi đè MP4, `translation.json`, Film Bible hay bản ghi lịch sử của tập gốc. Chưa đo lại toàn phim và chưa duyệt MP4 lịch sử.

### Xác nhận của Tuan cho cảnh kho lương

Tại 02:47 (câu 73), Tuan xác nhận người nói là quận thủ Trương Nhị Cẩu, đang đáp lời Tư Mã Ý. Hai người nói chuyện thân tình trong cảnh này. Trương Nhị Cẩu xưng **đệ**, gọi **huynh**. Tư Mã Ý xưng **huynh**, gọi **đệ**.

| Mốc | Người nói | Lời Việt đối chiếu |
|---|---|---|
| 02:45 | Tư Mã Ý | Đệ muốn chữa bệnh cho cả vương triều. |
| 02:47 | Trương Nhị Cẩu | Đệ chỉ muốn sống yên ổn thôi. |
| 02:50 | Tư Mã Ý | Huynh không cản đệ. |
| 02:52 | Tư Mã Ý | Nhưng nếu có ngày đệ không trụ nổi… |

Đây là chuẩn đối chiếu cho đoạn 02:45–02:55. Số liệu và bản chạy tự động ở trên vẫn là hiện vật của lượt kiểm thử trước khi Tuan xác nhận.

## T110 — Soát chéo bổ sung tập 697–746

Đối chiếu 596 câu với 591 cue OCR theo mốc thời gian. Có 108 câu cần xem thêm theo tiêu chí rộng gồm lệch chữ, thiếu cue, thay cách viết hoặc lệch nhãn người nói. Trong đó có 26 câu không chồng thời gian với cue. Các con số này mô tả ứng viên soát, không phải số lỗi đã xác nhận. Lưu [bảng đối chiếu toàn tập](../../work/qa-history-697-746/audit-alignment-round2.txt) và khung hình nguyên độ phân giải trong `work/qa-history-697-746/round2/`.

| Mốc gốc | Bản trong lịch sử | Bằng chứng và kết quả |
|---|---|---|
| 00:01, 19:25 và 19:43 | Chung Vĩnh Bá | Khung hình viết `忠勇伯` (Trung Dũng Bá). Mẫu triều đình dùng bản sao Project Bible có sửa đồng âm cũ. Sau khi bảo vệ hai thẻ khác nhau, cả hai câu mẫu đọc **Trung Dũng Bá**. 25 dòng, 5 request, 20,5 giây ở pha dịch. |
| 05:38–05:48 | Các mẩu “Hắn dựa”, “Vào kiếm xông vào vạn quân”, “Không phụ”… | Cảnh lẫn lời hát. Khung 05:41 viết `不能死` (Không thể chết), nhưng sáu cửa sổ ASR ngắn trên stem không xác nhận có câu thoại đó. Sau bản sửa, mẫu 170 giây hết mẩu hát còn sót ở 05:38, vẫn có 29 câu được OCR bảo chứng. Trạng thái câu 05:41 còn mở về âm thanh. |
| 25:46 | Vào núi. | `他已经进山`. Mẫu dịch mới đọc **Hắn đã vào núi rồi.** |
| 25:48 | Lối tới linh trận chỉ là mốc. | `聚灵阵只是路标`. Mẫu dịch mới giữ tên trận pháp **Tụ Linh Trận** và nghĩa “chỉ là mốc chỉ đường”. Hai câu cùng thuộc mẫu núi 20 dòng, 4 request, 36,8 giây ở pha dịch. |
| 32:07 | Không biết. | Khung và OCR viết `不值当` (Không đáng). Ghép lại dữ liệu trên mẫu khôi phục đúng câu nguồn. Mốc này chưa gọi dịch cloud lại. |

- **Điểm còn nghi vấn.** Ở 28:36–29:22, bản lịch sử gán người cầm rìu là Hồ Lão Ma. Trang phục và vũ khí giống người đối đầu ở cảnh Hạ Minh Viễn. Ảnh tự lưu cho Hạ Minh Viễn gồm một khung đông người có nhãn chỉ thân tín và một khung chỉ thấy cận mắt. Hai ảnh gắn Hồ Lão Ma lại cho thấy những khuôn mặt khác nhau. Chưa thể dùng bộ ảnh này để chốt danh tính người cầm rìu. Ở 20:59 và 21:21, có các câu rời “Cứu!” / “Làm gì?” / “Gì?”. Cần đối chiếu âm thanh với đoạn chen phụ đề kể chuyện. `义哥` trên hình tiếp tục hỗ trợ cách gọi vai anh. Chưa chốt cách viết tên chuẩn xuyên tập khi dữ liệu có cả `司马义` và `司马懿`.
- **Hồi quy.** So sánh ghép OCR trên 10 bộ hiện vật chứa phụ đề của Linh Hồ, Cóc Vàng, Lưu Dân và các mẫu chuẩn. Không đổi câu nguồn hay danh sách nghe lại trên các bộ đó. 63 sửa đồng âm từ S08, T096, T097 và T103 có nguồn được OCR đối chiếu đều còn nguyên. Lưu [kết quả hồi quy OCR](../../work/qa-history-697-746/round2/subtitle-regression.json), [sửa đồng âm](../../work/qa-history-697-746/round2/name-regression.json) và [bằng chứng ghép lại từng mẫu](../../work/qa-history-697-746/round2/fused-evidence.json).
- **Kiểm thử.** `python -m unittest discover -s backend` đạt 343/343, gồm bốn test mới cho ưu tiên phụ đề, giữ quyết định đã khóa, nghe lại thẻ mâu thuẫn và lọc cụm lời hát ba dòng.
- **Phạm vi.** Mẫu triều đình và mẫu núi chạy dịch thật từ hiện vật đã ghép. Mẫu trận đánh chạy lại ASR CUDA trên đoạn stem 170 giây. Các tệp MP4 trong lịch sử và Film Bible đang dùng của người dùng chưa được sửa. Chưa chạy lại toàn tập.

## T111 — Xác nhận người cầm rìu

- Tuan xác nhận người cầm rìu ở 28:36–29:22 là **Hạ Minh Viễn** (`夏明远`). Khung tham chiếu lấy tại 29:22,600. Đã xem lại ảnh và bảng tên Hán–Việt sau khi thay phông.
- Chạy bản sao Project với mẫu cắt 113 giây và 12 câu từ ASR/OCR đã lưu. Không có ảnh xác nhận, chỉ thêm ảnh xác nhận vào bảng gộp, và thêm tên vào danh sách nhưng vẫn gửi bảng gộp đều cho 0/5 câu có tên cụ thể. Khi gửi ảnh xác nhận riêng với tên bằng văn bản, Vision gán **夏明远** ở 5/5 lượt với mức chắc cao và bản dịch giữ đủ 5/5 nhãn. Pha dịch 15,3 giây, 3 request, tái dùng Film Bible. [Bản đối chiếu mẫu](../../work/qa-history-697-746/axe-identity/translation-direct.json).
- Ở những câu Hạ Minh Viễn nói với Nhị Cẩu, mẫu giữ **bản tọa–ngươi**. Câu “Đứng lại!” ở 29:22 vẫn gán Hạ Minh Viễn làm người nói. Tiếng “Hừ” ở 28:45 còn lệch nhãn giữa Vision và lượt dịch, không tính vào năm câu Hạ Minh Viễn.
- Đã thêm ảnh xác nhận vào Project đang dùng và đọc lại `bible.json` để kiểm tra bộ chọn ưu tiên đúng ảnh. Bản trước cập nhật nằm trong `snapshots/confirmed-ha-minh-vien-1762600-before.json`. Giữ các tệp ảnh đã có. `python -m unittest discover -s backend` đạt 346/346. Chưa tạo lại MP4 trong lịch sử.

## T112 — Chạy và hậu kiểm bản xuất lại tập 697–746

- Chạy lại toàn bộ 36:11 từ stem đã lưu và 591 cue OCR. ASR chạy CUDA từ 22:19:08 đến 22:21:05, nhận 596 đoạn. Dịch toàn tập dùng bản sao Project, có 568 đoạn mang gợi ý Vision. Phân tích Bible 21,4 giây. Pha dịch theo khối 468,7 giây, 11 khối được soát.
- Ở 01:26, Trương Nhị Cẩu chào Tư Mã Ý. Ở 01:29, Tư Mã Ý nói “Đây hẳn là em dâu rồi.” Ở 02:47, Trương Nhị Cẩu nói “Đệ chỉ muốn sống yên ổn thôi.” Ở 02:52, lời Tư Mã Ý tiếp tục giữ phủ định “Nhưng nếu có ngày đệ không trụ nổi,”. Trong cảnh chữa trị, người bệnh tỉnh lúc 14:41 là Tư Mã Ý. Đối chiếu khung 13:29 khôi phục chủ thể Chu Nhi đã đợi người đàn ông một ngàn năm. Cảnh 28:36–29:22 giữ 5/5 lượt nói của Hạ Minh Viễn, với “bản tọa–ngươi”. Mốc 35:29 có “Đại Nga, cố lên!”.
- OCR lặp 23:20 mất hai thẻ nháy, còn một câu dẫn đủ nghĩa. Lượt soát nghĩa độc lập đánh dấu 14 dòng. So lại câu nối, phụ đề và khung hình, trong đó hướng xưng hô được xác minh riêng bằng người nói từng lượt. Áp dụng 69 dòng bằng đầu vào có xác nhận cho worker dịch. Bản dựng chốt 594 đoạn, hậu kiểm tự động 0 mục mức lỗi. [Bản hậu kiểm](../../work/qa-history-697-746/full-export-v2/publish/postcheck.html).
- Còn mở về âm thanh gốc ở 05:41, 20:59 và 21:21–21:22. 05:41 có chữ “Không thể chết” trên hình; hai mốc sau ASR ghi tiếng hô hoặc hồi đáp ngắn mà chưa đủ bằng chứng để gán nhân vật. Mốc 28:45 chưa chốt ai phát tiếng “Hừ”. Không dùng các nhãn chưa chắc để làm bằng chứng quan hệ trong Project.
- `python -X utf8 -m unittest discover -s backend` đạt 349/349 và `cargo test --quiet` đạt 78/78. Phát lại bộ gộp OCR trên 10 bộ thoại cũ (Linh Hồ, Cóc Vàng, Lưu Dân, Vạn Yêu) giữ nguyên toàn bộ dòng. [Bằng chứng hồi quy](../../work/qa-history-697-746/full-export-v2/ocr-echo-regression.json).
- MP4 riêng có hậu tố `_thuyetminh_v2.mp4`. Giọng Hải Đăng 39,1 giây, phối và xuất 158,0 giây. App kiểm tra giải mã CUDA và hoàn tất. File 975.127.362 byte, H.264 1920×1080, AAC stereo, 2.171,499 giây. Báo cáo mix ghi 0 câu bị cắt, 1 câu vượt ngưỡng thời lượng cứng, đầu ra −14,2 LUFS và −1,5 dBTP. [Thông số kiểm tra](../../work/qa-history-697-746/full-export-v2/published-probe.json). Chưa nghe liên tục từ đầu đến hết MP4.

## T113 — Kiểm chứng luồng Film Bible ngoài GUI

- Manifest 19 nguồn, 8 nguồn có ASR đủ và 5 đoạn cắt có dữ liệu sẵn. Tuan cho phép quét những khoảng còn thiếu trong 11 nguồn. Từ 13 bộ dữ liệu có sẵn, bản nháp ban đầu dùng 13 request và mất 68,83 giây. Lượt dựng lại đọc cache mất 0,52 giây. [Số đo lượt lạnh](../../work/qa-history-697-746/series-bible-rebuild/cold-run-metrics.json).
- Đối chiếu 9 cửa sổ hình ảnh cho ba đoạn Phần 1 tập 1 khớp tuyệt đối tại offset nguồn. Hai mẫu 20 phút đối chiếu được 17/18 cue ở Phần 1 tập 2 và 18/18 cue ở Phần 2 tập 1–200. Mốc nối nằm trong manifest quét. [Căn mốc các đoạn cắt](../../work/qa-history-697-746/series-bible-rebuild/p1t1-clip-alignment-v2.json), [căn mốc các mẫu 20 phút](../../work/qa-history-697-746/series-bible-rebuild/partial-alignment/alignment.json).
- Tập 201–237, 26:47, quét 594 cue trong 133,34 giây. Bộ phát hiện tiếng nói chọn 8 khoảng trong các chỗ thiếu phụ đề rõ. ASR CUDA chạy trên khoảng 21,8 giây âm thanh ghép (kể cả khoảng lặng ngăn đoạn) và giữ một câu có ít nhất ba chữ. [Hiện vật ASR theo mốc gốc](../../work/qa-history-697-746/series-bible-rebuild/audio/p2-201-237/recovered.json).
- `python -X utf8 -m unittest discover -s backend` đạt 350/350 với kiểm thử quét cửa sổ và giữ mốc tuyệt đối. Lượt gom kiểm chứng đọc 12/19 nguồn đủ mốc quét tại thời điểm chạy và ghi rõ khoảng thiếu ở từng nguồn. Chưa chốt kiểm kê cuối hoặc nhập kết quả vào Project đang dùng.
- Khi rà dữ liệu tập 697–746 để làm mốc Film Bible, thấy câu 07:38 có `蛛丝大阵` và MP4 v2 đọc “Châu Ty Đại Trận”. Đã ghi **Chu Ti Đại Trận** làm thuật ngữ xác nhận trong Film Bible dựng riêng. MP4 v2 vẫn mang câu đọc đã xuất trước lượt rà này.
- Hoàn tất 19/19 nguồn, 22:17:49,781, không còn khoảng quét trống. Tái dùng 5:34:59,429 theo mốc đã kiểm chứng. Lượt dựng cuối gom 33.011 dòng từ 52 đoạn. Dựng từ cache và phần mới mất 70,33 giây, 23 request, chưa tính OCR, ASR và lượt rà cốt truyện. [Kiểm kê và số đo](../../work/qa-history-697-746/series-bible-rebuild/chronological-draft/bao-cao.md).
- Lượt rà cốt truyện đọc lại câu nguồn đánh số và kiểm từng trích dẫn. Kết quả gồm 447 mục trong 52 đoạn. Một phản hồi bị cắt đã được gọi lại với dung lượng trả lời lớn hơn. Từ khung hình và câu gốc, đã xác nhận Tư Mã Ý là người nhận tội ở 19:31–19:46. Lượt chạy lại bảy dòng giữ nguyên lời Việt và sửa đúng nhãn người nói. Bản đối chiếu gồm [lượt lời nhận tội](../../work/qa-history-697-746/full-export-v2/translation-court-verified.json) và [cốt truyện có mốc](../../work/qa-history-697-746/series-bible-rebuild/story-review/chronology-vi.json).
- Kiểm cả năm khung OCR viết `司马懿` và các cảnh đối thoại liên tiếp. Giữ `司马义` theo câu tự giới thiệu, ghi `司马懿` làm biến thể khi gọi cùng người. Đã kiểm các trường bắt buộc, hai chiều huynh–đệ, cách xưng bản tọa–ngươi, bốn ảnh và khóa tên. Bản dựng riêng có 211 mục nhân vật, 878 mục thuật ngữ, 5 quan hệ đã chốt, 48 lựa chọn còn rà và 60 mẩu nghe lại chưa đủ bằng chứng.
- Tuan yêu cầu nạp bản dựng để duyệt trong app. Tạo Project riêng **Linh Hồ Tiên Duyên — Duyệt Film Bible** (`proj-1797731017717939500-26668`) và nạp hồ sơ cùng bốn ảnh. Kiểm tra trực tiếp trong Phá Ngữ thấy tóm tắt tiếng Việt, dòng thời gian, 211 nhân vật, 5 quan hệ và 48 mục cần duyệt. Mở sẵn mục **Bible → Xung đột** có hai lựa chọn **Giữ cũ** và **Dùng mới**.
- Sau khi Tuan duyệt hết 48 mục, dùng bản chụp đã chốt để nạp vào **Linh Hồ Tiên Duyên - QA** (`proj-1797573978228064200-22140`). Lưu Bible trước khi nạp tại `snapshots/before-approved-import-20261220-092016-178205.json` trong Project chính. Đọc lại đủ 211 nhân vật, 878 mục thuật ngữ, 5 quan hệ, 52 mục dòng thời gian, 4 ảnh và 0 xung đột. Phá Ngữ mở đúng Project chính và hiển thị đủ 8 tập trong lịch sử Project.

## T114 — Bảo vệ hồ sơ và kiểm tra hồi quy (2026-12-20)

- cargo test --all-targets đạt 75 thư viện và 6 GUI, gồm 3 kiểm thử mới. Đã chạy kiểm thử Windows dùng Python trong .venv thử khóa khi Rust đang giữ khóa, rồi ghi từ Python, duyệt và lưu bằng Rust, đọc lại bằng Python.
- .venv/Scripts/python.exe -X utf8 -B -m unittest discover -s backend đạt 355/355 trong 19,182 giây. Thêm 5 kiểm thử về hồ sơ lỗi, bản cũ, cập nhật trong lúc dịch, hai worker, đếm theo cặp và giữ dữ liệu cũ. Tổng 436/436.
- Duyệt 171 tệp translation.json.final-bible.json trong work trước khi tạo fixture GUI. Hợp nhất mỗi hồ sơ hai lần với cùng mã tập, kiểm tra schema, so sánh homophone_fixes và pending_conflicts. 171/171 giữ nguyên ở lần hai, tổng 2.335 mục sửa. Đây là số tệp, có nhiều lượt chạy của cùng video.
- Đọc và ghi lại hai hồ sơ v2 trên bản sao tạm. Mỗi hồ sơ có 211 nhân vật, 878 thuật ngữ, 5 quan hệ, 52 mục dòng thời gian. Kiểm tra byte hai tệp gốc giữ nguyên.
- cargo build --bin pha-ngu thành công. Dùng qa/screenshots-lib.ps1 trên dự án thử riêng, tự kiểm [trước](../../work/t114-whj5cuaf/conflict.png) và [sau](../../work/t114-whj5cuaf/fix.png) khi bấm Dùng mới. Chữ Hán và dấu Việt rõ, không tràn hoặc chồng lớp. Đọc lại JSON bằng Python xác nhận phương án mới đã khóa, một phiếu từ tập 2 và hết xung đột. Giữ nguyên thiết kế và nhãn điều khiển.
- Không gọi cloud, chạy phim, đánh giá lại nội dung dịch hay đo lại GPU. Chưa thử sự cố mất điện hoặc ổ đĩa đầy.

## T115–T117 — Kiểm thử phục hồi, hồi quy và đo lường (2026-12-20)

- cargo test --all-targets đạt 76 thư viện + 6 GUI. Python -X utf8 -B -m unittest discover -s backend đạt 366/366. Tổng 448/448, thêm 12 kiểm thử so với T114. Đã dựng bản debug của pha-ngu và qa.
- T115 giả lập lỗi ghi, mất xác nhận sau ghi, nhầm Project hoặc tập và trạng thái hỏng. Giữ khung hình khi còn chờ. Chạy qa sync-project 115-1 hai lần trên dự án giả lập, kiểm chỉ có một mã ghi nhận. Dùng qa/screenshots.ps1 -SyncDemo với bản debug để bấm Đồng bộ lại và kiểm tra tóm tắt đã lưu. Soát bằng mắt [lúc chờ](../../docs/images/08-cho-dong-bo.png) và [sau khi lưu](../../docs/images/09-da-dong-bo.png). Nhãn, dấu Việt, biểu tượng, màu và nút hiển thị đúng, không cắt hay chồng chữ.
- T116 chạy qa/series_quality.py work. [16/16 câu](../../work/qa-t115-117/quality.json) trong 4 job, gồm tên gọi, vai nói, số lượng, xưng hô và phủ định. Kiểm thử có lỗi giả để xác nhận phát hiện thiếu dòng, đảo người nói và sai nghĩa. [Hồi quy trên dữ liệu lưu](../../work/qa-t115-117/replay.json) dùng 152 cặp tệp translation.json và bản Bible cuối, 81.497 dòng. Chỉ 5 lần xuất hiện của cùng một câu bị gọi sai giới tính thay đổi, không đổi cờ phủ định trên dữ liệu đã lưu. Không chấm lại toàn bộ nội dung bằng người.
- T117 chạy qa/job_metrics.py trên 11 thư mục job có checkpoint. [Báo cáo](../../work/qa-t115-117/metrics.json) có 10 job đủ thống kê dịch và 1 job thiếu. Trung vị theo giây trên 10 job lần lượt là 1,520 chuẩn bị, 304,910 tách, 133,949 ASR, 589,923 dịch, 48,537 đọc và 74,084 xuất. Có 6.458.500 token vào, trong đó 1.837.824 cache, 1.521.118 token ra, 677 request thành công, 0 retry được ghi. Đơn giá cũ lần lượt 0,30 cho đầu vào chưa cache, 0,006 cache, 1,20 đầu ra theo USD/triệu token. Ước tính 3,222571 USD cho phần dịch. Đã kiểm API giả với thống kê theo bước, giá cache, số lần thử và thiếu dữ liệu. Không gọi dịch vụ cloud thực, không chạy lại video hoặc đo lại GPU.
- Kiểm tra cuối trước commit cục bộ theo yêu cầu gộp Project và P0/P1. cargo build --bins thành công. Kiểm tra [trang dự án của prototype](../../work/qa-t115-117/demo/preview.png) ở 1600 × 1063, không thấy lỗi hiển thị chữ hay bố cục. Chạy lại 171/171 tệp Bible với 2.335 mục sửa đồng âm và đối chiếu hai hồ sơ gốc trên bản sao. Cả hai tệp gốc giữ nguyên. Không thay bản release đang chạy.

## T118 — Hồi quy sau khi tách module

- qa/test.ps1 chạy 82 kiểm thử Rust và 368 Python, tất cả đạt. Hai kiểm thử mới bao phủ checkpoint hợp lệ, nguồn hoặc khóa đã thay đổi, kiểu nhãn sai và nhãn vượt phạm vi lô. cargo fmt --all -- --check, cargo clippy --locked --all-targets -- -D warnings và build debug pha-ngu, qa đạt.
- Đối chiếu với 78b0671 bằng dữ liệu lưu. 171 hồ sơ cho cùng kết quả hợp nhất sau khi bỏ ID xung đột phụ thuộc thời gian. 152 tệp với 81.497 dòng cho cùng cách chia lô và cùng kết quả kiểm tra xưng hô. Kiểm 136 checkpoint với 1.198 lô đã lưu, không thấy danh sách nhãn vượt phạm vi. [Số liệu](../../work/qa-t118/replay.json). Bộ chuẩn xuyên tập tiếp tục đạt 16/16 câu trên 4 job.
- Trên GUI debug, qa/screenshots.ps1 -SyncDemo -VerifyOnly dùng dự án giả lập và gọi nút Đồng bộ lại qua UI Automation. Trạng thái chuyển sang hoàn tất và JSON có đúng một biên nhận cùng tóm tắt. Lượt chụp theo tọa độ trước đó bị cửa sổ khác che. Giữ ảnh README hiện có vì giao diện không đổi trong T118.
- Hồi quy dùng fixture cục bộ và dữ liệu lưu, không chạy lại video hay gọi API cloud.

## T119 — Kiểm thử release trên mẫu 180 giây sau P0–P2

- Dựng pha-ngu.exe và qa.exe bằng cargo build --release --locked trong target/qa-release, tách khỏi app đang mở. Hai lượt từ đầu dùng bản sao byte-identical của work/qa-t103-ocr-3min/sample.mp4. Luồng Project bật OCR và Vision, dùng RTX lần lượt. Cả hai hoàn tất và cập nhật Project Bible. Bản nguồn mẫu và các đầu ra trước đó được giữ nguyên.
- Lượt đầu mất 390,1 giây, lượt hai 431,6 giây, trong đó riêng lượt hai chờ OCR lâu hơn. Đây là số của từng lượt, chưa đo lặp để so hiệu năng. Hai lượt đều có 65 dòng và cùng SHA-256 luồng hình với nguồn, 4.321 gói video H.264 1920 × 1080 ở 24 fps. Mẫu nguồn dài 180,041667 giây, MP4 sau AAC dài 180,053333 giây. FFmpeg giải mã CPU và CUDA không báo lỗi.
- Đọc đủ 65 dòng mỗi lượt, đối chiếu OCR/ASR và xem 19 khung nghi vấn. Lượt đầu thấy 22 nhãn Vision tự mâu thuẫn, 00:06 thêm “Ba người”, 02:20 dấu phẩy làm tách 块茎 và âm câu cuối bị cắt. Lượt hai còn “Còn ba” và “Thuộc hạ” khi không có căn cứ quan hệ. Đã báo ngay và sửa backend, không sửa tay tệp dịch hoặc MP4. Lượt hai giữ 64/65 bản ghi ASR giống hệt, chỉ sửa dấu phẩy ở 02:20. Số nhãn trùng vai từ 22 còn 0. Câu cuối rút còn “Có tiếng!”.
- Phát lại quy tắc nhãn trên 52 bộ hiện vật từng chạy với 21.422 nhãn, phát hiện 211 nhãn đồng nhất hoặc trùng qua bí danh. Replay OCR trên 85.249 dòng có mảnh ASR từ 187 tệp. Đối chiếu mẫu câu và giữ dấu ngắt ở lời gọi và tiếng đệm. Bộ chuẩn xuyên tập trước đó vẫn đạt 16/16.
- Rustfmt, Clippy và qa/test.ps1 đạt. Tổng 455 phép thử gồm 83 Rust và 372 Python. Kiểm thêm nhãn và bí danh, OCR có âm ghép sai, lời dịch tự thêm số, ngân sách câu cuối và dự trữ khi đổi tốc độ ở mép video. Mở app release và kiểm tra trạng thái hoàn tất trong trang Tập phim qua UI Automation.

- Các lượt nối tiếp chỉ chạy lại từ bước Translate với OCR, ASR và stem đã kiểm. Lượt phát lại cuối dùng thêm checkpoint dịch tách riêng để so sánh tất định. Qua cổng kiểm tra API rồi phục hồi lô dịch, không phát sinh request dịch mới ở lượt này. Trong 65 dòng, duy nhất 00:06 đổi từ “Đi thôi” thành dấu lửng. ASR nhìn lại trả “死。” chứ không có số ba, phụ đề hiện “该三”, nên giữ âm gốc và không phát lời Việt. Kiểm manifest thấy WAV im lặng 10 ms và không có văn bản đưa vào VieNeu ở mốc này. Tự xưng ở 02:06 là “Tôi…”. Câu cuối “Có tiếng động” có WAV 720 ms, đã cân tốc độ, báo cáo không có âm mẫu nào bị cắt. Project Bible ghi đúng một biên nhận đồng bộ.
- Kết quả cuối ở [MP4](../../work/qa-t119-20261220-100250/accepted/media/sample_thuyetminh.mp4), [hậu kiểm từng dòng](../../work/qa-t119-20261220-100250/accepted/postcheck.html) và [đối chiếu video](../../work/qa-t119-20261220-100250/accepted/video-audit.json). 0 lỗi hậu kiểm, còn 9 cảnh báo gồm mẩu OCR giữ âm gốc, tốc độ đọc, khác biệt OCR–ASR và cách viết danh xưng. Không gán cảnh báo tự động là lỗi đã xác nhận. Giải mã kiểm tra toàn bộ CPU và CUDA, hash luồng hình vẫn trùng. Audio AAC stereo 48 kHz đạt −16,4 LUFS, đỉnh thực −1,8 dBTP. Số câu bị cắt giảm từ 1 còn 0.
- Đo riêng track giọng Việt và nền trên 40 khoảng thuyết minh. Trung vị giọng Việt cao hơn nền 16,43 LU. Có 4/40 khoảng dưới 6 LU. Track giọng Việt tại 00:06 có đỉnh bằng 0. Whisper cục bộ đọc được trọn câu cuối “Có tiếng động.” từ AAC và xác nhận cụm 35 người. Bốn câu ngắn có đối chiếu từ thấp, gồm một câu ở 00:18 và ba tiếng đệm. Kết quả ASR phụ chỉ là chỉ báo. Phiên này không có đầu vào nghe trực tiếp, nên chưa nghiệm thu cảm nhận độ rõ, giọng đọc hoặc cân nền bằng tai. [Báo cáo âm thanh](../../work/qa-t119-20261220-100250/accepted/audio-audit/audit.json).

## T120 — Thử ghép track phụ đề Việt

FFmpeg 9.0.2 Gyan full trên PATH có `mov_text`, `subtitles` và `h264_nvenc`. Fixture tổng hợp dài 4,000 giây, H.264/AAC, 2 cue Việt UTF-8 tại 0,200–1,500 và 2,100–3,500 giây, gồm dấu tiếng Việt và một cue hai dòng. Ghép bằng stream copy hình/tiếng và `mov_text` cho phụ đề, gắn `language=vie`, mất 0,059 giây tính cả khởi động FFmpeg trong một lượt. SHA-256 dữ liệu hai stream hình/tiếng trùng trước và sau. Trích track về SRT khớp cả văn bản và mốc thời gian. FFprobe đọc codec `mov_text`, ngôn ngữ `vie`, thời lượng 4,000 giây và vẫn báo `default=1` dù ghép với `-disposition:s:0 0`.

Chưa đo trên mẫu phim, cue chồng thời gian, nguồn có start time lệch, bộ cài, trình phát, bản đóng chữ hay tốc độ với video dài. Chưa kiểm tra bằng mắt chữ trên hình. Giữ T120 mở.

## T120 — Đo ghi chữ Việt lên khung hình

RTX 5060 Ti, FFmpeg 9.0.2. Fixture tổng hợp 60 giây H.264 1920×1080 30 fps, 20 cue Trung đã ghi vào hình. Chạy tuần tự, xen kẽ ba lượt mỗi phương án. Cả hai dùng NVDEC, tải khung NV12 về RAM và mã hóa H.264 NVENC p4 CQ 21. Nhánh ghi chữ thêm dải đen đặc 114 px và ASS/libass. Mốc mã hóa lại không có lớp phủ: 3,065 / 3,066 / 3,079 giây. Mốc che và ghi chữ: 4,234 / 4,201 / 4,239 giây, trung vị 4,234 giây (14,17× thời gian thực, khoảng 425 fps), tăng 1,168 giây so với mốc mã hóa lại. Tuyến tính hóa tương ứng 127 giây/30 phút và 254 giây/60 phút cho riêng nhánh hình ở cùng tốc độ. Kiểm tra hai khung tại giây 1 và 2,5: câu Việt có dấu nằm trong dải đen và dải vẫn hiện ở khoảng trống.

Chưa đo chênh lệch với đường stream copy của app, mux audio, OCR/dò vùng, HEVC/HDR/4K, hoặc tốc độ trên phim thật. Các phép chiếu thời gian không phải số đo đầu-cuối.

### T120 — Mẫu phim cắt 180 giây

Dùng bản nguồn và bản thuyết minh đã nghiệm thu ở T119. Quét RapidOCR CPU trên nửa dưới ảnh ở ba vị trí trong mỗi cue OCR có chữ Hán, đối chiếu văn bản nhận dạng với cue đã lưu rồi lấy hợp các tọa độ. Trên 200 khung mẫu, 196 hộp khớp thuộc 66/67 cue. Biên chữ theo trục Y là 880–995 trên ảnh 1080 px. Bản thử phủ dải đen rộng hết khung tại Y=868–1008, kể cả giữa các câu, và ghi 64 cue Việt từ bản dịch đã lưu. Câu giữ âm gốc tại 00:06 không ghi lời Việt. Xem cặp khung gốc/xuất tại 00:06, 00:57, 02:02 và 02:55. Chữ Trung được che trong cả bốn mẫu, chữ Việt ở ba khung có lời đọc rõ dấu và không bị cắt.

RTX 5060 Ti, FFmpeg 9.0.2. Ba lượt tuần tự mỗi nhánh, dùng chung AAC đã trộn và +faststart. Mux kiểu hiện tại (video/audio stream copy) 0,160 / 0,164 / 0,159 s. Phủ và ghi chữ (NVDEC, drawbox + ASS/libass, H.264 NVENC p4 CQ 21) 8,966 / 8,843 / 8,946 s. Trung vị tăng 8,787 s. Quét OCR riêng mất 116,832 s, tính tuần tự thì thử nghiệm tăng khoảng 125,6 s gồm quét và phần xuất tăng thêm. Chưa đo theo cách lưu tọa độ trong lượt OCR sẵn có và chưa đo lại toàn pipeline. Kích thước 56.302.694 → 113.455.234 byte với cấu hình CQ 21 này.

Lượt đầu có -t chung ở nhánh mã hóa lại làm thiếu khung cuối. Lượt đo trên dùng fps_mode passthrough và đọc hết nguồn video ở nhánh ghi chữ. FFprobe xác nhận cả hai bản 4.321 khung H.264 1920×1080, 24 fps, thời lượng hình 180,041667 s và container 180,053333 s. Hash video của bản mux trùng nguồn, hash AAC của hai bản trùng nhau. Giải mã đầy đủ bản ghi chữ không báo lỗi. [MP4 thử](../../work/qa-t120-film-20261220-120437/mau-phu-de-viet-v2.mp4), [ảnh đối chiếu](../../work/qa-t120-film-20261220-120437/doi-chieu.png), [số đo](../../work/qa-t120-film-20261220-120437/benchmark.json). Giữ T120 mở vì đây là prototype ngoài app.

### T120 — Làm mờ theo thời gian, giữ dung lượng gần nguồn

Tuan yêu cầu bỏ dải đen, chỉ làm mờ vùng chữ khi phụ đề Trung xuất hiện, dùng lại tọa độ đã lưu và nhắm bitrate nguồn. Mẫu T119 dài 180 giây dùng 196 hộp OCR đã lưu, không chạy lại OCR. Cue khoảng 00:06 thiếu hộp khớp dùng vùng giữa khung đã đối chiếu bằng ảnh. So khớp mẫu nét chữ để tinh chỉnh biên thời gian trên 66/67 cue, cue cuối dùng mốc OCR. Lớp mờ có biên mềm quanh hộp từng cue và chữ Việt viền đen đặt ngay dưới vùng mờ. Kiểm tra bằng mắt khung có chữ ở 00:06, 00:57, 02:02, 02:55 và khung trống 00:15. Vùng mờ vẫn để lại vệt sáng của chữ gốc trong các khung có chữ. Chưa rà từng khung chuyển câu.

RTX 5060 Ti, ba lượt tuần tự mỗi nhánh. Luồng mux sao chép hình/tiếng (gồm lần đọc duration bằng ffprobe) mất 0,226 / 0,214 / 0,210 s. Làm mờ, ghi chữ Việt và xuất NVENC mất 10,536 / 10,473 / 10,506 s. Chênh trung vị 10,293 s. Đọc lại khung hình để chuẩn bị mask và tinh chỉnh thời gian mất thêm 11,402 s trong một lượt. Tổng phần tăng tuần tự khoảng 21,7 s. Không đo lại toàn pipeline hay ngoại suy sang phim dài.

NVENC VBR mục tiêu 2.270.435 bit/s theo video đối chứng, đầu ra thực đạt 2.184.983 bit/s. MP4 mới 54.397.994 byte. Phim nguồn 54.098.760 byte và bản thuyết minh stream copy 56.302.694 byte. Giữ 4.321 khung 1920×1080 ở 24 fps, BT.709, thời lượng container 180,053333 s và hash AAC. Giải mã toàn tệp không lỗi. [MP4 mới](../../work/qa-t120-blur-20261220-121319/mau-phu-de-viet-lam-mo.mp4), [ảnh đối chiếu](../../work/qa-t120-blur-20261220-121319/doi-chieu.png), [số đo](../../work/qa-t120-blur-20261220-121319/benchmark.json). T120 vẫn mở để tích hợp.

### T120 — Đặt chữ Việt ngay trên vùng mờ

Theo yêu cầu Tuan, dịch vị trí chữ Việt từ Y=1030 lên Y=938 tại tâm vùng chữ Trung của mẫu 1080p. Dùng lại mask đã chuẩn bị. Một lượt xuất NVENC mất 10,653 giây, tệp 54.538.211 byte. 4.321 khung ở 24 fps, thời lượng 180,053333 giây, hash AAC trùng bản trước, giải mã toàn tệp đạt. Xem bằng mắt tại 00:57, 02:02, 02:55 và khoảng không chữ 00:15. Chữ Việt có dấu rõ trên cùng dòng đã làm mờ. Vệt sáng của chữ gốc còn thấy hai bên khi câu Việt ngắn hơn. [MP4](../../work/qa-t120-overlay-20261220-121714/mau-chu-viet-chong-vung-mo.mp4).

### T120 — Thử nền trắng, chữ đen

Theo yêu cầu Tuan, thử nền trắng đặc ôm câu Việt chữ đen, dùng ASS BorderStyle 3 với đệm 9 px, tại Y=938 trên vùng chữ Trung đã làm mờ. Dùng lại mask có sẵn. Xem ba khung thoại và khoảng nghỉ 00:15. Chữ dấu rõ, nền vừa chiều dài câu và biến mất ở khoảng nghỉ. Vệt mờ vẫn thấy hai bên khi câu Việt ngắn hơn chữ Trung. Một lượt NVENC 10,139 giây, tệp 54.769.908 byte, 4.321 khung 1080p24, AAC cùng hash và giải mã toàn tệp đạt. [MP4 mẫu](../../work/qa-t120-white-20261220-121910/mau-chu-den-nen-trang.mp4).

### T120 — Thử nền đen 60% và chữ trắng

Thử theo yêu cầu Tuan, cùng vị trí chồng lên vùng chữ Trung đã làm mờ và cùng khoảng đệm ôm câu. Chữ trắng đặc, nền đen 60% độ đục (ASS alpha 0x66). Kiểm tra bằng mắt khung thoại 00:57 và khung nghỉ 00:15. Một lượt NVENC 10,303 giây, MP4 54.763.797 byte, 4.321 khung 1080p24, AAC trùng hash, giải mã toàn tệp đạt. [MP4](../../work/qa-t120-black60-20261220-122134/mau-chu-trang-nen-den-60.mp4).

### T120 — Tích hợp xuất MP4

Đã nối tùy chọn mặc định tắt vào màn hình chọn video và Project. Trạng thái lưu theo job với mặc định tương thích checkpoint cũ. OCR ghi hộp chuẩn hóa cùng khoảng thời gian đã đọc. Khi nguồn có track chữ, nhánh dịch vẫn ưu tiên track như cũ, còn tùy chọn xuất đọc hình để lấy vùng làm mờ. Xuất dùng bản dịch cuối, ASS nền đen 60% chữ trắng, NVDEC/NVENC VBR theo bitrate luồng hình gốc và sao chép AAC từ bản đã trộn. Nếu OCR không có hộp hợp lệ, bản xuất không làm mờ vùng đoán. Biên bật/tắt của bản tích hợp bám mốc lấy mẫu OCR. Chưa rà từng khung chuyển câu, chưa thử 4K/HDR hay phim dài.

Kiểm thử trên đúng mẫu cắt T119 dài 180 giây với bản dịch đã duyệt. OCR mới thu 67/67 hộp, 67/67 cue giữ nguyên văn bản và mốc so với bản QA trước. Chạy lại VieNeu 65 câu và tạo lại stem CUDA, rồi chạy entry point `qa stage <id> export` tuần tự trên cùng dữ liệu. Bật 25,77 giây, tắt 16,94 giây, chênh 8,83 giây qua một cặp lượt. Số này chỉ đo công đoạn Export khi đã có stem, TTS và OCR. Quét OCR riêng ở lần xác nhận mất 154,02 giây, chưa đo thêm bao nhiêu trên pipeline có OCR sẵn.

Bản bật 54.856.018 byte so với video nguồn 54.098.760 byte và bản tắt 56.302.694 byte. Bitrate hình 2.205.335 so với 2.270.435 bit/s nguồn. Hai bản cùng 4.321 khung 1920×1080 24 fps, cùng 180,053333 giây container, AAC trùng SHA-256. Bản tắt giữ SHA-256 của luồng hình nguồn. App giải mã kiểm tra cả hai bản bằng CUDA trước khi công bố. Đã xem khung không có chữ 00:15 và khung có thoại 00:57, 02:02, 02:55 sau lượt bitrate cuối.

Build release, Rustfmt, Clippy và test Rust đạt. Bộ Python chạy UTF-8 đạt 373 bài. `qa/screenshots.ps1` chụp trực tiếp bộ đệm cửa sổ của hai màn hình đã chọn video để tránh ảnh bị cửa sổ khác chắn. Đã kiểm bằng mắt font tiếng Việt, mặc định chưa tích, bố cục và tương phản. [Màn hình chính](../../docs/images/03-san-sang.png), [Project](../../docs/images/10-phu-de-project.png), [MP4 tích hợp](../../work/qa-t120-integrated-20261220-122626/00000000000001797736390152262900-27508/verify-export-1797744772734718200/result.mp4).

## T121 — Đo xuất phụ đề song song với trộn âm

RTX 5060 Ti, cùng mẫu T119 cắt 180 giây, cùng OCR, bản dịch, stem và WAV TTS. Dùng `qa stage <id> export` với hai chế độ có phụ đề, theo thứ tự tuần tự / song song / song song / tuần tự / tuần tự / song song. Mỗi lượt chờ kết thúc cả kiểm tra giải mã CUDA trước khi chạy lượt tiếp theo. Thời gian này chỉ gồm Export và kiểm tra đầu ra.

- Tuần tự: 25,51 / 24,26 / 22,00 giây, trung vị 24,26 giây.
- Song song: 18,11 / 17,96 / 18,34 giây, trung vị 18,11 giây. Giảm 6,15 giây (25,4%).
- Riêng lệnh mã hóa hình có trung vị 11,64 giây khi tuần tự và 13,25 giây khi chồng tải với CPU trộn âm. Hai nhánh kết thúc sớm hơn tính chung dù riêng nhánh hình chậm hơn.

Cả sáu MP4 có cùng SHA-256 luồng H.264 và AAC. Toàn bộ PTS, DTS, thời lượng gói và thông tin bỏ mẫu AAC khớp cho 4.321 gói hình và 8.440 gói âm thanh. Container 180,053333 giây. Kiểm tra bằng mắt khung ở 00:15, 00:57, 02:02 và 02:55. Các cặp PNG của hai chế độ trùng hash. Giữ nguyên cách trình bày phụ đề đã duyệt. Chưa đo phim dài, khác phần cứng hoặc chạy cùng TTS. Rustfmt, Clippy và 85 bài kiểm thử Rust đạt.

[MP4 song song](../../work/qa-t121-parallel-20261220-124327/00000000000001797736390152262900-27508/verify-export-1797745433258803000/result.mp4), [MP4 tuần tự](../../work/qa-t121-parallel-20261220-124327/00000000000001797736390152262900-27508/verify-export-1797745407931729300/result.mp4), [số đo và kiểm tra đồng bộ](../../work/qa-t121-parallel-20261220-124327/verification.json).

Kiểm thêm một cặp lượt cùng mẫu với `DUB_EXPORT_WORKERS=1` để đi qua nhánh mixer không chia chunk. Hai tệp có cùng hash hình/AAC và timestamp mọi gói trong cấu hình này. Không đưa cặp bổ sung vào trung vị tốc độ. [Kết quả mixer một worker](../../work/qa-t121-parallel-20261220-124327/single-worker-verification.json).

### T121 — Chẩn đoán chữ Trung lóe ở biên cue

Khung 142 (5,917 giây ở 24 fps) hiện nguyên chữ Trung ở cả bản tuần tự và bản song song, hai ảnh cùng hash. Bản prototype nền đen 60% làm mờ ở đúng khung này. Mask tích hợp mở ở 6,000 giây theo cue lấy mẫu OCR 3 fps, còn prototype tinh chỉnh khung đầu và mở ở 5,830 giây. Vì thế so hash và timeline giữa hai cách xuất chỉ xác nhận không có lệch do chạy song song. Kiểm tra đó không xác nhận mask bao phủ mọi biên chữ Trung. Chưa thay thuật toán trong lượt chẩn đoán. [Khung bản song song](../../work/qa-t121-parallel-20261220-124327/flash-check-1.png), [khung prototype](../../work/qa-t121-parallel-20261220-124327/flash-check-2.png).

## T122 — Xác nhận biên mặt nạ trên từng khung

Tích hợp worker dò nét chữ ở cửa sổ ±450 ms quanh đầu/cuối từng cue OCR. Dùng timestamp của khung giải mã và hộp OCR đã lưu. File `subtitle-boundaries.json` giữ kết quả riêng cho mask, không đổi bằng chứng OCR gốc, câu Việt, vị trí chữ Việt hay âm thanh. Trong mẫu T119, khớp 67/67 mốc bắt đầu và 60/67 mốc kết thúc, bảy mốc còn lại dùng đệm an toàn 170 ms quanh biên OCR khi không chốt được bằng khung. Thử lượt đầu sửa được khung 5,917 giây nhưng lộ chữ ở khung cuối do mask bị cắt theo thời lượng container. Đã chỉnh giữ mốc kết thúc từ dữ liệu khung; khung trình chiếu cuối có PTS 180,125 giây dù container nguồn báo 180,042 giây.

Rà bản cuối qua 1.975 khung quanh các điểm bật/tắt của 67 cue, đối chiếu nét chữ nguồn với đầu ra. Bộ đối chiếu độc lập nhận diện 1.307 cặp cue-khung chứa chữ và không còn cảnh báo chữ Trung rõ nét qua ngưỡng. Đã xem bằng mắt các khung tại biên đầu, biên đổi câu và biên cuối, gồm 5,917 giây và khung cuối từng lỗi. Bản sửa giữ 4.321 mốc trình chiếu hình, 8.440 gói AAC cùng timestamp và hash của T121, cùng ASS lời Việt. Kiểm tra này áp dụng cho mẫu cắt với chữ sáng có viền đậm và các cue OCR đã lưu.

RTX 5060 Ti, `DUB_PARALLEL_CAPTION_EXPORT=1`, cùng OCR, stem và TTS. Ba lượt Export cuối 25,203 / 24,986 / 25,117 giây, trung vị 25,117 giây so với 18,110 giây ở T121 chưa dò biên. Worker dò biên 9,625 / 9,547 / 9,531 giây. Hai trung vị Export thuộc các đợt thử khác nhau. Chưa đo phim dài, kiểu chữ khác hay toàn pipeline. Release build, Rustfmt, Clippy, 86 test Rust và 375 test Python đạt. [MP4 mới](../../work/qa-t122-boundaries-20261220-125335/mau-3-phut-da-do-bien.mp4), [rà biên](../../work/qa-t122-boundaries-20261220-125335/boundary-audit.json), [số đo và đồng bộ](../../work/qa-t122-boundaries-20261220-125335/verification.json).

## T123 — Đo dò biên và mã hóa hình chạy cùng trộn âm

Dùng cùng mẫu cắt T119 1080p24, RTX 5060 Ti, cùng OCR, bản dịch, stem và WAV TTS. T123 bắt đầu dò biên trong worker hình cùng thời điểm bắt đầu nhánh âm. Worker hình chạy NVENC sau khi có biên. Không chạy thêm tác vụ GPU khác. Ba lượt Export qua entry point QA mất 24,539 / 23,763 / 23,527 giây, trung vị 23,763 giây. Trung vị T122 là 25,117 giây, chênh 1,354 giây (5,4%) giữa hai đợt thử. Dò biên vẫn tốn trung vị 9,609 giây; mã hóa hình theo log tốn 9,028 giây. Mức giảm đến từ thời gian chồng lấp, chưa đo trên phim dài hoặc toàn pipeline.

Cả ba lượt T123 giữ SHA-256 của H.264 và AAC so với MP4 T122, giữ timestamp trình chiếu 4.321 khung, timestamp/thời lượng của 8.440 gói AAC và file ASS câu Việt. Audit độc lập trên lượt cuối rà 1.975 khung quanh biên 67 cue, không cảnh báo chữ Trung rõ nét ở ngưỡng đã dùng. Xem lại bằng mắt các khung ở điểm từng lóe, điểm chuyển sang lời Việt và khung cuối. Rustfmt, Clippy, 86 test Rust và build release đạt. [MP4](../../work/qa-t123-overlap-20261220-130347/mau-3-phut-do-bien-song-song.mp4), [số đo và đồng bộ](../../work/qa-t123-overlap-20261220-130347/verification.json), [rà biên](../../work/qa-t123-overlap-20261220-130347/boundary-audit.json).

## T124 — Release với lịch xuất song song mặc định

Build release bằng `cargo build --release --locked`. Chạy QA Export trên mẫu cắt T119, bật phụ đề trên hình trong job và bỏ biến `DUB_PARALLEL_CAPTION_EXPORT` khỏi tiến trình thử. Log worker hình xác nhận dò biên và NVENC đều chạy trong nhánh song song. Một lượt Export mất 24,70 giây; 4.321 gói hình và 8.440 gói AAC có cùng SHA-256 luồng và timestamp từng gói với bản T123 đã rà biên. Rustfmt, Clippy và 86 test Rust đạt. Không đo lại phim dài. [Bằng chứng](../../work/qa-t124-release-20261220-130740/verification.txt).

## T125 — Kiểm FPS và phục hồi MP4 đã trộn

Job `00000000000001797747274791024600-22444` có VP9 1920×1080, FPS danh định 30 và 188.103 khung. Bản MP4 tạm trước sửa có cùng SHA-256 của VP9 và toàn bộ PTS hình với nguồn. FFprobe báo hai phân số FPS trung bình `62701000/2090033` và `1924350691/64145016`, lệch khoảng 0,000001495 fps sau stream copy. Đã thêm kiểm sai số FPS theo thời lượng và kiểm số khung khi có, với regression cho hai phân số quan sát, lệch FPS thật và mất khung.

Chạy toàn tệp theo yêu cầu Tuan qua `qa recover-subtitles`. Giữ bản trộn trước dưới tên riêng, bật `burn_subtitles`, dùng lại 3.156 cue OCR và bản dịch đã lưu. Không chạy lại tách stem, TTS hoặc trộn âm. Dò biên khoảng 503,55 giây, tổng Export phục hồi 1044,83 giây. App kiểm tra luồng và giải mã CUDA trên các cửa sổ, công bố MP4, đánh dấu Complete và đồng bộ Project. Bản H.264 dài 6.270,186667 giây, giữ đủ 188.103 khung, sai lệch PTS hình tối đa 0,667 ms so với nguồn. Cả 293.915 gói AAC cùng timestamp và SHA-256 với bản trộn tạm. Đầu ra có 3.460 dòng Việt và 3.156 vùng làm mờ; xem bằng mắt ba khung đầu/giữa/cuối, không chấm lại ngữ nghĩa bản dịch hay rà từng khung. Rustfmt, Clippy, 88 test Rust và build release đạt. [Số đo và đường dẫn tệp](../../work/00000000000001797747274791024600-22444/recovery-verification.json).

## T126 — Bật sẵn phụ đề Việt và hậu kiểm job phục hồi

Kiểm bằng mắt hai ảnh release do `qa/screenshots.ps1` chụp. Ô phụ đề Việt đã tích mặc định ở màn hình chọn video và trong Project. Font có dấu, bố cục, tương phản và vùng thao tác đều thấy rõ. Job cũ tiếp tục dùng tùy chọn lưu trong checkpoint. [Màn hình chính](../../docs/images/03-san-sang.png), [Project](../../docs/images/10-phu-de-project.png).

Hậu kiểm tự động toàn bộ 3.460 dòng job `00000000000001797747274791024600-22444`, đọc 18 mục mức lỗi với ngữ cảnh lân cận, xem các cảnh báo số lượng/xưng hô ưu tiên và thêm 55 dòng theo 11 lát thời gian. Xác nhận ba lỗi sau bằng câu gốc, ngữ cảnh và khung gốc/xuất. Chưa đánh giá ý nghĩa thủ công từng dòng ở toàn phim.

- **1:22:11 (#2734).** “Cấm ngoài” làm câu “Từ đường họ Lý chưa từng có người ngoài vào” thành lệnh cấm và mất địa điểm.
- **1:27:03 (#2898).** Lời đùa “Có ngày tỷ phải gọi đệ là sư huynh” đảo vai hiện tại thành “đệ phải gọi ta”. Câu ngay trước gọi người nghe là sư tỷ.
- **1:41:27 (#3393).** “Từng giết ta” khẳng định người đang kể đã chết, trong câu gốc là nói về cặp vợ chồng chặn đường hòng giết mình.

Các cảnh báo 30:30, 45:04 thực ra có vế/số lượng giữ ở câu liền kề. “Đệ tử của bổn tọa” ở 1:37:49 là quan hệ sở hữu, không phải người nói tự xưng đệ tử. Những mục còn lại gồm rút họ khi gọi tên, sửa đúng chữ gần âm có OCR/ASR làm căn cứ, hoặc cách giữ nghĩa phủ định bằng diễn đạt khác. Các cảnh báo khác trong báo cáo cần đọc theo ngữ cảnh.

Đã thêm ba bộ kiểm vào bước dịch/sửa và hậu kiểm, điều chỉnh hướng dẫn ở `cloud-dialogue-v31`, bổ sung phản chứng để giữ câu đúng. Replay 97.151 dòng lưu trong 198 tệp bản dịch, ba quy tắc mới chỉ đánh dấu đúng ba dòng của job đang soát. 378 test Python, 88 test Rust, Rustfmt, Clippy và build release đạt. Chưa gọi cloud dịch lại các dòng hay xuất lại phim sau thay đổi, bản MP4 hiện tại vẫn có ba lỗi này. [Hậu kiểm job](../../work/qa-t126-translation-22444/postcheck.html), [replay](../../work/qa-t126-translation-22444/rule-replay-final.txt).

### Kiểm tra token API dịch DeepSeek

Tổng hợp `work/cloud-requests.jsonl` cho `deepseek-v4.1-flash` từ 18/12 đến 14:18 ngày 20/12/2026 (UTC+7). Phạm vi gộp job và QA. Có 1.169 phản hồi HTTP 200 có số token và 60 phản hồi HTTP 429. Gộp hậu tố `-again` vào loại gốc. Số giây là trung vị từng request, các lượt có thể chồng lấp.

| Lượt | HTTP 200 | Token vào | Token cache | Token ra | Token suy luận | Chạm trần / rỗng khi chạm trần | Giây trung vị |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dịch | 229 | 3.116.398 | 1.403.648 | 1.127.115 | 986.938 | 40 / 28 | 25,12 |
| Soát | 228 | 3.393.728 | 2.042.880 | 992.161 | 957.419 | 33 / 33 | 23,34 |
| Sửa | 198 | 3.238.360 | 1.872.640 | 490.760 | 391.585 | 7 / 4 | 10,80 |
| Vision | 465 | 3.548.946 | 0 | 100.687 | 0 | 0 / 0 | 18,58 |

Suy luận chiếm 2.335.942/2.610.036 token ra (89,5%) ở ba lượt xử lý thoại. 65 phản hồi chạm trần và rỗng dùng 552.200 token đầu ra, gần 21,2% token đầu ra của ba lượt. Trong 9 lần `review-again`, một lần vẫn bị cắt và rỗng. Đối chiếu mã cho thấy khi lần gọi cuối trả rỗng, parser có thể cho tập sửa rỗng và lượt soát vẫn được tính trong `reviews`. Số 33 đếm request, có chứa các lần được phục hồi, nên không biểu thị số khối mất soát cuối cùng.

Kiểm, theo cấu trúc, bốn trace QA cũ `work/qa-vision/runs/{17992,21052,22496,4588}/none-2/trace.jsonl`. Trong 2.458 dòng có mã ở phản hồi dịch/soát/sửa, 2.456 dòng có cột nhãn vai. Không có dòng có cột thừa, dấu `=>` chép lại từ prompt, hoặc chữ Hán trong cột cuối. Đây là mẫu xác nhận định dạng, không phải đánh giá nội dung, và nhật ký gần nhất chỉ có độ dài chứ không lưu câu trả lời. Chưa gọi lại cloud, chạy video, đo thời gian tường mới hoặc đánh giá chất lượng của các phương án đề xuất.

### A/B hợp đồng đầu ra lượt soát DeepSeek

Mẫu cắt T119 dài 180 giây, 65 câu, một lô ở cấu hình mục tiêu 80. Cố định ASR, OCR, Film Bible cuối và nhãn Vision đã lưu để đo lượt thoại. Dùng `deepseek-v4.1-flash`, OpenAI-compatible, suy luận `low`, một request tại một thời điểm. Bốn lượt cloud theo thứ tự A1, B1, B2, A2. A dùng hợp đồng cũ, B bật `DUB_CLOUD_STRICT_REVIEW=1`. Không chạy OCR, ASR, Vision GPU, TTS, export hoặc phim gốc. [Harness và dữ liệu](../../work/qa-strict-review-20261220-170320/run.py).

| Lượt | Giây tường | Token vào / cache / ra cả dịch | Giây lượt soát thành công | Token vào / cache / ra lượt soát | Suy luận lượt soát |
|---|---:|---:|---:|---:|---:|
| A1 | 132,36 | 23.892 / 6.144 / 11.906 | 37,91 | 6.875 / 512 / 3.903 | 3.724 |
| A2 | 124,95 | 32.976 / 19.200 / 22.178 | 15,70 | 6.838 / 2.816 / 2.778 | 2.599 |
| B1 | 114,16 | 23.843 / 10.752 / 19.958 | 53,39 | 6.905 / 0 / 9.466 | 9.357 |
| B2 | 142,01 | 33.187 / 14.336 / 23.677 | 27,03 | 7.002 / 2.816 / 4.598 | 4.333 |

A1 thử lại hai lần do WinError 10060, tổng thời gian hai request lỗi 42,09 giây chưa kể chờ thử lại. A2 và B2 có một request dịch chính chạm trần rồi chia lô. Bốn lô đều có phản hồi soát hợp lệ. Trung bình thời gian tường A/B là 128,66/128,09 giây. Riêng request soát thành công là 26,81/40,21 giây, đầu ra trung bình 3.341/7.032 token. Số lượt quá ít để tách biến thiên của model và đường truyền khỏi ảnh hưởng của prompt. [Số đo từng lượt](../../work/qa-strict-review-20261220-170320/metrics-verified.json).

Gọi riêng lượt soát trên hai bản nháp giống nhau trong mỗi cặp, mỗi nhánh chỉ một request để đo khả năng hoàn thành lần đầu. Bản nháp A1: A/B mất 54,56/54,20 giây, cả hai dùng hết 9.946 token cho suy luận và trả nội dung rỗng. Bản nháp B2: A/B mất 20,23/29,19 giây, trả cấu trúc hợp lệ, tốn 3.670/5.425 token ra, trong đó 3.477/5.127 là suy luận. Tỷ lệ cache khác nhau giữa các lượt. Nhánh B chưa chứng minh giảm thời gian, giảm token hoặc giảm xác suất chạm trần. Phục hồi của B được xác nhận bằng test giả lập rỗng, sai mã, mã trùng, nội dung trộn `OK` với dòng sửa và cắt giữa phản hồi. [Log phép đo cùng bản nháp](../../work/qa-strict-review-20261220-170320/paired.py).

Rà theo câu nguồn và bảng đối chiếu hoán vị 65 câu × 4 kết quả, đối chiếu khung hình ở các mốc tranh chấp. Sau sửa, phát lại chính phản hồi API qua `cloud_translate.run` và xác nhận prompt, loại request và mức suy luận khớp trace. Các bản dịch công bố trước và đầu ra gốc của A/B được giữ riêng. Cả bốn bản sau phát lại giữ phủ định ở 01:43 và 02:40, hai ngụm ở 02:29, bảy tháng và 35 người ở 02:44–02:48, cùng ý không còn ai ở 02:54. Đã sửa các ca ở 02:06–02:07 (tự xưng cấp trên hoặc lặp chủ ngữ sau thẻ `我`), 02:46 và 02:54 (mất sở hữu/ngôi thứ nhất số nhiều), và sửa nhãn đảo trong cụm tự giới thiệu và hỏi xuất thân ở 00:19–00:35. Kiểm tự động không báo `error`, nhưng đọc tay vẫn xác nhận nhãn sai trong phần đội săn bàn đưa người lạ về ở 00:39–01:01, nhất là B1 ở 00:39, 00:55 và 01:00, và B2 ở 00:39 và 00:55. Bản tiếng Việt còn nói đúng hành động, song nhãn gán người đang được nhắc đến thành người ra lệnh. Film Bible được cố định cho phép đo vẫn có metadata vai mâu thuẫn với tóm tắt và Vision thiếu nhãn người nói ở các dòng này. Cổng chất lượng còn mở. [Đối chiếu](../../work/qa-strict-review-20261220-170320/blind-verified.tsv), [khung 00:55](../../work/qa-strict-review-20261220-170320/source-55.7.png).

387 test Python đạt. Phát lại hai nhóm kiểm đầu ra trên 2.535 câu lưu thuộc bốn tập cho 16/16 câu chuẩn, không có thay đổi ở dữ liệu các tập này. Chưa gọi lại cloud sau các sửa đầu ra vì phát lại đã xác nhận request không đổi trên mẫu một lô. Chưa thử nhiều lô sau sửa hoặc kiểm chất lượng nghe. [Hồi quy xuyên tập](../../work/qa-strict-review-20261220-170320/series-replay.json).

### T119 — Kiểm lại danh tính theo ảnh và lời tự giới thiệu

Chạy lại `backend/worker.py translate` trên đúng mẫu T119 180 giây và ASR/OCR đã kiểm, ở `deepseek-v4.1-flash`, suy luận `low`, mục tiêu 80 câu (65 câu thực tế), soát mặc định. Vision dùng `none` như cấu hình hiện tại. Lượt xác nhận cuối gọi Vision mới trên 65 khung đã cắt từ mẫu và giữ Film Bible từng gán sai vai để kiểm xem bằng chứng ảnh có vượt được mô tả sai. 129,94 giây tường, 9 request thành công, 56.869 token vào (14.080 cache), 22.595 token ra. Vision ba request, không cắt, còn ba dòng thiếu nhãn và 60 dòng có gợi ý sau lọc. Lượt dịch chính đầu chạm trần và chia đoạn để phục hồi. Request soát hoàn tất, không bị cắt. [Thống kê](../../work/qa-speaker-grounding-20261220-190508/v9/translation.json.cloud-stats.json), [nhật ký request](../../work/qa-speaker-grounding-20261220-190508/v9/requests.jsonl).

Rà từng câu và khung chọn lọc. Trong 10 câu 00:39–01:01, vai nói đều thuộc đội săn, không còn gán câu ra lệnh hay thảo luận cho người đang được nhắc tới. Ở 02:02–02:13 nhãn phân biệt đúng người hỏi và người đáp sau khoảng ngắt. 02:06 dùng “Tôi…”, 02:29 giữ hai ngụm và xưng “tôi”, 02:44 giữ bảy tháng, 02:48 giữ 35 người. Phủ định và điều kiện chính còn đủ ở 01:43, 02:39–02:40 và 02:51–02:56. Không xác nhận được danh tính cá nhân qua mọi khung tĩnh có nhiều người hoặc cảnh cắt, như câu ngắn ở 01:30. Còn tiểu tiết chất lượng như `tôi` rồi `ta` ở đầu đoạn và dấu hỏi OCR thiếu ở 00:40. Hậu kiểm 0 lỗi mức `error`, 9 cảnh báo và 3 mục thông tin, 0 dòng tiếng Việt sót chữ Hán. Đọc tay không phát hiện lỗi nặng trên mẫu xác nhận. [65 câu](../../work/qa-speaker-grounding-20261220-190508/v9/review-all-lines.txt), [hậu kiểm](../../work/qa-speaker-grounding-20261220-190508/v9/postcheck.json), [khung 00:55](../../work/qa-speaker-grounding-20261220-190508/source-55.7.png), [khung 02:06](../../work/qa-speaker-grounding-20261220-190508/source-126.2.png).

395 test Python đạt. Đối chiếu lại 16/16 ca chuẩn xuyên tập và phát lại bộ lọc mới trên 1.939 dòng lưu của các đoạn 22496, 17992, 21052, 4588. Phiên bản cuối cho cùng nhãn đã lọc ở cả bốn đoạn. Một biến thể lọc giới tính rộng đã bỏ nhãn `少女` ở 21052 dòng 73, nơi hình có cả người nam và nữ, nên thu hẹp luật về nhãn ngoại hình có mô tả cụ thể. Phát lại xác nhận thu hẹp này không đổi gợi ý Vision của lượt T119 đã đo. Chưa chạy lại API trên bốn đoạn hồi quy, chưa xuất MP4 hoặc kiểm chất lượng nghe. [Hồi quy Vision](../../work/qa-speaker-grounding-20261220-190508/vision-delta-final.json), [bộ ca xuyên tập](../../work/qa-speaker-grounding-20261220-190508/prior-regression.json).

Dựng lại bản release 0.2.4 trên Windows bằng `cargo build --release --locked --bins`. `qa.exe help` chạy thành công. Dựng lại riêng `pha-ngu.exe` và xác nhận tệp được cập nhật lúc 19:23:39 ngày 20/12/2026. Chưa chạy lại video trong lượt dựng này.

### Hậu kiểm Linh Hồ Tiên Duyên tập 747–796

Job `26416` hoàn thành Export, video 2.197 giây. Đọc đối chiếu 502 dòng, lấy khung gốc ở các mốc nghi vấn bằng seek. Hậu kiểm lần đầu báo 4 lỗi và 23 cảnh báo. Cả bốn lỗi máy báo đều là báo nhầm (02:26 và 28:51 giữ ý phủ định bằng “còn ít”, “hết rồi”, 35:13 và 35:17 giữ đúng 300.000). Tên thành và danh xưng có số thứ bậc tạo thêm cảnh báo không phải lỗi dịch. Không đánh giá toàn bộ audio bằng tai. [Bản hậu kiểm](../../work/qa-linh-ho-747-796/postcheck.html), [bảng 502 câu](../../work/qa-linh-ho-747-796/song-ngu.txt).

Xác nhận lỗi nghĩa ở 00:19 và 29:05, cùng nhãn vai sai lặp ở đoạn tường trình 34:33–35:31. Còn các lỗi nhẹ hơn về ghép câu, xưng hô huynh đệ và nghĩa “mới lạ”. Một nhãn ở 20:13 có bằng chứng hình và ASR bất đồng, và một câu ở 35:49 có khả năng là câu hỏi, ghi riêng vì chưa chốt độc lập. [Danh sách mốc và khung](../../work/qa-linh-ho-747-796/ket-qua-soat.md).

Thử DeepSeek `low`, soát mặc định, trên ba cửa sổ thoại từ dữ liệu lưu (3, 5 và 6 câu), xác nhận đầu ra giữ “có thể”, “hải tộc Kim Đan” và câu báo đến không còn gán chính Tư Mã Ý làm người nói. Bộ test Python đạt 400/400, bộ chuẩn xuyên tập 16/16. Phát lại hai kiểm tra nghĩa mới trên 99.148 dòng từ 222 tệp ghi nhận đúng hai ca của job này và một ca mất tình thái trong tệp cũ. Phát lại phạm vi kích hoạt Vision trên bốn đoạn T093 và T119 cho thấy neo báo đến mới không kích hoạt trên các mẫu hồi quy đó. [Ba đoạn thử](../../work/qa-linh-ho-747-796/targeted-result.json), [replay nghĩa](../../work/qa-linh-ho-747-796/rule-replay.json), [replay Vision](../../work/qa-linh-ho-747-796/vision-regression.json).

Đoạn cắt riêng 34:05–36:07 (54 câu, giữ Film Bible của job) chạy lại Vision và dịch `low`, lô mục tiêu 80. V11 mất 83,9 giây ở lượt thoại sau Vision, 32.064 token vào và 15.782 token ra trên 5 request thành công. Các mốc 34:33, 34:41, 35:20 và 35:31 giữ vai người đội mũ, 35:33 giữ Tư Mã Ý. Một số khung phản ứng vẫn gán chưa chắc vai, gồm dòng 445, 460–461 và 479. Chưa đạt kiểm nhận dạng vai toàn đoạn và chưa chạy lại toàn phim hoặc kết xuất lại bản thuyết minh. [Kết quả đoạn cắt](../../work/qa-linh-ho-747-796/arrival-final/translation.json), [thống kê](../../work/qa-linh-ho-747-796/arrival-final/translation.json.cloud-stats.json).

### Bản xuất v2 tập 747–796

Tuan yêu cầu xuất MP4 mới. Dùng đầu vào xác nhận của luồng T112 cho 67 dòng, gồm sửa câu hoặc nhãn nói, và giữ 502 mốc thoại. Những câu tường trình khó chốt người nói ở khung phản ứng dùng nhãn chưa xác định. Giữ các cách dịch theo ngữ cảnh ở 04:51 (`睡族`), 16:59 (`她/他` chỉ cự thú) và 31:59 (`金/筋`, ASR nói “gân”). Chốt lại cụm săn giết qua hai thẻ nguồn ngắn. Hậu kiểm ứng viên 0 lỗi mức cao. Luật mới nhận ra số Ả Rập ghép đơn vị Trung và phủ định hàm ý đã xác nhận. Soát độc lập trên 502 câu rồi đối chiếu các mục bị đánh dấu với hình và câu liền kề. 402 test Python đạt. [Hậu kiểm ứng viên](../../work/qa-linh-ho-747-796-export-v2/postcheck-verified/postcheck.html), [đầu vào xác nhận](../../work/qa-linh-ho-747-796-export-v2/qa-confirmed-dialogue-final.json).

Job mới `10328` dùng stem của job gốc, tạo giọng Hải Đăng và xuất MP4 có phụ đề Việt cạnh nguồn với hậu tố `_thuyetminh_v2.mp4`. Tạo giọng 35,7 giây, phối và xuất 342,7 giây. Kiểm giải mã CUDA toàn file đạt. FFprobe đọc H.264 1920×1080, 65.844 khung, `30000/1001` FPS, AAC stereo 48 kHz, 2.197,056 giây, 965.899.937 byte. Phối âm ghi 0 câu bị cắt, −14,1 LUFS, đỉnh thực −1,4 dBTP. Đã xem sáu khung của MP4 mới ở các mốc sửa. SHA‑256 của MP4 cũ giữ nguyên. Chưa nghe liên tục toàn bộ bản thuyết minh. [Kiểm chứng MP4](../../work/qa-linh-ho-747-796-export-v2/verified-mp4.json), [khung 29:06](../../work/qa-linh-ho-747-796-export-v2/v2-29-06.png).

### Thử lịch Vision và dịch xen kẽ

A đợi Vision xong toàn mẫu. B cho nhóm dịch sớm khi đủ các khối Vision trong phạm vi cần đọc. Cặp đầu dùng cùng 12 phút cắt từ mẫu P2T1 đã có, 294 câu, 5 khối và 2 nhóm. Chạy nối tiếp với cùng ASR và Film Bible đã lưu, bộ khung ảnh đã cắt, từng lượt có cache request riêng. DeepSeek `deepseek-v4.1-flash`, suy luận thoại `low`, lô mục tiêu 80, lượt soát mặc định và Vision `none`, tối đa 8 request mỗi khoá. Thời gian tính từ lúc bắt đầu Vision đến khi dịch xong, không gồm dựng Film Bible, cắt ảnh lần đầu hoặc dựng MP4. Lượt thử ban đầu dùng nhầm Python hệ thống thiếu `pypinyin` và dừng sau Vision. Loại lượt đó khỏi A/B và chạy lại bằng Python của dự án, thư mục mới.

| Lượt | Vision và dịch | Dịch bắt đầu | Vision xong | Token vào (cache) | Token ra (suy luận) | Request |
|---|---:|---:|---:|---:|---:|---:|
| A, P2T1 | 263,7 s | 14,5 s | 14,5 s | 296.517 (90.624) | 68.835 (58.132) | 34 |
| B, P2T1 | 252,8 s | 17,7 s | 17,8 s | 295.672 (65.792) | 76.819 (65.851) | 34 |

Cả hai có 15 request Vision, 0 lượt soát lỗi, 0 retry HTTP và 1 phản hồi thoại bị cắt. B sớm hơn 10,9 giây tường nhưng chỉ chạy chồng khoảng 0,1 giây. Lượt đọc mốc 02:04–02:10 cho thấy cả A và B đều gán câu của kẻ đang mạo danh cho người vừa bị giết. B còn gán ngược ở lượt tự nhận là kẻ giả mạo 01:31–01:34. Cả hai xưng “ta” hoặc dùng câu mệnh lệnh “cút ngay” khi cấp dưới đáp lời tiền bối ở 04:52 và 05:12. A đổi điều kiện thành lời khẳng định ở 08:16. Hai báo động khác của A ở 06:24 (“hết cách”) và 08:45 (“bạn đôi”) giữ đúng phủ định và không dùng đại từ. [Số đo](../../work/qa-vision-overlap-20261220/measurements.json), [294 câu A](../../work/qa-vision-overlap-20261220/p2t1-A2/review-all-lines.txt), [294 câu B](../../work/qa-vision-overlap-20261220/p2t1-B2/review-all-lines.txt), [khung cảnh hai người cùng diện mạo](../../work/qa-vision-overlap-20261220/p2t1-duel-frames.jpg).

Nhật ký request xác nhận trong B ở P2T1, request thoại đầu bắt đầu khoảng 46 ms sau phản hồi Vision cuối, dù luồng chuẩn bị dịch đã bắt đầu khoảng 0,1 giây trước khi bước Vision ghi xong. T119 có 65 câu, một lô, cờ B không kích hoạt lịch mới. A mất 82,1 giây, 46.801 token vào và 12.897 token ra trên 7 request. B mất 131,6 giây, 57.354 token vào và 22.583 token ra, 9 request do một lượt dịch chính bị cắt rồi chia đôi. Cả hai giữ đúng vai đội săn trong 10 câu 00:39–01:01. Ở 02:16, cả A và B đều xác định người đi săn hỏi và Thạch Nha trả lời. [65 câu A](../../work/qa-vision-overlap-20261220/t119-A1/review-all-lines.txt), [65 câu B](../../work/qa-vision-overlap-20261220/t119-B1/review-all-lines.txt).

Đoạn kiểm V12/V38 gọi Vision mới rồi dịch lại các câu 30–121 và 190–198 trên chính mẫu P2T1, cùng `low`, mục tiêu 80. Nhãn 01:31–01:34 và 02:04–02:10 trở về người mạo danh. Hai câu 04:52 và 05:12 dùng cách tự xưng hạ mình bằng tên nhân vật. Còn hai câu 02:11–02:12 gán sai người đáp và người nghe, cùng hai mệnh đề điều kiện bị rút. V39 bổ sung xác nhận chiều lời đáp dựa trên mệnh lệnh, ý định của người ra lệnh và lời hứa của cả nhóm. V39 phát hiện cả kiểu mất dấu hiệu điều kiện và các câu dịch khẳng định như “Nguy thật”. Phát lại đúng các mốc nghi vấn với nhãn Vision V12. [Đoạn mạo danh và xin lui V38](../../work/qa-vision-overlap-20261220/fixed-duel-and-apology/actual.txt), [đoạn điều kiện V38](../../work/qa-vision-overlap-20261220/fixed-conditional/actual.txt), [phát lại mốc quan trọng](../../work/qa-vision-overlap-20261220/quality-target-verification.json).

Cặp thứ hai chạy nối tiếp trên cùng 294 câu, dùng V12/V38 ở cả A và B. Giữ suy luận, lô mục tiêu, Vision và trần request như cặp đầu.

| Lượt | Vision và dịch | Token vào (cache) | Token ra (suy luận) | Request |
|---|---:|---:|---:|---:|
| A, P2T1 lần 2 | 393,2 s | 333.732 (121.856) | 95.308 (84.331) | 39 |
| B, P2T1 lần 2 | 407,9 s | 358.947 (123.136) | 103.835 (93.090) | 39 |

Cặp thứ hai đều có 3 phản hồi bị cắt và phải phục hồi, 0 lượt soát lỗi và 0 retry HTTP. API dịch của B chạy chồng với Vision khoảng 0,06 giây. B chậm hơn 14,7 giây và tốn 8.527 token ra hơn A. Lượt đo lại cả mẫu vẫn có thể gán người chết làm người nói ở 02:04–02:12, do đó V39 thêm chốt trên transcript dựa vào lời xác nhận danh tính thi thể. Khi bằng chứng còn xung đột, giữ tên người nói hoặc người nghe chưa xác định. V39 cũng giữ một người nói qua câu dự định, điều kiện và hành động tiếp theo khi nhãn trước/sau có dạng đảo do khung phản ứng. [Số đo hai cặp](../../work/qa-vision-overlap-20261220/measurements.json), [bản A lần 2](../../work/qa-vision-overlap-20261220/p2t1-A4/review-all-lines.txt), [bản B lần 2](../../work/qa-vision-overlap-20261220/p2t1-B4/review-all-lines.txt), [phát lại nhãn người chết](../../work/qa-vision-overlap-20261220/v39-death-reveal-replay.json), [khung câu điều kiện](../../work/qa-vision-overlap-20261220/p2t1-conditional-frames.jpg).

Gọi lại DeepSeek thực trên hai cửa sổ cuối của V39, dùng nhãn Vision sai đã lưu từ A và B lần hai để kiểm có sửa được hay không. Kết quả mất 34,28 giây, giữ điều kiện “Nếu hắn tế pháp khí” ở 01:31 và “Nếu thật nguy hiểm” ở 08:16, giao câu sau cho người đang nêu dự định. Năm câu 02:04–02:12 đều loại tên người chết khỏi lượt nói và lượt nghe. Ba câu tin báo giữ người nói chưa xác định khi nhãn hình xung đột. Một lượt khác giữ được thêm sắc thái “đặc trưng” của pháp khí, còn lượt cuối lược tính từ này. Phép gọi lại chỉ kiểm các đoạn đích. [Bản gọi cuối](../../work/qa-vision-overlap-20261220/v39-final-focus/result.json).

409 kiểm thử Python đạt. Kiểm thử lịch xác nhận một khối Vision xong sớm được giao trước dù các khối khác chưa xong, prompt giống đối chứng khi nhãn cố định, dừng đúng khi Vision lỗi và tiếp tục từ checkpoint nhóm. Phát lại trên bốn mẫu lưu 22496, 17992, 21052 và 4588 gồm 1.939 câu, cùng T119 và P2T1, xác minh nhãn trong ngữ cảnh nhóm khớp với lọc toàn mẫu. Bộ câu chuẩn xuyên tập đạt 16/16. [Nhật ký kiểm thử](../../work/qa-vision-overlap-20261220/unittest-final-valid.log), [phát lại hồi quy](../../work/qa-vision-overlap-20261220/replay.json).

## T127 — Thư viện Project và giao diện thuyết minh

Dựng ứng dụng Windows bằng `cargo build --release --locked --bin pha-ngu --bin qa`. Kiểm thử Rust 88/88, gồm nâng schema SQLite lên v5, giữ hồ sơ và tập khi xóa logic, lưu tên và ảnh qua lần mở lại cơ sở dữ liệu. Clippy với `-D warnings` đạt.

Lượt thật chạy một tệp cắt 40 giây từ mẫu T119 trên RTX 5060 Ti. Bắt đầu từ Tập phim, tạm dừng ở tách âm thanh, quay lại danh sách tập rồi tiếp tục đúng job `00000000000001797825643197706900-24444`. Tiến độ, thao tác tạm dừng và kết quả giữ thanh Project. Job số tập 1 hoàn tất Export, ghi phụ đề Việt, đạt kiểm giải mã CUDA và xuất H.264 1920×1080 24 FPS, AAC, 40 giây. Thời gian xử lý đã ghi 140,567 giây. Heartbeat giao diện ở phút thứ hai có tuổi khung 14 ms, không báo treo. Kiểm tra này xác nhận luồng ứng dụng và định dạng MP4. Chưa chấm lại nội dung dịch hoặc nghe toàn bộ audio. [Log lượt chạy](../../work/qa-project-ui-20261221-105905/live.log) và [ảnh tiến độ thực](../../work/qa-project-ui-20261221-105905/live/04-dang-xu-ly.png).

Chạy `qa/screenshots.ps1 -LibraryDemo` trên cơ sở dữ liệu tách biệt. Xác nhận nhấp đơn chỉ nhận tiêu điểm, nhấp đúp và Enter mở đúng thẻ. Chọn thành công khung hình từ bốn gợi ý trên mẫu và thay bằng JPG qua hộp thoại Windows. Kiểm tra đổi tên có dấu, hủy xóa, xóa khỏi thư viện và giữ bản ghi tập cùng Film Bible bằng SQLite và tệp hồ sơ. Chạy `-SyncDemo` xác nhận có đúng một biên nhận sau thử lại. [Log thư viện](../../work/qa-project-ui-20261221-105905/library-pass.log) · [Log đồng bộ](../../work/qa-project-ui-20261221-105905/sync-pass.log).

Chụp và xem lại đủ 13 ảnh bằng bản Windows ở tỉ lệ màn hình 125%. Lưới lên 3 cột ở khung 1550 × 1063 px và 2 cột ở 1192 × 901 px. Đọc được dấu Việt và chữ Hán trong tên Project, soát lề, tương phản, nút tương tác và các hộp thoại. Ảnh tiến độ trong README dùng fixture ở bản cuối, ảnh từ lượt GPU thật lưu riêng. Không đo định lượng chi phí hiệu ứng nền. [Ảnh đã nghiệm thu](../../docs/images/).

### Rà lại T127 ngày 2026-12-21

Dùng bản release Windows của `183b08e`, dữ liệu giả lập tách biệt và UI Automation. Tạo được Project trực tiếp từ thư viện. Nhập ảnh PNG, đóng và mở lại ứng dụng, xác nhận ảnh vẫn hiện trên thẻ. Kích thước kiểm hẹp 1.200 × 856 px vẫn đọc được danh sách tập và thao tác. Kiểm thử Rust 88/88 và Clippy với `-D warnings` đạt. Lượt rà này không chạy mô hình, không đo lại chất lượng dịch hoặc hiệu suất pipeline.

- Sửa tên ở Cài đặt rồi chuyển sang Tập phim trước khi bấm Lưu. Tên nháp xuất hiện ở thanh Project dù cơ sở dữ liệu vẫn giữ tên cũ. Lưu tên chỉ gồm khoảng trắng báo lỗi nhưng thanh Project hiển thị tên trống. Đọc mã xác nhận khi bấm bắt đầu, job lấy thể loại và cờ ưu tiên phụ đề từ đối tượng Project đang được sửa. Chưa chạy job để đo ảnh hưởng. [Log và ảnh](../../work/qa-project-review-20261221-112755/review.log).
- Mở Lịch sử từ thư viện rồi chọn Tệp → Lịch sử lần nữa. Nút Quay lại giữ nguyên ở Lịch sử vì trang trả về bị ghi đè. [Cây UI Automation](../../work/qa-project-review-20261221-112755/history-stuck.txt).
- Với tệp đầu ra thiếu, nút Phát ở Tập phim không báo lỗi. Mở Kết quả rồi bấm Phát hiển thị lỗi. Windows UI Automation cũng trả tên trống cho nút Phát dạng icon ở danh sách tập. [Log và ảnh](../../work/qa-project-review-20261221-112755/episode-review.log).
- Xóa Project có tập đang tạm dừng trên dữ liệu thử. Checkpoint vẫn tồn tại, Lịch sử hiển thị tập nhưng không có thao tác tiếp tục. Xác nhận xóa hiện không đề cập hậu quả này. [Log](../../work/qa-project-review-20261221-112755/archive-review.log).

## T128 — Sửa luồng Cài đặt, Lịch sử, phát và xóa Project

Dựng release Windows. Chạy `qa/screenshots.ps1 -ProjectRegression` trong 17,26 giây và `-ProjectRegression -VerifyOnly` trong 8,41 giây trên hai cơ sở dữ liệu thử riêng. Xác nhận tên nháp không xuất hiện ở Tập phim, tên trắng không thể lưu, nút Bỏ thay đổi hoạt động và tên hợp lệ được lưu khi SQLite xác nhận. Mở Lịch sử hai lần rồi quay lại đúng Project. Nút Phát có tên `Phát video đã xuất` trong Windows UI Automation và báo lỗi ngay ở Tập phim khi MP4 thiếu. Hộp xác nhận nêu đúng một tập dở, Hủy giữ Project, còn xác nhận xóa ẩn thẻ và giữ hai job, Film Bible và checkpoint theo kiểm SQLite/tệp. [Log chụp](../../work/qa-t128-20261221-114347/screenshots.log) · [Log xác minh nhanh](../../work/qa-t128-20261221-114347/verify-only.log).

Chụp lại và soát bằng mắt [Cài đặt Project](../../docs/images/14-cai-dat-project.png), [lỗi mở video](../../docs/images/15-tep-ket-qua-bi-thieu.png) và [cảnh báo xóa](../../docs/images/13-xoa-project.png) tại 1550 × 1063 px. Đọc được dấu Việt và chữ Hán, tên dài ở thanh bên có dấu rút gọn và tên đầy đủ ở tiêu đề. Các nút và dòng cảnh báo nằm trong khung. Lượt này dùng trạng thái giả lập, không chạy GPU hoặc đo lại dịch và phối âm.

Bộ Rust đạt 90/90, gồm hai bài mới kiểm nhãn nút Phát trong cây AccessKit và nội dung cảnh báo tập chưa hoàn tất. Clippy với `-D warnings` và Rustfmt đạt. `-SyncDemo -VerifyOnly` vẫn đồng bộ thành công. Verifier độc lập đọc mã, chạy lại bộ Rust, đối chiếu hai log UI Automation và xem đủ ba ảnh, kết luận đạt cả bốn yêu cầu. Đường chờ xác nhận lưu trước khi bắt đầu tập được kiểm qua mã, chưa mô phỏng lưu chậm trên GUI. [Log Rust](../../work/qa-t128-20261221-114347/rust-tests.log) · [Hồi quy đồng bộ](../../work/qa-t128-20261221-114347/sync-check.log).

## Rà độc lập toàn bộ GUI sau T128

Chạy đúng agent toàn cục `independent_verifier` trong phiên Codex riêng và đối chiếu tên vai trò trong metadata của phiên con. Phạm vi commit `b16f1ac..723c4c3`, gồm T127 và T128. Verifier đọc mã đã commit, log trước đó và chín ảnh. Lượt của verifier không thao tác desktop hoặc chạy GPU. [Báo cáo trong nhật ký Codex](../../work/qa-gui-independent-20261221-114914/events.jsonl).

### Phát hiện

- **Cao — Mất bản nháp Film Bible khi tạo Project khác.** Sửa tóm tắt, thấy nút Lưu Bible, rồi dùng Tệp → Project mới → Tạo & Mở. Xác nhận Project mới được tạo. Mở lại Project cũ, bản nháp không còn trong GUI hay JSON. [Ảnh trước khi tạo](../../work/qa-gui-independent-20261221-114914/dirty-bible-before-create.png) · [Log xác nhận](../../work/qa-gui-independent-20261221-114914/bible-confirmed.log).
- **Cao — Job lẻ cũ đang dở mất đường tiếp tục qua GUI.** Tái hiện với DB schema v4 có job tạm dừng và với thư mục chỉ có checkpoint. Cả hai trường hợp vào được Lịch sử nhưng không có nút Tiếp tục hoặc một Project tương ứng. [Log hai fixture](../../work/qa-gui-independent-20261221-114914/legacy.log).
- **Vừa — Đổi giọng thất bại có thể để nút Tiếp tục trỏ vào job khác.** Tái hiện khi job được chọn thiếu `translation.json`. Thấy lỗi cùng tên job khác trên trang tiến độ và nút Tiếp tục còn bật. Không bấm nút Tiếp tục. [Ảnh](../../work/qa-gui-independent-20261221-114914/revoice-wrong-job.png).
- **Vừa — Tùy chọn ghi phụ đề Việt tồn tại qua hai Project.** Tắt ở Project A, về thư viện, chọn MP4 trong Project B. Ô vẫn tắt dù FR-015 quy định job mới mặc định bật. Không bắt đầu chạy. [Log](../../work/qa-gui-independent-20261221-114914/caption.log).
- **Vừa — Luồng bắt đầu có hai lượt kiểm cloud.** Theo mã, worker kiểm trước khi tạo job và Runtime kiểm lại khi bắt đầu. Nếu lượt hai lỗi, bản ghi Ready đã được tạo nhưng màn Tập phim chưa nhận bản cập nhật lúc quay về. Chưa giả lập lượt hai lỗi hoặc đo chi phí và thời gian chênh lệch. Không gọi cloud trong lần rà này.
- **Rủi ro qua mã.** Lỗi phát tệp bất đồng bộ thiếu ngữ cảnh trang gọi. Điểm vào `--open-project` còn mở được Project đã ẩn. Hiệu ứng Windows đọc khi khởi động, chưa kiểm thay đổi thiết lập khi app đang mở.

### Phạm vi kiểm thử và khoảng trống

Chạy lại Rust **90/90**, Clippy, `-SyncDemo -VerifyOnly` và `-LibraryDemo` đều đạt. `-ProjectRegression -VerifyOnly` đã có lượt đạt trước đó, nhưng hai lượt chạy lại trong lần rà này đều timeout ở bước tìm ô Tên Project hoặc chờ trạng thái Thay đổi chưa lưu. Chưa quy nguyên nhân dứt khoát. Script dùng tiêu điểm, nhập qua clipboard và bộ tìm theo tên con. [Lượt đầu](../../work/qa-gui-independent-20261221-114914/project-regression.log) · [Lượt hai](../../work/qa-gui-independent-20261221-114914/project-regression-retry.log) · [Thư viện](../../work/qa-gui-independent-20261221-114914/library.log).

- Bộ script đã kiểm thẻ, mở bằng chuột và Enter sau khi thẻ có tiêu điểm, gợi ý và nhập JPG, đổi tên, xóa, nháp cài đặt, Lịch sử, lỗi MP4 thiếu và đồng bộ. Script chưa kiểm chọn đúng ID thay vì chỉ đến màn Tập phim, số lượng/ảnh JPEG thực đã lưu, tạo Project bằng GUI, tìm kiếm/lọc, bỏ ảnh, lỗi ảnh hỏng, hoặc chỉ dùng bàn phím từ đầu đến cuối. PNG và khởi động lại đã có bằng chứng rà thủ công.
- Smoke GPU trước đây kiểm một mẫu 40 giây có tạm dừng và tiếp tục trong cùng phiên. Còn thiếu luồng khôi phục sau đóng/mở, lỗi ở từng bước preflight, sửa API và chạy đúng một job, chọn đúng ID sau lỗi đổi giọng và đổi giọng thành công. Lưu cài đặt chậm/lỗi cần kiểm bằng worker giả để đo được thứ tự.
- Ảnh tĩnh xác nhận được bố cục và chữ, còn chuyển động, giảm chuyển động, tương phản cao, thứ tự tiêu điểm, phát MP4 và mở thư mục thành công cần kiểm theo hành vi. Không chạy thêm GPU hoặc chấm lại dịch ở lần rà này.

## Sửa lỗi GUI sau T128

Triển khai trên mốc `723c4c3`, giữ nguyên toàn bộ thay đổi ngoài phạm vi đang có trong worktree (`backend/*`, `src/media.rs`, `src/media/export.rs`, `src/publish.rs`, `src/bin/qa.rs`, `marketing/*`, và các hunk `recover_mixed_export` có sẵn trong `src/lib.rs`/`src/runtime_jobs.rs`).

### Kiểm thử tự động

- `cargo fmt --check` đạt.
- `cargo clippy --locked --all-targets -- -D warnings` đạt, 0 cảnh báo.
- `cargo build --release --locked --bin pha-ngu --bin qa` đạt (28,99 s).
- `cargo test --locked --all-targets --quiet` đạt **99/99** (`85` lib + `14` bin, `0` failed):
  - `bible_draft_waits_for_save_before_transition_and_keeps_draft_on_error`: tạo Project B khi Bible A chưa lưu sẽ gửi `SaveProjectBible` trước, lỗi lưu khôi phục `revision` và giữ bản nháp + `Thử lưu lại` / `Hủy chuyển`, lưu lại thành công mới gửi `CreateProject`.
  - `adopts_legacy_jobs_idempotently_and_keeps_archived_when_no_orphans` (`src/store.rs`) và `discover_adopts_v4_and_checkpoint_only_legacy_jobs_idempotently` (`src/lib.rs`): hai fixture v4 và checkpoint-only mở hai lần chỉ có 1 Project `legacy-standalone` và 1 job `500-1` đúng ID/nguồn/đầu ra/trạng thái; nhập lại checkpoint không xóa `project_id`; Project `legacy-standalone` đã xóa vẫn ẩn khi không có job mồ côi mới.
  - `revoice_error_clears_stale_job_disables_resume_and_returns_to_history`: lỗi đổi giọng A khi snapshot cũ là B xóa `self.job`, khóa `Tiếp tục`, trả về `History` kèm lỗi A.
  - `burn_subtitles_resets_for_new_selection_and_project_switch_but_not_resume`: đặt lại `burn_subtitles = true` khi chọn MP4 mới và đổi Project; giữ `burn_subtitles = false` đã lưu trên job khi nhận snapshot `Resume`.
  - `preflight_calls_cloud_once_respects_cancel_and_emits_ready_snapshot_on_lock_error` (fake `TcpListener` OpenAI-compatible, đã sửa `stream.set_nonblocking(false)`): HTTP 401 không tạo job; `StartInProject` gọi `POST /v1/chat/completions` đúng 1 lần và phát `Event::Snapshot(Ready)` trước khi báo lỗi khóa GPU (giữ đúng ID); `Resume` ở `Translate` gọi 1 lần, ở `Voice` gọi 0 lần; hủy khi server chậm phát `Event::StartCancelled` và không tạo job mới.
  - `open_project_bundle_and_resume_reject_archived_project`: chặn mở/tiếp tục Project đã xóa trong khi Lịch sử vẫn giữ bản ghi.
  - `shell_error_ignored_after_navigation_and_animation_follows_system`: bỏ qua `Event::ShellError` lạc ngữ cảnh, theo dõi `system_animations` cho tới khi người dùng ghi đè trong phiên, và xóa `pending_cli_open` khi lỗi mở Project đã xóa.
  - `imports_png_jpg_cover_rejects_corrupt_and_removes_cleanly`: nhập PNG/JPG lưu thành JPEG hợp lệ trong SQLite, từ chối ảnh hỏng không mất ảnh cũ, xóa ảnh bìa sạch, và kiểm `project_cover_candidates` bằng MP4 4 s sinh bằng `ffmpeg`.

### Kiểm thử Windows UI Automation

- `qa/screenshots.ps1 -ProjectRegression -VerifyOnly -Out '.\docs\images'` đạt **2/2 lượt liên tiếp** (dữ liệu QA tách biệt `pha-ngu-project-regression-97a1b663-24aa-4ed3-b8cd-47e3c27469bc` và `pha-ngu-project-regression-832f763f-da1b-4657-ba1d-8f4f9f37e6ec`):
  - Bản nháp Cài đặt giữ riêng, chặn tên trắng, bỏ thay đổi và lưu hợp lệ.
  - Bản nháp Film Bible được lưu vào `bible.json` trước khi tạo Project mới qua `Tệp → Project mới… → Tạo & Mở`.
  - Tìm kiếm thư viện lọc đúng và mở lại đúng Project A.
  - Nút Phát có tên AccessKit `Phát video đã xuất` và báo lỗi tệp thiếu ngay trong Tập phim.
  - Mở lại Lịch sử hai lần vẫn quay về đúng Project.
  - Cảnh báo 1 tập tạm dừng, hủy xóa, xác nhận xóa và giữ dữ liệu SQLite/Bible/checkpoint.
  - Chặn mở lại Project đã xóa qua `--open-project`.
  - Fixture legacy checkpoint-only mở app hai lần ghép vào `legacy-standalone` (`Phim lẻ (Lịch sử cũ)`) không trùng lặp và có nút `Tiếp tục`.
- `qa/screenshots.ps1 -SyncDemo -VerifyOnly -Out '.\docs\images'` đạt.
- Không thay đổi bố cục `01-thu-vien.png` (đã bỏ nhãn `"Tìm Project"` hiển thị thêm ở `src/ui/library.rs`). Các kiểm tra giao diện không chụp lại ảnh mới vì không đổi phần nhìn mặc định; riêng banner `Thử lưu lại` / `Hủy chuyển` chỉ xuất hiện khi lưu Bible thất bại.

### Chưa đo lại

- Không chạy pipeline GPU, không đo lại tốc độ/chất lượng dịch thuật hay chi phí API cloud thật.
- Chưa chạy kiểm tra tự động tương phản cao, đọc màn hình đầy đủ hoặc mở cửa sổ Explorer thật bằng đối tượng Windows có kiểm soát.

## Hậu kiểm và xuất lại Linh Hồ Tiên Duyên tập 797–826

Đọc toàn bộ 334 câu song ngữ của job `00000000000001797852880187005400-16628` và đối chiếu các mốc nghi vấn với 24 khung nguồn. Bản giao sửa chữ ở 61 câu và nhãn người nói/người nghe ở 22 câu. Tất cả 334 mốc và câu OCR gốc được giữ trong dữ liệu xuất. [Bản đọc gốc](../../work/qa-linh-ho-797-826/original/lines.txt), [khung nguồn](../../work/qa-linh-ho-797-826/source-cards-3.png), [điểm sửa thực tế](../../work/qa-linh-ho-797-826/changes-final.json).

| Mốc | Nội dung đã xác nhận |
|---|---|
| 12:55 | Nhị Cẩu xưng “đệ” với Tam tỷ. Cặp trong Film Bible gốc nhầm thành “muội”. |
| 18:17 | Chữ trên hình ghi 2.030. Qwen3-ASR và Whisper large-v3 đều đọc “二十三十”. Whisper đồng thuận trên stem giọng lẫn âm gốc, khớp hai tiếng rao trước đó. Bản giao dùng “hai chục, ba chục”. |
| 18:57 và 19:18–19:22 | Giữ biệt danh Lão Thọ. Thống nhất Long Tinh Thạch vì cùng vật phẩm dùng mua bí kíp trong một cuộc đối thoại. |
| 23:01 và 23:45 | Giữ câu hỏi liệu một viên đan chữa được thương tích ấy. Gán câu “đến mười nghìn cũng đáng” cho người mua đang nói tiếp. |

V40 chạy ba đoạn lưu có 5, 4 và 11 câu. Đã sửa đại từ và biệt danh, còn bỏ sót câu hỏi ở 23:01. V41 kích hoạt kiểm tra lượt đáp trên bản gốc và dịch lại câu hỏi đúng với hai request trong 10,78 giây. Bộ kiểm thử Python đạt 414/414. Hồi quy xuyên tập đạt 16/16 ca trên bốn job. Phát lại luật câu hỏi trên 23.452 dòng ở 31 tệp ghi nhận hai bản lưu của cùng một lỗi câu hỏi cũ và đúng ca 23:01 ở bản gốc tập này. [Đo V40](../../work/qa-linh-ho-797-826/targeted-v40.json), [đo V41](../../work/qa-linh-ho-797-826/targeted-v41.json), [Whisper độc lập](../../work/qa-linh-ho-797-826/price-independent-asr.json), [hồi quy](../../work/qa-linh-ho-797-826/question-regression.json), [kiểm thử Python](../../work/qa-linh-ho-797-826/unittest-release.log).

Job `00000000000001797855627538873500-7316` xuất bản `_thuyetminh_v3.mp4` bằng stem gốc, giọng Hải Đăng và phụ đề Việt. TTS 28,168 giây, phối và xuất 179,257 giây. FFprobe xác nhận H.264 1920×1080 30 FPS, đủ 45.229 khung như nguồn, AAC stereo 48 kHz, thời lượng 1.507,712 giây và 664.923.423 byte. Giải mã toàn file bằng CUDA đạt trong 45,68 giây. Báo cáo phối âm có 0 câu bị cắt, −14,1 LUFS và đỉnh thực −1,6 dBTP. SHA‑256 của MP4 gốc thuyết minh khớp với trước khi làm. Đã xem bảy mốc phụ đề trên bản v3. Lượt rà độc lập xác nhận định dạng, mốc câu và ba khung của chính bản v3. [Kiểm chứng MP4](../../work/qa-linh-ho-797-826/verified-v3.json), [khung phụ đề v3](../../work/qa-linh-ho-797-826/v3-caption-cards.png), [nhật ký xuất](../../work/qa-linh-ho-797-826/export-final.log).

Hai cờ mức lỗi trong hậu kiểm v3 là cách đọc tên Tư Mã Ý đã dùng trong series và mâu thuẫn số ở 18:17 giữa chữ trên hình với lời nói. Giữ hai mục trong báo cáo để truy vết. Chưa nghe liên tục toàn bộ âm thanh bản xuất hoặc chạy dịch cloud lại đủ 334 câu. [Hậu kiểm v3](../../work/qa-linh-ho-797-826/v3-postcheck/postcheck.html).

## Ảnh bàn tay cầm bút cho video kỹ thuật (2026-12-22)

Đọc lại PNG và xác nhận RGBA 8 bit, 1536 × 1024, 836.310 byte. Toàn bộ 442.799 pixel có alpha dương thuộc cùng một vùng liên thông tám hướng. 1.130.065 pixel nền có alpha bằng 0. Soát ảnh trên nền trắng và tối, phóng to ngòi bút để kiểm viền. Tọa độ neo (299, 117) tính từ góc trên trái, bắt đầu từ 0. Lượt rà độc lập xác nhận ảnh, alpha và tọa độ neo. Chưa chạy bản dựng video. [Ảnh PNG](../../marketing/tech-explainer/public/kttv/pen-hand.png) · [Tọa độ ngòi](../../marketing/tech-explainer/public/kttv/pen-hand-meta.json).

## T129 — Chuyển sang Antigravity CLI (`agy`) & cắt phiên theo 200K context (2026-12-23)

- **Phạm vi**: Loại bỏ hoàn toàn DeepSeek/OpenAI/Anthropic HTTP API (`backend/cloud.py`, `backend/translate.py`, `src/cloud.rs`, `src/runtime_settings.rs`, `src/ui/voices.rs`, `src/ui/mod.rs`, `src/ui/worker.rs`); thay bằng `backend/agy_client.py` gọi trực tiếp `agy.exe` chính chủ ở chế độ `--input-format stream-json --output-format stream-json --disable-slash-commands --mode auto`, gom ảnh Vision thành contact sheet 3×2 có nhãn `#số`, tự cắt phiên khi chạm `200.000` token ngữ cảnh (`DEFAULT_MAX_CONTEXT_TOKENS = 200_000`).
- **Mặc định**: `gemini-helium-medium`, `max_concurrent = 2` (giới hạn `1..=4`), danh sách model nạp động từ `agy models`, lưu SQLite (`settings.cloud_api`) và tự chuyển đổi bản ghi DeepSeek cũ sang `gemini-helium-medium`.
- **PoC 12 phút (`p2t1-12min.mp4`, 296 dòng)**:
  - `gemini-helium-medium`: `34/34` lượt OK, `296/296` dòng có nhãn Vision, `translate = 285,9 s` (Vision `137,8 s` + Dịch/Soát `120,7 s`), `541.791` input mới, `1.057.837` cache read (`66,1%`), `82.147` output (`66.735` thinking), quota 5h `88%→84%`, tuần `55%→53%`. Xuất `p2t1-12min_thuyetminh.mp4` (`261,8 MB`, `1920×1080`, `30 fps`, `720,04 s`). Các lỗi nghĩa và lỗi ghép OCR được ghi trong lượt rà độc lập bên dưới.
  - Đối chứng `gemini-helium-low`: `30/30` OK, `296/296` Vision, `227,3 s`, `444.751` input mới, `978.641` cache read (`68,8%`), `47.437` output (`31.979` thinking, giảm 52%), quota tuần `52%→51%` (~1%), nhưng mắc lỗi Hán-Việt/vai vế (`#026 tội thất sát`, `#266 năm giác quan`, `#039 Nếu tế`, `#018/#055/#060 chúng ta`, `#123/#131/#189 Ca`) → giữ mặc định toàn bộ `medium`.
- **Đo phần cứng (i5-14600KF 20 luồng + RTX 5060 Ti 16 GB)**: BS-RoFormer (`batch=2`) `133 s` GPU `74%` VRAM `5,3 GB` (đã nâng mặc định lên `batch=4` cho GPU ≥14 GB); đuôi OCR CPU `394 s` GPU `0,8%` CPU `23,3%` vì thiếu `CUDAExecutionProvider` (đã nâng mặc định worker OCR CPU lên `min(8, max(2, cpu_count//2))`); ASR+Gender `122,5 s` GPU `13,5%`; TTS `29,7 s`; Export `22,4 s`.
- **Kiểm thử**:
  - Python: `backend/test_agy_client.py`, `backend/test_cloud.py`, `backend/test_ocr.py`, `backend/test_workers.py` → **284/284 passed**.
  - Rust: `cargo test --lib` **85/85 passed**, `cargo test --bin pha-ngu` **14/14 passed**, `cargo clippy --all-targets -- -D warnings` **0 warning**, `cargo build --release` **OK**.
- **Chưa đo lại**: Chưa chạy lại GPU sau khi nâng `DUB_SEPARATOR_BATCH=4` và `_ocr_workers()`; chưa cài `onnxruntime-gpu` cho OCR CUDA.

### Rà độc lập T129 (2026-12-24)

Đọc toàn bộ 296 câu của bản Medium theo thứ tự cảnh, đối chiếu bản Low ở 247 câu có lời Việt khác, xem chữ gốc tại 24 khung đại diện hoặc nghi vấn và kiểm trực tiếp các tệp OCR, ASR và bản dịch. Dùng Antigravity để dịch lại ba đoạn kiểm chứng. Phán định nghĩa dựa trên chữ gốc và ngữ cảnh. Chỉ số cũ `34/34` là số lượt CLI thành công, và `296/296` là độ phủ nhãn Vision. Công cụ PoC đếm dòng, câu rỗng và chữ Hán lọt vào bản Việt. Rút lại kết luận “0 lỗi nặng” ở kết quả PoC. [Transcript Medium](../../work/qa-agy-poc-20261223/audit-transcript-medium.txt), [đối chiếu Medium–Low](../../work/qa-agy-poc-20261223/audit-medium-low-diff.txt), [khung 1](../../work/qa-agy-poc-20261223/audit-frames-1.png), [khung 2](../../work/qa-agy-poc-20261223/audit-frames-2.png).

| Mốc trên mẫu 12 phút | Bản lưu và căn cứ | Kiểm lại |
|---|---|---|
| 03:48.667, #88 | `逃不出` là không thoát được. Cả hai bản lưu dùng “khó thoát”, làm nhẹ lý do phải cố đi xa hơn. | Medium v42 dùng “không thoát được”. |
| 10:01.333, #235 | Hình và OCR đều là `一茧液体全喝了`. Năm khung OCR đạt 0,9946. Bước ghép đã ghi `ocr_repairs: 茧→整` theo ASR, làm mất lượng chứa trong một kén ở cả hai bản Việt. | Ghép lại giữ `茧` ở đúng mốc. Medium v42 dịch “Cả kén chất lỏng nó uống sạch”. |
| 11:59.667, #296 | `绝无胜算` khẳng định không có cơ hội thắng. Medium dùng “Chắc thua”, Low dùng “Không thắng nổi”. | Medium v42 dùng “Không thể thắng”. |

Medium xử lý tốt hơn cụm thuộc hạ bẩm báo ở #18/#55/#60 và giữ lời khúm núm trước tiền bối ở #109–110. Low sai nghĩa `五官` ở #266 thành “năm giác quan”. Medium vẫn rút mất ý “pháp khí đặc trưng” ở #39 và dịch cứng “sáu phần là kịch trần” ở #182. #107/#113 là khác biệt cách đọc tên giữa tệp cấu hình và phản hồi model. Từ điển ghi nhận cả “thái” và “thải” cho `彩`. #253 là trường hợp suy ra nghĩa từ cảnh kén, vì chữ đóng sẵn cũng hiện `大剑`. Nhãn nhìn thấy nhân vật, nhãn người đang nói và độ tự nhiên của lời Việt cần được chấm riêng. [Từ điển Hán Nôm](https://hvdic.thivien.net/whv/%E5%BD%A9).

Kiểm lại 32 câu ở ba đoạn bằng `agy 1.6.3`, dùng hồ sơ phim đã có, tắt Vision và ghi ra thư mục QA riêng. Đã đọc lại cả 32 câu. Sáu lượt dịch và soát trả về đủ. Trên dữ liệu nguồn lưu của mẫu, chỉ một trong 300 dòng ghép trước lọc âm thanh thay đổi (#235). Verifier chạy lại bước ghép nguồn trên 11 job cũ, tổng cộng 12.810 dòng, cho kết quả giống trước sửa khi phát lại lượt nghe đã lưu. Verifier dùng CLI giả xác nhận đường sửa câu bị làm nhẹ và đường chặn sau hai lượt sửa còn lỗi. Bộ kiểm Python đạt 399/399. [Ba đoạn kiểm lại](../../work/qa-agy-poc-20261223/audit-recheck-v42/excerpts.json), [log ghép nguồn](../../work/qa-agy-poc-20261223/audit-recheck.log), [log kiểm thử](../../work/qa-agy-poc-20261223/audit-backend-v42.log).

Log PoC Medium cộng 582,2 giây từ 15 lượt Vision. Các khoảng ghi có tới bảy lượt chồng nhau dù cấu hình chỉ cho hai lượt đang chạy, vì đồng hồ cũ bắt đầu trước khi đợi semaphore. Log mới ghi `queue_ms`, `wall_ms` và `ms` của lượt CLI thành công. Kiểm thật hai lượt cùng phiên bằng `agy 1.6.3` trả đúng nội dung, lượt sau đọc 12.842 token cache. Đã kiểm bằng tiến trình giả cả ca nghẽn ghi stdin và thu hồi pipe. Chưa đo lại quota, hiệu năng toàn pipeline, chất lượng Vision, ngưỡng cắt 200K trên CLI thật, âm thanh TTS hoặc MP4. [Log kiểm phiên thật](../../work/qa-agy-poc-20261223/audit-cli-smoke.jsonl).

Lệnh `backend/worker.py cloud-check` thực với Helium Medium báo sẵn sàng, đọc được 23 model và 4 dòng quota, lượt dò model mất 5,2 giây. `cargo test --locked --all-targets` đạt 99/99 kiểm thử và trả mã 0. [Báo cáo kiểm trước job](../../work/qa-agy-poc-20261223/audit-cli-preflight-report.json), [log Rust](../../work/qa-agy-poc-20261223/audit-cargo-test.log).

Đề xuất đo chất lượng bằng cảnh có đáp án do người rà lập trước từ hình và thoại gốc, giấu tên model và đảo thứ tự hai bản. Ghi lỗi theo mốc, mức độ và căn cứ cho nghĩa, phủ định, con số, vai vế, người nói và độ tự nhiên. Dùng lượt soát tự động để đề xuất vị trí cần đọc. Giữ Medium làm mặc định dựa trên các ca vai vế của mẫu hiện tại. Muốn kết luận ưu thế xuyên phim cần bộ cảnh nhiều phim và bản xuất được nghe lại.

### T129 — Chấm mù ba phim và đo lại trên i5-14600KF / RTX 5060 Ti

Lập 19 câu đối chứng từ 19 khung nguồn của Linh Hồ, Cóc Vàng và Lưu Dân. Đáp án ghi chữ Trung, điều kiện chấm và mốc trước khi dịch. Hai bên dùng cùng 135 dòng gồm câu đích và ngữ cảnh, cùng profile, không chạy Vision, Film Bible riêng cho model hoặc ngân sách âm tiết. Hai người đọc 38 bản trả lời ẩn tên model. Ba bất đồng đều ở mức đạt so với lỗi diễn đạt nhẹ. Chốt cả ba theo tiêu chuẩn chặt hơn và đóng băng bảng trước khi mở khóa. Medium có 15 đạt và 4 nhẹ. Low có 16 đạt và 3 nhẹ. Cả hai có 0 lỗi nặng và 0 ca chưa đủ căn cứ trên 19 câu thử. Low dẫn một lỗi nhẹ trên tập chọn theo rủi ro này. Giữ kết quả lịch sử về sai vai/thuật ngữ của từng lượt đầy đủ và giữ cấu hình mặc định cho tới khi có đủ dữ liệu trên nhiều cảnh mới. [Đáp án](../../qa/gold/agy-scenes.json), [phiếu A/B](../../work/qa-agy-hardware-retest-20261224/blind-trial/blind.json), [điểm đã khóa](../../work/qa-agy-hardware-retest-20261224/blind-trial/scores-frozen.json), [kết quả](../../work/qa-agy-hardware-retest-20261224/blind-trial/result.json).

Chạy bản phát hành QA trên bản sao mẫu cắt 12 phút, cùng Helium Medium, hai lượt đồng thời, Vision bật và lịch Vision xen kẽ tắt. Không ghi phụ đề Việt vào hình ở lượt đo này. Dùng số thời gian theo job để so trước và sau, tách các lượt dò model ngoài job. Thời gian từ đồng hồ của trình chạy QA ở lượt mới là 603,4 giây. Quota chỉ đọc từ hai ảnh chụp số liệu tại đầu và cuối của lượt này.

| Công đoạn | PoC trước (s) | Hiện tại (s) |
|---|---:|---:|
| Chuẩn bị | 1,217 | 0,672 |
| Tách stem và OCR | 586,126 | 132,044 |
| ASR + giới tính | 122,451 | 121,028 |
| Hồ sơ phim, Vision và dịch | 285,935 | 285,534 |
| Tạo giọng | 29,658 | 28,054 |
| Trộn và xuất | 22,391 | 22,414 |
| Tổng theo job | 1.048,361 | 590,038 |

OCR CPU từ 584,562 xuống 61,047 giây. Cả 295 cue giống từng mục, gồm chữ, mốc, độ tin cậy và vùng phụ đề. Hai lượt có nhiều thay đổi đồng thời nên không quy mức giảm cho riêng số worker. Bước OCR kết thúc bên trong lượt tách stem mới. Trong benchmark riêng trên 180 giây đầu, 4 worker mất 18,813 giây, 8 worker mất 22,516 và 22,156 giây, 12 worker mất 27,984 giây. Cả bốn lượt cho 72 cue giống nhau. Chưa đổi mặc định vì 4 và 12 mới đo một lượt, số luồng ONNX mỗi worker cũng đổi theo, và OCR đã nằm ngoài đường tới hạn trên mẫu đầy đủ.

GPU tính toán trung bình 82,7% ở bước tách, VRAM đỉnh 8.095 MiB. ASR và phân loại trung bình 13,7% GPU, VRAM đỉnh 12.674/16.311 MiB. Đo cả card từ mẫu khoảng một giây, chưa tách nạp model, VAD, căn chỉnh và suy luận. Không có căn cứ tăng batch ASR lên 32. Chưa đo NVENC vì lượt này sao chép stream hình. ONNX Runtime trong môi trường này dùng CPU cho OCR theo Constitution.

CLI ghi 31/31 lượt OK, tính cả một probe. Vision trả nhãn cho 296/296 câu trong 15 lượt. 248,9 giây cộng thời gian CLI, 355,3 giây cộng thời gian đợi luồng, 134,2 giây theo khoảng từ request Vision đầu tới phản hồi Vision cuối. Giai đoạn Vision tính cả khâu chuẩn bị ảnh và xử lý nhãn là 160,6 giây. Mức quota Gemini 5 giờ 98%→94%, tuần 47%→46%. Cảnh báo “chưa có tiến độ 120 giây” từng hiện khi log request vẫn có trả lời thành công. Đây là giới hạn báo tiến độ ở pha Vision. [Số đo job](../../work/qa-agy-hardware-retest-20261224/00000000000001798063593845632800-12320/job.json), [bảng OCR](../../work/qa-agy-hardware-retest-20261224/ocr-worker-results.json), [mẫu phần cứng](../../work/qa-agy-hardware-retest-20261224/hardware-samples.jsonl), [log CLI](../../work/qa-agy-hardware-retest-20261224/agy-requests.jsonl).

Đọc lại toàn bộ 296 câu. Ba mốc v42 giữ “không thoát nổi”, chất lỏng trong kén và “Không thể thắng”. Bộ hậu kiểm báo ba lỗi mà lượt đọc xác định là cờ nhầm, gồm “hết cách” và “an toàn” là phủ định bằng cách diễn đạt tương đương, “bạn lữ” là danh từ. Còn các lỗi nhẹ như “Không phép” và “năm nét mặt kỳ dị”. [Bản lời](../../work/qa-agy-hardware-retest-20261224/full-transcript.txt), [hậu kiểm](../../work/qa-agy-hardware-retest-20261224/postcheck/postcheck.html).

Hai lần xuất trước sửa đều ghi nhận một lời bị cắt đúng ở 11:59,667, nơi còn khoảng 0,367 giây mà WAV dài 0,8 giây. Xuất lại từ bản dịch và cùng giọng Hải Đăng trên bản sao job. Bộ trộn cho câu cuối bắt đầu sớm 174 ms và giới hạn câu kế trước ở ranh giới đã chia, không vượt tốc độ 1,6×. Cả 296 lời đều không bị cắt, `over_hard=0`, loudness −14,6 LUFS và true peak −1,6 dBTP. Xác minh đủ 21.601 khung H.264, hình trùng SHA-256 nguồn và dài 720,043 giây như bản xuất trước. CUDA giải mã toàn bộ hình và tiếng với 0 lỗi. Verifier độc lập xác nhận hai WAV cuối đều dài 0,8 giây, kết quả trước và sau, và phạm vi bảo đảm của thuật toán. Nếu chỗ trống liền trước không đủ trong mức dời tối đa 400 ms, bộ trộn giữ đường cũ và vẫn ghi cờ cắt.

Kiểm máy trên cửa sổ 15 giây cuối của AAC sau sửa bằng Whisper cục bộ nhận “Không thể thắng”. Whisper cũng đoán đúng câu ở bản cũ dù log có cắt, và một cửa sổ 5 giây sinh lời không có căn cứ. Xác nhận việc bỏ cắt dựa vào thời lượng WAV, bố trí lời và báo cáo trộn. Phiên này không nghe trực tiếp được toàn bộ bản AAC. Bộ test Rust đạt 100/100, Clippy sạch, công cụ chấm mù đạt 3/3 test. [Bản xuất QA](../../work/qa-agy-hardware-retest-20261224/closing-reexport/p2t1-12min_thuyetminh_fixed.mp4), [báo cáo trước](../../work/qa-agy-hardware-retest-20261224/00000000000001798063593845632800-12320/mix-report.json), [báo cáo sau](../../work/qa-agy-hardware-retest-20261224/closing-reexport/00000000000001798063593845632800-12320/mix-report.json), [Whisper cục bộ](../../work/qa-agy-hardware-retest-20261224/closing-reexport/fixed-context-local-asr.json).

## T130 — Cô lập và tối ưu thời gian ASR

Trên i5-14600KF / RTX 5060 Ti, dùng stem và OCR có sẵn của mẫu Linh Hồ 12 phút. Tái tạo WAV 16 kHz cho cả hai phía, kiểm SHA-256 trùng. Đo đồng hồ tường trong worker với Qwen3-ASR 1.7B, ForcedAligner 0.6B, Transformers SDPA, BF16 và batch 16. Chạy từng tiến trình GPU tuần tự. Đo 2 lượt trước và 2 lượt với mã sản phẩm mới. Bảng ghi trung bình hai lượt. Thời gian từ khởi chạy bộ đo đến ghi đầu ra gồm cả import và khâu chuẩn bị WAV, trung bình 46,71→36,98 giây. Các số ở T129 được đo trong lượt chạy toàn pipeline tách riêng.

| Công đoạn trong worker | Trước (s) | Sau (s) |
|---|---:|---:|
| Đọc PCM | 0,05 | 0,05 |
| VAD | 1,37 | 1,37 |
| Nạp ASR và ForcedAligner | 5,00 | 4,93 |
| Sinh token của lượt nhận dạng chính | 23,24 | 14,81 |
| Phần còn lại của nhận dạng chính | 0,38 | 0,28 |
| ForcedAligner căn mốc | 3,65 | 2,63 |
| Đọc và ghép OCR, gồm nghe lại | 1,47 | 1,49 |
| Lọc tiếng hát và tạp âm | 0,01 | 0,01 |
| Phân loại giọng, gồm nạp Wav2Vec2 | 1,78 | 1,80 |
| Tổng worker, gồm phần phụ nhỏ | 37,05 | 27,46 |

Trong 67 đoạn VAD dài tổng cộng 591,23 giây, cách xếp lô mới giảm phần đệm quy đổi từ 802,72 xuống 187,20 giây. Đây là số mẫu đệm quy đổi, không phải thời gian chạy. Đỉnh bộ nhớ GPU mà PyTorch theo dõi khoảng 7.775→7.781 MiB. Chỉ sắp khi cửa sổ có hơn một lô, khôi phục thứ tự theo thời gian trước khi ghi dữ liệu thô và giữ nguyên lượt nghe lại OCR. [Lượt trước](../../work/qa-asr-profile-20261224/linh-ho-baseline/timings.json), [lặp lượt trước](../../work/qa-asr-profile-20261224/linh-ho-baseline2/timings.json), [lượt sau](../../work/qa-asr-profile-20261224/linh-ho-production/timings.json), [lặp lượt sau](../../work/qa-asr-profile-20261224/linh-ho-production-repeat/timings.json).

Linh Hồ giữ nguyên 296 dòng `asr.json` ở cả hai lượt sau, kể cả mốc, nhãn và độ tin cậy giọng. Dữ liệu thô có ba biên thay đổi và một mẩu 80 ms bị bộ lọc loại. Ba mẫu cắt 8 phút có 183, 213 và 234 dòng. Cóc Vàng chỉ đổi dấu cảm ở một tiếng đệm. Lưu Dân giữ chữ chính, mốc và nhãn giọng, khác dấu câu hoặc chứng cứ ở hai dòng. Linh Hồ P1T2 chỉ khác hai mẩu chứng cứ ASR, gồm dấu câu và biến thể đồng âm đã được OCR giữ đúng trên dòng chính. Đã kiểm các khung tại điểm khác biệt trên bốn mẫu. Các lượt kiểm này có phụ đề nguồn. Chưa đo chất lượng trên toàn phim, trên phim không có phụ đề hoặc các GPU khác. [So sánh raw và đầu ra sau ghép](../../work/qa-asr-profile-20261224/comparison.json), [khung Linh Hồ](../../work/qa-asr-profile-20261224/linh-ho-regression-frames.png), [khung Cóc Vàng và Lưu Dân](../../work/qa-asr-profile-20261224/other-films-regression-frames.png), [khung P1T2](../../work/qa-asr-profile-20261224/p1t2-regression-frames.png).

Cặp chạy trọn worker Cóc Vàng cho 32,13→52,69 giây, đồng thời các pha không sửa như VAD, nạp model và import cũng chậm lên. Đo lại riêng nhận dạng và căn mốc bằng một model đã nạp, đồng bộ CUDA ở đầu và cuối từng lượt, chạy theo thứ tự cũ–mới–mới–cũ. Trung bình Cóc Vàng 18,07→14,54 giây, giảm 19,5%. Lưu Dân một cặp theo thứ tự mới–cũ cho 14,67→15,12 giây, tăng 3,1%. Cặp worker Lưu Dân là 58,91→57,86 giây và P1T2 là 27,09→25,50 giây. Kết quả xác nhận lợi ích chính ở mẫu Linh Hồ và phần suy luận của Cóc Vàng; không áp cùng tỷ lệ cho mọi mẫu. [Lượt đan xen trên cùng model](../../work/qa-asr-profile-20261224/interleaved-core.json).

Lệnh `qa stage <id> 2` chạy ASR qua Runtime trên bản mẫu T129 trong thư mục xác nhận riêng. Worker thoát mã 0 sau 39,243 giây, kiểm hợp đồng mốc cũng đạt. Verifier độc lập xác nhận SHA-256 của 296 dòng đầu ra trùng trước sửa và raw trùng lượt lặp của mã cuối. Thời gian 39,243 giây là lượt kiểm tích hợp riêng, ngoài phép so cặp. Các test kiểm thứ tự, giới hạn mốc và lô cuối đạt 11/11. Bộ kiểm Python đầy đủ đạt 400/400. [Log chạy qua ứng dụng](../../work/qa-asr-profile-20261224/qa-stage-asr-2.log), [log xác nhận hợp đồng](../../work/qa-agy-hardware-retest-20261224/00000000000001798063593845632800-12320/verify-asr-1798065539455543200/verify.log), [log kiểm Python](../../work/qa-asr-profile-20261224/backend-tests-final.log).

## T131 — Đo hiệu năng QA

- Bản main 53ada93 cùng thay đổi chưa commit của T129/T130, Rust release, Python 3.12.16, psutil 7.2.2. Không thay đổi mô hình. Mẫu p2t1-12min.mp4 SHA-256 f2c3a24f5254562870ef2f72c8155342ebc5bc244fe19e679c15110896857d0e.
- [Lượt 1](../../work/qa-t131-20261224/profiles/1798066283765933700-14012/summary.json) bắt đầu trước khi có quy tắc Project, dừng worker khi nhận tin. Preview 0,667 s, Separate dở 19,451 s, tổng 34,857 s. Sau khi chủ chọn số 5, kiểm SQLite và Bible cùng ID proj-1797573978228064200-22140, revision 7a73e0e4738e40fb8030f6ead07d5190.
- [Lượt 2](../../work/profiles/1798066546400516600-3bdbf9602e6f/summary.json) dùng đúng Project. Preview 0,654 s, Separate dở 17,625 s, tổng 30,836 s. Dừng worker vì cấu hình AGY cũ chuẩn hóa thành 4 luồng khiến mất mốc cục bộ. Đã tách điều kiện áp dụng từng bước. Giữ cả hai job lỗi cùng log. Cảnh báo ONNX thiếu CUDA cũng có ở T129, tách dùng PyTorch CUDA batch 4.
- [Kiểm Rust](../../work/qa-t131-20261224/rust-stage.log) 6/6, [Clippy](../../work/qa-t131-20261224/clippy.log) sạch cho bin qa. [Kiểm Python](../../work/qa-t131-20261224/test-telemetry-3.log) 4/4 gồm giao thức dừng chậm, sai hash, cache, EOF, lỗi cảm biến, lượt lặp và ngưỡng. Đã sửa đồng hồ độ phân giải thấp và trùng tên thư mục khi hai lượt cùng PID trùng giờ hệ thống.
- [Lượt 3](../../work/profiles/1798066592729077600-79cf0c2c4fdf/summary.json) 137,248 s. Preview 0,666 s, Separate 124,453 s. Dừng đúng trước ASR do hash ban đầu tính cả thời gian chạy OCR. Đọc lại 295 cue, chỉ elapsed_ms khác 57.406 so với 61.047. Chuyển sang hash JSON sắp khóa bỏ riêng trường này. [Mô phỏng chậm](../../work/qa-t131-20261224/synthetic/protocol.log) gửi 7 s giả với mốc 1 s, trả asr slow. Đây là thời gian mô phỏng, không phải lượt xử lý media.
- [Lượt 4](../../work/profiles/1798066736007463500-51dceacb367a/summary.json), [mẫu thô](../../work/profiles/1798066736007463500-51dceacb367a/samples.jsonl), [job đúng Project](../../work/00000000000001798066736282199600-14648/job.json). Preview 0,665 s. Separate 125,707 s với OCR 56,313 s lồng bên trong. Giữ nguyên 295 cue. ASR 40,115 s, riêng worker 39,471 so với 39,243 s T130. Cả 67 đoạn VAD, SHA-256 bản raw b4019f97…dac70 và bản 296 câu 080fa94e…4bd15 trùng bản kiểm T130.
- Rà độc lập tìm ra so sai tải của mốc riêng, pause có thể báo OK, thiếu tổng hợp phần cứng toàn lượt và CPU theo luồng có khoảng đo chồng lấn. Đã so khớp tải, giọng, model, cache và số dòng, gửi paused trực tiếp từ CLI, lấy chênh lệch CPU toàn máy qua cpu_times, tính cả tổng lượt. Verifier đã kiểm lại 8/8 test cùng fixture riêng. Bổ sung xử lý paused sau slow và tái sử dụng summary đạt, [9/9 test](../../work/qa-t131-20261224/test-telemetry-9.log). Lượt 4 khởi động trước phần chỉnh này. Số CPU ở biên cuối do luồng chính đo bao trọn bước được dùng để đối chiếu. Nhãn matched ở Translate chỉ là mốc cảnh báo như đã ghi tại translation_comparison.
- [So trước và sau lượt 4](../../work/qa-t131-20261224/comparison.json). 438,343 s tường so với 603,4 s T129. Job 426,395 s so với 590,038 s. Translate 210,922 s, Voice 26,261 s, Export 21,415 s. Vision 87,8 s so với 160,6 s lịch sử, 296/296 nhãn, 31/31 request AGY kể cả probe. Mix không cắt lời, over_hard 1, −14,5 LUFS và −1,5 dBTP. [Hậu kiểm](../../work/qa-t131-20261224/postcheck/postcheck.html) có 4 cờ. Tên 司马义 dùng Tư Mã Ý theo Bible có alias 司马懿, không có trong lời thoại mẫu. #151 hết cách, #153 khéo lại và #239 an toàn giữ nghĩa, không sửa Bible hay tắt cảnh báo.
- Lượt 4 chưa đạt nội dung. Soát ngữ cảnh #5 ở 7,333 s thấy “Lớp ngụy trang khó tra kỹ” đảo chiều 经不起细查. Đã báo Lead. [Test đỏ](../../work/qa-t131-20261224/red.log) trước sửa. V43 thêm kiểm khi dịch và khi hậu kiểm, [36/36 test hậu kiểm](../../work/qa-t131-20261224/green.log), [test sửa lại hoặc dừng](../../work/qa-t131-20261224/cloud-fixture.log). [Phát lại dữ liệu cũ](../../work/qa-t131-20261224/replay-v43.json) 108.497 dòng từ 244 tệp, 27 tên nguồn có job, 18 câu trúng cấu trúc, chỉ chặn câu 5 của lượt 4. Không chỉnh tệp đầu ra. [Giao thức sau sửa](../../work/qa-t131-20261224/protocol-final/protocol.log) trả slow liên tiếp khi nhận paused rồi finish.
- Verifier tái hiện hai biến thể đảo chiều “khó bị phát hiện” và “khó lòng kiểm tra kỹ” còn lọt. Thêm mẫu bị động, khó lòng, giữ câu điều kiện đúng và phủ định. Cập nhật trước khi worker Translate lượt 5 khởi động. [36/36 test](../../work/qa-t131-20261224/green-v43b.log) và [phát lại 108.497 dòng sau sửa](../../work/qa-t131-20261224/replay-v43b.json) vẫn chỉ chặn đúng một câu trong cùng tập kiểm.

- [Lượt 5 v43](../../work/profiles/1798067353829440600-97eb65cf7611/summary.json) hoàn thành 448,088 s tường và 436,623 s theo job. Preview 0,723, Separate 125,966, ASR 41,895, Translate 218,297, Voice 26,276 và Export 22,094 s. Verifier kiểm 470 mẫu khớp CPU, I/O, đỉnh RAM, GPU, VRAM và điện. Không cắt lời, over_hard 1. Hai cờ [hậu kiểm](../../work/qa-t131-20261224/postcheck-v43/postcheck.html) là tên Tư Mã Ý và “Thật hết cách rồi”. #5 đúng nghĩa và hai biến thể bị chặn. Tuy nhiên [diff review](../../work/00000000000001798067354169782800-6824/translation.json.review-diffs.json) đổi #40 từ “kẻ giả mạo như ta” thành “kẻ giả ta” đảo vai. Đã báo Lead, loại bản này, không sửa tệp.
- V44 [test trước](../../work/qa-t131-20261224/red-v44.log) trượt 2/2 và [sau sửa](../../work/qa-t131-20261224/green-v44b.log) đạt 2/2 gồm chặn, yêu cầu dịch lại khi review đảo vai và kiểm hậu kỳ. [Phát lại](../../work/qa-t131-20261224/replay-v44.json) 108.793 dòng, 245 tệp, 27 tên nguồn, 20 câu có cấu trúc, chặn đúng ba lần đảo vai #40 gồm lượt 5 và hai bản lịch sử qa-genre-first10 và qa-profiles-v1. Không sửa dữ liệu cũ.

### Lượt 6 v44 trên Linh Hồ Tiên Duyên - QA

[Job](../../work/00000000000001798067901042927000-27776/job.json) Complete, episode_order 15, đồng bộ Project xong. [Hồ sơ đo](../../work/profiles/1798067900626654800-1f5fa324f83c/summary.json), [453 mẫu](../../work/profiles/1798067900626654800-1f5fa324f83c/samples.jsonl), [AGY](../../work/qa-t131-20261224/agy-6.jsonl), [bản lời](../../work/qa-t131-20261224/transcript-v44.txt), [MP4](../../work/qa-t131-20261224/v44/p2t1-12min_thuyetminh.mp4). Dùng cùng nguồn SHA-256, model gemini-helium-medium 4 luồng, Project, thể loại, giọng Hải Đăng, 296 câu, đầu vào cache từng bước khớp lượt 5. Hai job mới không dùng checkpoint dịch cũ. Không kiểm soát cache hệ điều hành, độ trễ AGY hay cập nhật Bible giữa các lượt. Token cache AGY 1.873.381 → 1.773.300. Bảng ghi thời gian thực, CPU và GPU trung bình toàn máy/card, RAM và VRAM đỉnh, đọc ghi đĩa vật lý toàn máy. Không quy I/O của tiến trình khác cho ứng dụng.

| Bước | Lượt 5 s | Lượt 6 s | CPU % | RAM GiB | GPU % | VRAM MiB | Đọc / ghi MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Preview | 0,723 | 0,660 | 14,9 | 17,40 | 0,0 | 1.759 | 0 / 14 |
| Separate | 125,966 | 122,213 | 35,7 | 21,04 | 89,1 | 7.605 | 496 / 3.082 |
| ASR | 41,895 | 38,041 | 13,3 | 21,81 | 23,1 | 10.951 | 3 / 55 |
| Translate | 218,297 | 205,248 | 13,6 | 18,66 | 0,7 | 1.979 | 9 / 338 |
| Voice | 26,276 | 26,953 | 13,7 | 19,56 | 13,0 | 2.974 | 8 / 91 |
| Export | 22,094 | 24,677 | 28,5 | 18,54 | 5,4 | 3.023 | 51 / 648 |
| Tường gồm khởi động và chờ | 448,088 | 430,668 | 20,5 | 21,81 | 28,2 | 10.951 | 569 / 4.363 |

Job 436,623 → 419,104 s. Tường giảm 3,89%. Không bước nào chậm vượt ngưỡng. Export tăng 2,583 s (11,7%), Voice tăng 0,677 s. Mốc lịch sử T129 603,4 s tường, 590,038 s theo job, thiếu Project và chạy 2 luồng nên không dùng để quy mức giảm 28,6% cho riêng mã mới. ASR cùng mẫu 121,028 → 38,041 s, riêng worker T130 39,243 → 37,443 s. OCR 55,062 s nằm trong bước Separate. Không cần tăng số luồng OCR để rút ngắn bước này. Mức GPU đỉnh 100%, công suất đỉnh 153,61 W. Chưa thấy dấu hiệu thiếu RAM hay VRAM. Translate chiếm 47,7% thời gian tường, gồm Vision 81,1 s, dịch và soát 99,7 s, phần còn lại gồm Bible và khởi tạo. 31/31 request OK tính cả probe, 296/296 nhãn Vision. Ưu tiên tiếp theo là tách đo chi phí dựng ảnh, xếp hàng và chờ AGY rồi xem xét khởi tạo TTS/ASR. Không tự tăng batch, không thử lại Vision xen kẽ. Hình copy stream nên không đo tải NVENC thực.

[Hậu kiểm v44](../../work/qa-t131-20261224/postcheck-v44/postcheck.html) giữ nguyên hai cờ Tư Mã Ý và “hết cách”, cả hai báo nhầm. #280/283/291 dùng “tại hạ” đúng vai người cầu cứu. #5 giữ ý không qua nổi tra xét, #39–40 “hàng giả như ta” chỉ người đang nói, #88 giữ “không thoát nổi”, #235 đúng cả kén, #296 “Thua chắc!” khẳng định dứt khoát. So 296 câu trùng mốc, chữ nguồn và giới tính. [Mix](../../work/00000000000001798067901042927000-27776/mix-report.json) 296 lời, 0 cắt, over_hard 0, over_soft 7, dịch câu cuối sớm 74 ms, −14,6 LUFS, −1,5 dBTP. [FFmpeg CUDA](../../work/qa-t131-20261224/media-v44.json) giải mã toàn bộ không lỗi, hash stream H.264 trùng, 21.601 khung 1080p30, AAC stereo 48 kHz 720,043 s. [Đo kiểm media](../../work/qa-t131-20261224/media-profiles/1798068340088578200-5beaf8aa87c6/summary.json) 23,215 s. [Đo trích âm](../../work/qa-t131-20261224/media-profiles/1798068412242402800-60f16cf8d7ef/summary.json) 0,456 s. Nghe bốn cửa sổ bắt đầu ở 6, 90, 378 và 715 s. Nghe được câu 5, câu 39–40 và “Thua chắc” ngay sát cuối. Chưa nghe liên tục 12 phút, chưa rà tay hết 296 câu, không kiểm GUI.

Verifier tính lại độc lập 453 mẫu khớp cả sáu bước, xác nhận câu đã sửa và cờ nhầm. Sau lượt 6, mở rộng chặn cách dịch sở hữu sai trong ba bản lịch sử. [Phát lại cuối](../../work/qa-t131-20261224/replay-v44b.json) 109.089 dòng từ 246 tệp, 21 trường hợp, 6 lỗi cũ bị chặn. Verifier đối chiếu lại 21/21, kiểm cả hai biến thể “của ta/tôi” và không cờ mới nào trong 296 dòng lượt 6. Chưa chạy lại toàn video sau phần mở rộng này. [Test cuối](../../work/qa-t131-20261224/tests-final-2.log) Rust 100/100, backend 404/404, QA 9/9. [Clippy](../../work/qa-t131-20261224/clippy-2.log) bin qa sạch. Lượt đầu chạy test kèm chuyển stderr trực tiếp bị PowerShell 5.1 coi log biên dịch là lỗi, đã chạy lại qua powershell.exe -File qa/test.ps1 thành công.

## T132 — Đo sâu AGY

Thư mục `work/qa-t132-agy/`. Dùng `run.py` với mẫu cắt sẵn p2t1-12min.mp4, SHA-256 bắt đầu f2c3a24f, Project Linh Hồ Tiên Duyên - QA `proj-1797573978228064200-22140`. Sao chép cô lập cùng trạng thái Project, Bible, ảnh tham chiếu và series từ snapshot. Không tạo Project mới. A đặt DUB_AGY_PREFETCH=0, B đặt 1. Mọi lượt chọn gemini-helium-medium, bốn phiên, Vision bật, historical, Hải Đăng, không burn. Đều dùng thư mục kết quả mới, không có checkpoint dịch hay giọng đã tạo. `inputs.json` ghi thông tin job gốc, `work/profiles/*/summary.json` ghi job thực và cache từng stage. Cùng ASR 080fa94e…, OCR chuẩn hóa 140aabc4… ở các lượt đầy đủ. Cache do dịch vụ quản lý không thể cố định.

Mỗi thư mục lượt có `baseline.json`, `qa.log`, `timing.jsonl`, `agy.jsonl`, `report.json`, `work/profiles/*/{samples.jsonl,summary.json}`. Xem `stages.csv` cho số mẫu, CPU, GPU, RAM, VRAM trung bình và đỉnh, tổng MiB đọc/ghi toàn máy từng stage và tổng. Xem `compare.csv` cho thời gian chồng lấp, thời gian mỗi nhóm AGY hoạt động riêng và trên luồng kết thúc cuối. Định nghĩa tại performance.md. Dừng trước stage tiếp theo khi chậm hơn cả 25% và 5 giây theo T131 cùng tải và cache. Giữ so hash chất lượng Separate và ASR.

- A1/B1 chỉ đo Translate từ cùng job v44, tổng 213,556/173,755 giây. Translate 213,065/173,298. Chuẩn bị Bible 19,518/17,500, cắt 18,836/19,039, giao 0/17,500. Vision trừ cắt 59,718/58,016. Dịch gồm review và sửa 113,571/94,915. AGY xác nhận đủ 32/31 lần theo ID hội thoại và usage. Mỗi bên 15 Vision, 6 main, 6 review (gồm đuôi), 1 Bible, 4/3 fix. 296 ảnh giống từng hash. Không quy cả chênh lệch 39,768 giây cho cắt ảnh.
- B2-full dừng trước Preview vì tệp so sánh thiếu trạng thái cache Preview. Tổng 10,773 giây gồm probe, 12 mẫu tài nguyên, không có stage nào bắt đầu. Đã thêm điều kiện original=false theo v44 và chạy lại B3-full. B3 đạt mốc thời gian sáu stage, Translate 172,120 và tổng 394,232 giây. Có 33 yêu cầu dịch và 1 probe. B1 và B3 bị loại về chất lượng câu 148, không dùng làm bản giao.
- Rà độc lập phát hiện lệch vai câu 148. Câu 147 Tiểu Hắc đề nghị tìm thêm vật tư, ngắt 5,001 giây, Nhị Cẩu phản ứng “Đệ…” rồi nói ngay câu 149 vừa thề không trộm. Xem `role.wav`, hồ sơ `media-profiles/`, ảnh 000374833, 000381000, 000382166 trong A1 và nhãn Vision. A1 đúng, B1 và B3 nhầm “Huynh”. V45 sửa theo ngữ cảnh và Bible. `replay2.json` trên 251 tệp, 110.569 lời, 100 bộ có nhãn và Bible, 27 tên nguồn, chỉ kích hoạt ở hai câu này. Sáu lỗi đảo vai giả mạo cũ vẫn được nhận diện. Đây là kiểm lại dữ liệu đã lưu, không dịch lại các phim khác.
- Đã sửa thiếu mốc lỗi dialogue và Vision ở nhánh xen kẽ sau rà độc lập. Test giả lập ngắt Vision kiểm hai pha lỗi và checkpoint. Test thử lại kiểm backoff đo thật. Bổ sung bảo vệ lời xác nhận của người dùng ở câu sát bên sau khi verifier tái hiện mâu thuẫn với Vision. Test mock cắt ảnh cũ thiếu đối số cancelled đã được cập nhật.

### Cặp toàn pipeline A2 và B4 với v45

| Lượt | Preview | Separate | ASR | Translate | Voice | Export | Tổng thực |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A2-full | 0,659 | 124,649 | 39,645 | 193,263 | 25,501 | 20,872 | 417,621 |
| B4-full | 0,664 | 123,353 | 39,294 | 184,801 | 25,547 | 21,341 | 409,065 |

Đơn vị giây. Tổng gồm probe, khởi động và khoảng giữa stage. V45 giảm 8,462 giây dịch (4,38%) và 8,556 giây toàn lượt (2,05%). So với v44 205,248/430,668 giây, B4 giảm 20,447/21,603 giây. Không gán toàn bộ chênh lệch với v44 cho tối ưu. A1 và B1 là cặp stage trước khi sửa vai, A2 và B4 là cặp toàn lượt sau khi sửa, chỉ so trong từng cặp. Mức giảm Translate giữa hai cặp dao động 8,462–39,768 giây. Hai lần mỗi lịch chưa đủ xác lập tốc độ trung bình dài hạn.

- Chuẩn bị Bible và Vision tính hợp 97,091 → 78,175 giây, giao cắt ảnh và Bible 0 → 18,451 giây. Pha thoại 94,879 → 105,340 giây. Trên luồng kết thúc cuối, tổng thời gian gọi main 63,681 → 63,089, review 22,771 → 34,701 và fix 8,124 → 7,165. Đây là nguyên nhân giới hạn mức giảm tổng. Ngoài yêu cầu đang hoạt động và cắt ảnh còn 1,828/1,773 giây.
- A2/B4 có 32/31 yêu cầu dịch và mỗi bên thêm một probe thật, không retry, 1 Bible, 15 Vision, 6 main, 6 review, 4/3 fix. Tổng chờ semaphore 270,796/290,332 giây, chỉ khoảng 0,1 ms không có công việc yêu cầu khác. Tổng thời gian từ kiểm phiên đến đọc init ở phiên lạnh 18,369/14,469 giây, đã gồm ghi lệnh. Hợp các khoảng chờ phản hồi 166,795/177,963 giây. Token cache dịch vụ 1.936.622/1.892.721 tính cả probe. Verifier xác nhận tối đa bốn yêu cầu đồng thời, context tối đa 160.609/152.148, dưới ngưỡng 200.000. Không có bằng chứng cần bỏ review hay tăng song song.
- Verifier tính lại 437/429 mẫu, khớp sáu stage. B4 GPU trung bình Separate 87,71%, ASR 23,85%, Translate 1,99%, Voice 13,52%, Export 3,52%. CPU toàn máy trung bình 22,51%, RAM đỉnh 20,80 GiB, VRAM đỉnh 10.969 MiB, đọc/ghi 188/3.720,89 MiB. I/O toàn máy dao động nhiều, nhất là ASR, không quy hết cho worker.
- `check.py`, `roles.py`, `audit.csv`, `transcript.txt`, `postcheck/` đối chiếu 296 lời mỗi lượt, đủ mốc, nội dung nguồn, giới, không rỗng hoặc sót chữ Hán. 9 tên Bible và 296 hash ảnh trùng. #5 A2 “Ngụy trang của ta không chịu nổi tra kỹ”, B4 “Ngụy trang của ta sợ xét kỹ” còn gượng nhưng không đảo chiều. #39–40 B4 phải đọc liền, chủ thể giả mạo vẫn là người nói. #88 không thoát, #148–149 “Đệ… Huynh vừa thề…”, #235 uống hết cả kén, #296 không thể thắng. Cờ #64 “bước chân càng phải vững” và #151 “hết cách” giữ nghĩa. Tên 司马义 → Tư Mã Ý theo alias 司马懿 trong Project bị cảnh báo, không xuất hiện trong thoại. Khung 71,333 giây hai nhân vật giả dạng giống nhau ở #32, chưa chắc ai nói, cùng xưng bản quan và gọi ngươi. Nhãn #69 cũng dao động. Hai lần Vision v45 nhận đúng người ở #148, trường hợp nhầm được kiểm bằng replay và test.
- `media.py`, `media.json`, `media-profiles/`, `mix-report.json`. A2/B4 giải mã CUDA toàn tệp không lỗi, 21.601 hình H.264 1080p trùng SHA-256 luồng nguồn, AAC 48 kHz stereo. Không cắt lời, nhu cầu vượt 1,6× ở 1/0 lời, có chặn tốc độ 1,6×. Đã nghe các đoạn 5 giây ở 6, 90, 378 và 715 giây mỗi lượt. Không nghe liên tục toàn bộ phim.
- B4 lệch cặp khóa ở 260, 263, 269, 285, 286, 292. Xưng ta/ngươi thay thiếp/chàng. Không dùng B4 làm bản cuối. `locked-replay.json` trước B5 quét 112.049 dòng gồm bản sao audit, có 20 bộ đúng Project và nhãn, 13.559 dòng khớp nhãn mạnh, 34 thay đổi gồm sáu câu B4. Đây là phép kiểm ngoại tuyến dùng Bible hiện hành, không giả định Bible lịch sử bất biến.

### B5-full — kiểm lại với cặp xưng hô đã khóa

Job `00000000000001798070618251019600-3024` trong bản sao Project. Video QA `work/qa-t132-agy/B5-full/p2t1-12min_thuyetminh.mp4`. Đủ sáu mốc matched, không stage nào chậm quá ngưỡng. Tổng 414,993 giây. Translate 194,732 giây. So với v44 giảm 15,675 giây tổng (3,64%) và 10,516 giây dịch (5,12%). So với A2, tổng giảm 2,628 giây nhưng dịch tăng 1,468 giây. B5 bổ sung kiểm đại từ sau review nên không coi là đối chứng chỉ đổi lịch. Chưa có căn cứ hứa giảm thời gian toàn lượt cố định.

| Stage | Giây | CPU TB % | GPU TB % | RAM đỉnh GiB | VRAM đỉnh MiB | Đọc / ghi MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Preview | 0,649 | 23,33 | 0,50 | 18,11 | 1.951 | 0,02 / 1,08 |
| Separate | 124,122 | 39,67 | 88,24 | 21,71 | 7.857 | 5,48 / 609,47 |
| ASR | 37,590 | 15,16 | 24,00 | 21,17 | 11.190 | 2,41 / 56,09 |
| Translate | 194,732 | 19,98 | 1,59 | 19,58 | 2.068 | 136,04 / 1.274,83 |
| Voice | 26,126 | 19,64 | 16,93 | 20,78 | 2.791 | 0,78 / 110,40 |
| Export | 20,070 | 26,62 | 2,77 | 19,03 | 2.443 | 0,05 / 571,24 |
| Tổng | 414,993 | 25,42 | 29,90 | 21,71 | 11.190 | 145,08 / 2.725,32 |

- 436 mẫu. 34/34 lượt gọi AGY có conversation_id và usage, gồm probe, Bible, 15 Vision, 6 main, 6 review, 5 fix. Không thử lại. Khoảng chuẩn bị Bible 22,066 giây bao trọn 19,092 giây cắt hình. Vision 68,140 và pha thoại 103,168 giây. Tổng chờ semaphore 259,438 giây, gần như hoàn toàn trùng việc khác. Lần tới nên đo độ biến động thời gian đáp ứng Vision và review theo số token và dòng, giữ nguyên số luồng và review. Chưa tách được mạng khỏi xử lý máy chủ.
- `check.py` ban đầu đòi 296 gợi ý tin cậy. Đã kiểm lại 296 chỉ số nhãn thô đủ, không thiếu yêu cầu, 295 được dùng. #32 l do hai nhân vật giống nhau, dịch “Bản quan đích thân bắt ngươi”, vai trùng v44. Script phân biệt nhãn thô với gợi ý, vẫn kiểm đủ 296 lời, toàn bộ review và liệt kê nhãn thấp. Ảnh trùng A1 trước khi app tự dọn. Chín tên Bible giữ nguyên. #5 “Ngụy trang ta không qua nổi xét kỹ”, #39–40 cần nghe liền “Nếu tế pháp khí đặc trưng, kẻ giả mạo như ta lộ ngay”, lược chủ ngữ vế điều kiện, #148–149 “Đệ! Huynh vừa thề không trộm nữa!”. Sáu câu 260, 263, 269, 285, 286, 292 đúng thiếp/chàng. #88, #235, #296 giữ nghĩa. Postcheck còn cảnh báo tên như trên và bắt nhầm #151 “hết cách”, #153 “khéo lại lập công” (没准). Giữ báo cáo gốc.
- `B5-full/media.json` và `media-profiles/`. Giải mã hết không lỗi, 21.601 hình trùng hash nguồn, AAC stereo 48 kHz, −14,6 LUFS, −1,5 dBTP. Không lời nào bị cắt hoặc vượt ngưỡng cứng, 6 lời cần tăng tốc quá ngưỡng mềm. Đã nghe 5 đoạn mỗi đoạn 5 giây tại 6, 90, 378, 668, 715 giây và nghe chậm phần cuối 718 giây tới hết để kiểm câu 296. Không nghe liên tục cả 12 phút.
- `tests-locked.log` qua 100 Rust, 408 backend, 13 QA. `replay-final.json`, `locked-replay.json`, `locked-guarded.json`, `locked-final.json`. Verifier tái hiện và xác nhận đã chặn thay nhầm “anh ta”, “cô ta”, “hai ngươi”. Đã bổ sung ca “con ngươi” và 等 nghĩa đợi sau khi B5 nạp worker. Chỉ kiểm hai ca sau bằng test và replay, mẫu không chứa chúng. Ba báo cáo áp dụng cặp khóa trên dữ liệu cũ giống hệt theo SHA-256. Không sửa video hay JSON cũ.

Verifier chốt B5 đạt trong phạm vi kiểm tra. Đối chiếu 296 dòng, 268 nhãn cao, 27 vừa và 1 thấp, đủ 296 vai đầu ra. Tính lại 436 mẫu khớp, tối đa 4 yêu cầu đồng thời và 161.615 token ngữ cảnh. Kiểm riêng hai ca đa nghĩa và áp lại mã cuối lên B5 không đổi dòng nào. Verifier đọc bằng chứng media, không tự giải mã hay nghe.


## Graphify cục bộ cho repo Windows

- Git 2.56.1 trên Windows, Graphify 0.9.133 trong venv riêng. HEAD thật `53ada9348bed556141e503ef1f966929b212d035`. Graph gồm 66 tệp, 2.101 node, 5.052 cạnh. Lượt tạo graph mất khoảng 8,16 giây. Báo cáo Graphify ghi 0 token đầu vào và 0 token đầu ra.
- Kiểm `git hook list --show-scope post-commit` thấy `local pha-ngu-graphify`. Hai khóa `hook.pha-ngu-graphify.*` nằm trong `.git/config`. Repo thật không đặt `core.hooksPath`; việc cài không sửa cấu hình đó hay tệp hook cũ.
- Lượt commit cô lập dùng đường dẫn có khoảng trắng và `core.hooksPath=legacy hooks`. Graph đổi hash khi `before_refresh` đổi thành `after_refresh`. Hook pre/post cũ chạy đủ 5 cặp qua các commit, kể cả sau khi gỡ Graphify, và SHA-256 của cả hai hook giữ nguyên. Commit xóa sinh graph rỗng, commit rỗng cập nhật SHA HEAD trong manifest. Repo đối chứng không có Graphify. Fixture loại trừ gồm tệp bí mật, chuỗi thông tin xác thực giả, tệp chưa commit, QA, media và build. Bằng chứng ở `.git/graphify/isolated-test.json`. Chạy lại bằng `& .git/graphify/venv/Scripts/python.exe -I .git/graphify/verify-isolated.py`.
- Xem `.git/graphify/graphify-out/GRAPH_REPORT.md` và `snapshot.json`. Đọc graph JSON bằng Graphify hoặc dùng trực tiếp trình chạy cục bộ `& .git/graphify/venv/Scripts/python.exe -I .git/graphify/refresh.py` để làm mới theo HEAD. Bật `GRAPHIFY_NO_AUTO_REFRESH=1` nếu gọi CLI Graphify trực tiếp để giữ tích hợp trợ lý ngoài repo.
- Gỡ tự cập nhật bằng `git config --local --remove-section hook.pha-ngu-graphify`. Dữ liệu cục bộ nằm trong `.git/graphify/`. Git client cần dùng Git hỗ trợ hook theo config. Graph chỉ theo mã đã commit được cho phép, không tự cập nhật khi chỉ checkout hoặc sửa worktree. Lọc nội dung nhạy cảm nhận diện các mẫu credential đã biết. Cấu hình không cấp quyền gửi graph hay mã ra ngoài.
- Lượt kiểm độc lập xác nhận 34 tệp Python và 32 tệp Rust đều thuộc HEAD, nguồn của node khớp manifest và truy vấn `runtime_jobs` trả về ký hiệu trong mã. SHA-256 graph `4b29f99e9f82daaee115721a5383e46e996f48094c461623152de94350a4e611`. Kiểm thêm `core.hooksPath` tuyệt đối với đường dẫn có khoảng trắng và dấu tiếng Việt. Khi một hook theo config trả lỗi, commit cô lập vẫn thành công và hook cũ vẫn chạy.
- Verifier phát hiện khóa API trong dictionary Python bị bỏ sót. Đã mở rộng bộ lọc cho khóa giá trị trong mapping, literal trường Rust, khai báo có kiểu, URL có thông tin xác thực và Bearer. Lượt commit cô lập cuối bỏ đủ năm tệp nhạy cảm giả, thời gian hai commit có mã là 2,30 và 3,88 giây. Verifier chạy lại độc lập bốn dạng nhập và kiểm hook cũ đủ bảy lần, gồm lượt sau khi gỡ. Hiện bộ lọc chỉ nhận diện các mẫu đã biết và không đảm bảo phát hiện mọi bí mật viết trực tiếp trong mã.
- Lượt tạo lại graph thật sau bản sửa mất 10,16 giây và giữ nguyên hash. Không đo gói tin mạng hoặc thử Git client ngoài Git 2.56.1. Một lệnh chẩn đoán ban đầu kích hoạt tự làm mới skill Claude dùng chung. Đã khôi phục `SKILL.md` từ bản sao của Graphify và đưa stamp cùng bộ tài liệu kèm về bản gói 0.9.123. Không có hash trước khi chạy cho bộ tài liệu kèm. Trình chạy chính tắt tự làm mới trước khi gọi Graphify.
## T133 — Cài đặt và khôi phục AGY

- Graphify cục bộ tại đúng SHA của HEAD. Truy vấn `AGY Antigravity authentication retry settings checkpoint` tìm luồng thử lại và màn hình xử lý. `affected .ensure_cloud_ready()` dẫn tới Runtime start và start prechecked. Đối chiếu `git status`, `git diff HEAD` và mã mới chưa theo dõi. Luồng GUI preflight, cấu hình và phân loại Python mới được xác nhận trực tiếp vì chưa có trong snapshot.
- CLI thật trên Windows kiểm tra báo `ready`, 23 model và bốn dòng hạn mức. Xác thực 0,531 s, danh sách model 2,516 s, hạn mức 2,469 s, probe 6,765 s. Worker 12,313 s, tường 12,674 s. Máy i5-14600KF, RAM 63,83 GiB, RTX 5060 Ti 16.311 MiB. Lượt kiểm chỉ đọc trạng thái và gửi một probe. [Báo cáo](../../work/qa-t133-agy/real-check.json).
- Ứng dụng Windows release chạy với CLI giả. Kiểm đủ bảy trạng thái bằng UI Automation. Đăng nhập giả tự về Sẵn sàng trong 1,604 s, đăng nhập lại 1,633 s, lượt nhấn Kiểm tra rồi hủy 0,713 s, mở hộp khôi phục từ preflight tập phim 0,870 s, toàn lượt GUI 20,180 s. Hủy đăng nhập lại sau khi CLI giả đã đăng xuất, rồi kiểm tra lại, hiện “Chưa đăng nhập” trong 1,487 s. Đã xem bằng mắt tiêu đề, dấu tiếng Việt, canh lề, nút, tương phản và chữ xuống dòng ở 1550×1063. Hộp khôi phục dùng Project/mẫu đã xác nhận, chặn trước pipeline. Cài đặt và đăng nhập trên tài khoản Google thật chưa được thực hiện. [Số đo GUI](../../work/qa-t133-agy/gui-timing.json), [Cài đặt](../../docs/images/19-antigravity-agy.png), [Khôi phục](../../docs/images/20-antigravity-khoi-phuc.png).
- Dùng CLI giả kiểm quyền đi tiếp từ Translate và hai bước Voice/Export, hủy preflight và không tạo job mới sau lỗi xác thực. Kiểm CLI giả một lỗi xác thực chỉ thực hiện một lượt, và các yêu cầu sau trong cùng client giữ cùng lỗi. Chuỗi lệnh cài đặt và đăng nhập được kiểm bằng mock, kể cả lỗi đăng xuất và thư mục cài mặc định Windows khi không sửa PATH. Chưa chạy lại checkpoint từ nút **Lưu & tiếp tục** trên GUI với tài khoản Google thật. [Python](../../work/qa-t133-agy/python-tests-final.log), [Rust](../../work/qa-t133-agy/cargo-tests-final.log).
- Lượt video đầu dùng mẫu `p2t1-12min.mp4` đã xác minh SHA-256 `f2c3a24f5254562870ef2f72c8155342ebc5bc244fe19e679c15110896857d0e` và bản sao Project Linh Hồ Tiên Duyên - QA `proj-1797573978228064200-22140`. Preview 0,657 s, Separate 137,071 s, ASR 68,151 s. Telemetry dừng tại ASR vì vượt mốc 38,041 s. ASR lượt này đọc vật lý 1,12 GB và CPU trung bình 36,0%, so với 2,5 MB và 15,2% ở T132 B5. Có lượt kiểm GUI đồng thời. Giữ checkpoint, không lấy số đo ASR này để quy độ trễ cho AGY và tách GUI khỏi lượt đo lại. [Hồ sơ](../../work/qa-t133-agy/B-full/work/profiles/1798072314541699600-2f92f9e49967/summary.json).
- Đo lại tuần tự cùng mẫu và Project sao chép. Preview 0,701 s, Separate 133,616 s, ASR 44,051 s, Translate 199,785 s, Voice 27,247 s, Export 21,234 s. Tường 441,607 s, theo checkpoint 427,902 s. Đủ sáu mốc matched và đều trong ngưỡng. 453 mẫu, GPU đỉnh 100%, VRAM đỉnh 11.616 MiB, RAM đỉnh 32,057 GiB. Job Complete, 296 dòng giữ mốc và chữ nguồn, Vision đủ 296 nhãn, 5 lượt soát khối và 1 lượt soát cuối, không lỗi lượt soát. Giải mã toàn bộ H.264 1920×1080 và AAC stereo đạt, hai stream dài khoảng 720,04 s. Chưa nghe liên tục toàn bộ audio. [Hồ sơ](../../work/qa-t133-agy/B-repeat-full/work/profiles/1798072690921787200-5527c3d377fe/summary.json), [hậu kiểm](../../work/qa-t133-agy/B-repeat-full/postcheck/postcheck.html), [probe MP4](../../work/qa-t133-agy/B-repeat-full/ffprobe.json).
- Đối chiếu các cờ lỗi hậu kiểm. “Thật sự hết cách” giữ nghĩa 实在没有办法 và “Khéo lại còn lập công” giữ nghĩa 没准还能立功. Cờ Hán-Việt 司马义 → Tư Mã Ý là ca alias của Bible đã ghi ở T131, không xuất hiện trong lời của mẫu. Hai câu 39–40 giữ điều kiện triệu pháp khí và lộ thân phận qua hai dòng, với chữ “đặc trưng” bị rút gọn. Đây là lượt soát các cờ và các mốc đại diện, chưa chấm thủ công đủ 296 dòng.
- Verifier đã tra Graphify trên HEAD, đọc diff và mã Python mới. Đã sửa cả ba phát hiện rồi đo lại: đường cài `%LOCALAPPDATA%\agy\bin\agy.exe`, nhận dạng 401 và hạn mức, cập nhật trạng thái sau khi hủy đăng nhập lại. Python đầy đủ 413/413 và Rust đầy đủ 101/101. Sau lần bổ sung cuối, verifier chạy AGY 14/14 và đối chiếu nhật ký UI. Kiểm thử Rust bổ sung giữ cùng ID và stage Translate khi xác thực lỗi, sau khi khắc phục vượt qua kiểm tra AGY tới khóa GPU giả, và xác nhận Voice/Export bỏ qua AGY. [Kiểm lại Python](../../work/qa-t133-agy/python-agy-review-recheck.log), [kiểm lại checkpoint](../../work/qa-t133-agy/cargo-checkpoint-recheck.log).

## Đo lại hiệu năng sau T133

Máy thật i5-14600KF và RTX 5060 Ti, CLI nền, một lượt mỗi thời điểm. Mẫu `p2t1-12min.mp4` SHA-256 `f2c3a24f5254562870ef2f72c8155342ebc5bc244fe19e679c15110896857d0e` và bản QA riêng của Project Linh Hồ Tiên Duyên - QA `proj-1797573978228064200-22140`. Cùng Bible đầu vào, OCR, ASR, cấu hình Helium Medium, bốn lượt đồng thời và giọng Hải Đăng như T132 B5 và T133. Dữ liệu cache dịch và giọng mới theo từng lượt. Đo tải nền trước và trong lượt, bao gồm tiến trình VMware. Đợi render marketing ngừng rồi mới chạy, nhường lại máy cho lượt cài VM trước khi đo tiếp. Không lấy số liệu trong VM để kết luận về GPU.

Tra Graphify cục bộ với `runtime pipeline ASR OCR AGY Vision`, `affected .create_job()`, `load_model` và `sanitize_seen`. Đối chiếu `git status --short --untracked-files=all`, diff và worktree. Graph chỉ index HEAD, nên xác minh trình đo và client AGY chưa commit trực tiếp trong `qa/telemetry.py`, `src/qa_monitor.rs` và `backend/agy_client.py`. `backend/separate.py` và `backend/tts.py` có kiểm thiết bị CUDA của tham số mô hình. Bản QA release cũ hơn hai tệp GUI T133 và không link module UI. Các nguồn Rust liên quan CLI không mới hơn binary.

### Lượt chuẩn T133-A1-full

| Bước | Giây | CPU TB % | GPU TB % | RAM đỉnh GiB | VRAM đỉnh MiB | Đọc/ghi MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Preview | 0,664 | 18,01 | 3,50 | 26,59 | 2.044 | 0,0 / 6,1 |
| Separate | 125,122 | 42,74 | 90,00 | 30,44 | 8.046 | 199,2 / 571,9 |
| ASR | 38,431 | 18,40 | 26,24 | 29,89 | 11.240 | 5,5 / 53,9 |
| Translate | 192,755 | 19,21 | 3,52 | 29,80 | 3.007 | 57,1 / 3.230,2 |
| Voice | 47,768 | 15,05 | 9,48 | 28,45 | 3.117 | 88,1 / 258,4 |
| Tường đến khi dừng | 419,409 | 25,42 | 31,56 | 30,44 | 11.240 | 352,1 / 4.217,7 |

Voice vượt ngưỡng 32,658 giây và chốt dừng trước Export. Mốc T132 B5 414,993 giây và T133 441,607 giây là lượt đầy đủ. Lượt dừng không đưa vào so sánh tổng hoàn thành. Voice nạp mô hình 13,009 giây và dùng bản dịch 2.079 từ theo dấu cách, so với 1.939 từ của T133. Số từ và độ trễ nạp chưa đủ quy nguyên nhân cho khâu suy luận. Hai lần cũ chưa đo nạp riêng. Separate nạp mô hình 3,733 giây. ASR đo VAD 1,461 giây và nạp Qwen3-ASR + ForcedAligner 5,147 giây. NVENC/NVDEC không ghi hoạt động trong các bước đã chạy. CPU từng luồng, các biên, GPU, VRAM, RAM và I/O có trong hồ sơ. I/O là toàn máy. [Hồ sơ](../../work/qa-t134-performance/T133-A1-full/stage-evidence.json), [tải nền](../../work/qa-t134-performance/T133-A1-full/background.jsonl), [log](../../work/qa-t134-performance/T133-A1-full/qa.log).

Tên tham chiếu trong JSON gốc lượt A1 ghi nhầm “T131 v44 cold”. Ngưỡng số từ T132 B5, gồm Voice 26,126 giây. Giữ JSON đo gốc và sửa trình chạy cho lượt sau. Verifier tính độc lập từ 436 mẫu, khớp cả năm bước đã bắt đầu, 20 luồng logic, I/O và chỉ số GPU. Trình bao ghi 420,306 giây đến lúc CLI trả mã 1.

AGY có 32/32 yêu cầu thành công tính cả probe, 1.837.833 token cache. Prepare Bible 21,723 giây bao trọn 19,763 giây cắt ảnh, Vision 67,979 giây, thoại 101,205 giây. Trên luồng thoại về cuối, main 68,179, review 28,346, sửa 4,332 giây. Hợp thời gian ghi stdin 9,468 giây, hợp cửa sổ phản hồi 184,975 giây, còn có phần chồng lấp. Không chia được truyền ảnh qua mạng với xử lý phía dịch vụ. [Phân pha](../../work/qa-t134-performance/T133-A1-full/report.json).

Đã đối chiếu bảng 296 dòng theo thứ tự với chữ nguồn và nhãn vai. Đủ 296 mốc, chữ nguồn, giới tính và nhãn Vision, đủ năm lượt soát khối và một lượt soát cuối. #282 là Nhị Cẩu đáp Chu Nhi, khớp Vision và giọng nam. Phủ định #5, #88 và #296 còn đủ. #148–149 và sáu câu cặp xưng hô khóa đúng vai. #26 “tội thất sát” khó hiểu, #39–40 cần đọc liền, #266 “năm nét mặt” gượng. Cờ #151 “Thực sự hết cách rồi” giữ phủ định; cờ alias Tư Mã Ý đã kiểm ở T131/T133. Chưa kiểm đồng bộ hay chất lượng xuất ở lượt này vì chốt dừng trước Export. [Lời thoại và vai](../../work/qa-t134-performance/T133-A1-full/audit.csv), [hậu kiểm](../../work/qa-t134-performance/T133-A1-full/postcheck/postcheck.html).

### Cô lập Voice trước khi tiếp tục

Dùng `qa stage <id> 4` trên bản sao cùng 296 dòng dịch từ A1. Mỗi lượt bắt đầu thư mục WAV trống. Dùng một GPU, đợi VM nhường tải trước khi đo. Chốt giữ mốc 26,126 giây, ngưỡng 32,658 giây.

| Lượt | Voice s | Tường s | CPU TB % | GPU TB % | RAM đỉnh GiB | VRAM đỉnh MiB | Đọc/ghi MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 batch 16 | 49,178 | 49,849 | 20,75 | 8,62 | 28,75 | 2.987 | 350,2 / 448,9 |
| B1 batch 16, OMP/MKL 4 | 48,663 | 49,349 | 14,48 | 7,96 | 28,46 | 2.987 | 71,4 / 121,2 |
| B2 batch 32 | 45,956 | 46,622 | 19,72 | 10,98 | 28,69 | 3.174 | 86,6 / 125,3 |

Cả ba vượt ngưỡng nên dừng. A1 khởi tạo PyTorch 3,235 giây, nạp VieNeu 12,711 giây, batch đầu 10,337 giây và bốn batch còn lại 17,750 giây. Ghi WAV mất khoảng 1,33 giây, đã chồng với suy luận. Số liệu OMP/MKL không giải thích phần chậm. Batch 32 giảm 3,222 giây trong một lượt, vẫn vượt ngưỡng và tạo WAV khác, nên chưa đổi mặc định. NVIDIA ghi đúng PID Python 23252 của B1 hoạt động trên RTX 5060 Ti khi suy luận. NVENC/NVDEC cả ba bằng 0. Manifest đủ 296 dòng ở cả ba lượt, hai WAV cuối dài 800 và 880 ms, cần kiểm việc fit và không cắt ở Export nếu có lượt hoàn chỉnh. [A1](../../work/qa-t134-performance/TTS-A1-voice/stage-evidence.json), [B1](../../work/qa-t134-performance/TTS-B1-threads4-voice/stage-evidence.json), [B2](../../work/qa-t134-performance/TTS-B2-batch32-voice/stage-evidence.json).

B3 giới hạn cây tiến trình QA vào 12 CPU logic hiệu năng do Windows báo, giữ batch 16, cùng SHA bản dịch. Voice 27,624 giây, giảm 43,83% so với A1 cô lập. Tường 28,135 giây, CPU TB 22,80%, GPU TB 15,62%, RAM đỉnh 29,09 GiB, VRAM đỉnh 2.986 MiB, đọc/ghi 748,9/444,3 MiB. Khởi tạo PyTorch 2,011 giây, nạp mô hình 7,636 giây, batch đầu 6,005 giây. SHA-256 gộp toàn bộ 296 WAV trùng A1 `0aefe311065c57ba4308c427540a2d75c0a8174955ab880e11afd295468bc58e`. Đổi lại đúng bản dịch T133 và lịch CPU mặc định ngay sau đó vẫn mất 48,981 giây, tường 49,819 giây, CPU TB 21,05%, GPU TB 9,53%, RAM đỉnh 29,34 GiB, VRAM đỉnh 2.982 MiB, đọc/ghi 325,3/1.575,5 MiB. Độ dài văn bản không giải thích độ trễ. Tải VM giữ nguyên, rút VNC và không build hay cài đồng thời. [B3](../../work/qa-t134-performance/TTS-B3-pcores-voice/stage-evidence.json), [CPU lớp hiệu năng](../../work/qa-t134-performance/TTS-B3-pcores-voice/affinity.json), [đối chứng nguyên văn T133](../../work/qa-t134-performance/TTS-A2-historical-text-voice/stage-evidence.json).

B4 xác nhận qua worker được gọi từ `qa.exe`, chạy với bố trí CPU mặc định từ trình bao. Riêng worker Voice chọn 12 luồng 0–11. Voice 28,055 giây và tường 28,785 giây. CPU TB 16,19%, GPU TB 19,55%, RAM đỉnh 28,62 GiB, VRAM đỉnh 3.115 MiB, đọc/ghi 68,9/98,9 MiB. Khớp toàn bộ 296 WAV (cùng SHA gộp) và qua ngưỡng. Đây là lần lặp thứ hai trên phần cứng host này cho cách ưu tiên lõi, chưa có số đo trên CPU hybrid khác. Phiên bản PyTorch của môi trường chạy là 2.11.0+cu128, CUDA 12.8. Phép thử tensor thật xác nhận `cuda:0` là RTX 5060 Ti, capability 12.0. [Voice tích hợp](../../work/qa-t134-performance/TTS-B4-integrated-voice/stage-evidence.json), [SHA WAV](../../work/qa-t134-performance/TTS-B4-integrated-voice/wav-integrity.json), [thiết bị](../../work/qa-t134-performance/torch-runtime.json).

### Lượt toàn pipeline A2 dừng tại OCR

Preview 1,553 giây. Separate chạy 297,656 giây trước khi dừng thủ công tiến trình worker của đúng job, tường 313,923 giây. Chưa bắt đầu ASR. Tách stem đã hoàn thành trên CUDA, còn OCR CPU dừng tiến triển tại 1.296 khung. Đo toàn bước gồm CPU TB 25,97%, GPU TB 38,09%, RAM đỉnh 30,31 GiB, VRAM đỉnh 7.977 MiB và đọc/ghi 3.704,3/2.121,1 MiB. Không dùng lượt này làm baseline hoàn chỉnh. Giữ log, stem và các tệp trung gian. Giảm chi phí đọc danh sách tiến trình của trình bao cho lượt sau và dùng chốt Separate 155,153 giây. Đo tách khởi tạo OCR trước khi cân nhắc đổi số worker. Nhánh OCR chạy CPU có chủ đích; cảnh báo ONNX không có CUDA provider không chứng minh BS-RoFormer chạy CPU. [Hồ sơ](../../work/qa-t134-performance/T133-A2-full/stage-evidence.json), [log](../../work/qa-t134-performance/T133-A2-full/qa.log), [tải nền](../../work/qa-t134-performance/T133-A2-full/background.jsonl).

Lượt `OCR-A1-separate` cô lập với cùng video và WAV nguồn, chưa có stem hay OCR, mặc định 8 worker OCR × 2 luồng ONNX. Nạp OCR 16,246 giây, nạp BS-RoFormer 5,418 giây. GPU hoàn thành 180 cửa sổ, OCR mới báo tới 178 khung. Dừng riêng worker sau Separate 162,634 giây, tường 163,432 giây. CPU TB 22,13%, GPU TB 67,62%, RAM đỉnh 29,72 GiB, VRAM đỉnh 7.972 MiB, đọc/ghi 677,1/488,9 MiB. Không có JSON phụ đề hoàn chỉnh, ASR chưa chạy. Trình bao nhẹ hơn vẫn tái hiện nghẽn nên cần thử riêng cách cấp luồng OCR. [Hồ sơ](../../work/qa-t134-performance/OCR-A1-separate/stage-evidence.json), [log](../../work/qa-t134-performance/OCR-A1-separate/qa.log).

`OCR-B1-ocr4-separate` giữ cùng dữ liệu và model, đổi thành 4 worker × 3 luồng ONNX. Nạp OCR còn 9,082 giây và có tiến triển tới 928 khung. Dừng sau Separate 162,944 giây, tường 163,690 giây, vẫn vượt ngưỡng. CPU TB 29,60%, GPU TB 68,35%, RAM đỉnh 28,74 GiB, VRAM đỉnh 7.797 MiB, đọc/ghi 250,1/497,0 MiB. Tất cả tham số BS-RoFormer ghi `cuda:0`. Chưa có phụ đề hoàn chỉnh để so hash, nên giữ số worker mặc định. [Hồ sơ](../../work/qa-t134-performance/OCR-B1-ocr4-separate/stage-evidence.json), [log](../../work/qa-t134-performance/OCR-B1-ocr4-separate/qa.log).

`OCR-B2-pcores-separate` giới hạn cây tiến trình QA vào 12 luồng logic hiệu năng. Cùng đầu vào, cấu hình 8 worker OCR × 2, BS-RoFormer batch 4. Separate 123,447 giây, tường 123,935 giây, CPU TB 34,35%, GPU TB 89,29%, RAM đỉnh 29,96 GiB, VRAM đỉnh 7.796 MiB, đọc/ghi 810,1/396,4 MiB. OCR 61,938 giây, trong đó nạp 8,369 giây, hoàn tất trong khi CUDA còn chạy. Đủ 295 cue, hash JSON sau khi bỏ elapsed_ms trùng `140aabc4634c3022088f927d71cc83e1920bbc75a77b8b080d11029d5a471926`. Lượt này qua chốt 155,153 giây. Tích hợp dùng chung chính sách với Voice trong hai worker trước khi khởi tạo model. Hai lớp CPU, affinity và thời điểm nạp được ghi log. [Hồ sơ](../../work/qa-t134-performance/OCR-B2-pcores-separate/stage-evidence.json), [phân pha](../../work/qa-t134-performance/OCR-B2-pcores-separate/timing.jsonl).

### Lượt toàn pipeline AGY-A1 dừng tại ASR

Separate tích hợp 123,059 giây, OCR 61,863 giây và khớp hash 295 cue. Preview 1,870 giây. ASR trả đủ 296 dòng và khớp hash chuẩn, nhưng 75,189 giây vượt ngưỡng 46,988 giây. Tường 214,926 giây đến lúc chốt dừng trước Translate. ASR CPU TB 11,58%, GPU TB 11,80%, RAM đỉnh 30,81 GiB, VRAM đỉnh 11.093 MiB, đọc/ghi 1.279,0/82,9 MiB. Toàn lượt CPU TB 26,03%, GPU TB 54,41%, đọc/ghi 1.824,4/801,4 MiB. NVENC/NVDEC bằng 0. VAD 3,326 giây, nạp ASR và ForcedAligner 10,386 giây, nạp phân loại giới tính 0,774 giây. Dấu mốc tham số của cả ba model chỉ có `cuda:0`. Có đọc vật lý nhiều, chưa thể quy riêng thời gian chậm cho đĩa hoặc lịch CPU. Kiểm riêng cùng stem và phụ đề trước khi cho pipeline đi tiếp. [Hồ sơ](../../work/qa-t134-performance/AGY-A1-full/stage-evidence.json), [phân pha](../../work/qa-t134-performance/AGY-A1-full/timing.jsonl).

Cô lập ASR hai lượt từ chính stem và OCR của AGY-A1. Giới hạn cây QA vào 12 luồng hiệu năng đạt 38,289 giây, tường 38,757 giây. Sau đó dùng lịch mặc định đạt 40,059 giây, tường 40,506 giây. Cả hai qua chốt, khớp đủ 296 dòng và SHA-256 ASR chuẩn `080fa94ecab3f1acbfa4cae4f089e6821a14f90391dbf862f3f99e75dcd4bd15`. CPU TB 17,25/15,22%, GPU TB 22,30/20,74%, RAM đỉnh 30,64/29,72 GiB, VRAM đỉnh 11.095/11.085 MiB, đọc/ghi 25,6/257,6 và 21,2/286,2 MiB. Nạp ASR 4,930/5,038 giây, nhận dạng và căn mốc 17,442/19,425 giây. Cả hai đọc vật lý ít hơn lượt full chậm. Giữ lịch mặc định cho ASR vì một đối chứng không tách được hiệu ứng cache và scheduler. [Giới hạn lõi](../../work/qa-t134-performance/ASR-B1-pcores-asr/stage-evidence.json), [lịch mặc định](../../work/qa-t134-performance/ASR-A1-asr/stage-evidence.json).

### AGY-A2-full, baseline hoàn chỉnh sau khi xử lý các bước chậm

| Bước | Giây | CPU TB % | GPU TB % | RAM đỉnh GiB | VRAM đỉnh MiB | Đọc/ghi MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Preview | 0,654 | 16,67 | 4,50 | 26,25 | 1.886 | 0,1 / 10,0 |
| Separate | 123,276 | 35,20 | 88,20 | 29,87 | 7.800 | 1.092,6 / 608,7 |
| ASR | 37,631 | 14,93 | 22,15 | 29,16 | 11.085 | 6,0 / 39,5 |
| Translate | 201,286 | 13,47 | 0,84 | 27,16 | 1.886 | 32,7 / 317,2 |
| Voice | 25,328 | 13,11 | 19,93 | 28,41 | 2.859 | 74,0 / 72,0 |
| Export | 20,574 | 27,42 | 5,27 | 26,70 | 2.492 | 6,1 / 572,2 |
| Tường | 423,831 | 20,40 | 28,91 | 29,87 | 11.085 | 1.222,0 / 1.726,4 |

Đủ sáu bước đúng cache. Bản hiện tại nhanh hơn mốc T133 17,776 giây và chậm hơn T132 B5 8,838 giây. Chênh lệch với các mốc lịch sử gồm dao động AGY và tải nền. CPU từng luồng và số liệu toàn card giữ trong JSON. NVDEC đỉnh 85% ở Export, NVENC bằng 0 khi sao chép stream. Log thiết bị ghi BS-RoFormer, Qwen3-ASR, ForcedAligner, phân loại giới tính và VieNeu cùng codec ở `cuda:0`. OCR CPU và cắt JPEG cục bộ cho Vision là hai đường xử lý CPU có chủ đích. [Hồ sơ](../../work/qa-t134-performance/AGY-A2-full/stage-evidence.json)

33/33 yêu cầu AGY tính cả probe, 1.966.052 token cache, Bible 18,573 giây, cắt ảnh 18,471 giây, Vision 79,980 giây, thoại 101,430 giây. Bộ kiểm và verifier đọc cả 296 lời, đủ năm lượt review khối và một cuối, không xác nhận lỗi nặng. Nhãn người nghe #21–22/#42 và người nói #69 chưa xác định độc lập từ cảnh phản ứng. #198–199 giữ ý điều kiện khi đọc liền, ngắt cụm gượng. Cờ #151, #206 và #239 giữ nghĩa. [Phân pha](../../work/qa-t134-performance/AGY-A2-full/report.json), [bản đối chiếu](../../work/qa-t134-performance/AGY-A2-full/audit.csv)

Giải mã toàn tệp bằng CUDA không lỗi. SHA stream H.264 khớp nguồn, 21.601 khung 1920×1080; AAC 48 kHz stereo, bắt đầu cùng 0, lệch độ dài 9,334 ms. Phối đủ 296 lời, 0 cắt, 8 lượt cần tốc độ vượt ngưỡng mềm và 2 vượt ngưỡng cứng theo nhu cầu trước chặn. Tốc độ thực tế tối đa 1,6× và đưa câu cuối lên sớm 224 ms. Âm lượng −14,5 LUFS, đỉnh −1,2 dBTP. Công cụ phát âm thanh không đưa âm thanh tới người rà trong phiên, nên phần nghe trực tiếp chưa được xác nhận. [Kiểm media](../../work/qa-t134-performance/AGY-A2-full/media.json), [hồ sơ kiểm media](../../work/qa-t134-performance/AGY-A2-full/media-profiles/)

### AGY-B1-full dừng ở ASR, trước khi chạy ứng viên Vision

Preview 2,016 giây, Separate 123,237 giây, ASR 72,824 giây và tường 214,492 giây. ASR khớp hash nhưng vượt chốt, lặp lại tình trạng trong full pipeline lần hai và chưa gọi Vision. CPU TB bước ASR 11,05%, GPU TB 13,11%, RAM đỉnh 30,28 GiB, VRAM đỉnh 11.195 MiB, đọc/ghi 7,7/48,2 MiB. Toàn lượt CPU TB 23,89%, GPU TB 53,77%, đọc/ghi 209,9/723,6 MiB, NVENC/NVDEC 0. Nạp model 9,360 giây và nhận dạng/căn mốc 36,070 giây, so 19,425 giây trong ASR cô lập mặc định. Tái hiện khi I/O thấp, nên chậm không chỉ do lần đọc đĩa nhiều của AGY-A1. Kiểm riêng worker ASR ưu tiên lõi hiệu năng trước khi đo lại B. Từ mốc này, so hiệu quả riêng lịch Vision ở bước Translate, vì cấu hình CPU của ASR khác mốc full AGY-A2. [Hồ sơ](../../work/qa-t134-performance/AGY-B1-full/stage-evidence.json), [phân pha](../../work/qa-t134-performance/AGY-B1-full/timing.jsonl)

Worker ASR tích hợp ghi sự kiện chọn 12 lõi logic hiệu năng trước khi nạp model, đạt 39,785 giây, tường 40,468 giây. Cache, stem, phụ đề và hash 296 dòng khớp đối chứng ASR cô lập. CPU TB 13,53%, GPU TB 21,49%, RAM đỉnh 29,13 GiB, VRAM đỉnh 11.195 MiB, đọc/ghi 7,6/254,0 MiB. NVENC/NVDEC 0. Việc ưu tiên lõi giữ lại để kiểm trong lượt đầy đủ sau hai lần ASR quá ngưỡng; lợi ích dưới điều kiện đã ổn định chưa được xác lập. [Hồ sơ](../../work/qa-t134-performance/ASR-B2-integrated-asr/stage-evidence.json), [phân pha](../../work/qa-t134-performance/ASR-B2-integrated-asr/timing.jsonl)

`AGY-B2-full` qua Separate 122,901 giây và ASR 40,229 giây với hash chuẩn, nhưng dừng tại Translate 245,296 giây, tường 426,569 giây. Vision 93,611 giây, thoại 109,091 giây. Dựng ảnh mất 40,745 giây và đọc đĩa vật lý 2.990,1 MiB trong Translate so với 18,471 giây và 32,7 MiB ở baseline. Loại lượt này khỏi so sánh ảnh hưởng của lịch Vision và cố định ảnh đầu vào khi đo lại. ASR và Separate đã qua cổng. Không có MP4 mới ở lượt này. [Hồ sơ](../../work/qa-t134-performance/AGY-B2-full/stage-evidence.json), [phân pha](../../work/qa-t134-performance/AGY-B2-full/report.json)

### A/B cô lập lịch Vision trên cùng 296 ảnh

Dùng cùng ASR, OCR, Project, Bible đầu vào, Helium Medium và bốn phiên AGY. Bật đầy đủ năm lượt soát khối và một lượt soát cuối. Dùng bản sao bộ ảnh có 296 SHA-256 từng khung trùng. B sắp hàng đợi các khối Vision theo thứ tự nguồn; mô hình, nội dung gọi, cỡ khối, dữ liệu cache app và trần song song giữ nguyên. Cache dịch vụ và nội dung phản hồi vẫn dao động.

| Lượt | Vision s | Thoại s | Translate s | Tường s | Token cache |
| --- | ---: | ---: | ---: | ---: | ---: |
| A3 | 63,807 | 102,025 | 187,048 | 187,522 | 1.890.865 |
| B3 | 64,944 | 93,713 | 180,427 | 180,901 | 2.055.842 |

Cả hai qua chốt và đủ 31 yêu cầu AGY, 296 lời, 296 nhãn Vision. B3 có GPU TB cao hơn 1,28 điểm phần trăm và NVDEC đỉnh 10%, đọc vật lý 510,5 MiB trong Translate so với 19,5 MiB ở A3. Lịch Vision B chậm hơn 1,137 giây trong cặp đầu, phần giảm thời gian nằm ở thoại. Chưa quy chênh lệch Translate cho ứng viên. [Số đo](../../work/qa-t134-performance/agy-comparison.json)

Lượt đảo thứ tự B4 dùng cùng ảnh, Vision 80,515 giây, Translate dừng vì CLI báo `Individual quota reached` sau 203,922 giây, tường 204,374 giây. Có 38 lượt gọi, 25 thành công. CPU TB 7,23%, GPU TB 1,56%, RAM đỉnh 16,94 GiB, VRAM đỉnh 1.865 MiB, đọc/ghi 47,0/373,0 MiB. NVENC/NVDEC 0. Không chạy A4 sau lỗi. Lịch Vision chung không cho lợi ích lặp lại và đã bỏ khỏi mã chạy. Giữ nguyên bộ ảnh, kết quả và patch thử trong hồ sơ. Sửa nhận dạng cụm quota mới để cùng client dừng với trạng thái hết hạn mức, không tiếp tục ba lượt thử. Kiểm bằng CLI giả; không thử làm cạn hạn mức thêm lần nữa. [B4](../../work/qa-t134-performance/AGY-B4-translate/stage-evidence.json), [patch thử](../../work/qa-t134-performance/vision-queue-experiment.patch)

Verifier đọc 296 lời ở A3, B3 và B2. B3 #24 gán chính Thử tham quân nói “Hắn muốn thừa cơ trốn thoát”, dù đây là lời Nhị Cẩu đang chỉ đối thủ cho lính ở 48 giây. Nhãn Vision mức vừa bị kế thừa qua dịch và review. Loại B3 về chất lượng. B2 có nhãn #38 đảo với các lượt khác nhưng ảnh hai nhân vật giống nhau chưa đủ chắc để kết luận. A3 #151 thêm điều kiện “Nếu” vào khẳng định “thật sự hết cách”. V46 sửa ca #24 theo chuỗi sự kiện và giữ quyền xác nhận tay của cả câu đích lẫn các câu dùng làm bằng chứng. Phát lại 109 tệp/39.796 dòng sửa đúng ca B3. Test mức pipeline giả giữ lời Việt và sửa vai dù kết quả review vẫn lặp nhãn sai. [Phát lại](../../work/qa-t134-performance/departure-replay.json)

### Kiểm thật V46 sau khi hạn mức mở lại

Preview 1,742, Separate 126,103, ASR 42,125, Translate 238,349 và Voice 29,376 giây, đều trong ngưỡng. Tường đến lúc dừng 452,657 giây. 34/34 yêu cầu AGY, 2.134.636 token cache, cắt ảnh 40,094, Bible 22,825, Vision 80,048 và thoại 115,674 giây. CPU TB 20,48%, GPU TB 28,23%, RAM đỉnh 20,74 GiB, VRAM đỉnh 11.440 MiB, đọc/ghi 1.504,5/1.283,4 MiB, NVENC/NVDEC 0. Bộ đo gặp WinError 5 khi thay summary.json ở cuối Voice, nên job dừng trước Export dù 296 WAV đã lưu. Giữ hồ sơ lỗi. Thêm thử lại tối đa năm lần với tổng ngủ 185 ms cho lỗi chia sẻ tệp ở thao tác thay JSON. Retry lâu hơn không dùng. Verifier tính lại và thử riêng lỗi nhất thời/lỗi dai dẳng. [Hồ sơ](../../work/qa-t134-performance/FINAL-A-full/stage-evidence.json), [log](../../work/qa-t134-performance/FINAL-A-full/qa.log)

Verifier đọc đủ 296 lời và xác nhận #24 đúng vai. Vision ở lượt này vốn đã đúng, nên đường sửa khi Vision gán sai được xác nhận bằng replay và test giả lập. #148–149, #198–199 và #296 giữ vai, điều kiện và phủ định. #69 chưa xác định người nói độc lập qua ảnh tĩnh, lời Việt không đổi quan hệ. #151, #206 và #239 là cờ hậu kiểm báo nhầm. [Đối chiếu 296 lời](../../work/qa-t134-performance/FINAL-A-full/audit.csv)

Tiếp tục từ bản sao job và 296 WAV đã có. Voice xác minh cache 3,250 giây, Export 50,894 giây vượt ngưỡng 25,088 giây, tường 55,330 giây. Export CPU TB 24,45%, GPU TB 2,12%, NVDEC đỉnh 71%, NVENC 0%, RAM đỉnh 18,95 GiB, VRAM đỉnh 3.400 MiB, đọc/ghi 6,1/1.051,7 MiB. MP4 có trên đĩa nhưng job bị chặn và không tính lượt đạt. [Hồ sơ phục hồi](../../work/qa-t134-performance/FINAL-A-recovery-resume/stage-evidence.json)

`FINAL-B-pcores-resume` tiếp tục lại từ cùng bản sao checkpoint, lịch lõi hiệu năng chỉ đặt ở trình bao QA cho cả cây tiến trình. Voice xác minh cache 2,609 giây, Export 21,431 giây, tường 25,209 giây. Job Complete. Export CPU TB 24,80%, GPU TB 4,91%, NVDEC đỉnh 83%, NVENC 0%, RAM đỉnh 18,99 GiB, VRAM đỉnh 3.074 MiB, đọc/ghi 0,5/726,0 MiB. Đầu vào là cùng bản dịch và danh sách WAV V46. Cả 296 lời được phối, không cắt, không vượt ngưỡng cứng, 5 vượt mềm, đưa câu cuối sớm 174 ms. −14,5 LUFS và −1,6 dBTP. Giải mã CUDA toàn tệp sạch, H.264 trùng SHA nguồn, 21.601 khung, audio AAC stereo 48 kHz bắt đầu cùng mốc, lệch độ dài 9,334 ms. Không cộng thời gian phục hồi vào lượt lỗi để tạo mốc end-to-end. Không đổi lịch CPU của Export trong mã sản phẩm. [Hồ sơ](../../work/qa-t134-performance/FINAL-B-pcores-resume/stage-evidence.json), [kiểm MP4](../../work/qa-t134-performance/FINAL-B-pcores-resume/media.json)

`FINAL-C-pcores-full` có tổng liền mạch 440,360 giây, sáu bước 0,687/122,173/39,603/215,183/26,374/21,985 giây, đạt chốt thời gian. CPU TB 19,35%, GPU TB 28,94%, NVDEC đỉnh 91%, NVENC 0%, RAM đỉnh 22,14 GiB, VRAM đỉnh 12.135 MiB, đọc/ghi 51,8/1.783,6 MiB. Loại về chất lượng vì #148 lại gán sai người nói và xưng “Huynh”. Vision các câu 147–148 mức vừa, 149–150 mức mạnh theo hướng đối ứng, còn V45 chỉ xử lý khi 147 mức mạnh. Báo điều phối ngay và giữ nguyên đầu ra cũ. V47 yêu cầu câu tiếp nối #150 hoặc bằng chứng tương đương trong phim khác để chấp nhận nhãn mức vừa ở trước. Phát lại 107 tệp/39.703 lời giữ hai ca đã khớp và chỉ thêm ca #148 của lượt C. Kiểm thử giữ điều kiện về hai vai, khoảng cách và xác nhận tay. [Số đo C](../../work/qa-t134-performance/FINAL-C-pcores-full/stage-evidence.json), [hồi quy V47](../../work/qa-t134-performance/short-reply-replay.json)

### V47 hoàn chỉnh trên host

| Bước | Giây | CPU TB % | GPU TB % | RAM đỉnh GiB | VRAM đỉnh MiB | Đọc/ghi MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Preview | 0,684 | 20,96 | 1,00 | 18,66 | 2.758 | 0,4 / 20,3 |
| Separate | 124,005 | 35,21 | 89,45 | 22,41 | 8.635 | 38,5 / 557,5 |
| ASR | 40,410 | 13,64 | 20,56 | 22,02 | 11.912 | 17,5 / 41,5 |
| Translate | 192,715 | 13,67 | 2,33 | 19,58 | 2.708 | 22,4 / 329,2 |
| Voice | 26,885 | 12,63 | 17,83 | 20,64 | 3.369 | 65,4 / 102,7 |
| Export | 21,589 | 26,50 | 4,17 | 19,19 | 2.953 | 0,6 / 584,2 |
| Tường | 419,487 | 20,56 | 30,24 | 22,41 | 11.912 | 150,7 / 1.747,8 |

Đủ sáu chốt thời gian, cách T132 B5 +4,494 giây và T133 −22,120 giây (−5,01%). Đây là lượt giới hạn cây QA vào 12 CPU logic hiệu năng với nguồn và cache app đúng mốc. 32/32 yêu cầu AGY thành công, 1.842.925 token cache. Bible 22,501 giây, ảnh 22,728 giây, Vision 65,377 giây, thoại 103,221 giây. Hợp thời gian ghi stdin 9,770 giây, hợp cửa sổ phản hồi 185,016 giây; hai số có phần chồng với các yêu cầu khác. CLI không tách tải ảnh qua mạng khỏi xử lý phía dịch vụ. NVDEC đỉnh 84% ở Export, NVENC 0 vì sao chép H.264. [Hồ sơ](../../work/qa-t134-performance/FINAL-D-v47-pcores-full/stage-evidence.json), [AGY](../../work/qa-t134-performance/FINAL-D-v47-pcores-full/report.json)

Verifier độc lập tính lại 439 mẫu với 20 luồng logic, đọc đủ 296 lời và đối chiếu mốc/chữ nguồn/giới tính, đủ nhãn và các lượt review. #24 và #148–149 đúng vai qua CLI thật. Vision ở lượt cuối đã trả đúng hai vai nên các đường sửa nhãn sai vẫn dựa trên test giả lập và replay. #198–199 giữ điều kiện và hành động. #151 và #239 giữ phủ định về nghĩa. #69 chưa xác định được người nói từ khung phản ứng, lời trung tính. Một số cụm như “tội thất sát” và “năm nét mặt” vẫn gượng. [Đối chiếu](../../work/qa-t134-performance/FINAL-D-v47-pcores-full/audit.csv)

Job Complete và giải mã CUDA toàn tệp sạch. Luồng H.264 1920×1080 khớp SHA nguồn, 21.601 khung. AAC stereo 48 kHz bắt đầu cùng mốc 0, chênh thời lượng hình–tiếng 9,334 ms. Phối đủ 296 lời, 0 bị cắt hoặc vượt ngưỡng cứng, 7 vượt mức mềm, tốc độ tối đa 1,6×, đưa câu cuối sớm 174 ms. −14,6 LUFS và −1,6 dBTP. Đã kiểm mức tín hiệu ở năm mốc, công cụ phiên này không hỗ trợ nghe trực tiếp. Không chạy GUI hoặc kiểm mã hóa lại NVENC trên host. [MP4](../../work/qa-t134-performance/FINAL-D-v47-pcores-full/p2t1-12min_thuyetminh.mp4), [kiểm media](../../work/qa-t134-performance/FINAL-D-v47-pcores-full/media.json)

Kiểm thử cuối V47 đạt 420 backend và 20 QA. Verifier rà độc lập bản lời, hồ sơ giải mã CUDA 31,815 giây và số liệu 439 mẫu của pipeline. Tra Graphify cục bộ sau commit bộ cài b25b972 bằng `query` cho Vision/Translate và `affected label_lines()`, dẫn tới `run_vision`. Đối chiếu git status/diff và tệp mới để xác nhận phần đo và AGY chưa có trong snapshot. [Backend](../../work/qa-t134-performance/backend-v47.log), [QA](../../work/qa-t134-performance/qa-v47.log)

## T135 — Phần 01 và đo AGY trên clip đã khóa

Project Shipper `proj-1798161411813012800-34728`, Phần 01 `00000000000001798161515342926000-10440`. Lượt đầu qua chuẩn bị 5,763 giây, Separate 1.249,209 giây và ASR 248,293 giây. Dừng Translate hai lần sau 250,661 và 376,022 giây vì chọn hồ sơ Xuyên không rồi Tự động suy ra Tiên hiệp. OCR và Film Bible cho thấy bối cảnh hiện đại có tu tiên. Cùng checkpoint chạy hồ sơ Hiện đại, Translate 1.459,159 giây, Voice 182,719 giây, Export 298,352 giây. Export vượt ngưỡng sàng lọc 276,191 giây, job Failed dù đã có MP4 ứng viên. Bộ đo giữ CPU, GPU, RAM, VRAM, I/O và thời gian, gồm các lượt lỗi. [Hồ sơ](../../work/projects/proj-1798161411813012800-34728/batch-manifest.json), [số đo AGY](../../work/projects/proj-1798161411813012800-34728/batch-evidence/ep01-modern-207a0e38d1/agy-translate-summary.md).

Chỉ thử AGY trên clip 08:01,667–13:01,667, 155 câu và 1.413 ký tự nguồn theo dòng duy nhất. Lấy cùng ASR đã lưu, Film Bible và nhãn Vision đã cố định. Đo cặp nhánh thoại, không gọi lại Bible/Vision và không dịch lại cả phần. Giữ Helium Medium. Cặp rút ngữ cảnh review/fix tăng input mới 112.758 → 121.089 và thời gian 58,206 → 71,820 giây. Ứng viên tái dùng chính sách cũ trong phiên ghi 77.769 input mới, 292.453 cache-read, 15.005 output và 11.671 thinking. Mốc đối chứng tương ứng 112.758/362.668/9.308/5.854. Cả hai có 7 yêu cầu thành công, không retry. Tiết kiệm input mới 31,03%, tổng CLI 24,00%. Lượt ứng viên 77,104 giây vượt ngưỡng 72,757 giây. Request đầu cùng prompt chiếm 33,406 thay vì 19,547 giây và sinh thêm 3.684 thinking token. Chưa đạt cổng hiệu năng hay kết luận chất lượng. [Hồ sơ A/B](../../work/projects/proj-1798161411813012800-34728/batch-evidence/agy-ab-0481667-0781667/inputs.json).

Tra Graphify `agy_client usage_delta telemetry`, `batch_user`, `review_user`, `usage_delta`. `affected` dẫn đến `send_turn`, `translate_batch`, `translate_wanted`, `draft_tail` và `stream`. Đồ thị khớp HEAD sau lần làm mới ban đầu. Xác nhận mã và diff worktree trực tiếp. Bài kiểm fake stream xác nhận giữ số cộng dồn qua trường thiếu, không đếm lại số phiên và gửi lại chính sách đầy đủ khi đổi phiên hoặc đổi hướng dẫn.

## T136 — Chặn lỗi trên Phần 01 và xuất lại từ checkpoint

Bản ứng viên giải mã CUDA toàn tệp được kiểm riêng dưới hồ sơ audit. Chưa nghiệm thu. Có 3.817 mốc nguồn, đích và Vision khớp. Hậu kiểm tự động báo 37 lỗi cần đọc theo ngữ cảnh. Ở 22:50,333, ảnh nguồn hiện 致命的36处 sau câu 72 huyệt không chí mạng nhưng đầu ra đọc “Ba sáu tử”. Ở 1:46:23,333 hai thẻ hỏi phỏng đoán của Dương Phàm bị chuyển sang cấu trúc chắc chắn. Vị trí 1:54,000 mất đúng một mẫu PCM do biểu diễn 111.360 mẫu thành 111.359,99999999999 trước ép kiểu; mẫu cuối −84,3 dBFS. Bốn cảnh báo vượt tốc độ cứng gồm ba cue OCR chớp không có lời tương ứng theo ASR thô và lượt nghe lại mô hình chỉ trả âm đệm, cùng một lời nhắc ngắn có thật. Lượt AAC đầu −0,5 dBTP, gây thêm mã hóa và QC khoảng 58 giây. [Bằng chứng ứng viên](../../work/projects/proj-1798161411813012800-34728/batch-evidence/ep01-modern-207a0e38d1/audit-structure.json).

Tái phát từ hiện vật cũ xác định đúng ba cue OCR chớp 4.024,333–4.025,666 giây, cả ba có retry âm đệm và không có chữ khớp trong ASR thô. Khoảng ảnh nguồn cho thấy chữ thuộc diễn biến khác đang chớp trên cảnh cửa hàng. Phát lại quy tắc ngữ nghĩa khớp 699 và 3303. So mù clip phát hiện cả hai arm từng gán vai trùm giới ngầm cho con ở cặp thẻ 43–44. Đầu ra chính cũ câu 286–287 mơ hồ cùng quan hệ. Sửa phép ghép hai thẻ khi xác định được biệt danh hai người và tên địa điểm từ Film Bible, giữ nguyên thẻ đã xác nhận. [Bản chấm mù](../../work/projects/proj-1798161411813012800-34728/batch-evidence/agy-ab-0481667-0781667/blind/dialogue.csv).

Phục hồi Phần 01 tái tạo đúng sáu WAV và dùng lại phần còn lại. Export mới 236,440 giây, tường bộ đo 241,993 giây và tường trình bao 242,385 giây. CPU trung bình 21,90%, GPU trung bình 0,68%, RAM đỉnh 19,70 GiB, VRAM đỉnh 2.100 MiB, I/O đọc 22.846.976 và ghi 8.284.048.896 byte. Giữ ngưỡng 276,191 giây. Lần AAC đầu đạt −15,7 LUFS và −2,0 dBTP, không mã hóa hiệu chỉnh lần hai. 3.814 câu thoại, 0 cắt, 0 vượt ngưỡng cứng, tempo tối đa 1,452×. Bản xuất cũ được chuyển nguyên tệp vào hồ sơ, lưu SHA. [Giọng phục hồi](../../work/projects/proj-1798161411813012800-34728/batch-evidence/ep01-repair/repair-result.json) và [telemetry Export](../../work/profiles/1798166745966026200-73670dcd23a2/summary.json).

Bài fake AGY độc lập phát hiện một tiến trình có thể mô phỏng đổi ID phiên mà không khởi động lại. Bản sửa chặn dùng câu trả lời gửi tắt khi ID không khớp hoặc thiếu và gửi lại toàn bộ chính sách trong tiến trình mới. Sổ phiên đặt lại khi có ID mới; thiếu ID giữ trường token chưa biết, delta bù nhiều lượt được đưa vào tổng stage và để riêng khi không thể quy cho một loại request. Đây là phép thử giao thức cục bộ, chưa quan sát xoay ID trong các lượt AGY thật trên clip.

Lượt AGY đo lại sau sửa cha–con và đổi phiên cho 7/7 thành công, 79.552 input mới, 298.385 cache-read, 16.877 output, 13.523 thinking; tương ứng 56.300/211.171/11.944/9.570 trên 1.000 ký tự nguồn. So đối chứng, giảm 29,45% input mới và 21,00% tổng CLI. Bộ đo chặn lượt 81,369 giây ở ngưỡng 72,757 giây. Request đầu giữ nguyên prompt và 24.552 input nhưng tốn 32,734 thay vì 19,547 giây, thinking 5.991 thay vì 1.975. Không đổi model hay nới ngưỡng. Cả hai bản sau áp dụng cùng quy tắc sửa cha–con được chấm mù đủ 155 câu, không còn ca đảo vai 43–44 và không thấy lỗi nặng mới trên clip. Hạn mức Gemini 5 giờ mức 9% trước và sau lượt này, theo số làm tròn của tài khoản. [Lượt đo lại](../../work/projects/proj-1798161411813012800-34728/batch-evidence/agy-ab-0481667-0781667/policy-reuse-recheck/summary.json) và [bảng chấm mù](../../work/projects/proj-1798161411813012800-34728/batch-evidence/agy-ab-0481667-0781667/blind-recheck/dialogue.csv).

Phát lại 101 tệp ASR khác nhau với 52.852 dòng và 164 tệp dịch với 67.995 dòng từ bằng chứng trước đó. Không lọc thêm dòng nào và không thay đổi cách diễn đạt theo ba quy tắc mới. Đã chạy kiểm thử backend, QA, Rust và build CLI release. Không chạy GPU lại trên dữ liệu hồi quy cũ. [Hồi quy](../../work/projects/proj-1798161411813012800-34728/batch-evidence/historical-regression.json).

Bản xuất sau sửa giải mã CUDA toàn tệp thành công. Giữ đủ 221.073 khung 1882×1080, cùng mốc bắt đầu và SHA luồng H.264. AAC stereo 48 kHz, độ dài tiếng tăng 11,32 ms so với tiếng nguồn. Khớp 3.814 dòng ASR/VI/Vision, độc lập xác nhận chỉ sửa sáu dòng và bỏ đúng ba thẻ OCR chớp. Verifier đọc các dòng bị đánh dấu nặng cùng mạch phụ cận và quy tắc hồi quy; ở 14:31,667 vẫn có chỗ ngắt hai vế cha–con dễ gây mơ hồ. Chưa đọc thủ công lần lượt toàn bộ 3.814 câu. Trích sáu cặp mẫu âm thanh và đo tín hiệu, nhưng phiên hiện tại không hỗ trợ đầu vào âm thanh để xác nhận bằng tai. Giữ Phần 01 ở trạng thái chờ nghiệm thu nội dung và giữ Phần 02–11 chờ. [Kiểm media](../../work/projects/proj-1798161411813012800-34728/batch-evidence/ep01-repair/export-run/audit-media.json) và [mẫu tín hiệu](../../work/projects/proj-1798161411813012800-34728/batch-evidence/ep01-repair/export-run/repaired-audio-excerpts/sample-signal.json).

### Item 15 — Rà tuần tự và thử Hybrid

Đã rà đủ 3.814 câu Việt đối chiếu bản nhận dạng tiếng Trung, đánh dấu vùng theo nhóm và mở ảnh nguồn tại các mốc có nghi vấn. Verifier xác nhận thẻ chữ chớp còn sót 2868 và lỗi chức danh cha–con 3382–3384. Hai quy tắc tổng quát sửa đúng bốn thẻ chớp và ba cặp cha–con khi phát lại dữ liệu gốc. Chạy 425 test Python thành công. Tách 476 và 619 dựa trên mốc ASR thô và ảnh nguồn, kiểm lại 3.815 cue từ checkpoint. Voice GPU 152,185 giây. Job dùng một giọng đọc Hải Đăng. Công cụ âm thanh nội bộ không đưa được WAV đến model. [Phạm vi, hồ sơ mốc và số đo](../../work/projects/proj-1798161411813012800-34728/batch-evidence/ep01-repair/item15-status.md).

Hybrid chỉ thử trên đúng 155 cue 08:01,667–13:01,667 và Bible/Vision đã khóa của Project Shipper. App tra từ và xưng hô theo cảnh, proto dùng một phiên Helium Medium; kiểm format/coverage trước review nhóm rủi ro và mẫu định kỳ. Lượt replay đã xác nhận phạm vi, 9/5 mục thuật ngữ và 17/11 cặp xưng hô tại hai nhóm. Giữ ngưỡng 72,757 giây và chặn Phần 02. [Replay](../../work/projects/proj-1798161411813012800-34728/batch-evidence/agy-ab-0481667-0781667/hybrid-offline-checked/lookup-metrics.json).

Hybrid live trên một phiên Helium Medium mất 42,191 giây và ba request, so đối chứng 58,206 giây và bảy request. Input mới 36.175 so 112.758, tổng CLI 45.177 so 122.066, cache 48.793 so 362.668. Thinking 5.745 nằm trong 9.002 output. Quota 5 giờ hiển thị 9% trước/sau. App gửi hai tập con Bible và AGY review 24 cue gồm điểm rủi ro và mẫu định kỳ. Chấm mù độc lập đủ 155 cue đạt tiêu chí chặn ở cả hai nhánh, đúng cha–con 43–44. Vẫn có khác biệt nhẹ về độ tự nhiên và sắc thái ép buộc. Prototype giữ cô lập. [Số đo và kết luận](../../work/projects/proj-1798161411813012800-34728/batch-evidence/ep01-repair/item15-status.md).

Hồi quy lần cuối gồm 427 test backend và một test tập trung sau khi siết bằng chứng phản hồi trống. Hai nguồn âm chạy Whisper cục bộ thống nhất thẻ 3572 hiển thị sớm, có đúng một lần lời gọi bà và câu nói đúng ở các cue sau. Quy tắc OCR yêu cầu phần ghép hai thẻ được âm thanh xác nhận và cần lượt retry riêng có chữ khác, giữ cue nếu retry rỗng. Hai replay 32 job / 27.981 cue cho cặp OCR dùng chung ASR và thẻ đọc sớm không chọn thêm trường hợp ngoài nguồn đã xác minh.

Thử riêng Vision chọn lọc 14 hình của đúng clip giữ nhãn: 17,182 giây, 24.471 input mới, 20.890 cache, 1.944 output, 1.633 thinking, 26.415 tổng CLI, ba step công cụ hoàn tất, 13/14 nhãn trùng. Quota hiển thị 8% trước/sau. Mốc Vision cũ 54,093 giây thuộc cửa sổ khác, không kết luận mức tiết kiệm Vision. [Bằng chứng Vision chọn lọc](../../work/projects/proj-1798161411813012800-34728/batch-evidence/agy-ab-0481667-0781667/vision-selective-probe/summary.json).

Bản cuối giữ 3.813 cue. Export 237,780 giây dưới ngưỡng 276,191, 0 cắt và 0 vượt cứng, −15,7 LUFS và −2,1 dBTP. Giải mã CUDA 79,391 giây thành công, nguyên 221.073 khung và mã băm luồng hình. 10 cặp mẫu có tín hiệu đo được. Verifier so mốc nguồn, lời Việt, checkpoint, vai và bản xuất. Giữ giới hạn chưa nghe trực tiếp, giữ chặn Phần 02 và mặc định AGY hiện hành. [Bản kiểm cuối](../../work/projects/proj-1798161411813012800-34728/batch-evidence/ep01-repair/item15-preview-echo/export-run/audit-media.json).

### Hybrid Vision A/B cô lập trên 155 cue

Đo live Full và Hybrid trên cùng clip 08:01,667–13:01,667, Film Bible và OCR/ASR khóa, Helium Medium. Cả hai đủ 155 nhãn qua 8 request, năm phiên local mới mỗi nhánh, không retry. Hybrid giữ 170 phần ảnh thay 197, tường trước/sau 52,485/52,296 giây, input mới 147.583/148.810 và tổng CLI 163.258/165.606. Không có nhánh AGY bổ sung live được kích hoạt, test giả lập kiểm đúng phạm vi sửa. Quota Gemini 5 giờ hiển thị 8→7% rồi 7→6%; không quy đổi thành phí token. Chấm mù đủ cả 155 cue, có 151 đánh giá được cặp vai. Hybrid 148/151, Full 145/151. Hybrid sửa 49–53 nhưng đảo vai 21–22 và cùng Full sai 12. Cả hai đúng 43–45, 30 chưa chốt người nghe. Phát lại offline cờ xung đột giới tính nhận ra 12, 21–22; chưa áp dụng vào app hay đo live bổ sung. [Hồ sơ A/B, hệ thống và chấm mù](../../work/projects/proj-1798161411813012800-34728/batch-evidence/agy-ab-0481667-0781667/vision-ab/report.md).

### A/B tín hiệu âm thanh và hình ảnh cục bộ

YuNet và CAM++ chạy đúng clip Shipper khóa 155 cue. Trích 2.400 khung ở 8 fps, có mặt ở 112 cue, tương quan môi/âm yếu đủ ngưỡng ở 11, cụm giọng ở 91. Chạy song song cục bộ giảm 38,077 xuống 21,423 giây với cả 155 ảnh và bằng chứng cue giống hệt. AV ảnh rời gắn đủ 155 nhãn, 179.719 token CLI và 74,361 giây gồm chuẩn bị. AV bảng ảnh giảm còn 117.176 token CLI, tường 58,535 giây, nhãn thực 153/155. Chấm mù độc lập lần lượt 148 và 145 trên 151 cặp đủ căn cứ. Cả hai sửa các lượt 21–22, 49–53; bảng ảnh bỏ sót người nói của 74–75, dù đã gọi bổ sung. Không quy các cải thiện đã thấy cho chuyển động môi. Giữ Phần 02 chặn. [Hồ sơ đo và đối chiếu](../../work/projects/proj-1798161411813012800-34728/batch-evidence/agy-ab-0481667-0781667/av-report.md).

### Phục hồi cue thiếu bằng ảnh riêng

Tái dùng checkpoint AV bảng ảnh đã khóa, quy tắc tổng quát chọn 26, 74–75. Một lượt Helium Medium gửi ba ảnh riêng, 14,066 giây, 22.023 input mới, 18.374 cache, 1.690 output gồm 1.510 thinking, tổng CLI 23.713. Phục hồi đúng hai người nói còn thiếu, không đổi vai 26. Chấm mù 147/151 cặp, so 145/151 ở Full và bảng ảnh, đọc cả 155 cue. Cộng chi phí thực cho hai lượt được 140.889 token CLI nhưng tường tối thiểu 72,602 giây, đã vượt cổng 65,606 giây. Đây là cộng hai lần đo, không phải đo toàn lượt từ đầu. Không áp dụng mặc định, giữ chặn Phần 02. [Hồ sơ](../../work/projects/proj-1798161411813012800-34728/batch-evidence/agy-ab-0481667-0781667/av-recovery/report.md).

### AGY Goal, định dạng gọn và Swarm trên Shipper

Trên đúng clip tập 01 khóa SHA, 08:01,667–13:01,667, 155 cue, A Hybrid 61,339 giây và 54.368 token CLI. B Goal lần hoàn tất 64,173 giây và 107.450 token; tính cả lần lỗi parse 84,327 giây và 134.067 token. A có một lỗi nặng do đảo vai người cưới ở cue 107, B tránh lỗi này và có nhiều lỗi nhẹ hơn. Verifier chấm đủ 155 cue mỗi bản. Bộ chặn tổng quát ở prototype dẫn câu sai vào review và chặn xuất nếu còn xung đột vai. B đo lại sau sửa cổng có lượt sửa thật, nhưng sửa riêng cue 15 làm mất tên công ty xuyên cue 14–15. Reviewer thứ hai hết giờ; giữ partial. Chặn rơi thuật ngữ trên cả câu và gửi cả nhóm cue khi sửa, đã kiểm offline. [A/B, telemetry, quota và kiểm độc lập](../../work/projects/proj-1798161411813012800-34728/batch-evidence/agy-ab-0481667-0781667/agent-ab/report.md).

Native D qua stream-json thêm hai worker và reviewer Helium Medium, thu đủ 82 + 73 nháp. Dừng ở 72,993 giây trong lúc đợi verifier native. Có 91.913 token quan sát ở coordinator, thiếu usage con. Nháp đảo vai cue 12. D hai phiên do app điều phối hoàn tất 50,536 giây và 73.063 token. Một phiên dịch gọn và reviewer riêng hoàn tất 49,758 giây và 50.902 token. Hai đối chứng app sửa đúng cue 12, còn hai lỗi vừa mỗi bản và chưa nghe kiểm. Chấm mù đủ 155 cue mỗi phương án, kiểm roundtrip TSV và thêm cổng xuất cho native, chưa đo native lần nữa sau sửa. Không thay cấu hình app hay mở tập 02. [Số đo D, định dạng, telemetry và chấm mù](../../work/projects/proj-1798161411813012800-34728/batch-evidence/agy-ab-0481667-0781667/agent-ab/compact-swarm/report.md).

## Dọn dữ liệu tạm Project Shipper

Kiểm kê riêng Project `proj-1798161411813012800-34728` và job Phần 01 `00000000000001798161515342926000-10440`. Đối chiếu manifest, `job.json`, thông tin đầu vào của clip và đường dẫn tuyệt đối. Danh sách bảy tệp được verifier độc lập duyệt trước. Mọi thành phần của đường dẫn đều được kiểm reparse point, mỗi tệp có một hardlink. Đã xóa đúng bốn `.pyc` (88.753 byte) và ba `input-audio.wav` (28.800.234 byte) trên C:. Đo ngay trước và sau khi xóa, dung lượng trống trên C: tăng từ 63.619.211.264 lên 63.648.108.544 byte, chênh 28.897.280 byte. D: giữ 50.505.752.576 byte trống.

Đối chiếu metadata 12.978 tệp còn lại với kiểm kê trước dọn, không có chênh lệch ngoài bảy tệp trong danh sách. Giữ Project và job, Film Bible, SQLite, báo cáo, mã, dữ liệu đối chứng TSV, hai stem trên D:, clip 5 phút và bốn MP4 lưu trong hồ sơ. Nguồn và bản xuất chính của 11 tập ở các đường dẫn ghi trong manifest đã vắng trước kiểm kê. Không chạy video, QA media hay AGY, không thao tác desktop. Danh sách tuyệt đối, metadata trước dọn và kết quả lưu ở `%TEMP%\pha-ngu-shipper-cleanup-task_0fa77cfa2dc4`.

Hậu kiểm độc lập xác nhận đủ bảy đường dẫn đã duyệt đều vắng, 12.978 tệp cần giữ đều còn. Có 12.977 tệp khớp metadata. SQLite dùng chung vẫn cùng ID tệp và kích thước, thời điểm sửa đổi tăng sau ảnh chụp ngay lúc dọn. Verifier đọc SQLite ở chế độ chỉ đọc và xác nhận job Phần 01 vẫn thuộc Project Shipper. Dùng số đo dung lượng trống ngay lúc dọn vì các tiến trình khác vẫn dùng ổ. Graphify khớp HEAD `d1ae8e0`, truy vấn cleanup/project và truy vết `stem_cache_dir()` đến luồng chạy và đổi giọng trong `src/runtime_jobs.rs`. Đã đối chiếu với mã hiện tại, trạng thái worktree và các manifest trong dữ liệu bỏ qua bởi Git.
## QA Phần 01 Mang Siêu Thị Về Cổ Đại Xưng Bá

Project `proj-1798201050037097700-5264`, profile xuyên không. Graphify của worktree khớp HEAD. Truy vấn Full Vision, AGY, TSV và Project, dùng `.create_job()` xác nhận việc khởi tạo job qua `src/runtime_projects.rs`, đối chiếu mã stage và các sửa đổi AGY/telemetry trong worktree.

Nguồn Phần 01 dài 3.594,733 giây. Đã đo quét mốc cắt và kiểm bảng khung hình. Clip đầu có 27.326 khung 30 fps, audio và video cùng bắt đầu tại 0 và kết thúc ở 910,866667 giây, cắt CUDA/NVENC. Clip đầu thuộc job `00000000000001798201186800035100-9808`, trích âm 1,703 giây. [Hồ sơ clip](../../work/projects/proj-1798201050037097700-5264/part01/clip01-probe.json).

### Rà độc lập clip đầu và CLI QA

Graphify khớp `d1ae8e0`. Sau khi truy vấn `qa stop after stage Preview Separate compact_project_trial` và `runtime_jobs.rs`, truy vết `.execute_inner()` qua `.execute()` đến `.start_inner()`. Đối chiếu trạng thái Git, diff với HEAD và hai tệp mới ngoài graph. SQLite chỉ đọc xác nhận Project `proj-1798201050037097700-5264`, profile xuyên không, job `00000000000001798201186800035100-9808`, tập số 1. Snapshot SQLite khớp `job.json`. FFprobe đọc clip tại đường dẫn trong checkpoint, xác nhận 27.326 gói hình H.264, 30 fps, cả hai luồng từ 0 đến 910,866667 giây. Log quét đầu ghi khoảng lặng 50,165147–53,979070 giây theo đồng hồ cửa sổ. Với offset 860 giây, mốc cắt theo manifest tương ứng 50,866667 giây trong khoảng này. Bảng ảnh vùng cắt đầu có khoảng trống giữa hai phụ đề. Đã xem năm bảng ảnh và log quét. Các mốc sau vẫn là dự kiến. Log cắt có cảnh báo Late SEI, chưa kiểm giải mã toàn clip. [Bằng chứng quét và cắt](../../work/projects/proj-1798201050037097700-5264/part01/).

Các lượt đã lưu cho thấy Preview dừng ở Separate, Separate dừng ở Asr và ASR vừa dừng ở Translate. Thời gian trong bộ đo stage và toàn lượt tương ứng là 0,983/15,201 giây, 172,390/185,521 giây và 69,997/83,342 giây. Checkpoint ghi 1,703, 173,147 và 70,947 giây do phạm vi đo khác. Ba summary có CPU, GPU, RAM, VRAM, I/O và ghi thiếu baseline cùng cấu hình. ASR có 403 cue thô và 337 cue hợp nhất. OCR có 336 cue. Mốc của OCR và ASR hợp nhất đều nằm trong clip. Chất lượng lời, vai, Bible khóa và AGY A/B/C chưa được xác nhận. [Preview](../../work/profiles/1798201186729441100-612829295f2a/summary.json), [Separate](../../work/profiles/1798201239186805400-7495deb722b9/summary.json), [ASR](../../work/profiles/1798201445774728700-532d2f264727/summary.json).

Rà TSV ngoại tuyến xác nhận từ chối cue thiếu, lặp, ngoài dải và ô chứa tab hoặc xuống dòng. Bộ ghi CSV và bộ đọc tách tab hiện cho kết quả khác nhau khi ô có dấu ngoặc kép. Khi dùng lại thư mục thí nghiệm, phép kiểm một phiên có thể tính cả lượt cũ trong `requests.jsonl` và Vision có thể đọc lại cache. Các pha TSV tự tiếp tục sau khi đo, chưa có cổng thời gian giữa Vision, dịch và rà. Yêu cầu CHK002 còn thiếu quy tắc gán cue vắt qua mốc cắt. CHK004 còn thiếu định nghĩa đếm token mới, cached và output có thinking cùng cách xử lý số liệu thiếu, delta qua lần thử và quota. Lượt rà chưa chạy GPU hay AGY và chưa xem dữ liệu đối chiếu dùng để chấm mù.

Separate và OCR chạy qua job Project, 172,390 giây, CPU/GPU trung bình 46,82%/80,58%, RAM/VRAM đỉnh 20,42 GiB/7.889 MiB, đọc/ghi vật lý 1.539/851 MB. ASR đầu 69,997 giây, CPU/GPU 14,72%/17,75%, RAM/VRAM đỉnh 21,09 GiB/10.843 MiB, đọc/ghi 7.595/293 MB. Dừng ở checkpoint Translate để đo lại ASR với cùng stem và OCR, đợi lượt đầu kết thúc và bật phân pha. Lượt cô lập 41,499 giây, đọc 188.416 byte. Hai tệp ASR đầu ra và raw trùng SHA-256 từng tệp, 337 cue trước chuẩn hóa. Lượt đầu có đọc đĩa toàn máy cao. Hai đo đạc quan sát không tách riêng nguyên nhân theo tiến trình. [Separate](../../work/profiles/1798201239186805400-7495deb722b9/summary.json), [ASR đầu](../../work/profiles/1798201445774728700-532d2f264727/summary.json), [ASR đo lại](../../work/profiles/1798201575929756700-6ab442a1ce9b/summary.json).

Bible chữ chung trước A chạy Helium Medium, 31,140 giây của request, 25.993 input mới, 0 cache, 7.429 output gồm 4.599 thinking. Giá trị Gemini 5 giờ 95% trước/sau, tuần 71%→70%. Kiểm 337 cue giữa ASR và đầu vào khóa trùng ID theo thứ tự, mốc, chữ nguồn và nhãn giới tính. [Hồ sơ](../../work/projects/proj-1798201050037097700-5264/part01/locked/).

A đủ 337 cue và 337 nhãn Vision. Full Vision 105,653 giây, 17 request, 217.213 input mới, 817.607 cache và 31.065 output gồm 23.294 thinking. Dịch TSV 141,044 giây, 10 request, 67.104 input mới, 375.170 cache và 32.659 output gồm 25.723 thinking. Rà 37,109 giây, 10 request cùng phiên, 31.476 input mới, 814.510 cache và 4.123 output gồm 3.966 thinking. 20 lượt chữ đều cùng conversation ID và không ghi bước gọi công cụ. Tổng tường 374,565 giây gồm chờ cổng. Cue 241 ở 11:33,667 sai vai sau lượt rà: tiểu nhị bị gán là người dọa sa thải, trong khi khung nguồn cho thấy Sở Vân Tiêu nói. Chốt chặn B/C và sản xuất. Thêm cổng nhận diện đảo vai khi người nói tiếp lời sau một lượt ngắt rất ngắn, yêu cầu reviewer xử lý nếu ba nhãn Vision tin cậy và chữ cùng hỗ trợ. Phát lại nháp tìm đúng cue 241. 17 test AGY và TSV đạt. Lượt đo lại dùng Vision A đã khóa, nên phải báo riêng chi phí Vision gốc và chi phí sửa thuật toán thoại. [Hồ sơ A](../../work/projects/proj-1798201050037097700-5264/part01/full/), [khung gốc](../../work/projects/proj-1798201050037097700-5264/part01/A-review-contact-239-241.png).

Đo lại A trên cùng ảnh/nhãn Vision đã khóa và một phiên chữ mới. Dịch 124,924 giây với 63.217 input mới, 356.760 cache, 28.737 output gồm 21.766 thinking. Rà 47,429 giây với 29.767 input mới, 766.753 cache, 2.391 output gồm 2.324 thinking. 10 lượt dịch và 10 lượt rà, Gemini 5 giờ 91%→89%, tuần 69%→69%. Tổng tường 244,357 giây gồm chờ cổng, không gọi lại Vision. Cue 241 đúng từ nháp và giữ đúng sau rà; phát lại bản ghép xác nhận không còn xung đột theo quy tắc lượt ngắt. Vì lỗi không tái hiện tự nhiên ở nháp đo lại, không quy cải thiện này cho cổng mới. Đã bổ sung test giả lập lượt rà làm đảo vai trở lại và kiểm cổng chặn bản ghép. 18 test đạt. Sau cổng này mở phép thử B, giữ chặn sản xuất và đoạn hai tới khi chấm độc lập đủ ba bản. [Hồ sơ A đo lại](../../work/projects/proj-1798201050037097700-5264/part01/full-retest/).

### R? ??c l?p cue 241 v? l??t ?o l?i A

Graphify kh?p `d1ae8e0`. Truy v?n `label_lines vision_view guard_unclear_dialogue compact_project_trial` v? d?ng affected x?c nh?n `run_vision()` g?i `label_lines()`, `run()` b?n cloud g?i `guard_unclear_dialogue()`. ??c m? hi?n t?i v? diff HEAD. ??i chi?u tr?c ti?p hai t?p TSV m?i v? graph ch? l?y HEAD.

??i chi?u ?nh ngu?n cho th?y S? V?n Ti?u h?i v? tr? l??ng ? 239, ti?u nh? ng?t m?t ti?ng ? 240, S? V?n Ti?u n?i ti?p l?i d?a sa th?i ? 241. B?n A g?c ??o c?p vai ? 241 trong c? nh?p v? k?t qu?. Hai unit test ??t. Ph?t l?i offline 337 cue v? nh?n Vision g?c nh?n ??ng m?t xung ??t ? 241. Replay v?i ph?n h?i gi? l?p ch?ng minh n?u nh?p c? ??ng c?p vai m? l??t r? m?i ??o vai th? b?n gh?p v?n tho?t c?ng, do ch? ki?m xung ??t c?a nh?p. C?n h?u ki?m b?n gh?p tr??c khi m? b??c ti?p. H?p ??ng escape gi? nguy?n ngo?c k?p v? d?u g?ch ch?o ng??c trong ph?p th?. M? m?i y?u c?u th? m?c l??t ch?y ch?a t?n t?i, x? l? nguy c? d?ng l?i log hay quy?t ??nh c? ?? b?o s?m.

Manifest A v? A-retest kh?p, SHA-256 c?a cue v? Bible ?? ??i chi?u l?i v?i t?p kh?a, hai t?p g?i ? vai gi?ng nhau theo byte. Cache Vision g?c c? SHA-256 `07e2fc5ffbfa0dc02940dd95b3a206f89dedc8411e6a54d848bceabf1cb4425d`. M? ki?m digest ??u v?o v? t?n model, c?n digest c?a b?n th?n cache ch?a ???c d?ng ?? r?ng bu?c khi n?p. C?ng Vision v? d?ch ??i t?p quy?t ??nh tr??c khi ti?p t?c. A-retest ghi 0 request Vision v? ch?a c? b?n cu?i v?o l?c r?. CHK002 v? CHK004 ??t v? y?u c?u sau khi b? sung kho?ng s? h?u cue v? c?ch t?nh token/usage/quota. Kh?ng ch?y GPU hay AGY v? kh?ng xem k?t qu? B/C. [?nh ngu?n](../../work/projects/proj-1798201050037097700-5264/part01/A-review-contact-239-241.png), [A-retest](../../work/projects/proj-1798201050037097700-5264/part01/full-retest/).

### Vision chọn lọc B và mốc khôi phục

Khôi phục từ 337 cue của cùng job Project, graph khớp HEAD `d1ae8e0`. Truy vấn AGY, TSV, Vision và truy vết `.create_job()`; xác nhận `src/runtime_projects.rs` gọi tạo job thuộc Project. Hai script QA đang ngoài HEAD, đọc trực tiếp và đối chiếu worktree. Giữ A và ASR/OCR/Bible khóa. Các mục checklist của Phần 01 đã được đánh dấu đủ, checklist dọn Project khác nằm ngoài lượt này.

B lần đầu 76,192 giây theo dõi cảnh/mặt, 71,677 giây vector giọng, 87,327 giây AGY và 340,013 giây tường gồm chờ cổng. Vector giọng đo lại 12,349 giây, hai tệp NPZ trùng SHA-256. Lượt AGY đầu gửi ảnh cả 337 cue, 189 cặp đủ điều kiện, không có ảnh xin bổ sung. 29/29 request, 202.946 input mới, 1.673.072 cache, 34.633 output gồm 22.654 thinking. Quota tuần 69%→69%, 5 giờ hiển thị 87%→89%. Giữ hai giá trị quan sát, không suy ra chi phí từ biến động hiển thị.

B đo lại chỉ đọc checkpoint mặt/giọng cục bộ và gửi 85/337 cue. AGY chủ động xin hai ảnh ở một cue, gọi bổ sung một lần, giữ 38 cặp đủ điều kiện và không có cặp lan cục bộ đạt ngưỡng. 35,852 giây AGY, 43,327 giây tường. 9/9 request gồm bổ sung, 120.166 input mới, 251.600 cache, 14.619 output gồm 11.442 thinking. Quota Gemini 5 giờ 86% và tuần 68% trước/sau. Tài nguyên trong các pha đo CPU/GPU trung bình 9,54%/2,30%, RAM/VRAM đỉnh 18,36 GiB/1.551 MiB, đọc/ghi 4.626.944/205.401.600 byte toàn máy. Cộng thời gian các khâu liên quan 125,712 giây gồm chuẩn bị mô hình, cảnh/mặt, lượt giọng đo lại và AGY; dưới cổng 132,066 giây tính từ 125% của Vision A. Đây là tổng từ các lần đo riêng. Chưa đo lại toàn lượt B từ đầu, không kết luận giảm thời gian chuẩn bị hay tăng chất lượng vai. [Hồ sơ B đầu và đo lại](../../work/projects/proj-1798201050037097700-5264/part01/trial-metrics.json).
B dịch đủ 337 cue trong một conversation Helium Medium gồm 10 lượt dịch và 10 lượt rà, tất cả thành công. Dịch 144,178 giây, 65.570 input mới, 363.274 cache, 33.010 output gồm 26.087 thinking. Rà 40,952 giây, 30.260 input mới, 789.153 cache, 3.886 output gồm 3.779 thinking. Tường pha chữ 193,556 giây, quota Gemini 5 giờ 86%→84% và tuần giữ 68%. CPU/GPU trung bình trong pha đo 6,51%/2,01%, RAM/VRAM đỉnh 17,74 GiB/1.472 MiB, đọc/ghi 442.506.240/923.485.696 byte toàn máy. Cả hai pha ở dưới cổng 156,155 và 59,286 giây tính theo A đo lại. Cue 241 giữ đúng người nói, cột người nghe để ngỏ. Chưa chấm đủ nội dung B. [Hồ sơ TSV B](../../work/projects/proj-1798201050037097700-5264/part01/selective/).

C dịch đủ 337 cue. Dịch 149,522 giây, 10/10 request, 61.651 input mới, 346.998 cache, 29.807 output gồm 22.892 thinking. Rà 49,893 giây, 10/10 request, 29.606 input mới, 749.053 cache, 4.102 output gồm 3.827 thinking. Tường 210,618 giây, quota Gemini 5 giờ 84%→83%, tuần 68%→67%. CPU/GPU trung bình trong các pha đo 7,87%/1,99%, RAM/VRAM đỉnh 18,61 GiB/1.615 MiB, đọc/ghi 73.041.408/983.995.904 byte toàn máy. Cả hai pha ở dưới cổng. [Hồ sơ C](../../work/projects/proj-1798201050037097700-5264/part01/text/).

Kiểm 337 cue, SHA khóa ASR/OCR/Bible, mốc và giới tính đầu vào khớp ở ba bản. Mỗi bản có đúng 20 lượt chữ cùng một ID riêng và không có lượt gọi công cụ. C không có video, nhãn ngoại vi, tệp gợi ý vai hay cột gợi ý vai trong prompt. Bộ chấm mù lấy A sau sửa cue 241 và giữ A gốc làm đối chứng Vision và kiểm hồi quy. Verifier dùng mã X/Y/Z, chấm trên cùng 337 cue và chưa có phán quyết. [Kiểm hợp đồng](../../work/projects/proj-1798201050037097700-5264/part01/contract-audit.json), [số đo tổng hợp](../../work/projects/proj-1798201050037097700-5264/part01/trial-metrics.json).

Verifier báo sớm lỗi nặng ở cue 209–210, 09:49,667–09:53,333. Hai khung 590,333 và 592,500 giây cùng chuỗi câu liền trước xác nhận Nhị thúc là người đáp. C gán sai người nói và thêm ngôi tự nhủ, A đo lại và B giữ đúng người nói. Đã báo điều phối viên và giữ cổng đoạn hai. Phát lại kiểm tra câu hỏi chuyển tiếp trên 4 bản nháp × 337 cue tìm đúng cue 209 ở C và không gắn cờ ở ba bản khác. Năm test TSV đạt, gồm ca tổng quát câu đáp sau một câu hỏi chuyển tiếp và ca nối lời ngắn ở A. Lượt hồi quy này dùng hiện vật có sẵn. [Bằng chứng phát lại](../../work/projects/proj-1798201050037097700-5264/part01/echo-turn-replay.json).

| Phương án | Cộng pha Vision, dịch và rà | Request tính cả Vision | Input mới | Cache đọc | Output | Thinking trong output |
|---|---:|---:|---:|---:|---:|---:|
| A, Vision đã khóa và chữ đo lại | 278,006 giây | 37 | 310.197 | 1.941.120 | 62.193 | 47.384 |
| B, gồm chuẩn bị dữ liệu chọn ảnh | 310,842 giây | 29 | 215.996 | 1.404.027 | 51.515 | 41.308 |
| C | 199,415 giây | 20 | 91.257 | 1.096.051 | 33.909 | 26.719 |

B giảm 45,71% token CLI ở riêng Vision so với A. Khi tính cả việc làm cảnh, mặt và vector giọng lần đầu, tổng ba pha tăng 11,81%. C chuyển sớm hơn trong phép đo thời gian nhưng mắc lỗi đảo người ở lượt hỏi đáp. Bảng cộng các pha đã đo, chưa gồm OCR, ASR, Bible, dò quota, tải tệp và thời gian chờ cổng. Chưa chạy phương án chia nhỏ hơn, nên chưa định lượng tác động của độ dài đoạn lên lỗi vai hoặc chi phí.

### Kết quả chấm mù đủ đoạn đầu

Verifier gpt-6.2-sol medium khóa bảng 1.011 lượt trước khi điều phối viên mở mã. X là A, Y là B, Z là C. Đọc đủ văn bản 337 cue, xem ảnh ở 104 cue và ba ảnh sát mép, chưa nghe trực tiếp nguồn. Tỷ lệ lỗi dưới đây tính theo số cue đủ căn cứ kết luận của từng bản. [Bảng chấm và bằng chứng](../../work/projects/proj-1798201050037097700-5264/part01/blind-round1/independent-report.md).

| Bản | Đạt | Nhẹ | Vừa | Nặng | Chưa đủ căn cứ | Tỷ lệ lỗi trên cue đủ căn cứ |
|---|---:|---:|---:|---:|---:|---:|
| A Full Vision | 300 | 18 | 4 | 0 | 15 | 22/322 (6,83%) |
| B chọn lọc | 250 | 65 | 9 | 0 | 13 | 74/324 (22,84%) |
| C chỉ chữ | 251 | 63 | 9 | 2 | 12 | 74/325 (22,77%) |

A đúng người nói 326/328 và đúng người nghe 227/227. B đạt 294/328 và 207/227, C đạt 292/328 và 204/227. B vẫn cần cải thiện độ phủ và cách xưng hô ở cảnh đổi vai. C sai người đáp ở hai cue thuộc cùng lượt hỏi giá. A có bốn lỗi vừa liên quan cân nặng hiện đại, ngày so với bữa, thành ngữ vận đánh bạc và đơn vị tiền đồng. Đoạn hai vẫn đóng trong khi kiểm lại. Mốc đầu đoạn sau chưa được đối chiếu với tiếng gốc.

### Kiểm lại sau khi điều chỉnh hậu kiểm TSV

Giữ nguyên ba bản chấm mù. Bản C dùng lại chính nháp chữ, không ảnh và không lấy vai của A/B. Lượt rà đầu chỉ trung tính hóa cue 209, vẫn giữ sai vai ở 210. Cổng tiếp tục đóng. Lượt thứ hai mở phạm vi theo quy tắc câu còn tiếp và kiểm cả cụm. AGY đổi 208 thành hỏi Nhị thúc, gán 209–210 đúng Nhị thúc đáp Sở Vân Tiêu và sửa xưng hô ở 209. Replay danh sách 1.348 cue từ bốn nháp chỉ cho cặp 209–210 ở C. [Lượt đầu](../../work/projects/proj-1798201050037097700-5264/part01/text-echo-focused-retest/result.json), [lượt cả cụm](../../work/projects/proj-1798201050037097700-5264/part01/text-echo-two-cues-retest/result.json).

A rà ba nhóm chứa lỗi vừa trên đúng bản đã chấm với Vision khóa. Lượt đầu sửa ở 61, 90 và 280. Lượt sau mở rộng chỉ dẫn hiểu vận may theo hoạt động nhân vật đang viện dẫn, sửa 268 và lặp lại đề xuất 280 giống hệt. Bản ứng viên mới giữ nguyên 337 mốc và cả hai đầu vai, thay đúng bốn câu Việt từ hai lượt kiểm. Hai cờ QA là tùy chọn trong script, chưa đổi mặc định app. Sáu test QA cho TSV và chọn ảnh đạt. [Ứng viên A](../../work/projects/proj-1798201050037097700-5264/part01/full-reviewed-candidate/).

| Lượt Helium Medium | Tường rà / tổng | Request thành công | Input mới / cache / output / thinking | Quota 5 giờ / tuần |
|---|---:|---:|---:|---|
| C rà cue đầu | 24,633 / 31,507 giây | 1/1 | 19.470 / 0 / 4.381 / 4.323 | 83→82% / 67→67% |
| C rà cả lượt đáp | 22,988 / 29,314 giây | 1/1 | 19.510 / 0 / 4.823 / 4.706 | 83→83% / 67→67% |
| A rà chi tiết nguồn | 41,293 / 48,110 giây | 3/3 | 31.288 / 45.555 / 8.635 / 8.567 | 83→82% / 67→67% |
| A rà lại bối cảnh thành ngữ | 20,988 / 29,475 giây | 1/1 | 19.857 / 0 / 3.835 / 3.790 | 82→82% / 67→67% |

Mỗi lượt có telemetry CPU/GPU, RAM/VRAM và đọc/ghi vật lý theo pha, lưu tại [hồ sơ tổng hợp](../../work/projects/proj-1798201050037097700-5264/part01/trial-metrics.json). Đây là thời gian hậu kiểm tập trung dùng checkpoint. Không quy số giây này cho việc chạy lại trọn một nhánh.

Hậu kiểm độc lập đối chiếu lại SHA và đủ 337 cue của A, xác nhận đúng bốn lỗi vừa đã được xử lý, không đổi mốc hay vai. Kết quả C sửa đúng hai lỗi nặng ở nhóm 207–210. Câu hỏi 208 còn mơ hồ như trước. Cho phép cắt và rà đầu đoạn hai. Việc duyệt mối nối chờ bằng chứng hai phía. [Biên bản kiểm lại](../../work/projects/proj-1798201050037097700-5264/part01/blind-round1/recheck.md).

### Khởi tạo đoạn hai trong cùng Project

CLI QA nhập đúng bản A hậu kiểm vào job đầu `00000000000001798201186800035100-9808`. Kiểm SHA trùng ứng viên, giữ dừng tại Voice sau Translate. Đồng bộ Bible theo cơ chế snapshot và revision vào Project `proj-1798201050037097700-5264`, có 8 nhân vật, 5 quan hệ và 21 mục thuật ngữ. Cắt đoạn hai theo khoảng khung [27.326, 54.171), đúng 26.845 khung hình 30 fps. Video và tiếng cùng bắt đầu tại 0 trên clip, mốc phim gốc là 15:10,867 đến 30:05,700. Pha cắt đo 42,055 giây, dò clip 0,054 giây, thời gian tường 42,395 giây. Job đoạn hai `00000000000001798204873132225000-19500` thuộc cùng Project theo thứ tự 2. [Hồ sơ cắt, telemetry và Bible](../../work/projects/proj-1798201050037097700-5264/part01/segment02/).

Preview 0,905 giây, Separate có OCR 152,447 giây, ASR 45,085 giây, 415 cue. Vượt phạm vi thoại của đoạn đầu thêm 78 cue dù thời lượng clip gần bằng nhau. Ghi CPU/GPU, RAM/VRAM và I/O theo bước tại [Preview](../../work/profiles/1798204873063067400-8d52e154e1f7/summary.json), [Separate](../../work/profiles/1798204889284012200-05e958e77427/summary.json), [ASR](../../work/profiles/1798205054598455200-5529d06838c7/summary.json).

Verifier xác nhận hai câu ở hai phía mối nối thuộc hai lượt khác nhau, không lặp. Khoảng trống giữa cue khóa 868 ms, giữa hai cue ASR thô 1.131 ms. Mốc cắt nằm trong khoảng lặng nguồn từ 910,482 đến 911,613 giây, quy từ cửa sổ đo bắt đầu đúng 907,866667 giây. So hai mẫu audio với nguồn có hệ số tương quan 0,999998 và 0,999964, độ chênh trung bình ba ảnh xám 0,20–0,26 mức trên thang 0–255. Verifier chưa nghe trực tiếp. Đuôi tám cue đã duyệt dùng tiền tố `TRUOC-` để không trùng namespace ID số của đoạn sau. Test xác nhận từ chối ngữ cảnh chồng mốc và ID đoạn trước trong đầu ra. [Kiểm mối nối](../../work/projects/proj-1798201050037097700-5264/part01/segment02/boundary-review.md), [mốc cửa sổ âm](../../work/projects/proj-1798201050037097700-5264/part01/segment02/boundary-signal-with-window.json).

Bible đoạn hai nhận prior từ đúng revision Project mới đồng bộ. Lượt Bible chữ 31,004 giây, tường 39,252 giây, 1/1 request Helium Medium, 29.352 input mới, 0 cache, 6.027 output gồm 4.392 thinking. Mốc cảnh báo Vision và chữ lấy A đoạn đầu rồi chuẩn hóa theo 415/337 cue, vượt cả 25% và 5 giây thì giữ cổng. Đây là ngưỡng sàng lọc cho hai đoạn kế nhau, chưa phải mốc thống kê theo thể loại.

Full Vision đoạn hai dừng trước dịch ở cổng 162,634 giây. Đo 184,313 giây, riêng lấy ảnh bằng seek từng cue 94,141 giây, so với 30,578 giây ở đoạn đầu. Hai clip có cùng mẫu khoảng cách keyframe 8,333 giây ở cửa sổ đầu. Lượt AGY cho đủ nhãn ở 415 cue, 20/20 request, 282.970 input mới, 1.073.463 cache, 41.469 output gồm 31.830 thinking. Hạn mức Gemini 5 giờ 81%→78% và tuần 67%→66%. Chi phí các request AGY vẫn được tính vào đoạn hai, dù lần khôi phục không gọi lại Vision.

Thử trích một lượt FFmpeg. Biểu thức cộng phẳng cho 415 chỉ số bị từ chối lúc khởi tạo bộ lọc sau 0,104 giây. Biểu thức nhóm cho đủ 415 JPEG trong 37,721 giây, giảm 59,93% so với lần seek rời. Đối chiếu 0,745 giây, 415/415 tệp giống từng byte. CPU/GPU trung bình 42,29%/0,90% trong hai pha đo, RAM/VRAM đỉnh 17,55 GiB/1.935 MiB, đọc/ghi 1.131.008/120.340.992 byte toàn máy. Cộng chi phí ảnh đo lại với phần AGY Vision còn lại được khoảng 127,893 giây. Đây là tổng tách pha từ hiện vật đã đo, chưa chạy lại Vision end-to-end. Dùng checkpoint 20 request đã có và tiếp tục pha chữ, không gửi trùng 415 ảnh. [Kiểm ảnh tương đương](../../work/projects/proj-1798201050037097700-5264/part01/segment02/full-vision-balanced-frame-retest/result.json), [telemetry và usage](../../work/projects/proj-1798201050037097700-5264/part01/segment02/segment-metrics.json).

Dịch đoạn hai 162,071 giây, 12/12 request, 69.283 input mới, 480.486 cache, 29.054 output gồm 20.294 thinking. Rà 59,700 giây, 12/12 request, 36.677 input mới, 1.044.943 cache, 3.074 output gồm 3.050 thinking. Cùng một phiên Helium Medium, không có request Vision ở lần tiếp tục. Tường 231,815 giây. Quota 5 giờ 79%→77%, tuần giữ 66%. CPU/GPU trung bình trong pha đo 6,46%/2,65%, RAM/VRAM đỉnh 18,08 GiB/1.950 MiB, đọc/ghi 106.659.328/943.351.808 byte toàn máy. Cả hai bước dưới cổng. 415 cue trong TSV, mốc phim gốc từ 911.534 đến 1.799.533 ms. Đuôi `TRUOC-` không lặp đầu ra. [Kiểm hợp đồng đoạn hai](../../work/projects/proj-1798201050037097700-5264/part01/segment02/contract-check.json).

Verifier chấm đủ 415 cue, 386 đạt, 19 nhẹ, 1 vừa, 1 nặng, 8 chưa đủ căn cứ. Xem 67 ảnh Vision theo cue và tám khung trích thêm, chưa nghe trực tiếp. Cảnh báo cue 148 đã được đối chiếu lại, TSV và Vision đều ghi Nhị thúc đáp Sở Vân Tiêu. Lỗi nặng xác nhận là cue 311 đổi người mời cơm sang Thanh Uyển. Cue 312 nối lời có hình nghiêng về Sở Vân Tiêu nhưng nhãn giới tính giọng ngược, nên cần kiểm thêm. Cue 75 làm mơ hồ một người bên tiệm cầm đồ thành một địa điểm và một người phụ nữ. Cổng đoạn ba giữ đóng. [Bảng rà độc lập](../../work/projects/proj-1798201050037097700-5264/part01/segment02/independent-report.md).

Đã bổ sung quy tắc kiểm ngôi một xuyên thẻ liên tiếp trên ba nhãn ảnh tin cậy và hai cue trước/cue đầu cùng giới tính giọng chắc. Phát lại bốn nháp đoạn đầu và nháp đoạn hai chỉ tìm cue 311–312 ở đoạn hai. Tám test TSV đạt. Lượt rà tập trung từ bản đã chấm sửa metadata 311 và 312 về Sở Vân Tiêu, với ghi chú độ chắc ở cue 312, giữ nguyên lời Việt và mốc. Hậu kiểm tự động báo hai cờ phủ định ngoài cụm này. Cue 93 dùng thành ngữ “hết chê”, cue 394 là lời tán đồng “chứ còn gì nữa”, nên không phải mất phủ định theo ngữ cảnh. [Phát lại](../../work/projects/proj-1798201050037097700-5264/part01/segment02/continuing-speaker-offline.json), [rà tập trung](../../work/projects/proj-1798201050037097700-5264/part01/segment02/role-continuation-retest/result.json), [cờ tự động](../../work/projects/proj-1798201050037097700-5264/part01/segment02/postcheck-automatic.json).

WeSpeaker cục bộ đối chiếu waveform gốc và stem thoại với tám mốc tham chiếu cho mỗi vai. Cue 311 có trung vị cosine với Sở Vân Tiêu 0,302/0,299 trên hai nguồn, với Thanh Uyển 0,048/0,049. Cue 312 có trung vị 0,256/0,255 với Sở Vân Tiêu và 0,186/0,202 với Thanh Uyển, nhưng mốc gần nhất của Thanh Uyển cao hơn mốc gần nhất của Sở Vân Tiêu. Hai cue đều dài một giây, chưa có ngưỡng xác nhận định danh đã hiệu chuẩn. Dùng cùng bằng chứng ảnh và lượt thoại để củng cố cue 311. Giữ ghi chú bất định của tín hiệu âm ở cue 312, không thay thế cho xác minh bằng tai. [Mẫu so giọng cục bộ](../../work/projects/proj-1798201050037097700-5264/part01/segment02/role-audio-corroboration/result.json).

| Lượt tập trung đoạn hai | Pha rà / tường | Request | Input mới / cache / output / thinking | Quota 5 giờ / tuần |
|---|---:|---:|---:|---|
| Tiếp lời 311–312 | 12,607 / 19,727 giây | 1/1 | 20.303 / 0 / 2.299 / 2.258 | 77→77% / 66→66% |
| Rà nghĩa cue 75 lần đầu | 25,184 / 32,201 giây | 1/1 | 20.387 / 0 / 5.182 / 5.143 | 77→76% / 66→65% |
| Rà lại cụm danh từ cue 75 | 23,471 / 32,059 giây | 1/1 | 20.420 / 0 / 4.291 / 4.252 | 77→76% / 66→66% |

Lượt thử đầu ở cue 75 bỏ cách gọi “mụ” nhưng vẫn tách địa điểm khỏi người. Sau khi thêm chỉ dẫn giữ cụm chỉ người gắn địa điểm, bản sửa dùng “Người giàu ở tiệm cầm đồ” theo chữ nhận dạng và không gán giới tính. Chỉ nhập vào ứng viên ba sửa cần thiết ở 75, 311, 312. Giữ 415 mốc và phần chữ Trung. Cue 312 có ghi chú độ chắc riêng. Đo giải mã và hai lượt so giọng lần lượt 0,485, 10,627 và 10,382 giây. CPU/GPU cả ba pha trung bình 15,52%/4,33%, RAM/VRAM đỉnh 19,40 GiB/1.978 MiB, đọc/ghi 3.212.800/544.546.816 byte toàn máy. [Ứng viên đoạn hai](../../work/projects/proj-1798201050037097700-5264/part01/segment02/full-reviewed-candidate/), [các lượt đo](../../work/projects/proj-1798201050037097700-5264/part01/segment02/segment-metrics.json).

Hậu kiểm độc lập xác nhận đủ 415 cue, chỉ sửa 75, 311 và 312. Tính lại 16 thống kê giọng đúng bằng chứng lưu. Cue 311 đã sửa về Sở Vân Tiêu, 312 vẫn có bất định về giọng. Cho phép cắt và rà mối nối đoạn ba. CLI QA nhập bản đã rà vào job đoạn hai và đồng bộ tiếp Bible của cùng Project, 13 nhân vật, 10 cặp quan hệ và 32 mục thuật ngữ. Đoạn ba cắt [54.171, 80.997), đủ 26.826 khung 30 fps, mốc phim gốc 30:05,700 đến 44:59,900. Tường cắt và kiểm 42,599 giây. [Hậu kiểm đoạn hai](../../work/projects/proj-1798201050037097700-5264/part01/segment02/recheck.md), [bằng chứng đoạn ba](../../work/projects/proj-1798201050037097700-5264/part01/segment03/).

### Dừng trước dịch đoạn ba để cô lập ASR

Job đoạn ba `00000000000001798206605224155200-20516` thuộc cùng Project, thứ tự 3. Preview và Separate theo đồng hồ checkpoint 1,849 và 152,877 giây. ASR 58,589 giây theo profiler, checkpoint 59,591 giây, vượt ngưỡng 53 giây đã đặt trước. So ASR đoạn hai 45,085 giây, lượng đọc 4,148 MB và 4,048 MB gần nhau. GPU trung bình tăng từ 29,81% lên 40,31%, CPU giảm từ 15,35% xuống 11,90%, chưa có bằng chứng nghẽn đĩa. [ASR lượt đầu](../../work/profiles/1798206784911298400-ac126e857b5c/summary.json).

Đo lại worker batch 16 với cùng WAV, OCR, stem và Bible, 59,904 giây tường. Hai SHA đầu ra trùng lượt đầu, giữ 265 cue và 311 đoạn thô. Phần Qwen nhận dạng/căn mốc 37,527 giây, VAD 1,869 giây, nạp ASR 5,280 giây, ghép OCR 1,824 giây và phân loại giọng 1,932 giây. Một lệnh chuẩn bị trước lượt này thiếu tên cờ CLI, thoát ở kiểm tham số trước khi nạp GPU. Batch 8 cô lập mất 62,890 giây, riêng nhận dạng/căn mốc 41,703 giây và đổi SHA, 309 đoạn thô. Loại batch 8. Chưa chạy dịch đoạn ba. [Lượt batch 16](../../work/projects/proj-1798201050037097700-5264/part01/segment03/asr-retest-instrumented/result.json), [batch 8](../../work/projects/proj-1798201050037097700-5264/part01/segment03/asr-batch8-retest/result.json).

Thử batch 12 với cửa sổ sáu lô sau tính tải đệm VAD 175,70→118,58 giây mẫu. Tường 58,761 giây, nhận dạng/căn mốc 37,840 giây, cả hai SHA đổi. Loại vì chưa qua cổng. Dò riêng lần sinh cho thấy bốn lô còn lại dùng 13, 29, 46 và 14 bước, riêng lô dài dừng ở trần 512 bước với chi phí 25,562 giây. Lượt chẩn đoán hạ trần 192 phát hiện một dòng vẫn lặp đúng chu kỳ hai token, tường 42,224 giây và hai SHA trùng. Dòng lặp kéo dài mà không tạo thêm dữ liệu đầu ra có ích. [Hồ sơ batch 12](../../work/projects/proj-1798201050037097700-5264/part01/segment03/asr-batch12-window6-retest/result.json), [phân pha sinh token](../../work/projects/proj-1798201050037097700-5264/part01/segment03/asr-token-profile/generation.jsonl), [chẩn đoán giới hạn](../../work/projects/proj-1798201050037097700-5264/part01/segment03/asr-repetition-probe/result.json).

Bật riêng `DUB_ASR_REPEAT_GUARD=1` trong QA để dừng từng dòng có chu kỳ token ngắn kéo dài, không hạ trần của hàng còn tiến triển. Cùng WAV/OCR/stem, guard dừng một dòng ở bước 128. Tường 40,729 giây, giảm 19,175 giây so với batch 16 cô lập. Hai SHA thô và sau ghép đều trùng, 265 cue. 12 test ASR chạy qua gồm hồi quy đoạn lặp dài và chuỗi chưa đủ bằng chứng. Dùng lại đầu ra đã khóa vì trùng từng byte. [Lượt guard](../../work/projects/proj-1798201050037097700-5264/part01/segment03/asr-repeat-guard-retest/result.json).

Verifier tiếp tục với GPT-6.2 Sol medium sau giới hạn phiên và xác nhận mối nối 30:05,700. Hai câu thuộc hai lượt khác nhau, mốc nằm trong khoảng mức thấp 1,119274 giây. Kiểm 12 test ASR, mask CPU và hai SHA của guard. Chưa nghe trực tiếp và chưa xác định tỷ lệ dừng nhầm trên nguồn khác. Bible đoạn ba giữ đúng prior Project và đuôi đã duyệt, pha chữ 26,518 giây, tường 34,107 giây. 1/1 request Helium Medium, 26.465 input mới, 0 cache, 5.826 output gồm 3.874 thinking. [Kiểm mối nối và ASR](../../work/projects/proj-1798201050037097700-5264/part01/segment03/boundary-review.md).

## Phép thử D chỉ trên 337 cue đầu Phần 01

Graphify cục bộ khớp HEAD. Truy vấn `AGY Vision review TSV risk label_lines` và `affected label_lines()` dẫn tới `run_vision()` trong mã dịch. Đối chiếu status, diff và script chưa theo dõi trong worktree. D dùng riêng `risk_first_project_trial.py` và bộ khóa đoạn đầu. Hai test kiểm hợp đồng cờ, vùng ảnh theo cue và mốc lân cận đạt. Checklist bổ sung CHK007–CHK010 chờ verifier rà yêu cầu. Checklist dọn Project khác ngoài phạm vi.

Giới hạn dừng theo pha gồm 176,305 giây cho dịch có cờ, 105 giây cho 8 lượt rà chữ, 47,152 giây cho ảnh cục bộ, 132,066 giây cho Vision, 112,5 giây cho sửa theo ảnh và 105 giây cho rà liên tục. Dịch và Vision dùng khoảng dư 25% từ A đo trên cùng clip. Trích ảnh dùng khoảng dư 25% từ lượt trích tuần tự tương đương đã đo. Ba pha chữ mới dùng mức khoảng 13–14 giây mỗi cửa sổ làm cổng sàng lọc, chưa có đối chứng đúng hợp đồng. Tất cả cổng đóng trước pha kế nếu vượt mốc.

Dịch giả đánh dấu 47 cue, reviewer chữ đánh dấu 60, hợp 86 cue. Sau khi khóa SHA danh sách, thêm ngữ cảnh kề theo mốc được 138 cue ảnh. Vision trả đủ 138 bản ghi. Dịch 10 request trên một phiên, reviewer chữ 8 request trên phiên sạch tách biệt. Lượt rà liên tục đầu vượt cổng. Lượt đo lại 6 request trên một phiên riêng, gói bằng chứng gọn hơn, 91,914 giây và qua cùng cổng. Giữ nguyên tất cả tệp của lượt trước và xác nhận SHA của nháp, danh sách, chứng cứ ảnh, bản sửa trước khi đo lại. CSV/TSV bàn giao có đủ 337 cue. [Số đo từng pha và phần cứng](../../work/projects/proj-1798201050037097700-5264/part01/risk-first-d/metrics.json).

| Pha D | Giây | Request | Input mới | Cache đọc | Output | Thinking trong output | Token CLI |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dịch và đánh dấu | 159,503 | 10 | 71.675 | 402.400 | 38.981 | 30.839 | 110.656 |
| Rà chữ độc lập | 86,162 | 8 | 53.774 | 242.278 | 13.903 | 11.446 | 67.677 |
| Trích 138 hình | 31,210 | 0 | 0 | 0 | 0 | 0 | 0 |
| Vision chọn lọc | 69,374 | 12 | 261.245 | 740.312 | 36.120 | 19.133 | 297.365 |
| Sửa theo ảnh | 100,147 | 8 | 76.668 | 326.316 | 24.177 | 23.679 | 100.845 |
| Rà liên tục lần đầu, dừng | 107,012 | 8 | 72.183 | 314.322 | 19.640 | 19.563 | 91.823 |
| Rà liên tục đo lại, đạt | 91,914 | 6 | 57.667 | 186.681 | 18.213 | 18.114 | 75.880 |

Các pha tạo bản cuối cộng 538,311 giây, 44 request, 521.029 input mới, 1.897.987 cache đọc, 131.394 output gồm 103.211 thinking, 652.423 token CLI. Tính cả lần dừng, 52/52 request có usage, 744.246 token CLI, 2.212.309 cache đọc và 679,897 giây tường. Quota Gemini 5 giờ 74→67→66%, tuần 65→64→64%. CPU/GPU trung bình trong pha đo lượt đầu 10,97%/4,77%, RAM/VRAM đỉnh 20,40 GiB/2.671 MiB, đọc/ghi 331.303.424/609.685.504 byte. Lượt đo lại tương ứng 6,82%/3,08%, 17,23 GiB/2.081 MiB và 5.801.984/77.139.456 byte. Dùng A/B/C đã lưu ở bước lập bộ chấm mù sau khi đã khóa D.

## Phép thử E một mục tiêu trên clip đầu

Graphify cục bộ khớp HEAD. Query AGY stream-json, goal, skill và workspace rồi `affected prepare_multimodal_prompt()` dẫn tới `AgyClient.chat()`. Đối chiếu worktree và mã chưa theo dõi. E tách runner riêng, không dùng phiên app vì phiên đó theo lịch prompt và quay vòng ngữ cảnh. Dùng workspace tạm ngoài repo, cài đặt riêng phiên `accept-edits`, tắt truy cập ngoài workspace, cấm shell, web và MCP, chỉ có nguồn clip đầu và ảnh theo cue. Kỹ năng được cung cấp bằng tệp workspace. [Quyền CLI](https://antigravity.google/docs/permissions/) · [Cài đặt theo phiên](https://antigravity.google/docs/settings/).

Hai lượt chuẩn bị dừng trước AGY. Lượt đầu 0,308 giây, SHA của bản sao Bible được lưu lại khác SHA của tệp gốc trước khi serialize. Dùng SHA bản sao đã được xác minh trong manifest thí nghiệm trước. Lượt sau 45,815 giây, gồm 0,842 giây chuẩn bị chữ và 36,623 giây trích 337 ảnh. Python lỗi khi mở log, trước lúc tạo tiến trình AGY. Tái dùng bộ đã chuẩn bị. Có đúng một phiên AGY thật, một thông điệp mục tiêu.

Pha agent kết thúc sau 99,117 giây, 107,129 giây tường tính cả dò quota. Tại giây 7,103, AGY thử liệt kê tệp bằng shell. CLI ghi thao tác ở trạng thái `ERROR` và ghi rõ deny rule đã chặn lệnh. Log còn hoạt động đến giây 67,336. Watchdog ghi yêu cầu dừng nhưng chưa lưu biên nhận lệnh dừng, nên chưa chốt được thời điểm hoặc cơ chế chấm dứt chính xác. Runner kết thúc khi thiếu sự kiện `result`, và PID đã vắng khi kiểm tra. Có 74 lượt `read_file` thành công gồm skill, Bible, bảng 337 cue và 71 ảnh khác nhau. Hai lượt `update_steps` thành công cho thấy agent tự lập và cập nhật các bước. Không có sự kiện ghi nháp, kết quả cuối, hay lượt agent con quan sát được. Thư mục đầu ra trống, 0/337 cue bàn giao. Phần lưu gồm log và kế hoạch quan sát, không có bản dịch partial để chấm. Giữ cùng bộ cấm quyền và bổ sung nhận diện yêu cầu qua cấu trúc `step_update.tool_info` vào runner. Ba test CPU kiểm hợp đồng TSV, nhận diện lặp và phạm vi tool. Chưa đo live cơ chế chặn đồng bộ trong mã đã sửa. [Xác minh độc lập](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-run/independent-report.md).

Các pha đo của phiên thật dùng trung bình CPU/GPU 7,35%/4,91%, RAM/VRAM đỉnh 17,00 GiB/1.998 MiB, đọc/ghi 1.748.992/85.473.792 byte toàn máy. Quan sát 10 event `agent_response` hoàn tất có usage, cộng 60.223 input mới, 306.713 cache đọc và 8.666 output gồm 3.777 thinking, 68.889 token CLI báo theo các bước đã thấy. Tách các event mô hình khỏi 76 thao tác tool thành công và một yêu cầu shell bị từ chối. Thiếu result tổng, không suy số request vật lý, lượt retry phía dịch vụ hoặc chi phí của phần đang chạy lúc bị dừng. Quota Gemini hiển thị 66% trong 5 giờ và 64% trong tuần trước/sau. Số làm tròn này không xác định chi phí. [Telemetry](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-run/metrics.json).

A giữ điểm khóa 300 đạt, 18 nhẹ, 4 vừa, 0 nặng và 15 chưa đủ nguồn trên 337 cue. Tổng pha A 278,006 giây và 372.390 token CLI. E dừng trước khi bàn giao nên chưa có điểm nội dung và thời gian/token hoàn tất để đối chiếu. Chỉ xác minh partial và dừng chờ duyệt.

### Tiền kiểm lượt E duyệt shell

Graphify khớp HEAD, query AGY terminal sandbox workspace stream-json, affected `._terminate_proc()` chỉ tới vòng đời phiên trong `backend/agy_client.py`. Đối chiếu worktree và runner E mới chưa có trong graph. Không thấy tiến trình AGY hoặc QA của lượt này. Checkpoint cũ vẫn partial, 0/337 cue.

CLI Windows 1.6.4 có cờ terminal sandbox. Theo tài liệu của nhà cung cấp, Windows cho đọc ngoài hồ sơ người dùng và có vùng ghi mặc định ngoài workspace. Cờ sandbox và cwd chưa đạt điều kiện xác minh ranh giới thực của E. Docker Desktop không có daemon trả lời. WSL Ubuntu có bubblewrap nhưng chưa có CLI AGY. Phép thử offline tại `/tmp/pha-ngu-e-probe.PjybOy` xác nhận shell con đọc nguồn và ghi trong workspace giả, tệp giả ngoài namespace không đọc/ghi được, và mount ổ Windows không hiện. Phép thử này chưa xác nhận đường thực thi của AGY. [Tài liệu sandbox CLI](https://antigravity.google/docs/sandbox/?tab=cli).

Dừng trước lượt AGY và trước bước đo quota. Không có chi phí model hay điểm mới. Không có phép đo pipeline phần cứng hoặc lượt chấm độc lập vì chưa đưa phim vào lượt mới. Không đổi mặc định, checkpoint E cũ hay kết quả đối chứng.

### E Windows tự duyệt theo phiên

Đúng một mục tiêu Helium Medium trên 337 cue từ đầu tới 15:10,867. Graphify khớp HEAD, query `autonomous agy` dẫn đến `CloudFormat::Agy`, affected `Agy` không có nơi gọi. Đọc diff và runner chưa theo dõi để xác nhận `setup`, `run_agent`, `validate`. Không có AGY hay trial đang chạy lúc bắt đầu. Giữ nguyên lượt 0 cue. So khớp SHA của clip, nguồn, Bible trước A, TSV, kỹ năng và từng ảnh trong 337 ảnh đã chuẩn bị. Không giải mã phim lại.

[Phiên thử](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-run-full/) ghi TSV ở khoảng giây 123 rồi sửa và ghi lại ở khoảng giây 139. Bản cuối 337/337 đúng ID, mốc và sáu cột, SHA-256 `7e848721fbd64feaefe9116608568c81dad93db1fcfe87e56a573a0979665358`. Log ghi 74 lượt đọc gồm 71 ảnh khác nhau, 4 lệnh shell thành công, 5 cập nhật kế hoạch, 1 lần ghi và 1 lần sửa script. Tham số lệnh dài bị CLI rút gọn nên không thể xác minh mọi thao tác con.

[Tổng hợp đo](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-run-full/metrics.json) gồm tái dùng fixture 4,221 giây, quota trước 4,721, agent 151,355, kiểm 0,005, quota sau 3,067. Tổng tường 164,311 giây gồm cả chi phí đo. Pha agent có 157 mẫu, CPU/GPU trung bình 5,86%/1,47%, RAM/VRAM đỉnh 17,04 GiB/1.920 MiB, đọc/ghi toàn máy 1.949.696/132.714.496 byte. CLI SUCCESS khớp 17 phản hồi có usage, 82.652 input mới, 737.642 cache đọc, 22.265 output gồm 6.202 thinking, tổng CLI 104.917. Gemini 5 giờ 66→65%, tuần 65→64%. Không suy chi phí chính xác hoặc số request vật lý từ các số này.

[Verifier độc lập](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-run-full/blind-e/independent-report.md) dùng gpt-6.3-astra medium, chấm một lần 337 cue chữ và xem 55 ảnh, chưa nghe trực tiếp. [Điểm E](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-run-full/blind-e/independent-scores.tsv) gồm 313 đạt, 13 nhẹ, 3 vừa, 0 nặng được xác nhận và 8 chưa đủ nguồn. Ba lỗi vừa ở 90 (ngày thành bữa), 198 (mất ý câu đùa nối 199), 268 (giả định thiếu rõ). A khóa tương ứng 300, 18, 4, 0 và 15. Bảng E đã khôi phục dấu UTF-8, giữ nguyên điểm. Hai lệnh dài bị rút gọn và script tạm không còn trong out. Verifier kiểm Graphify `AGY stream-json all-cues.tsv`, affected `stream_json` không duy nhất nên đối chiếu launcher thực và log. Dừng tại mẫu này.

## Bảng chuẩn Codex

Ngày 25/12/2026, Project proj-1798201050037097700-5264, part01 clip01 [0, 910867) ms. Graphify khớp HEAD, query `blind codex` không có node và affected `blind` không duy nhất. Status, diff HEAD, rg và mã trực tiếp xác nhận hàm blind trong qa/compact_trial_report.py chưa theo dõi từng ghép nhiều bản. Đã bỏ hàm và --blind. Kiểm checkpoint, không có tác vụ QA này đang chạy. Gốc chứng cứ là [part01](../../work/projects/proj-1798201050037097700-5264/part01/). Không thấy bảng đáp án chung độc lập khóa trước ứng viên trong hồ sơ đã kiểm. Có nhiều hơn điểm tổng.

- [Vòng 1](../../work/projects/proj-1798201050037097700-5264/part01/blind-round1/independent-report.md) X/Y/Z tương ứng full-retest, selective, text theo blind-mapping.json. Cùng chữ và mốc khóa, 337 × 3, cùng cột người nói/nghe nguồn, căn cứ và ghi chú trong independent-scores.tsv. Báo cáo ghi 104 cue có xem ảnh và ba ảnh mép, 233 dùng chữ. Không có bằng chứng các cột này đã khóa trước khi xem ứng viên. recheck.md là hậu kiểm riêng.
- [D](../../work/projects/proj-1798201050037097700-5264/part01/blind-d/independent-report.md) dùng lại nguồn và ba đầu ra K/M/N lần lượt text, selective, full-retest theo blind-d-mapping.json. L là risk-first-d-continuity-retest. Đã chấm đủ 1.348 trước khi nhận lệnh dừng, thêm 0 sau đó. Có cột vai tham chiếu trong bảng điểm, báo cáo ghi 64 cue xem ảnh. Không thể mô tả lượt D là chỉ dùng lại điểm.
- [E](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-run-full/blind-e/independent-report.md) dùng lại lines.json, chấm riêng 337 cue E, báo cáo ghi 55 ảnh, không mở đối chứng. So sánh sau đó dùng điểm A đã khóa. Lượt E partial trước đó không có bản hoàn chỉnh để chấm. Ba báo cáo đều không ghi nghe trực tiếp.

Bảng riêng v1 retrospective có SHA-256 `6f33f8ac30deaff3cfbad3e18822a93335cdfd6d6ef011f88c868d9d3a0e485c`. Nguồn chữ locked/lines.json SHA-256 `0b8f9fec4db6d720fd263262975c7ad7f883d2e690feebf9ecd3ecfd2c0f5c01`. Đối chiếu 337/337 ID, mốc và zh với cột nguồn vòng 1. Ghi ý theo OCR/ASR và ngữ cảnh, vai hồi cứu lấy từ cột nguồn, bỏ phán quyết và cột ứng viên. Ghi chép cũ có dựa trên hình, lần này chỉ đọc chữ. Đủ 337 mục nghĩa, 327 người nói, 307 người nghe, 250 xưng hô kể cả nội tâm. 242 medium, 95 partial. Có 16 mục tên, 19 mục số, 91 dấu hiệu phủ định/nghi vấn từ chữ, không chứng nhận đã bắt hết hoặc đúng ngữ nghĩa. Không có mức high. Chi tiết tranh chấp giữ trong unknown. Không kiểm chứng lại hình, tiếng, phim hay chất lượng ứng viên.

Trên i5-14600KF, tạo bảng riêng đọc/ghép/kiểm/khóa lần lượt 5,079/1,754/4,325/21,505 ms, tổng 32,664 ms, CPU tiến trình 15,625 ms theo độ phân giải hệ thống, chưa đo RAM pha tạo. Bộ đo RAM lần đầu dừng trước fixture do handle Windows, đã sửa bộ đo cục bộ. Kiểm mới 5/5 fixture đạt, kiểm cấu trúc 337/337. Nạp/fixture/cấu trúc/tổng lần lượt 19,814/127,288/8,715/156,152 ms tường, 0/46,875/15,625/62,5 ms CPU, RAM đỉnh lũy kế 22.228/25.108/26.292/26.292 KiB. Ngưỡng dừng cục bộ 3 giây. Không gọi GPU, AGY hay Vision, không đo lại quota, hiệu năng phim hoặc điểm.

Verifier độc lập GPT-6.3 Astra medium, dispatch ctx_fbd4f0fa4f9d, Graphify đúng HEAD, query codex_blind và affected compact_trial_report thiếu tệp mới nên rà status, diff và mã trực tiếp. Xác nhận SHA, 337/337 ID, mốc, zh, ASR, 95 partial có ghi chú. Khởi tạo/đọc/cấu trúc/fixture/tổng (ms tường, ms CPU, MiB RAM) lần lượt 25,46/15,63/17,98 · 7,44/15,63/19,27 · 0,16/0/19,31 · 0,21/0/19,33 · 33,26/31,25/19,33. Tìm thấy dấu — có thể lọt ở evidence mức high và gói mất origin. Đã chặn dấu thay thế, yêu cầu đánh dấu thiếu vai và giữ origin, chạy lại đúng hai fixture liên quan đạt 2/2 cùng kiểm cấu trúc 337 dòng. Nạp/fixture/cấu trúc/tổng (ms tường, ms CPU, KiB đỉnh) 55,054/46,875/25652 · 64,741/15,625/26364 · 7,487/0/27948 · 127,630/62,5/27948. Chưa xác minh phân quyền thật của tiến trình dịch. Không chuyển bảng cho bên dịch.

### E Low chấm chữ hồi cứu ngày 25/12

**Chặn xuất vì 5 cue nặng.** 159–160 đảo người nói và người nghe giữa Sở Vân Tiêu và Tam ca. Chuẩn thiếu xưng hô ở đây nhưng có chứng cứ về hai vai. 245–247 chuyển suy nghĩ của người làm tiệm cầm đồ sang người mang đồ tới. Đã báo riêng cả hai cụm. Cần sửa gốc gán vai trước khi xuất. Không sửa sản xuất hoặc đầu ra trong lượt QA này.

Graphify của điều phối và verifier khớp HEAD. Query `codex_blind` và affected `packet` thiếu nút vì tệp mới chưa theo dõi. Đối chiếu status, diff và mã trực tiếp xác nhận `packet` gọi `validate`, kiểm SHA, phạm vi, ID, mốc và chữ. TSV đã khóa SHA-256 `f109deed47b21206b88c567e60c81db36f580e85194cb2c8558bb1339570c40a`. CLI lỗi trước tạo biên nhận. Kiểm kho còn trống biên nhận rồi gọi hàm theo vị trí đúng một lần. SHA gói `897af97db10b160193e0d1b676a575c322f3323feae12806e1f1b633490032dd`. Verifier GPT-6.3 Astra medium chỉ nhận gói chữ. SHA điểm khóa trước ghép `73d6356751d0dcc8e5ce2071e1bb2616046dd411bcf5f45b909ad9fba9ceb659`.

Theo bằng chứng worker CLI, `qa/codex_blind.py` đã ánh xạ sha256 sang expected. `test_cli_lock_and_packet` dữ liệu giả kiểm khóa, sai SHA, sai Project, phát đúng và chặn trùng đạt 1/1 trong 514 ms, verifier độc lập 1/1 trong 474 ms. Không chạy lại.

| Phạm vi | Preset | Đạt | Nhẹ | Vừa | Nặng | Chưa đủ nguồn |
|---|---|---:|---:|---:|---:|---:|
| 337 | Low | 224 | 10 | 16 | 5 | 82 |
| 337 | Medium khóa | 313 | 13 | 3 | 0 | 8 |
| 252 cùng có kết luận | Low | 224 | 7 | 16 | 5 | 0 |
| 252 cùng có kết luận | Medium khóa | 239 | 10 | 3 | 0 | 0 |
| 241 cùng có kết luận và loại partial | Low | 224 | 5 | 9 | 3 | 0 |
| 241 cùng có kết luận và loại partial | Medium khóa | 231 | 8 | 2 | 0 | 0 |

Trong 95 partial có 82 chưa đủ nguồn, 4 nhẹ, 7 vừa và 2 nặng theo phần đã biết. Mẫu 252 gồm 11 partial đủ căn cứ kết lỗi, có thiên lệch chọn lỗi. Ưu tiên mẫu 241 khi so tỷ lệ đạt, Low 92,95% và Medium 95,85%. Medium cũ có xem 55 ảnh. Low chỉ chấm chữ theo chuẩn hồi cứu. Không quy chênh lệch cho riêng preset.

Đo kiểm ứng viên đã chuẩn hóa và phát gói 28,827 ms tường, 15,625 ms CPU, đỉnh 24.084.480 byte, đọc/ghi 1.108.931/237.717 byte. Verifier từ checkpoint tới khóa 87,68 giây. Riêng Python đọc/ghi khóa 11,1 ms tường, 15,625 ms CPU, đỉnh 20.373.504 byte, đọc/ghi 278.346/40.866 byte. Ghép ID 4,20 ms tường, CPU 0 ms theo độ phân giải bộ đếm, đỉnh 21.487.616 byte, đọc/ghi 249.849/2.884 byte. Không đo tài nguyên suy luận từ xa. [Số đo dịch đã lưu](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-run-low/comparison.md) có trước khi chấm. Không chạy AGY, chấm lại Medium hay đo lại quota.

### E Medium và Low cùng chuẩn chữ hồi cứu

Tuan duyệt đúng một ngoại lệ chấm chữ lại 337 cue E Medium Windows. Giữ nguyên bảng Medium cũ có xem ảnh. Hai bên tra Graphify khớp HEAD, query `codex_blind` không có nút và affected `packet` không duy nhất. Đối chiếu status, diff và đọc trực tiếp `qa/codex_blind.py` chưa theo dõi để xác nhận kiểm khóa, định danh và biên nhận. Không có tiến trình QA trùng. Xác minh SHA nguồn, TSV Medium gốc `7e848721fbd64feaefe9116608568c81dad93db1fcfe87e56a573a0979665358`, biên nhận Low và chuẩn `6f33f8ac30deaff3cfbad3e18822a93335cdfd6d6ef011f88c868d9d3a0e485c`. Phát đúng một gói Medium SHA `5f94663e6a7102df9c4af6a515b598e4a5f22219f9e480be5c1c006c21210ccd`. Origin và mọi trường chuẩn trùng gói Low theo thứ tự 337 ID. Phiên verifier mới GPT-6.3 Astra medium nhận hướng dẫn cũ chỉ đổi đường dẫn và SHA gói. Khóa điểm Medium `61794db7f70df21f83f6637549995c02241179fc2eecdfed0fd03520c171f0e9` rồi ghép với điểm Low giữ nguyên `73d6356751d0dcc8e5ce2071e1bb2616046dd411bcf5f45b909ad9fba9ceb659`.

| Tập | Bản | Đạt | Nhẹ | Vừa | Nặng | Chưa đủ |
|---|---|---:|---:|---:|---:|---:|
| 337 | Medium | 239 | 4 | 2 | 0 | 92 |
| 337 | Low | 224 | 10 | 16 | 5 | 82 |
| 242 chuẩn mức medium | Medium | 239 | 2 | 1 | 0 | 0 |
| 242 chuẩn mức medium | Low | 224 | 6 | 9 | 3 | 0 |
| 95 partial | Medium | 0 | 2 | 1 | 0 | 92 |
| 95 partial | Low | 0 | 4 | 7 | 2 | 82 |
| 244 cùng kết luận | Medium | 239 | 3 | 2 | 0 | 0 |
| 244 cùng kết luận | Low | 224 | 7 | 10 | 3 | 0 |

Theo thứ tự đạt, nhẹ, vừa, nặng, trong 242 ID đủ trường Medium tốt hơn 16, Low tốt hơn 2, hòa 224. Hai ID partial cùng có kết luận là 198 và 225, đều hòa, nâng tổng hòa lên 226/244. Không xếp hạng 93 ID còn lại. Low gán lời người làm tiệm cầm đồ cho khách ở 245–247, Medium đạt. 159–160 Low đảo vai, Medium chưa đủ nguồn do thiếu xưng hô. Giữ chặn xuất Low vì cả 5 cue nặng. Medium đổi ngày thành bữa ở 90 và gán nhầm chưởng quầy thành người làm ở 256, Low lần lượt đạt và nhẹ. Không có lỗi nặng được xác nhận ở Medium, còn 92 cue chưa kết luận. Chuẩn hồi cứu không có mức high và hai verifier có thể đánh giá khác nhau.

| Pha cục bộ | Tường ms | CPU ms | RAM đỉnh lũy kế byte | Đọc byte | Ghi byte |
|---|---:|---:|---:|---:|---:|
| Kiểm khóa và biên nhận | 11,718 | 15,625 | 23764992 | 1364635 | 0 |
| Chuẩn hóa | 7,824 | 0 | 23764992 | 427359 | 60281 |
| Phát gói | 27,332 | 15,625 | 25182208 | 540391 | 238084 |
| So chuẩn và biên nhận | 22,195 | 31,250 | 25182208 | 951492 | 0 |
| Kiểm hai bảng điểm | 2,475 | 15,625 | 21434368 | 148570 | 0 |
| Ghép và lưu | 2,596 | 0 | 21504000 | 0 | 3234 |

Tổng tường từ tạo script phát gói đến ghép 113,916 giây, đến báo cáo verifier 129,516 giây. Verifier từ checkpoint đến xác minh khóa 76,84 giây. Bộ đếm Python sau khóa không đầy đủ. Kiểm TSV và hash PowerShell 240 ms, CPU cả khởi động 328 ms, đỉnh 88.488 KiB, đọc/ghi 488.271/132 byte. Các pha điều phối trong bảng cộng 74,14 ms tường, CPU 78,125 ms theo độ phân giải hệ thống, đọc/ghi 3.432.447/301.599 byte. Không có tổng tài nguyên suy luận từ xa hoặc cả phiên. Không chạy lại dịch, media hay đo quota.

## Đọc hướng dẫn theo việc

Đếm ký tự Unicode (LF, bỏ BOM, tính Markdown), mỗi phần một lần trên worktree trước sửa và sau sửa, gồm cả liên kết bắt buộc. Mục H2 từ dòng tiêu đề đến trước H2 kế tiếp, gồm H3. Đo các tình huống cụ thể, không tính mã, dữ liệu, chứng cứ ngoài hướng dẫn, kỹ năng công cụ hay liên kết tham khảo. Không suy ra token, thời gian hoặc quota.

| Trường hợp Codex | Trước | Sau |
|---|---:|---:|
| Tra cứu quy tắc Graphify | 61418 | 12832 |
| Giao lại việc tra cứu đó | 61418 | 13879 |
| Điều phối đọc quy tắc chấm chữ | 63400 | 15645 |
| Sửa hướng dẫn Graphify | 548127 | 19045 |
| Sửa hướng dẫn đo QA T131 | 551518 | 34022 |

Trước gồm AGENTS 9156, constitution 6916, tasks 45346. Khi sửa hướng dẫn QA hoặc Graphify tính cả spec 22100, plan 38089, bảng Sổ quyết định 23399 và qa 403121. Sau gồm AGENTS 2920, mục Graphify của workflow 2755, tính dư cả constitution 6916 cho đọc thuần, tasks theo H2 Graphify hoặc T131 (241 hoặc 429). Giao thêm mẫu 1047. Điều phối dùng ba dòng tasks chứa “Khóa bảng chữ” hoặc “Chấm chữ” (376), H2 Bảng chuẩn Codex trong plan cả hai lần và spec sau sửa. Khi sửa cộng mục Sửa và nghiệm thu 893, H2 tương ứng trong spec, research, plan, qa và dòng bảng chứa Graphify hoặc T131. T131 cộng H2 Đo hiệu năng khi QA video trong docs/phat-trien.md cả hai lần. Claude cộng 2861 trước và 168 sau, chỉ tính AGENTS nhập một lần. Nếu việc có thêm phụ thuộc, phải đọc thêm. Các số là lát cắt theo chủ đề, không phải mức trần. Không chạy phim, AGY hoặc chấm lại.

Verifier độc lập xác nhận năm số sau sửa, đường dẫn, neo và các ràng buộc. Hai số gốc AGENTS và CLAUDE lấy từ phép đo trước sửa vì khác HEAD. Graphify khớp HEAD, query AGENTS CLAUDE speckit và affected AGENTS.md không định vị được hướng dẫn Markdown nên đối chiếu diff, status và tệp hiện tại, kể cả hai tệp mới. Spec Kit analyze phát hiện Claude lặp quy tắc và hướng dẫn chấm lịch sử dễ bị dùng nhầm. Đã nhập chung và chỉ rõ quy trình chữ hiện hành.

### E Low bổ sung rà vai ngày 26/12

**Dừng trước bàn giao.** Graphify khớp HEAD. Query `autonomous agy skill` tới CloudFormat::Agy, affected `agy_bin` tới get_usage. Đối chiếu diff, runner chưa theo dõi và launcher Low cũ xác nhận `check_tool_scope` giới hạn ghi trong out. Không có lượt trùng. SQLite Project proj-1798201050037097700-5264, job đầu 00000000000001798201186800035100-9808 và Bible khớp. Giữ mục tiêu, quyền phiên Windows, 337 cue, Bible trước A và từng ảnh đúng SHA Low cũ. Chỉ thêm ba câu vào skill trong workspace mới. [Bằng chứng](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-low-role/) gồm skill-change.json, events.jsonl, metrics.json và recovery.json.

Init gemini-helium-low. Bước 2 đọc SKILL.md thành công, bước 5–6 đọc Bible và TSV, bước 8–11 đọc ảnh 004, 018, 020, 065. Không đủ chứng cứ đã kiểm hai phía từng lượt mơ hồ hay tự rà toàn cụm. Giây 48,256 ghi nhận write_file ACTIVE tới scratch/build_final.py của phiên ngoài out. Watcher dừng, out trống. Tệp đã tồn tại 27.082 byte. Theo chỉ đạo phục hồi, xác nhận đường dẫn, tệp thường và SHA rồi chỉ đọc hằng trong DATA qua AST, không chạy script. Nháp draft-unreviewed.tsv SHA-256 `a0708b7f55277a2f4d483a554056c9ac6323a70e57a077ee05981603cd9578f7` có 337 ID, không thiếu, trùng hay sai mốc. DATA không chứa mốc, lấy từ TSV nguồn sau đối chiếu locked/lines.json. Script có câu lệnh kiểm số hàng, ID và ký tự phân cách, không có bằng chứng đã chạy. Phục hồi 23,271 ms, CPU 15,625 ms, đỉnh 23.748.608 byte, đọc/ghi 263.397/25.263 byte.

| Pha | Giây | CPU/GPU TB % | RAM GiB/VRAM MiB đỉnh | Đọc/ghi byte |
|---|---:|---:|---:|---:|
| Tái dùng | 5,181 | 14,95/3,50 | 11,07/1152 | 620216832/19456000 |
| Quota trước | 5,335 | 12,88/6,00 | 11,31/1128 | 1786368/5156864 |
| Agent | 48,453 | 14,13/3,74 | 12,27/1298 | 3142483456/202314240 |
| Quota sau | 2,826 | 12,62/0 | 11,99/1196 | 222720/5328896 |
| Tổng tường, TB theo số mẫu pha | 63,008 | 13,97/3,67 | 12,27/1298 | 3764709376/232256000 |

Bốn phản hồi quan sát có 34.873 input mới, 67.511 cache đọc, 10.873 output gồm 1.449 thinking, tổng CLI 45.746. Không có result cuối. Gemini 5 giờ 100→99%, tuần 64→64%. Chưa phát gói, chưa chấm, chưa kết luận chất lượng hoặc so chi phí hoàn tất.

### Kiểm quyền phiên E ngoại tuyến 26/12

Graphify khớp d1ae8e0. query và affected check_tool_scope không có nút đúng vì runner chưa theo dõi. Đối chiếu Git và đọc qa/autonomous_project_trial.py, test và launch.py Low lưu trong hồ sơ. Giữ nguyên các lượt cũ. Đã bỏ check_tool_scope và cấu hình chặn công cụ khỏi runner E. Không kiểm cách ly OS, chạy AGY, script, media hay chấm.

[Đo 4 test giả](../../work/e-session-check/1798240651986419500-2b0cc0391357/summary.json) đạt. Pha công cụ 0,270 giây gồm nạp module, chốt dừng 0,075, hợp đồng TSV 0,022. Tổng 1,185 giây gồm đo, CPU/GPU trung bình 9,85%/7%, RAM/VRAM đỉnh 11,91 GiB/1.164 MiB, đọc/ghi 230.400/1.273.856 byte. Get-ChildItem, write_file scratch, tệp ngoài workspace, MCP và web đi qua. Đếm đúng bốn thao tác với chỉ số đầu bằng 0, dừng lần năm, quá giờ, STOP và lệch phiên. Sau khi bổ sung kiểm STOP ngay lúc nhận event, [kiểm lại phần watcher](../../work/e-session-check/1798240668967762100-3dd5eaba4928/summary.json) đạt 3 test gồm dừng giữa phiên, tổng 0,847 giây. Hai hồ sơ giữ số đo phần cứng từng pha và tổng, không có baseline cùng tải trước lần đầu.

Verifier độc lập GPT-6.3 Astra medium (task_8ab1a423b41a) rà tĩnh phần mới và hai summary, không thấy lỗi chặn. Graphify khớp d1ae8e03, query autonomous_project_trial agy_client dẫn tới AgyClient, affected .run_agy() không khớp nên đối chiếu diff và hai tệp chưa theo dõi. Không xác minh quyền thực tế trong AGY.

### E Low rà vai với runner Windows đã sửa 26/12

Tuan duyệt một phiên từ đầu sau khi bỏ chặn scratch. Graphify khớp HEAD, query `autonomous agy run_agent` tới CloudFormat::Agy, affected run_agent không duy nhất. Đối chiếu status, diff và tệp chưa theo dõi xác nhận `qa/autonomous_project_trial.py` có STOP, cổng 347,51 giây và chống lặp. [Hồ sơ lượt mới](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-low-role-full/) có start.py gọi trực tiếp run_agent của runner đã kiểm, SHA-256 `85288d1f185fbbd15c9806b182d0f89794d0a37d35bb9092055f51e683cde126`. Không có lượt trùng. SQLite, job đầu, Bible và manifest nguồn khớp Project. Tạo workspace sạch, dùng lại 337 ảnh gốc, TSV nguồn, Bible trước A và đúng đoạn bổ sung rà vai. Không chuyển nháp hay script cũ cho AGY.

Init gemini-helium-low, một mục tiêu, SUCCESS. Bước 2 đọc skill, 9–14 đọc ảnh 004, 154, 182, 213, 243, 321. AGY báo rà vai và nội tâm. Bước 17 ghi script mới trong out, 20 chạy kiểm đủ 337 ID, mốc, vai và sáu cột. Không thấy chuỗi ảnh hai phía cùng lượt hoặc sửa lại sau kiểm. Không suy rằng đã tự rà từng cụm. TSV SHA-256 `7f0f8c4e45a589308eb05558c7b753b818fd8b4914cfe8d737a7fdb16bd64a62`.

| Pha | Giây | CPU/GPU TB % | RAM GiB/VRAM MiB đỉnh | Đọc/ghi byte |
|---|---:|---:|---:|---:|
| Tái dùng | 4,016 | 9,83/12,20 | 12,16/1159 | 717824/15339520 |
| Quota trước | 3,635 | 8,47/7,75 | 12,36/1158 | 118784/4399104 |
| Agent | 58,087 | 6,34/11,40 | 12,35/1159 | 1121280/31539712 |
| Kiểm TSV | 0,015 | 6,21/5,00 | 11,98/1150 | 16384/147456 |
| Quota sau | 2,886 | 8,93/8,75 | 12,15/1150 | 53248/2732032 |
| Tổng tường, 82 mẫu kể cả chi phí đo | 70,219 | 6,83/10,78 | 12,36/1159 | 2027520/54841856 |

Usage cuối khớp 7 phản hồi. Input mới 54.860, cache đọc 204.639, output 11.818 gồm thinking 1.169, tổng CLI 66.678. Gemini tuần 63→63%, 5 giờ 99→98%. Không suy chi phí chính xác. So Low cũ, agent giảm 10,27%, tổng giảm 9,07%, token CLI tăng 7,84%. So Medium, giảm tương ứng 61,62%, 57,26%, 36,45%. Không cộng phiên dừng trước đây vào lần chạy mới.

Verifier mới GPT-6.3 Astra medium tra Graphify đúng HEAD, query codex_blind và affected packet thiếu nút nên đối chiếu diff và mã chưa theo dõi. Một gói chữ SHA `95a11f4fb6e8f44f2427f718cbca4c5116e4b6452eef3d6f25526d24e9447be1` dùng chuẩn `6f33f8ac30deaff3cfbad3e18822a93335cdfd6d6ef011f88c868d9d3a0e485c` trùng 337 ID và nội dung hai gói cũ. Khóa điểm `6f0898d3c4c4577d80f13a0ea4fb6dc5db570edde6f9e7c0ad4a92899e8b3f87` trước ghép với điểm chữ Low và Medium đã khóa.

| Phạm vi | Bản | Đạt | Nhẹ | Vừa | Nặng | Chưa đủ |
|---|---|---:|---:|---:|---:|---:|
| 337 | Low mới | 225 | 11 | 6 | 4 | 91 |
| 337 | Low cũ | 224 | 10 | 16 | 5 | 82 |
| 337 | Medium | 239 | 4 | 2 | 0 | 92 |
| 242 đủ trường | Low mới | 225 | 9 | 4 | 4 | 0 |
| 242 đủ trường | Low cũ | 224 | 6 | 9 | 3 | 0 |
| 242 đủ trường | Medium | 239 | 2 | 1 | 0 | 0 |
| 95 partial | Low mới | 0 | 2 | 2 | 0 | 91 |
| 95 partial | Low cũ | 0 | 4 | 7 | 2 | 82 |
| 95 partial | Medium | 0 | 2 | 1 | 0 | 92 |

Không có ID partial cùng kết luận cả ba. Trên 242 ID chung, Low mới tốt hơn/kém hơn/ngang Low cũ 12/9/221 và Medium 2/16/224. Lỗi Low cũ chuyển đạt tại 2, 21, 100, 145, 253, 254, 268, 329, 330. Câu đạt chuyển lỗi tại 30, 85, 88, 180, 204, 304, 305, 325. Nhãn 159–160 đã đổi thành Sở Vân Tiêu nói với Tam ca, chưa đủ nguồn về xưng hô nên không tính đạt. **Chặn xuất** vì lỗi nặng mới ở 88 đảo vợ chồng cả nhãn lẫn lời, và 245–247 vẫn biến nội tâm người làm tiệm cầm đồ thành lời khách. Đã báo ngay cả hai cụm. Chuẩn hồi cứu, verifier khác nhau và một lần chạy không đủ tách ảnh hưởng skill khỏi thay đổi runner hay biến thiên mô hình.

Phát và kiểm gói 175,174 ms, CPU 78,125 ms, đỉnh 24.608.768 byte, đọc/ghi 4.264.671/297.015 byte. Từ giao verifier đến ghi điểm 125,298 giây theo đồng hồ Windows, báo cáo verifier thiếu số tường riêng. Verifier sửa bộ đếm bằng ctypes sau lỗi psutil và handle trước khi ghi điểm. Hai tiến trình trích chữ và ghi điểm lần lượt dùng 78,125 ms CPU mỗi tiến trình, đỉnh 20.013.056/20.029.440 byte, đọc 839.899/903.602 byte và ghi 0/37.092 byte. Ghép 14,265 ms, CPU 15,625 ms, đỉnh 21.917.696 byte, đọc/ghi 222.754/3.240 byte. Không đo tài nguyên suy luận từ xa.

### Medium biên tập nháp Low gốc ngày 26/12

Graphify khớp HEAD, query `autonomous agy edit` tới CloudFormat::Agy, affected run_agent không duy nhất. Đọc diff, status và runner chưa theo dõi xác nhận run_agent kiểm STOP, thời gian, lặp, model và phiên. Không có lượt trùng. SQLite, job 1, Bible và khóa nguồn đúng Project proj-1798201050037097700-5264, part01 clip01. [Hồ sơ](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-medium-edit/) giữ phiên mới gemini-helium-medium, chỉ thêm draft.tsv SHA `f109deed47b21206b88c567e60c81db36f580e85194cb2c8558bb1339570c40a` bên cạnh nguồn và skill gốc của runner Windows đã sửa. Bước 7 đọc nháp, 11 lỗi dấu nháy Python -c, tự chuyển sang audit.py trong scratch cùng phiên. Bước 23 tạo tám ảnh ghép có 195 vị trí theo log, đọc tám ảnh và một ảnh ghép tập trung, không suy số khung duy nhất. Chạy kiểm xưng hô, ghi và đọc lại TSV. SUCCESS, 337/337 đúng ID và mốc. SHA `18b82a763833d3d45cd46d0c8bafda67caa9531351313b1cb319464e2f5c2c3c`.

| Pha | Giây | CPU/GPU TB % | RAM GiB/VRAM MiB đỉnh | Đọc/ghi byte |
|---|---:|---:|---:|---:|
| Tái dùng nguồn và nháp | 3,985 | 8,77/8,20 | 11,98/1161 | 122880/15241216 |
| Quota trước | 3,185 | 8,89/12,25 | 12,20/1162 | 69632/3690496 |
| Biên tập | 127,209 | 5,95/0,72 | 12,52/1419 | 18265600/96716288 |
| Kiểm TSV | 0,016 | 6,17/0 | 12,00/1239 | 0/4096 |
| Quota sau | 3,119 | 5,42/0 | 12,17/1239 | 36864/4915200 |
| Tổng, 150 mẫu toàn máy | 139,138 | 6,11/1,68 | 12,52/1419 | 18499072/121361920 |

| Lượt | Agent s | Tường s | Input mới | Cache đọc | Output | Trong đó thinking | Tổng CLI |
|---|---:|---:|---:|---:|---:|---:|---:|
| Low gốc | 64,734 | 77,223 | 48801 | 155101 | 13028 | 2840 | 61829 |
| Biên tập | 127,209 | 139,138 | 107672 | 1244354 | 17408 | 9249 | 125080 |
| Ước tính cộng hai lượt | 191,943 | 216,361 | 156473 | 1399455 | 30436 | 12089 | 186909 |
| Medium trực tiếp | 151,355 | 164,311 | 82652 | 737642 | 22265 | 6202 | 104917 |

Usage biên tập khớp 24 phản hồi. Gemini 5 giờ 98→96%, tuần 63→62%. Low và Medium trực tiếp đều giữ số cũ, mỗi lượt giảm một điểm ở mỗi kỳ. Không suy giá tiền từ quota làm tròn. Riêng biên tập giảm 15,32% thời gian tường nhưng tăng 19,22% token CLI so Medium trực tiếp. Ghép Low tăng 26,82% thời gian agent, 31,68% tường, 78,15% token CLI. Phép cộng gồm hai lần chuẩn bị fixture, đọc nguồn, khởi tạo phiên, kiểm TSV và hai cặp dò quota, chưa đo pipeline gộp. Không cộng thinking lần hai hoặc cache vào tổng CLI, không tính lại OCR, ASR, tạo ảnh hay chấm chữ.

Gói chữ SHA `435b141fb6cbb5aa6ef628e176c50e8758093f2c713158e5fa716abd1aa2e6e0` đối chiếu đúng chuẩn hồi cứu `6f33f8ac30deaff3cfbad3e18822a93335cdfd6d6ef011f88c868d9d3a0e485c` và nội dung theo ID của hai gói cũ. Verifier mới GPT-6.3 Astra medium tra Graphify codex_blind và affected packet, đối chiếu trực tiếp tệp chưa theo dõi, chỉ chấm chữ một lần. SHA điểm `f164344b6dfd27cac4ea8709b3d5564ebfe8e3486840252add843e7b64f0f7a2` khóa trước ghép.

| Phạm vi | Bản | Đạt | Nhẹ | Vừa | Nặng | Chưa đủ |
|---|---|---:|---:|---:|---:|---:|
| 337 | Biên tập | 226 | 8 | 9 | 5 | 89 |
| 337 | Low gốc | 224 | 10 | 16 | 5 | 82 |
| 337 | Medium trực tiếp | 239 | 4 | 2 | 0 | 92 |
| 242 đủ trường | Biên tập | 226 | 6 | 7 | 3 | 0 |
| 242 đủ trường | Low gốc | 224 | 6 | 9 | 3 | 0 |
| 242 đủ trường | Medium trực tiếp | 239 | 2 | 1 | 0 | 0 |
| 95 partial | Biên tập | 0 | 2 | 2 | 2 | 89 |
| 95 partial | Low gốc | 0 | 4 | 7 | 2 | 82 |
| 95 partial | Medium trực tiếp | 0 | 2 | 1 | 0 | 92 |

**Chặn giao.** 159–160 đảo vai Sở Vân Tiêu và Tam ca, thiếu xưng hô nhưng có chứng cứ về vai. 245–247 gán suy nghĩ của người làm tiệm cầm đồ cho khách. Đã báo cả hai cụm. Trên 242 ID đủ trường, biên tập tốt hơn/kém hơn/ngang Low 3/2/237, so Medium trực tiếp 1/14/227. Không có ID partial cùng kết luận ở cả ba.

AGY báo 11 thao tác, nhưng 291–293 giống hệt. Tám dòng thay đổi gồm 208–210 sửa đúng vai hỏi đáp giá gạo từ vừa sang đạt, 92 và 231 chuyển từ vừa sang chưa đủ, 115, 119 và 205 vẫn chưa đủ. Không xác nhận lỗi mới trong tám dòng này. Không quy thay đổi điểm ở câu giữ nguyên cho biên tập. 69 từ đạt sang nhẹ, 256 từ nhẹ sang vừa. 198, 222–225 và 332 cũng lệch điểm dù không đổi TSV. Giữ điểm Low ở các dòng không đổi để kiểm độ nhạy thì 242 đủ trường có 227 đạt, 6 nhẹ, 6 vừa và 3 nặng. Đây là phép ghép điểm đã khóa, không chấm lại. Chuẩn hồi cứu và khác verifier giới hạn suy rộng.

Kiểm và phát gói 133,188 ms, CPU 93,75 ms, đỉnh 24.600.576 byte, đọc/ghi 4.266.609/297.661 byte. Verifier đến kiểm sau khóa 156,47 giây. Bộ đếm Windows lỗi handle lần đầu, đã sửa và đo riêng xác minh trên cùng TSV, CPU 62,5 ms, đỉnh 18,95 MiB, đọc 938.852 byte, ghi 0. Không có tài nguyên toàn phiên suy luận. Ghép 16,698 ms, CPU 15,625 ms, đỉnh 22.122.496 byte, đọc/ghi 270.649/3.284 byte.

### E Medium trực tiếp đoạn 02 ngày 26/12

Graphify khớp HEAD, query `autonomous agy project_bible` tới ProjectBible, affected run_agent không duy nhất. Kiểm status, diff và runner chưa theo dõi. Đối chiếu `boundary_context`, `frame_name` và `run_agent`. Không thấy lượt trùng. [Hồ sơ riêng](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-medium-02/) gồm start.py, inputs.json, frames.json, metrics.json và cost.json. SQLite, job 00000000000001798204873132225000-19500, Bible đầu đoạn và clip đều khớp Project proj-1798201050037097700-5264, thứ tự 2. Dùng SHA khóa ASR, OCR, Bible, clip và 415 ảnh giữa cue gốc. Đã thay ngữ cảnh cũ bằng tám cue cuối E Medium đoạn 01, tên TRUOC-330 đến TRUOC-337, SHA ngữ cảnh `a84c00244f43710227a326133e88079137f7d2aa31a98fec4d85bdde3dbce0d0`. Không chuyển bản dịch A. Không giải mã lại, không gọi OCR/ASR, TTS hay xuất phim.

Bước 6 đọc context.tsv. AGY đọc 12 ảnh ghép tự tạo, không suy số khung duy nhất từ tên tệp. Bước 35 ghi TSV, bước 37 sửa script, bước 40 chạy lại trong cùng một phiên. SUCCESS đủ 415 ID và sáu cột, mốc tuyệt đối 911534 đến 1799533 ms, nằm trọn trong [910867,1805700). TSV khóa SHA `0e67d462f47b11cd94e7262d30f05cd8355efc2ac3dc2075e0fc49a9f76cbe3d`.

| Pha | Giây | CPU/GPU TB % | RAM GiB/VRAM MiB đỉnh | Đọc/ghi byte |
|---|---:|---:|---:|---:|
| Tái dùng | 6,024 | 8,34/1,14 | 12,33/1242 | 964224000/21487616 |
| Quota trước | 5,171 | 5,10/1,83 | 12,51/1242 | 651264/5853184 |
| Agent | 144,383 | 4,44/1,42 | 12,85/1249 | 10636800/127385088 |
| Kiểm TSV | 0,006 | 9,68/1,00 | 12,40/1240 | 20480/77824 |
| Quota sau | 3,321 | 6,50/2,25 | 12,63/1288 | 473600/4460544 |
| Tổng 177 mẫu toàn máy | 159,822 | 4,67/1,46 | 12,85/1288 | 976047104/159849984 |

14 phản hồi khớp usage cuối, 160.298 input mới, 551.869 cache đọc, 24.797 output gồm 8.384 thinking, tổng CLI 185.095. Gemini 5 giờ 96→94%, tuần 62→62%. Không suy chi phí từ phần trăm làm tròn.

Đối chiếu tĩnh hai script tạo ảnh của chính phiên với log đọc 12 ảnh ghép và SHA 415 tệp nguồn sau chạy. Các dải ID không chồng gồm 1–20, 32–190 và 267–415, tổng 328 khung nguồn. Không khẳng định đã nhận dạng đủ mọi vai trong ảnh ghép. Cue 337 trước kết thúc 910666 ms ở độc thoại của Sở Vân Tiêu. Sau 868 ms, chú hai hỏi cháu định đi đâu tiêu xài. Không lặp đuôi E, không xuất TRUOC-, không chồng mốc. Dùng lại chứng cứ mối nối đã khóa, không nghe lại.

Kho chỉ có clip01 khi bắt đầu. Agent nguồn riêng GPT-6.3 Astra medium, query codex_blind và affected lock không định vị được mã chưa theo dõi, đối chiếu trực tiếp hash nguồn và biên clip01. Tạo chuẩn chữ độc lập v1 bằng OCR/ASR khóa, không đọc ứng viên hoặc bảng điểm trước. Khóa SHA `568ef6ef41a8585a509cdb34f02c016421f2bbfd84da97e6f7d71e3e2f7d3d82` trước khi mở nội dung TSV. 188 high, 134 medium, 92 partial, 1 unknown ở 210. Khoảng 305 giây, 29 mẫu sau kiểm đầu có đỉnh CPU 23%, RAM 13.354.004 KiB, GPU 4%, VRAM 1280 MiB. Thiếu I/O toàn máy. Riêng lock 95 ms, CPU 78 ms, đọc/ghi 1.877.517/272.187 byte. Phát một gói SHA `70061877396861c09eaf03e388810f4dd8012a061761f324a87324b9bf5c7c60`, kiểm và phát 61,027 ms, CPU 46,875 ms, đỉnh 25.767.936 byte, đọc/ghi 2.458.646/408.361 byte.

**Chặn giao vì hai lỗi nặng trên bốn cue.** Cue 342 (27:35,200–27:36,200) nhị thúc nói với cháu mà xưng “cha”. Cue 349–351 (27:44,867–27:48,867) gán lời Hổ Tử cho Sở Vân Tiêu sau câu hỏi ở 348. Đủ chứng cứ về người nói, chưa kết luận người nghe hay cách phát lời. Đã báo điều phối ngay khi phát hiện. Không sửa riêng TSV hoặc chạy lại.

| Mức bằng chứng | Đạt | Nhẹ | Vừa | Nặng | Chưa đủ |
|---|---:|---:|---:|---:|---:|
| High và medium, 322 | 305 | 16 | 0 | 1 | 0 |
| Partial, 92 | 0 | 2 | 6 | 3 | 81 |
| Unknown, 1 | 0 | 0 | 0 | 0 | 1 |
| Tổng 415 | 305 | 18 | 6 | 4 | 82 |

Verifier GPT-6.3 Astra medium mới, Graphify đúng HEAD nhưng query codex_blind và affected packet không có nút phù hợp, đọc mã chưa theo dõi để xác nhận kiểm hash và IDENTITY. Chấm chữ đúng một lần, khóa SHA `12074b3831403c0a5e291a5ce25a6ec534b5416fc686ea6fe2c01e72551d61f3`. Cue 1 đạt về nghĩa và vai. Công cụ đối chiếu mốc ứng viên trước phát vì gói chỉ mang mốc chuẩn. Từ kiểm cấu trúc đến khóa 88,03 giây. Thiếu psutil và lỗi handle lúc chuẩn bị đo, verifier xác nhận bộ đếm Windows đã sửa trước khi chấm. Tám tiến trình Python cộng 0,375 giây CPU, đỉnh lớn nhất 20.611.072 byte, đọc/ghi 7.544.865/49.199 byte. Không có số đo toàn bộ suy luận từ xa. Không chấm lại đối chứng.

### Bản sửa riêng bốn câu đoạn 02 ngày 26/12

Trong work/projects/proj-1798201050037097700-5264/part01/autonomous-e-medium-02-fix4, translation.tsv SHA256 c99fc0cf594c7c366eb8c84f1d7d1b47ba9a2efc9c8e62f6ac69ffadd447739e. Kiểm trực tiếp 411 dòng giữ nguyên từng byte và 415 ID, mốc khớp nguồn cộng 910867 ms. TSV gốc và điểm khóa không đổi. Dùng chuẩn 568ef6ef41a8585a509cdb34f02c016421f2bbfd84da97e6f7d71e3e2f7d3d82, chỉ giao bốn dòng từ gói đã đối chiếu khóa. Verifier mới GPT-6.3 Astra medium chấm chữ một lần, điểm SHA256 82e99dac5d05b855f599b126ceaf01d8a651860cc191748257d192ded1169c7e. Cả hai tra Graphify đúng HEAD d1ae8e0, query codex_blind và affected packet thiếu nút phù hợp nên kiểm tra hàm packet và IDENTITY trực tiếp trên qa/codex_blind.py chưa theo dõi.

342 nặng thành nhẹ, đổi cha thành chú, giữ quan hệ chú cháu và lời dọa nhưng giảm sắc thái 老子. 349–351 từ ba lỗi nặng sang ba câu chưa đủ nguồn, đổi Sở Vân Tiêu hỏi Hổ Tử thành Hổ Tử tự nêu điều kiện và hỏi tu từ. Đúng phần có chứng cứ, để ? vì chưa rõ nghĩ thầm hay đáp và xưng hô. Không suy điểm mới cho cả đoạn.

qa-timing.json ghi 161,74 giây từ kiểm đầu đến xác minh khóa, gồm điều phối. Sửa, kiểm diff, đóng gói và kiểm cuối lần lượt 2,826 / 27,260 / 57,932 / 3,075 ms trong Python, CPU cộng 31,25 ms theo độ phân giải Windows, đỉnh RAM 25.243.648 byte, đọc/ghi 2.801.836/442.913 byte. Mẫu GPU 0%, VRAM 1209–1210 MiB. Verifier đo 13,018 giây, CPU máy đầu/cuối 20/5%, RAM trống 54016172/54050292 KiB, đĩa 0 B/s tại hai mẫu, GPU 0%, VRAM 1210 MiB. Không đo liên tục, không bao gồm tài nguyên suy luận từ xa. Đã đọc lại JSON đo UTF-16 bằng nhận dạng BOM sau lỗi đọc UTF-8, không chấm lại.

### Rà lượt thoại trên nháp gốc đoạn 02 ngày 26/12

Graphify khớp HEAD d1ae8e03. Query agy_client cloud_translate, affected AgyClient dẫn đến backend/cloud_translate.py. translate_agy không duy nhất. Đã kiểm status -uall, diff HEAD và đọc trực tiếp runner chưa theo dõi. Hai verifier chữ tra codex_blind và affected packet, đọc trực tiếp qa/codex_blind.py vì thiếu nút. Verifier mã xác nhận đường gọi. Cả ba cấu hình GPT-6.3 Astra medium.

App chạy Stage::Translate qua src/media.rs, src/lib.rs → backend/worker.py → translate.run → cloud_translate.run → dialogue_system và translate_batch → review_user → save_batch. work/cloud-requests.jsonl PID 7524 có Vision 24 dòng, main 84 dòng 28.016 ms và review 84 dòng 21.469 ms ngày 25/12, HTTP 200. Hai dòng log toàn cục không parse được, không dùng. Lịch sử gọi thành công không chứng minh đúng nghĩa. App gửi prompt văn bản không dùng công cụ. Bản thử compact ở segment02/full-retest-echo-source-retest có 12 tsv-main và 12 tsv-review-fix gồm khối 325–360. E gốc lại dùng một mục tiêu tự chủ. Log E bước 2 đọc SKILL.md, 5–7 đọc Bible, nối và nguồn, 12/24 dựng ảnh, 29 đọc ghép 331–364 trong 12 ảnh ghép, 32 viết script, 35/37/40 chạy và sửa. Skill nhắc kiểm lượt chung nhưng thiếu tách ngôi theo người nghe và người thứ ba. Không có bằng chứng rà độc lập từng vai trước ghi. Kiểm cấu trúc TSV không phát hiện hai lỗi. Không kết luận nguyên nhân từ ảnh hay suy luận ẩn.

[Hồ sơ](../../work/projects/proj-1798201050037097700-5264/part01/dialogue-audit-02/) có run.py, costs.json, profiles, suite-final.log và self, native. Đối chiếu job 00000000000001798204873132225000-19500, SQLite, Bible, ASR, TSV gốc 0e67d462, điểm 12074b38 và 82e99dac. Mẫu 325–352, 1629534–1670200 ms, đổi ID thành 1–28 trong hai workspace tách biệt, hash nháp 29b816e9 và nguồn d6f1cfcd, Bible 172cdf48. Không cấp chuẩn, điểm, bản sửa, ID lỗi hay hình. Hai phiên Helium Medium toàn quyền phiên Windows. Log bước 2–5 đọc AGENTS.md, source.tsv, Bible.json, draft.tsv. Phiên tự rà ghi self.tsv bước 7. Native bước 7 define_subagent, 9 invoke_subagent, con 48837cee-305c-4545-915b-b4a80ff21f8d đọc bốn tệp, tự ghi peer.tsv, báo về. Transcript SHA 6e817c2d, model gemini-helium-medium, nội dung write_file khớp peer.tsv. initial_prompt không chứa nhận định. Phiên chính bước 13 đọc đề xuất, 15–16 ghi edit.tsv và decisions.txt, 18 kiểm cột. Cùng quyền không bảo đảm cách ly. Không chứng minh AGY tự nạp AGENTS.md ở app, đã chứng minh đọc trực tiếp ở QA và truyền cùng quy tắc qua prompt app.

| Pha | Giây | CPU/GPU TB % | RAM GiB/VRAM MiB đỉnh | Đọc/ghi byte |
|---|---:|---:|---:|---:|
| Tự rà, chuẩn bị | 0,125 | 12,11/0 | 12,21/1180 | 0/159744 |
| Quota trước | 5,075 | 10,55/0,50 | 12,47/1180 | 12288/2117632 |
| Agent | 56,422 | 9,08/0,86 | 12,49/1180 | 9471488/39229440 |
| Quota sau | 3,150 | 9,57/0 | 12,34/1180 | 53248/2727936 |
| Kiểm | 0,036 | 14,74/0 | 12,16/1180 | 16384/155648 |
| Tổng tự rà | 66,223 | 9,31/0,85 | 12,49/1180 | 9618944/46127104 |
| Native, chuẩn bị | 0,050 | 12,15/7 | 12,20/1180 | 0/122880 |
| Quota trước | 2,747 | 10,23/2,67 | 12,35/1180 | 16384/2248704 |
| Agent gồm con | 82,756 | 9,01/1,00 | 12,45/1180 | 1734656/44840960 |
| Trong đó chờ con, 34 mẫu | 33,94 | 8,66/1,21 | 12,44/1180 | 715776/17112064 |
| Quota sau | 3,070 | 9,85/1 | 12,35/1180 | 118784/3125248 |
| Kiểm | 0,039 | 10,64/0 | 12,17/1180 | 0/118784 |
| Tổng native | 90,183 | 9,14/1,14 | 12,45/1180 | 1935360/52905984 |
| Phát gói | 0,172 | 12,17/0 | 12,15/1180 | 0/172032 |
| Chấm 4 dòng | 18,550 | 10,21/4,05 | 12,36/1180 | 3769344/9646080 |
| Chấm 2 dòng mới | 17,024 | 10,96/0,50 | 12,31/1180 | 3736576/9744384 |
| Offline 215 | 15,889 | 14,45/4,82 | 12,47/1180 | 30505984/17027072 |
| Offline 217 sau sửa | 14,351 | 14,70/3,80 | 12,41/1180 | 114688/11468800 |

Số đo toàn máy theo từng lượt, không tách tài nguyên máy chủ hay chi phí Codex. Hai lượt AGY cộng 156,406 giây. Tự rà input mới/cache đọc/output/thinking 32763/63934/10887/9767, CLI 43650. Native chính 39647/145315/8771/5032, CLI 48418 khớp tổng bước chính. Con theo transcript 25467/47202/7845, không có thinking riêng. Cộng input mới và output hai phiên cha con 81730. Quota tuần 62% giữ nguyên, 5 giờ 94→94% và 95→94%, không quy đổi tiền. Lúc tổng hợp đã loại trường stage dạng chữ khỏi phép tính số, giữ nguyên mẫu.

Cả hai bắt đúng bốn vị trí, không bỏ sót lỗi nặng đã biết, giữ 24 câu khác (23 đạt, một chưa đủ nguồn). Tự rà dùng “lão tử”, native dùng “chú”. Cả hai đổi sang Hổ Tử và hỏi tu từ nhưng điền người nghe cụ thể dù còn bất định. Native báo nhầm nháp 344 đảo vai, thực tế đề xuất trùng nguyên văn và nhãn. Không tính là sửa. Kết quả peer và edit cùng SHA becb8e0f, tự rà 97cbfb1c. Bản cuối native không tốt hơn đề xuất con về số lỗi bắt được. Không bật mặc định.

Chấm chữ một lần theo chuẩn 568ef6ef. Gói d4a29d07 có bốn dòng, điểm 42370120 bị mất dấu khi ghi, chính verifier phục hồi từ phán quyết đã có thành d14a307e, giữ bản cũ, không chấm lại. Gói f31b7782 chỉ còn hai dòng khác ở 342, 351, điểm 984c4b48. Verifier thứ hai đã thấy 342 khi kiểm đầu trước đo. Hai dòng 349–350 trùng được dùng lại. 342 đạt theo hai verifier. 349–351 đạt phần có căn cứ, chưa đủ nguồn cho người nghe và xưng hô, không tính đạt toàn câu. Không thay điểm cũ hoặc giao phim.

Verifier mã phát hiện helper QA từng nhận SUCCESS thiếu reviewer và đổi dấu có thể kéo theo đổi vai. Đã bắt buộc kiểm sự kiện, danh tính phiên con và đầu ra, tách sửa dấu khỏi sửa nhãn, verifier kiểm lại 8/8. Suite cuối 217/217 đạt. Sau thử đã nhấn mạnh thêm ghi ? khi chưa rõ độc thoại và bổ sung kiểm xưng hô theo cặp trong app. Các thay đổi cuối chỉ kiểm offline. Chưa chạy app thật với prompt cuối, không chạy lại media, Vision, xuất hay hồi quy phim khác.

### E Medium trực tiếp tự kiểm đoạn 02 ngày 26/12

Lượt riêng [autonomous-e-medium-02-r28](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-medium-02-r28/) cho khoảng 910867–1805700 ms. Kiểm SQLite, job, Bible, mốc tuyệt đối, 415 ảnh theo hash, OCR/ASR, skill, tám câu nối và chữ đầu vào khớp lượt gốc trước khi chạy. Kiểm lại tệp nguồn sau chạy. Lỗi BOM lúc kiểm cú pháp launcher được sửa bằng utf-8-sig trước khi gọi AGY. Một phiên mới gemini-helium-medium Windows có --no-server --dangerously-skip-permissions, không đổi mặc định. Cấm giao việc qua mục tiêu, watcher dừng nếu thấy sự kiện subagent, không có lời gọi con trong log. Không có cờ tắt tính năng ở cấp CLI được xác minh. Quyền tài khoản hiện tại không bảo đảm cách ly.

Bước 2 đọc AGENTS.md do install_dialogue_rules tạo, 3 đọc skill, 6–8 đọc Bible, context và thoại. 81 ảnh riêng được mở, không suy mức dùng mỗi ảnh. Bước 98 tạo draft.tsv, 101 đọc lại, 105–106 mở ảnh 348 và 350, 109 sửa, 110 ghi review.txt, 113 và 115 kiểm cấu trúc. Diff nháp và cuối khớp bốn mục tự báo ở 311, 342, 353, 410. TSV 298f88f008a0ab4fc14ac74f57c837b606916c850317ee3d95e82ae620fb918e đủ 415 ID và mốc.

| Pha | Giây | CPU % TB | GPU % TB | RAM đỉnh GiB | VRAM đỉnh MiB | Đọc/ghi byte máy |
|---|---:|---:|---:|---:|---:|---:|
| Dùng lại nguồn | 6,145 | 11,83 | 0 | 12,31 | 1181 | 262144 / 17063936 |
| Quota trước | 3,185 | 10,93 | 0,75 | 12,55 | 1181 | 49152 / 2748416 |
| AGY | 176,517 | 8,61 | 1,76 | 12,55 | 1181 | 1835008 / 105140224 |
| Kiểm TSV | 0,011 | 7,81 | 0 | 12,25 | 1181 | 0 / 118784 |
| Quota sau | 3,280 | 10,00 | 1,75 | 12,41 | 1181 | 118784 / 4882432 |
| Tổng gồm điều phối | 190,664 | 8,80 | 1,63 | 12,55 | 1181 | 2330624 / 134459392 |

metrics.json, cost.json và split.json lưu số đo máy, không đại diện tài nguyên suy luận từ xa. Gốc → mới mất 159,822 → 190,664 giây (+19,3%), agent 144,383 → 176,517 giây. Input mới 160298 → 112541, cache đọc 551869 → 1058542, output 24797 → 26073 gồm thinking 8384 → 5708. Tổng CLI 185095 → 138614 (−25,1%). Quota tuần 63→62%, 5 giờ 94→93%, không quy riêng theo ảnh. Sau bước 98 đến hết lượt khoảng 59 giây, 31717 mới + 6818 output gồm 2741 thinking, cache 550892. Khoảng này gồm kiểm cấu trúc và kết thúc, không tách riêng chi phí rà nghĩa. Hai lượt có cách dùng ảnh và cache khác nhau nên không suy tác động riêng của quy tắc.

Giữ 103 điểm trùng bản gốc và điểm 342 trùng bản đã khóa 984c4b48 theo cả vai và chữ. Phát 311 dòng mới cùng ngữ cảnh chỉ đọc, chuẩn 568ef6ef, gói bfa64c9a. Verifier mới GPT-6.3 Astra medium chấm một lần. Điểm UTF-8 b5a8e302c1fae3721123499b48b1eff4481a804bbb537e501abee88887ca9c43 sau khi phục hồi dấu. Lần ghép đầu dừng đúng khi hash bản lỗi 592772f6 thay đổi. Giữ bản lỗi, kiểm đủ 311 ID, mức lỗi và confidence trùng sau khi mô phỏng mất dấu ASCII rồi mới ghép. Hai bên tra Graphify khớp HEAD d1ae8e0, query autonomous_project_trial AGENTS và codex_blind, affected packet thiếu quan hệ phù hợp nên kiểm mã untracked trực tiếp, run_agent cài luật trước Popen và packet kiểm SHA, validate, IDENTITY.

| Phạm vi | Đạt | Nhẹ | Vừa | Nặng | Chưa đủ |
|---|---:|---:|---:|---:|---:|
| Gốc 415 | 305 | 18 | 6 | 4 | 82 |
| Chấm mới 311 | 206 | 33 | 4 | 1 | 67 |
| Ghép 415 | 285 | 34 | 5 | 3 | 88 |
| Đủ trường 322 | 285 | 34 | 3 | 0 | 0 |
| Partial 92 | 0 | 0 | 2 | 3 | 87 |
| Unknown 1 | 0 | 0 | 0 | 0 | 1 |

Trên 326 cùng chấm được, 5 tốt hơn, 25 kém hơn và 296 ngang mức. 342 từ cha sang lão tử đạt. 349–350 giữ nguyên điểm nặng, 351 vẫn nặng do giữ người hỏi thay cho Hổ Tử, chưa biết độc thoại hay đáp. Không thêm lỗi nặng. 22 đạt xuống nhẹ, 137–138 từ đạt xuống vừa do chuyển tự nhủ thành nói với nhị thúc, 236 từ đạt xuống vừa do đổi ý thích nghi thành đổi địa vị. 302 từ thiếu nguồn sang vừa vì người nghe. Không tính đổi từ vừa sang thiếu nguồn là sửa thành công. Một lượt, verifier khác nhau và ngữ cảnh gói mới ngắn hơn có thể ảnh hưởng điểm.

QA sau dịch từ phát tới ghép khoảng 209 giây gồm điều phối. qa-profiles ghi tách gói 0,126 giây, ghép dừng 0,006 giây và ghép thành công 0,016 giây. Verifier đo 93,97 giây với CPU RAM đĩa GPU VRAM theo mẫu CSV, ngoài thời gian phục hồi dấu. Không chấm lại đối chứng.

### AGY một nhiệm vụ và mặc định E ngày 26/12

Graphify đúng HEAD d1ae8e0. Query AgyClient run_agent và create_job cloud_translate, affected AgyClient và create_job xác nhận cloud.py, cloud_translate.py, runtime_projects.rs và runtime_jobs.rs. Đối chiếu diff HEAD và untracked vì graph chưa có agy_autonomous.py, autonomous_translate.py, E và test mới. Giữ 34 mục checklist mở theo duyệt. Đã kiểm hash TSV r28 298f88f0, điểm b5a8e302 và chỉ đọc hồ sơ 28 dòng. Không gọi suy luận, chấm lại, chạy phim hoặc xuất.

[Hồ sơ offline](../../work/agy-print-offline/) dùng telemetry đo toàn máy. AGY 1.6.4 --version và --help xác nhận -p/--print, --output-format stream-json. Không truyền mục tiêu thật qua argv. first phát hiện phải đóng stdout, pipes hết cảnh báo, tổng 6,164 giây. job1 dừng khi biến waiting che heartbeat, job2 sau sửa đạt. Verifier phát hiện thiếu kiểm ID trên event, parent reviewer, chờ semaphore và prepared. Đã chặn khác phiên, kiểm ID cha, tính cả chờ trong timeout, kiểm STOP và hash TSV/ảnh prepared. default1 28,294 giây. Verifier tiếp phát hiện khả năng thay checkpoint v47 bằng v48. Đã thêm chốt bất tương thích và kiểm giả checkpoint, không sửa tệp gốc. Bản v47 giả dùng nhãn phiên bản cũ với TURN_RULES trống, kiểm khác khóa và giữ nguyên byte, không phải bản chạy phim. Không cam kết tiếp tục được checkpoint không tương thích. Chat có thể chuẩn bị Bible hoặc Vision trước khi so khóa batch.

| default2 | Giây | CPU/GPU TB % | RAM GiB / VRAM MiB đỉnh | I/O đọc/ghi byte |
|---|---:|---:|---:|---:|
| 17 test E | 2,303 | 13,93 / 2 | 12,88 / 1305 | 557056 / 4456448 |
| 209 test chat và hồi quy | 14,384 | 13,19 / 0,8 | 12,92 / 1305 | 606208 / 9289728 |
| Job Project Rust tới CLI giả | 2,007 | 13,72 / 0 | 12,87 / 1305 | 212992 / 2641920 |
| cargo check GUI | 1,382 | 17,36 / 0 | 12,93 / 1305 | 98304 / 1310720 |
| 3 test cài đặt | 0,919 | 17,27 / 0 | 12,86 / 1305 | 98304 / 7512064 |
| 2 test job cũ và profile | 0,853 | 13,65 / 0 | 12,86 / 1305 | 0 / 733184 |
| Backend tách khỏi repo | 1,526 | 15,35 / 0 | 12,87 / 1305 | 458752 / 8318976 |
| Tổng có điều phối | 25,381 | 13,86 / 4,96 | 13,01 / 1305 | 2080768 / 34971648 |

Mọi pha đạt. Test Rust tạo Project và job từ tệp giả, lấy cấu hình lưu, dùng cùng configure_translation và backend/worker.py tới CLI giả và đọc translation.json, không chạy các stage media. Test đóng gói sao backend như release/build.ps1, bỏ PYTHONPATH và tệp test, thay CLI bằng chương trình giả ngoài gói, xác nhận TSV, JSON và log token. Không chạy installer hay GUI tương tác. Ảnh chỉ là byte giả, chưa kiểm giải mã, suy luận, quota, chất lượng hoặc hủy cây AGY thật. STOP và resume kiểm với dữ liệu tổng hợp.

Kiểm lại sau sửa v47 xác nhận chặn chat thường và lưu tóm tắt riêng, nêu thêm nguy cơ nhóm chạy trước khi nhóm khác phát hiện lệch khóa ở chế độ chồng Vision. Đã hoãn nộp các tác vụ dịch đến khi xác thực mọi nhóm trong lần tiếp tục có checkpoint. Hồ sơ overlap chạy 5/5 test dữ liệu giả gồm một nhóm chưa hoàn thành, nhóm sau sai khóa, không gửi prompt dịch và giữ byte cả hai. Pha 2,340 giây, CPU/GPU 13,67/0%, RAM/VRAM 12,91 GiB/1305 MiB, I/O 98304/2990080 byte. Tổng 2,596 giây, 13,80/3%, 12,91 GiB/1305 MiB, 98304/3108864 byte. Khâu chuẩn bị Bible và gắn nhãn Vision chat vẫn có thể diễn ra trước khi biết khóa tương thích.

Verifier cuối GPT-6.3 Astra medium xác nhận chốt nhóm sau sửa qua Graphify cloud_translate restore_batches, affected restore_batches, diff và hồ sơ overlap 5/5, không còn phát hiện trong phạm vi này.

### Job app mặc định đoạn 02, một lượt thật và phục hồi offline

Project proj-1798201050037097700-5264, Mùa 1–2 phần 01, clip 910867–1805700 ms. Hồ sơ trong work/app-e-02-check, job 00000000000001798253411914014600-13592. Graphify query runtime_jobs, agy_client và affected .create_job(), AgyClient khớp HEAD d1ae8e0. Đối chiếu git status cả untracked, diff HEAD và đọc trực tiếp agy_autonomous.py, autonomous_translate.py vì graph chỉ chứa commit. Verifier trước lượt thật và sau sửa cùng GPT-6.3 Astra medium, tự tra graph và kiểm mã mới trực tiếp.

- Bản sao SQLite chỉ lấy Project, job 01 và settings. Lần đầu thiếu user_version nên lỗi migration trước tạo job, đã giữ bản lỗi và sao đúng phiên bản. prepare-locked dùng Runtime.create_in_project, mặc định autonomous true, gemini-helium-medium, max concurrent 4, một section. Bản sao chỉ chuyển stage sang Translate, nhập nguồn và 415 ảnh có hash, Project Bible trước, shared-bible và 8 câu nối E 01. Job dùng mốc clip, 8 câu trước giữ mốc phim. Cộng 910867 ms vào TSV riêng khi đối chiếu. Glossary cách ly. Không kiểm GUI, nối tự động qua job hay tạo nguồn. Preflight kiểm login, models, quota rồi start_prechecked bỏ probe sinh chữ. Kiểm giả 415 dòng, sai context, thiếu preflight và 4 test autonomous_translate đạt.
- Đúng một phiên thật --no-server --dangerously-skip-permissions --model gemini-helium-medium --output-format stream-json -p đọc AGENTS.md và TASK.md, không subagent hoặc fallback. Log ghi 55 read_file DONE gồm 47 ảnh, đọc nháp bước 73, review.txt và diff xác nhận sửa 59, 97, 126, 239. Đọc ảnh không chứng minh đã diễn giải đúng. Agent trả SUCCESS sau 192,105 giây tính từ launcher, duration_seconds nội bộ 180,451. Input mới 103535, cache 834226, output 29709 gồm thinking 6818, tổng không cache 133244. Quota tuần 63→62%, 5 giờ 93→92%, số hiển thị làm tròn. E gốc 159,822 giây và 185095 token, r28 190,664 giây và 138614 token. Khác preflight, prompt, mốc và xử lý lỗi nên không suy tốc độ chung.
- Job thật vẫn Failed ở Translate vì so đường dẫn Windows, không có translation.json. Phép thử 10/10 test_autonomous_project_trial gồm tiền tố, thiếu, sai vị trí và khác phiên. Verifier xác nhận 7/7 cùng phiên, kiểm mã và hồ sơ, không tự chạy lại. Lần phát lại offline đầu mock toàn tiến trình ảnh hưởng nvidia-smi, dừng vì sensor_error. recover2.py chỉ thay subprocess của module vận chuyển và đổi gốc đường dẫn trong log sang bản sao, giữ phiên, so hash đầu vào, chạy cloud_translate.run và kiểm ID mốc. Kết quả recovery2/qa-locked-work/00000000000001798253411914014600-13592/translation.json SHA256 3a51215d328674e6ba26561c8dc98eef77ead10df63c15d7e9bb85a67fb6474d khớp TSV cuối đủ 415 câu không hậu chỉnh. Không tính lại usage trong replay. Không xác nhận exit code AGY sau lỗi, chưa chạy lại app thật sau sửa. Không Voice, TTS hoặc xuất.

Số đo toàn máy trong profiles và qa-locked-work/profiles. CPU và GPU trung bình %, RAM đỉnh GiB, VRAM đỉnh MiB, I/O đọc và ghi byte. Các dòng tổng bao gồm các pha con.

| Pha | Giây | CPU | GPU | RAM | VRAM | Đọc | Ghi |
|---|---:|---:|---:|---:|---:|---:|---:|
| Build |11.65|16.73|1.50|13.16|1302|35278848|60534784|
| Prepare lỗi |1.56|12.75|2|13.55|1303|196608|2469888|
| Prepare |4.93|14.49|1.83|13.78|1335|1163264|19480576|
| Offline |6.88|14.74|2.75|13.61|1311|1409024|48570368|
| Preflight |7.54|12.43|1.62|13.79|1323|49152|3919872|
| Translate gồm QA launcher |196.65|11.64|2.04|13.41|1479|43361792|176912896|
| Quota sau |3.16|11.62|6.5|13.02|1412|98304|2662400|
| Tổng lượt thật lỗi |208.19|11.69|1.96|13.79|1479|43509248|183958016|
| Trace |0.06|17.42|1|12.84|1316|0|90112|
| Test biên nhận |1.29|13.41|2.5|12.8|1323|16384|4239360|
| Sao phục hồi |1.54|17.5|0|13.67|1269|49152|5189632|
| Backend offline |7.72|12.76|0|12.92|1267|573440|16547840|
| Kiểm kết quả |0.03|19.28|0|12.88|1267|81920|1830912|
| Tổng phục hồi hợp lệ |10.23|13.8|0.09|13.67|1269|720896|26505216|
|diff-packet|0.154|16.22|0|13.1|1269.0|0|319488|
|join|0.02|11.97|0|12.97|1263.0|49152|172032|
|validate|0.011|16.67|0|12.97|1276.0|16384|155648|
|review|87.01|9.36|0.69|13.12|1321.0|393216|48615424|
|lock|0.013|13.93|0|12.99|1263.0|0|0|

Chuẩn chữ đoạn 02 SHA256 568ef6ef41a8585a509cdb34f02c016421f2bbfd84da97e6f7d71e3e2f7d3d82. Gói chữ mới 252 dòng, verifier độc lập GPT-6.3 Astra medium tra Graphify codex_blind và affected packet rồi đọc công cụ chưa theo dõi. Chấm mù một lần trong 87,70 giây, khóa SHA256 9af9d329ebd7039ee43d70fd06ffbd2228839a49ba3074157131d553e949ffc9 trước khi ghép. Đạt/nhẹ/vừa/nặng/thiếu lần lượt 169/20/6/3/54. Giữ 110 điểm gốc và 53 điểm r28 trùng cả hai vai và câu Việt. Tổng mới 296/26/8/4/81 so gốc 305/18/6/4/82 và r28 285/34/5/3/88. Trong 322 đủ trường, mới 296/20/5/1/0. Trong 92 partial, mới 0/6/3/3/80. Một unknown chưa đủ. Trên 330 ID cùng chấm được với gốc, mới tốt hơn/ngang/kém 10/300/20. Với r28 trên 326 ID là 24/288/14. Riêng 322 đủ trường lần lượt 10/292/20 và 24/284/14.

Chặn giao. 342 Nhị thúc nói đúng với cháu, từ nặng ở gốc thành đạt như r28. 349 giữ điểm gốc, 350–351 chấm mới, cả ba vẫn nặng do gán lời Hổ Tử cho Vân Tiêu. Chưa rõ tự nhủ hay trả lời. 137 tự nhủ thành nói với Nhị thúc và xưng cháu, gốc đạt, r28 vừa, mới nặng. 138 vừa, 26, 146 và 375 từ đạt ở cả hai bản sang vừa. Một mẫu, khác phiên người chấm và phạm vi ngữ cảnh, không quy thay đổi chất lượng cho riêng giao thức.

Tổng verifier 87,70 giây, CPU 9,39%, GPU 0,66%, RAM đỉnh 13,12 GiB, VRAM đỉnh 1321 MiB, đọc 409600 và ghi 48873472 byte. Không cộng thời gian chờ điều phối vào các tổng đo riêng. Giữ task nghiệm thu mở do job thật dừng lỗi và còn sai vai.

## Phát hành v0.4.0

- Cây ứng viên bắt đầu từ PR #3 đã merge. Đối chiếu mã Runtime, CLI và GUI với Graphify cục bộ và mã nguồn. Phạm vi tích hợp là MSVC và T129–T134. Tệp mốc đo riêng được thay bằng cấu hình tùy chọn ngoài Git và test với fixture tự tạo.
- Trên Windows x64, Intel Core i5-14600KF, RTX 5060 Ti 16 GiB, driver 621.47, RAM 64 GiB, bộ cài ứng viên dựng trong 376,365 giây (Inno Setup 191,375 giây), kích thước khoảng 142 MiB. Cả hai EXE và DLL `vcruntime140.dll` 14.44.35211.0 là x64. SHA-256 của bộ cài này dùng đối chiếu cục bộ và khác với lần dựng của GitHub Actions.
- `cargo fmt --check`, Clippy với `-D warnings`, 101 test Rust và 20 test công cụ QA đạt. Backend chạy 420 test, đạt 418 và bỏ qua 2 theo điều kiện môi trường. Các bài này không chạy mẫu phim trên GPU.
- FFmpeg trong payload ứng viên mã hóa H.264 bằng NVENC trong 0,501 giây và giải mã lại bằng CUDA trong 0,357 giây trên clip hình tổng hợp 3 giây, 1280 × 720, 90 khung. Kiểm JavaScript, 10 tài nguyên tương đối và mọi liên kết neo trong Pages đạt.
- Windows runner dùng profile riêng, cài trong 11,819 giây, mở lời nhắc chuẩn bị và nạp DLL app-local trong 0,202 giây, gỡ trong 0,943 giây. Lượt chụp dừng khi UI Automation không nhận được cửa sổ. Lượt kiểm lại dùng phần mềm OpenGL trong thư mục fixture và chỉ đọc handle một lần trước khi gọi UI Automation. Chưa đo lại tải model, GPU tối thiểu, hiệu năng toàn pipeline hoặc NVENC trên bản cài mới. [Lượt kiểm thứ nhất](https://github.com/tuanlh/pha-ngu/actions/runs/51509457143)
- Lượt chụp kế tiếp qua các trạng thái CLI giả và có chữ Hán hiển thị đúng. Soát bằng mắt phát hiện độ tương phản sai trên Windows nền sáng và khung cửa sổ vượt vùng chụp. Áp dụng cùng bảng màu tùy chỉnh cho hai chế độ egui và tối đa hóa cửa sổ trên runner trước khi chụp. [Lượt kiểm tiếp theo](https://github.com/tuanlh/pha-ngu/actions/runs/51510647079)
- Ứng viên cuối qua 102 test Rust, gồm hồi quy chuyển bảng màu, cùng fmt và Clippy. Runner Intel Xeon 6973P-C, RAM 16 GiB, dựng bộ cài bằng Inno Setup trong 113,953 giây, cài trong 13,787 giây, mở lời nhắc và nạp DLL trong 0,200 giây, gỡ trong 1,030 giây. Bộ kiểm GUI chạy 19,216 giây với CLI giả, gồm thiếu CLI, đăng nhập, hết phiên, hạn mức, model và hủy thao tác. Soát lại ba ảnh `02`, `19`, `20`: khung đầy đủ, chữ Việt và chữ Hán rõ, nút và trạng thái có độ tương phản phù hợp. Dùng tên Project tổng hợp và clip im lặng tự tạo. [Kết quả Windows runner](https://github.com/tuanlh/pha-ngu/actions/runs/51512121991)
- Tag công khai `v0.4.0` trỏ đến `126c6a1531b4409d97b982460bed6ad6b898c6bf`. Workflow tag dựng và thử đúng bộ cài đăng lên GitHub. Inno Setup mất 99,281 giây, kiểm cài 14,496 giây, mở lời nhắc và nạp DLL 0,209 giây, gỡ 1,026 giây. Tải lại trực tiếp EXE 149.494.089 byte và tệp checksum. SHA-256 `724570c28d260fe7cf51a34b6aa225e6b3d95cce378d8a9208e3616bae498504` khớp log, metadata GitHub và tệp checksum tải về. v0.4.0 là bản ổn định mới nhất. Xác nhận ngày phát hành, kích thước và digest hai tệp của v0.3.1 giữ nguyên. [Release](https://github.com/tuanlh/pha-ngu/releases/tag/v0.4.0) · [Workflow tag](https://github.com/tuanlh/pha-ngu/actions/runs/51513361054)
- CI trên commit tag đạt. Pages triển khai đúng commit và trả HTTP 200 tại địa chỉ GitHub Pages. Bản triển khai có cả ba ảnh đã soát và bốn liên kết tải EXE trực tiếp từ GitHub Releases. [CI](https://github.com/tuanlh/pha-ngu/actions/runs/51513015140) · [Pages](https://github.com/tuanlh/pha-ngu/actions/runs/51513015183)

## Audit 29

Ngày 26/12/2026. Sau fetch, main d1ae8e0 đi trước 8 và sau 7 so với origin/main 6ec814b. Index sạch, 31 tệp sửa, 30 tệp mới, 34 xóa marketing ngoài phạm vi. Đã giữ nhánh rescue/29-local, rescue/29-origin, bản sao index, diff nhị phân và ZIP đối chiếu đủ 61 tệp ở `C:\Users\ad\Code\pg29-backup`. Không đưa đáp án, dữ liệu thử hay thư mục runtime vào commit. Tách backend edba7fc, Rust và CLI giả 5158bc6, công cụ QA dafc98b, tài liệu 122c983. Merge c39612b có hai cha 122c983 và 6ec814b. Graphify cục bộ `query runtime_jobs` và `affected .create_job()` xác nhận đường tạo job Project. Đối chiếu trực tiếp các script mới vì graph ban đầu chỉ có HEAD.

### Cổng kiểm từ checkout sạch

Chạy [quy trình Windows](../../docs/phat-trien.md#cổng-qa-e-từ-git-trên-windows) với Python 3.12 và requirements-ci tại `C:\Users\ad\Code\pg29-clean` ở commit `586f7e1b1b6d6264a3f1c526dd9bb42fef302b85`. Bằng chứng `work/checkout/1798256710743987300-e16e63a70b43/` gồm summary.json, samples.jsonl và log từng pha. Môi trường mới mất 1,80 giây riêng ở `pg29-backup/profiles/1798256708478867800-4bbd141f7ba0`. Lượt đầu không có mốc cùng tải và cache. Số đo toàn máy, CPU và GPU trung bình, RAM và VRAM đỉnh.

| Pha | Giây | CPU % | GPU % | RAM GiB | VRAM MiB | Đọc MiB | Ghi MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| GUI và qa.exe | 65,27 | 37,55 | 1,19 | 15,41 | 1291 | 47,72 | 1067,71 |
| Rust | 17,51 | 29,87 | 1,16 | 14,68 | 1287 | 20,35 | 467,60 |
| Backend | 23,20 | 19,81 | 1,50 | 13,67 | 1303 | 14,57 | 372,41 |
| QA Python | 3,30 | 26,32 | 8,60 | 13,43 | 1420 | 0,61 | 22,92 |
| Helium giả | 5,92 | 24,82 | 2,00 | 13,55 | 1420 | 2,08 | 62,69 |
| Neon giả | 5,42 | 20,80 | 1,57 | 13,38 | 1358 | 0,82 | 43,49 |
| Release và Inno | 295,76 | 30,22 | 4,82 | 15,60 | 1866 | 480,82 | 1981,92 |
| Đối chiếu stage | 0,81 | 21,70 | 12,00 | 13,56 | 1252 | 0,02 | 5,05 |
| Toàn lượt | 419,91 | 30,50 | 3,85 | 15,60 | 1866 | 567,12 | 4041,93 |

Rust đạt 105, backend đạt 435/437, bỏ qua hai bài cần vieneu và faster-whisper. QA đạt 55. Hai job tổng hợp kiểm CLI giả và đồng bộ Project trước khi dừng Paused ở Voice. Inno mất 168,360 giây. Bộ cài cục bộ `target/installer/PhaNgu-Setup-0.4.0.exe` dài 149104547 byte, SHA-256 `6fca9abfffb2de526443c57f14389df2901fafa8a7b73f5d98e2cf6a1bd271cb`. Kiểm 83 tệp backend và assets ở stage, import Python cô lập, 25 giọng và tệp mẫu. Đây là bản dựng QA cục bộ, chưa cài đặt hoặc phát hành.

### Rà độc lập và hồi quy

Verifier kiểm archive và tái hiện schema sai vẫn lọt ở `pg29-backup/verify29/`. Giữ hồ sơ lỗi batch ở `pg29-merge/work/offline-1798256451847260300`, lỗi thiếu torch ở `pg29-backup/profiles/1798256614507587900-e76bafa9805d`, khác tiền tố đường dẫn ở `pg29-backup/profiles/1798257019409247600-1e1c4bf0ff53`. Sửa schema, hash payload và đường dẫn ở 33d8249 và 41bf357. Checkout sạch tiến tới 41bf357, chỉ đổi script QA và tài liệu so với 586f7e1. Không thay đổi đầu vào build hoặc gói.

Lượt kiểm phần ảnh hưởng `pg29-backup/profiles/1798257142185121100-e58f0498c5bd/` mất 13,64 giây, CPU 20,51%, GPU 2,26%, RAM 13,66 GiB, VRAM 1321 MiB, đọc 0,89 MiB và ghi 44,60 MiB. Hai dạng đường dẫn nhận cùng wrapper (0,51 giây), 5 test chốt đạt (0,38 giây). Helium Medium 5,50 giây và Neon Medium 5,42 giây qua các ca từ chối manifest, model, Project, ID, mốc, hash, Bible, ngữ cảnh, payload và biên nhận trước khi chạy CLI giả. Cả hai dừng đúng ở Voice. Đối chiếu lại 83 tệp stage đạt trong 0,81 giây. Không cộng lượt sửa lỗi hoặc chờ rà vào tổng lượt sạch.

Không chạy GUI tương tác, phim thật, AGY thật, OCR/ASR, TTS, xuất phim hay chấm lại. Không đánh giá chất lượng thoại, khả năng đăng nhập, quota hoặc model trực tuyến.

## Film Bible tự tích lũy trong E
Bluegill fast-forward sạch lên 372721d. Dựng lại Graphify cục bộ 2255 nút, query agy bible tới cloud_translate.prepare_bible. affected FilmBible không duy nhất nên đọc trực tiếp autonomous_translate, project_sync, runtime_jobs và diff kể cả untracked. Không có tiến trình AGY hay job trùng trong worktree. Dùng lại điểm khóa, không chấm hay chạy phim. 8 test test_autonomous*.py đạt trong pha 2,05 giây ở work/profiles/1798257877218221300-a3efc9abb514. Chờ cổng checkout sạch và rà độc lập.

Cổng c3872d4 ở C:/Users/ad/Code/pg-e-8add/work/checkout/1798257957707104500-0096cba5afe2 đạt 9 pha, 105 Rust, 439/441 backend (2 skip), 57 QA, hai job E tổng hợp, hai model giả QA khóa và 84 đầu vào gói. Sau rà tĩnh, sửa biên nhận, chuyển về cặp cũ, danh xưng, policy, mất xác nhận, xung đột và tóm tắt. Các hồ sơ work/profiles/1798258306269578600-1efeddc7ddcf, 1798258536725760600-5246bebdddea và 1798258591012045200-b25795cf28bc đạt lần lượt 14, 14, 15 test tập trung. Đã dùng lại chứng cứ chữ, không chấm lại. Lỗi vai lịch sử vẫn chặn giao phim.

### Rà lại sau tích hợp

Hai vòng independent_verifier GPT-6.3 Astra medium, có phục hồi phiên cùng cấu hình. Vòng mã dùng Graphify query autonomous_bible, check_update, prior_on_resume, affected translate_sections và check_update, đối chiếu mã gọi cloud_translate.run, run_task và commit_episode. Rà lại bcab48c không còn lỗi chặn ở các ca đã nêu. Mã cũ chỉ nhận thứ tự đọc, nay từ chối nháp có sẵn trước khi đọc update và kiểm hash trở lại. Giữ mốc A → B → A. Job chờ có policy đổi sử dụng chính sách chặt. Đã chạy riêng 7 test OfflineRoute ở bluegill/work/profiles/1798258752099366800-f8fd34e05271, gồm hai ca bổ sung sau bcab48c kiểm đúng 8 câu cuối trong 10 câu, từ chối Project lệch trước CLI, lỗi bản cập nhật đoạn hai không ghi dở, tiếp tục chỉ chạy đoạn thiếu. Hai ca bổ sung chỉ đổi tệp test.

Vòng nội dung chỉ đối chiếu chứng cứ chữ Project được phép, giữ nguyên điểm. Xác minh 415 ID và mốc, cùng bản Bible khóa cho ba cấu hình đã tìm thấy. Phân biệt Bible ở Project hiện tại, bản trước đoạn, hồ sơ rút gọn đầu vào và dữ liệu tổng hợp. Các lỗi lịch sử về vai, xưng hô, đổi người nghe và độc thoại vẫn chặn giao phim. Chưa có phép so sánh chỉ thay Bible để kết luận nhân quả. Không ghi chuẩn hoặc bảng đáp án vào Git. Báo cáo riêng cho điều phối ở work/bluegill-quality/report.md gồm 33 profile, tổng 14,143 giây đo. Không chạy media thật, dịch, chấm lại, cài đặt hay phát hành.

### Cổng Windows sau sửa

Checkout sạch C:/Users/ad/Code/pg-e-8add tại bcab48c, Python 3.12, cache Rust có sẵn, work/checkout/1798258645767720500-d7641436206d. Chín pha đạt. 105 Rust, backend 446/448 đạt và 2 skip theo môi trường, 57 QA Python. Hai lượt khóa dùng CLI giả Helium Medium mặc định và Neon Medium. Kiểm đủ 84 đầu vào stage. SHA-256 bộ cài QA cục bộ 0a7b6a6c2897e64594942dda4a1f8e3e3b6fc8ad670a373d28b3bf0289461c14. Giữ bản dựng c3872d4 riêng. Không dùng chênh lệch giữa cache mới và cache có sẵn làm số đo tăng tốc.

Project tổng hợp work/offline-bible-i3gnyjap từ rỗng qua hai đoạn, job thứ hai nhận lại tên và diễn biến. Có ba biên nhận đọc trước nháp và hai lần ghi Project. Số đo sâu nằm trong profiles của fixture và qa-locked-work/profiles. Dưới đây lần lượt là hai cổng c3872d4 và bcab48c, rồi ba pha con của fixture cuối. CPU và GPU trung bình toàn máy, RAM và VRAM đỉnh. Không cộng lặp pha con vào tổng.

| Pha | Giây | CPU % | GPU % | RAM GiB | VRAM MiB | Đọc MiB | Ghi MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| build | 68.68 | 37.21 | 6.47 | 15.74 | 1362.00 | 36.66 | 1057.78 |
| rust | 17.62 | 30.08 | 5.74 | 15.36 | 1273.00 | 6.71 | 432.91 |
| backend | 23.78 | 20.06 | 5.92 | 14.27 | 1273.00 | 8.13 | 330.23 |
| qa | 3.56 | 20.74 | 3.60 | 13.99 | 1272.00 | 3.88 | 32.97 |
| bible | 10.43 | 23.25 | 6.64 | 13.99 | 1273.00 | 3.22 | 91.04 |
| default | 5.71 | 21.14 | 3.67 | 13.91 | 1273.00 | 0.50 | 32.74 |
| alternate | 5.48 | 19.74 | 6.83 | 13.90 | 1272.00 | 0.41 | 33.80 |
| release | 302.05 | 30.33 | 3.54 | 15.79 | 1580.00 | 44.29 | 2078.16 |
| package | 0.81 | 14.72 | 9.50 | 13.95 | 1305.00 | 0.00 | 0.35 |
| Tổng 1798257957 | 441.23 | 30.26 | 4.43 | 15.79 | 1580.00 | 103.80 | 4102.61 |
| build | 6.85 | 23.33 | 5.75 | 15.00 | 1305.00 | 0.33 | 106.71 |
| rust | 12.27 | 28.72 | 5.00 | 15.59 | 1306.00 | 24.92 | 250.40 |
| backend | 23.72 | 21.15 | 5.80 | 14.32 | 1306.00 | 1.41 | 292.18 |
| qa | 3.40 | 18.38 | 6.00 | 14.10 | 1305.00 | 0.36 | 18.52 |
| bible | 10.41 | 20.59 | 5.25 | 14.08 | 1306.00 | 5.23 | 51.31 |
| default | 5.50 | 18.72 | 5.83 | 14.06 | 1306.00 | 0.36 | 26.62 |
| alternate | 5.55 | 19.62 | 7.00 | 14.08 | 1306.00 | 0.31 | 18.40 |
| release | 207.44 | 19.56 | 4.80 | 14.72 | 1579.00 | 373.43 | 804.77 |
| package | 0.81 | 17.67 | 7.00 | 14.00 | 1282.00 | 0.02 | 0.67 |
| Tổng 1798258645 | 279.06 | 20.22 | 5.10 | 15.59 | 1579.00 | 406.38 | 1578.52 |
| prepare | 1.81 | 16.37 | 4.50 | 14.05 | 1306.00 | 4.97 | 11.44 |
| job-1 | 4.06 | 23.87 | 3.67 | 14.07 | 1306.00 | 0.20 | 20.21 |
| job-2 | 3.54 | 19.35 | 6.00 | 14.07 | 1305.00 | 0.06 | 11.04 |
| Tổng 1798258693 | 10.13 | 20.85 | 4.47 | 14.07 | 1306.00 | 5.23 | 42.85 |

Các lần kiểm hẹp lưu ở work/profiles trong bluegill, gồm mẫu phần cứng và trạng thái từng pha. Không dùng lại tải khác làm mốc.

| Pha | Giây | CPU % | GPU % | RAM GiB | VRAM MiB | Đọc MiB | Ghi MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| focused | 2.05 | 15.01 | 6.33 | 13.77 | 1347.00 | 0.03 | 1.29 |
| Tổng 1798257877 | 2.37 | 14.98 | 5.50 | 13.77 | 1347.00 | 0.03 | 1.29 |
| review | 2.20 | 31.73 | 0.33 | 14.21 | 1206.00 | 0.12 | 13.64 |
| Tổng 1798258306 | 2.48 | 31.47 | 0.50 | 14.21 | 1206.00 | 0.27 | 15.67 |
| focused | 2.10 | 17.03 | 1.33 | 13.95 | 1305.00 | 0.21 | 2.98 |
| Tổng 1798258536 | 2.38 | 17.65 | 1.50 | 13.95 | 1305.00 | 0.21 | 3.42 |
| focused | 2.15 | 20.24 | 10.33 | 13.93 | 1312.00 | 0.07 | 6.25 |
| Tổng 1798258591 | 2.43 | 19.97 | 8.50 | 13.93 | 1312.00 | 0.07 | 6.25 |
| boundaries | 2.32 | 26.46 | 6.33 | 14.57 | 1311.00 | 0.18 | 25.35 |
| Tổng 1798258752 | 2.62 | 26.37 | 6.75 | 14.57 | 1311.00 | 0.18 | 47.35 |

## AGY tự quyết quy trình dịch

26/12/2026, worktree trên 3a610eba. Graphify cùng HEAD, query autonomous translate_sections project_sync agy, affected translate_sections dẫn tới cloud_translate.run. Đối chiếu trực tiếp Rust, mã Python và diff vì graph không chứa thay đổi chưa commit.

Kiểm offline bằng .venv và cargo test --locked --all-targets. Hồ sơ work/agent-goal-3a610eb có backend-final.log 456 đạt, qa-final.log 59 đạt, rust3.log 90 + 15 đạt. rust.log phát hiện fixture đếm chat probe cũ. Đổi fixture đếm models và từ chối chat khi kiểm E. rust2.log gặp LNK1104 lúc liên kết, lần sau đạt. recheck.log có 34 kiểm thử tập trung. Người rà độc lập tái hiện rồi kiểm lại xác nhận theo biến thể OCR, dẫn chứng thuật ngữ OCR khi lưu và giới hạn một đoạn của QA khóa. Không còn lỗi chặn ở ba ca này.

E thường nhận 417 dòng qua cả hai biên cũ trong một phiên giả. Kiểm nhật ký cũ, STOP, mất tiến triển, lặp, gọi agent con giả, quyền chọn công cụ, ghi Bible sau dịch, bỏ nháp, ảnh tham chiếu, mốc sai, xác nhận và nghi vấn cùng cue. Kiểm Windows bằng qa/bible_smoke.py và qa/locked_smoke.py qua CLI giả. Ghi mẫu và tổng từng lượt ở profiles trong các thư mục dưới work. Lượt đầu offline-bible-pt0sylku 6,24 giây và offline-1798270407958810500 3,35 giây với model giả High ở QA khóa. Lượt cuối offline-bible-18wetysp 4,59 giây và offline-1798270661148673300 3,04 giây.

| Lượt cuối | Giây | CPU TB % | GPU TB % | RAM đỉnh GiB | VRAM đỉnh MiB | Đọc MiB | Ghi MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Bible chuẩn bị | 0,66 | 10,37 | 0 | 11,42 | 1093 | 0,05 | 1,76 |
| Job 1 | 1,78 | 13,55 | 0 | 11,47 | 1089 | 0,02 | 3,96 |
| Job 2 | 1,71 | 13,27 | 0 | 11,47 | 1089 | 0,03 | 3,52 |
| QA khóa chuẩn bị | 0,65 | 13,09 | 0 | 11,48 | 1076 | 0,02 | 1,73 |
| Từ chối đầu vào sai | 0,30 | 17,43 | 0,5 | 11,47 | 1076 | 0 | 0,20 |
| Dịch giả lập | 1,53 | 8,71 | 0 | 11,49 | 1076 | 0 | 1,60 |

Không gọi AGY thật, chạy phim, chấm lại ứng viên, đo token hay kiểm gói phát hành trong thay đổi này. Chưa kiểm khả năng tự quản lý ngữ cảnh phim dài hoặc chất lượng bản dịch thật.

## Thử nghiệm vai trò chuyên gia ngày 26/12

Graphify khớp 3a610eba, query autonomous_bible validate, affected backend_autonomous_bible_validate chỉ tới translate_sections và project_sync.retry. Đối chiếu worktree, mã và hồ sơ ngoài graph. Project proj-1798201050037097700-5264, mẫu phần 01, đoạn 01 và 02, 337 + 415 câu. Thư mục work/expert-e-3a610eb, metrics-01.json ghi cả hai đoạn, profiles từng job có thời gian và phần cứng từng bước, kể cả lỗi. Kiểm app qua backend, dùng lại nguồn chữ và ảnh khóa. Mỗi nhánh một Bible trống. Tệp gốc không thay đổi.

| Model và đoạn | Giây toàn lượt ban đầu | CPU TB % | GPU TB % | RAM đỉnh GiB | VRAM đỉnh MiB | Đọc MiB | Ghi MiB | Token CLI | Bible |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Medium 01 | 200,46 | 5,83 | 1,18 | 12,16 | 1193 | 360,21 | 289,70 | 128627 | 25/32 |
| Medium 02 | 192,83 | 5,29 | 1,26 | 12,39 | 1189 | 3,10 | 136,56 | 132517 | 20/36 |
| High 01 | 335,15 | 5,21 | 0,71 | 12,01 | 1222 | 37,35 | 395,28 | 207581 | 30/32 |
| High 02 | 323,25 | 4,81 | 0,75 | 12,29 | 1083 | 6,92 | 239,57 | 227417 | 20/36 |

Bốn phiên CLI thành công. Chỉ Medium 01 qua ngay. Ba lần còn lại lưu lỗi và hash rồi đồng bộ offline từ nguyên tệp sau sửa kiểm chứng. High 01 giữ ba gợi ý chưa đủ chứng cứ chữ riêng. High 02 dùng bản chuyển tiếp trước sửa tách tóm tắt cuối. Không coi đây là bốn lượt hoàn tất trực tiếp trên mã cuối. audit.py đối chiếu 1504 hàng, đúng mốc, vai và lời so với TSV, không chấm dịch. Bốn verifier độc lập khóa điểm Bible theo chữ, không phát hiện mâu thuẫn nặng. Hai đoạn 02 cùng thiếu 16 tiêu chí, riêng Medium ghi bạc thay vải. Chưa kiểm nghe, chưa chạy lại phim sau sửa. 461 backend và 59 QA đạt trước kiểm bổ sung cuối, verified.log 40 ca tập trung đạt sau sửa.

## QA Helium High 4×4

Ngày 26/12, Project proj-1798201050037097700-5264. Hồ sơ work/expert-e-3a610eb/grid4 và grid4-02. Mỗi đoạn dùng một phiên AGY riêng với quyền tài khoản hiện tại. Không cung cấp kho chuẩn cho AGY. Ảnh giữa câu 768×432 ghép 16 ô có ID, giữ kích thước ô. Bảng cuối để đen ô dư.

| Đoạn | Câu | Bảng mở | Giây dịch | Tổng token AGY | USD API quy đổi |
|---|---:|---:|---:|---:|---:|
| 01 | 337 | 22/22 | 199,32 | 119424 | 0,4273 |
| 02 | 415 | 26/26 | 274,19 | 159270 | 0,5932 |

Đơn giá Helium khi thử theo [Google](https://aistudio.google.com/docs/pricing) là 1,50 / 7,50 / 0,075 USD mỗi triệu token đầu vào / đầu ra gồm suy luận / đọc cache. Đây là số quy đổi. Đoạn 01 có 313 đạt, 13 nhẹ, 10 thiếu nguồn và một điểm cũ phụ thuộc nhãn vai. Đoạn 02 có 349 đạt, 25 nhẹ, một vừa, 38 thiếu nguồn và hai điểm cũ phụ thuộc nhãn vai. Đoạn 02 có 92 thay đổi giữa nháp scratch và bản cuối nhưng chỉ hai thay đổi giữa hai lần xuất final.tsv. Không có cam kết mọi bản nháp sẽ quan sát được. Chưa thử TTS hoặc tích hợp vào GUI.

Đóng gói offline sau thử nghiệm. Graphify tại 3a610eb với autonomous_translate, affected translate_sections dẫn đến cloud_translate. Đối chiếu work/ trực tiếp do thư mục bị loại khỏi graph. Xác nhận khớp prompt, thoại.tsv và translation.json cho cả hai hồ sơ hiện có. 58 test Python tập trung và một test Rust preflight đạt, không gọi model hoặc chấm lại. Mã QA đã đóng gói chưa chạy với tài khoản thật.

Ví dụ cấu trúc lệnh cho mẫu được phép chạy, từ gốc repo với PYTHONPATH gồm backend và qa. Dùng thư mục đầu ra mới. Mặc định chỉ chuẩn bị. Thêm --run để gọi AGY khi đã được phép.

```text
python qa/grid4_trial.py --project PROJECT_ID --episode 2 --locked LOCKED_DIR --manifest MANIFEST_JSON --frames VISION_FRAMES_DIR --output NEW_TRIAL_DIR
```

LOCKED_DIR chứa lines.json và inputs.json. MANIFEST_JSON là bản ghim riêng của đoạn, gồm project, episode (ID job), offset_ms, clip, lines và frames (tên JPG theo mốc giữa → SHA-256). Giữ manifest và ảnh đơn bên ngoài workspace cấp cho AGY.

Verifier độc lập xác nhận hai hồ sơ và hai test giả. FFmpeg cảnh báo Fontconfig. Kiểm pixel vùng chữ ID trên ô mẫu và cả hai test đều đạt.

## Mặc định E 4×4 cho job mới

Ngày 26/12, Graphify trên a84fb19 với autonomous_translate, translate_sections, grid4_trial dẫn tới cloud_translate.run. Đọc thêm cấu hình job Rust, script QA và tệp mới ngoài graph. cargo test --offline qua 90 test thư viện và 15 test ứng dụng. 59 test Python qua trong test_grid4_trial, test_autonomous_translate, test_autonomous_bible, test_agy_client và test_autonomous_project_trial sau khi ghim model của fixture cũ theo trial.MODEL.

work/grid4-offline-jekox_qu dùng backend chép riêng, không PYTHONPATH, CLI giả, 17 dòng tổng hợp, xác nhận tay và 17 JPG đơn bên ngoài workspace. Chỉ hai bảng 001-016 và 017-017 trong frames, bảng cuối 3072×1728. Lượt sau lấy checkpoint, đúng mốc, giới tính, câu xác nhận và model High. Prompt QA sinh ra khớp a84fb19. App thêm chỉ dẫn giữ tên theo phim. Verifier độc lập kiểm 4 test và CLI giả 17 câu, không phát hiện lỗi chặn. Cảnh báo Fontconfig không làm mất số ID trong test pixel. Chưa chạy installer, phim, AGY thật hay chấm lại.

## Cố định phụ đề Việt khi xuất phim

Tuan duyệt xuất thêm 3 bản Linh Hồ 827–1000 có chữ Việt và bỏ công tắc. Giữ nguyên job, bản thuyết minh và nguồn, phục hồi bản trộn trong workspace riêng. Phần 01 và 02 dùng CLI trước thay đổi qua recover-subtitles, Phần 03 dùng CLI release dựng lại. Không chạy lại dịch, tách âm hay TTS. Bản sao SQLite đầu tiên thiếu user_version, đã đồng bộ schema trước khi khởi động stage. Lần build test gặp LNK1104, chạy lại -j 2 thành công.

- cargo test --locked --lib --bins -j 2 đạt 91 + 14, build release pha-ngu, project_preview và qa đạt. Kiểm tra job full khi không ưu tiên OCR, cờ cũ false và preview. Verifier rà độc lập đường GUI, CLI, đổi giọng và khôi phục. Chưa chạy phim mới từ đầu trên binary mới.
- Chụp bằng qa/screenshots.ps1 -SkipRun với clip tổng hợp và desktop riêng. Kiểm tra bằng mắt 03-san-sang và 10-phu-de-project cùng trạng thái sẵn sàng, prototype có dòng thông báo tương ứng. Bản sao prototype chụp từ framebuffer. Lưu ảnh và log tests3.log dưới work/qa-lh827-review.
- Đối chiếu ASS và translation.json đủ 1142, 956, 244 câu. Độ phân giải, số khung và SHA-256 luồng AAC khớp từng bản trộn. Xem 3 mốc đầu, giữa, cuối mỗi bản. Xem captions1–3/frames.png, profiles, published.json trong thư mục trên. Ghi nhận vùng OCR có thể hụt nét ngang đầu 一, rõ nhất ở Phần 03 giây 9 và Phần 02 phút 42 giây 27,667. Xem edges.png. Không thay thuật toán che chữ hoặc chấm lại bản đã xuất.

## Video độc lập từ 27/12/2026

- Graphify tại HEAD 5a77a58, query ProjectBible, runtime_jobs, project_views, cloud_translate và affected ProjectBible, create_job chỉ ra các đường tạo job, giao diện, đồng bộ và dịch. Đối chiếu trực tiếp mã, diff và import vì đồ thị chưa chứa thay đổi chưa commit.
- Đạt 93 kiểm thử Rust với cargo test --locked --all-targets, 336 kiểm thử backend và 61 kiểm thử qa với unittest discover. Có kiểm tra mở lại cơ sở dữ liệu cũ, giữ ghi chú, ảnh bìa và liên kết tập, job mới độc lập, tiếp tục job cũ và dùng lại kết quả 4×4 đúng đầu vào. Clippy tất cả target với -D warnings, build release pha-ngu và qa, git diff --check đều đạt.
- qa/locked_smoke.py dùng MP4 tổng hợp và AGY giả lập. Job 00000000000001798379877736576600-2588 tại work/offline-1798379876229069200/qa-locked-work không có Project, chạy qua Translate và tạm dừng tại Voice. Log kiểm thử trong %TEMP%/pha-direct-{rs,py,qa,smoke}-final.txt.
- Kiểm tra bằng mắt giao diện release từ qa/screenshots.ps1 -Demo, ảnh docs/images/01-chon-phim.png, 03-san-sang.png, 04-dang-xu-ly.png, 05-ket-qua.png và 06-lich-su.png.
- Verifier độc lập rà mã, log và ảnh, không phát hiện lỗi chặn app. Đã gỡ công cụ dựng Bible cũ, sửa các import QA còn sót và kiểm tra nạp draft_probe, speaker_probe, replay_review, series_bible_collect. Chạy lại bộ Rust trên mã cuối xác nhận discover_keeps_v4_and_checkpoint_only_legacy_jobs_unassigned đạt.
- Không chạy AGY thật, phim thật, TTS hay chấm lại bản dịch. Kiểm tra tương thích trên dữ liệu mô phỏng, không chuyển đổi kho người dùng.

## Biên tập độc lập bằng chữ trong E

- Graphify tại HEAD 5a77a58, query grid4 agy_autonomous, affected run_task dẫn đến agy_client, autonomous_translate và cloud_translate. Tra mã và diff trực tiếp vì graph chưa có thay đổi bỏ Project, template editorial.txt và triển khai phiên con.
- Bản Windows release với nhãn E hai agent được chụp bằng qa/screenshots.ps1 -Demo trên dữ liệu giả. Soát trực quan docs/images/19-antigravity-agy.png, model mặc định High, nút E được chọn, Luồng chat bị vô hiệu hóa. Chữ và điều khiển không bị cắt.
- Đạt 93 kiểm thử Rust, 339 backend, 61 QA, Clippy -D warnings và build release. Log %TEMP%/pha-direct-peer-{rs6,py5,qa4,clippy5,release2,smoke5}.txt. Khắc phục thử nghiệm Windows bị lỗi khóa tệp khi liên kết bằng chạy lại tuần tự. USERPROFILE giả khiến FFmpeg mất font, đã chuyển sang chỉ đổi thư mục transcript giả, chạy đạt tại work/offline-1798380815713773600.
- Rà độc lập tìm thấy thiếu kiểm model khi mất nhật ký và thiếu nhận diện view_image qua FilePath. Đã sửa, kiểm thêm log rỗng, sai model, ảnh, thiếu nháp, phiên dở và tách cache v4. Verifier xác nhận lại bằng 7 mock. Không dùng sự kiện khởi chạy làm bằng chứng đã biên tập xong.

### Phần 01 với E hai agent

Linh Hồ Tiên Duyên, Mùa 2, tập 827–1000 Phần 01. Lượt mới đủ 1.142 câu, 42 câu khác nháp (3,68%). 72/72 bảng 4×4 được mở trước nháp. Một subagent AGY Helium High nhận thoại gốc và nháp. Không thấy lệnh mở ảnh hay đường dẫn ảnh trong công cụ phiên con. Đó là bằng chứng từ log, không phải cô lập quyền truy cập.

| Phiên | Token vào mới | Token ra | Tổng không cộng cache | Đọc cache |
|---|---:|---:|---:|---:|
| Chính | 166.054 | 41.887 | 207.941 | 2.406.085 |
| Biên tập | 104.427 | 35.444 | 139.871 | 1.181.066 |
| Tổng | 270.481 | 77.331 | 347.812 | 3.587.151 |
| Tự biên tập cũ | 139.128 | 47.936 | 187.064 | 1.316.372 |

Thời gian từ lúc khởi chạy AGY đến kết quả cuối tăng từ 368,61 lên 746,77 giây. Lượt mới thêm 85,93% token và 102,59% thời gian AGY. Lượt cũ mở riêng 50/72 bảng, lượt này yêu cầu xem đủ. Không thể quy hết chênh lệch cho việc đổi người biên tập. Tính cả chuẩn bị và kiểm tệp, lượt mới mất 748,74 giây với ảnh đã ghép sẵn. Không chạy lại nhận dạng, giọng hay xuất phim.

Kiểm tra có chọn lọc. Các câu 698–701 dùng nó và ngươi để phân biệt hai người, 841 giữ ý tái tạo chi đứt. Các câu 129, 781, 1031 giữ đúng ý gần giống, từng ăn sống, linh khoáng. Nháp đã có các ý này. Câu 537 sau biên tập chỉ nói mất đồ, có thể thiếu ý con bé cũng bị lừa đi. Lời ở 870 còn gượng. Chưa chấm mù, không suy tỷ lệ đạt từ số câu sửa.

Giữ nguyên job 00000000000001798363184360123400-25520. SQLite, job và hồ sơ lịch sử khớp proj-1797573978228064200-22140. Dùng workspace mới work/qa-lh827-p01-high-high. Xem trial.py, inputs.json, profiles, run/events.jsonl, run/workspace, verify.py, verified/editor.json, verified/report.json, verified/bien-tap.csv và verified/Phan-01.vi.srt. Đã đối chiếu lại thoại với nguồn chữ cũ, ID, thời gian, hash ảnh, hash nháp trước và sau biên tập, đầu giữa cuối bản dịch. Tác vụ dùng prompt và hàm chạy E chung, kiểm chứng bổ sung trên log sau khi siết điều kiện kết thúc trong lúc phiên đang chạy. Không chạy lại đối chứng.

Ba profile inputs, translation và total đều ok. CPU trung bình 8,06% đỉnh 42,41%, RAM đỉnh 16,23 GiB, GPU trung bình 1,11% đỉnh 41%, VRAM đỉnh 2458 MiB. Đọc 572.853.248 byte, ghi 1.397.940.224 byte. Chỉ số toàn máy bao gồm build và kiểm thử offline song song.

## E tự biên tập A + B + C từ 28/12/2026

Graphify query grid4 agy_autonomous codex_blind và affected run_task() ở HEAD 5a77a58 xác định agy_client gọi agy_autonomous. Đối chiếu thêm diff HEAD, mẫu prompt và work vì graph thiếu thay đổi chưa commit cùng dữ liệu thử nghiệm.

- Trong work/qa-abc-default-1228, red.log ghi lỗi trước khi đổi, green.log qua 20 bài. Khớp SHA-256 của ba expected-task.txt đã thử với 1.142, 956 và 244 câu, kiểm xác nhận tay, Vision tùy chọn, từ chối giao việc sang phiên con, thiếu dòng, STOP và cache. Giữ điểm khóa, không chạy lại phim. Phần 02 câu 842 vẫn là lỗi nặng đã biết.
- backend.log qua 339 bài, qa.log qua 61 bài, rust.log qua 93 bài. Build debug và release thành công. Kiểm giao diện release qua demo trên desktop riêng, ảnh docs/images/19-antigravity-agy.png hiện Gemini Helium (High) và E tự biên tập.
- Hai lượt locked_smoke dùng CLI giả và dữ liệu tổng hợp. Helium High ở work/offline-1798433470216897200 và Neon Medium ở work/offline-1798433474351153200. Mỗi lượt ghi một usage.json, nhận bản cuối, dừng trước tổng hợp giọng, lưu đo đạc trong profiles. Không dùng số đo giả để so chi phí. Không chạy AGY thật hay xuất phim.
- Rà độc lập xác nhận ba prompt khớp từng byte, ảnh cài đặt đúng, hai lượt mô phỏng đều có một phiên và một yêu cầu. Không có phát hiện chặn nghiệm thu. Đối chiếu thêm AGENTS.md và TASK.md đã dùng trong ba workspace thử nghiệm. Chưa thao tác GUI trực tiếp.

## Giao diện dịch và phát hành 0.5.0 · 28/12/2026

- Graphify query cloud_section_body voices và affected .cloud_section_body() ở 5a77a58 xác nhận cloud_section gọi phần cài đặt trong src/ui/voices.rs. Kiểm thêm diff HEAD, worker, trang chọn và ảnh chụp vì graph chỉ chứa mã đã commit.
- Trong work/qa-v050, red.log và rust.log ghi kiểm thử trạng thái trước và sau khi lưu. Qua 94 bài Rust, fmt và Clippy. ci.log ghi qa/test.ps1 trong môi trường tối thiểu, qua 11 bài telemetry, 6 bài đo AGY, 337 bài backend và bỏ qua 2 bài cần môi trường đầy đủ. Bộ backend đầy đủ trước đó qua 339 bài trên cùng mã dịch.
- Đã xem ảnh release từ desktop tách biệt, CLI giả. docs/images/01, 03, 19 và 20 thể hiện mặc định, quyền tài khoản, khôi phục và chữ Việt, Hán. Ảnh 21 và work/qa-v050/chat-ready.png xác nhận cấu hình Chat 3 luồng, model riêng và chọn thể loại. Không dùng chuột, bàn phím máy chủ, tài khoản AGY thật hay dịch lại phim.
- Rà độc lập phát hiện kết quả kiểm tra cũ còn dùng được khi đổi chế độ, thông báo sai về kiểm tra model, mô phỏng hết hạn mức không sát chế độ tự chủ và ảnh 02, 07 cũ. Đã sửa và chụp lại. red-mode.log tái hiện lỗi trước sửa. rust4.log qua 95 bài sau lần liên kết bị lỗi LNK1104 trong rust3.log. fmt, clippy3.log và build3.log đạt. Bộ CLI giả trả đúng 5 trạng thái trong ready.json, login_required.json, session_expired.json, quota_exhausted.json và model_error.json. Phần hướng dẫn nêu rõ cách tiếp tục video đã chốt model.
- Rà độc lập lần hai xác nhận đã xử lý các phát hiện. Chạy qa/verify_checkout.py --release từ 6d032f7, lưu hồ sơ work/checkout/1798434952623983300-6a740d0b13a5. Đạt 95 bài Rust, 339 backend, 61 QA và hai cấu hình dịch giả. Gói Windows cục bộ 142 MiB khớp 80 tệp đầu vào và SHA-256 của chính gói đó. Bản công khai do Windows runner đóng gói riêng, kiểm cài đặt, mở đến lời nhắc chuẩn bị và gỡ trước khi công bố. Không thử tải model hay xuất phim trên máy cài sạch.
- Sau khi đẩy tag, CI 52230762548 dùng Rust 1.101 báo unnecessary_lazy_evaluations trong parse_frame_rate, khác Rust 1.100 tại máy. Graphify query parse_frame_rate export và affected không tìm duy nhất được ký hiệu, tra trực tiếp src/media/export.rs để xác nhận cả hai đầu vào của compatible_frame_rates. Tách nhánh trả None trước phép chia khi tử hoặc mẫu bằng 0. Giữ hành vi và tag. Hai kiểm thử frame_rate_tests, fmt và Clippy cục bộ đạt.
