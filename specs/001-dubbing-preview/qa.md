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
