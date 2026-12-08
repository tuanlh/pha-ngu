# Research — RTX 5060 Ti 16 GB

- Media. NVIDIA documents the CUDA frame and NVENC path. Independent local smoke decoded and encoded 60 frames from the first two seconds at 5.69×. Transcode only once, then remux H.264 at export. Audio extraction and PCM mixing use CPU. [NVIDIA](https://docs.nvidia.com/video-technologies/video-codec-sdk/13.1/ffmpeg-with-nvidia-gpu/index.html)
- ASR. Select cached Faster-Whisper large-v3 CTranslate2 int8_float16 with timestamps and Mandarin selected. It avoids an uncached download and provides the accuracy-oriented baseline for a noisy film. Turbo has a smaller decoder and is an alternative if the actual baseline misses its time budget. [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper)
- Translation. Select cached Tencent HY-MT2 7B CUDA Q8 as quality baseline. A smaller family member could improve latency at possible film terminology cost. Full GPU offload and bounded context must be verified. [Tencent HY-MT](https://github.com/Tencent-Hunyuan/Hy-MT)
- Voice. Select cached VieNeu v3 Turbo, a single preset voice and PyTorch CUDA. This avoids cloud/TTS charges and supports privacy. Compare voice output to source time slots and check words manually. [VieNeu](https://docs.vieneu.io/docs/sdk/standard-mode/)
- Run inference stages serially to bound VRAM. Keep audio and videos offline. Take an observed baseline on the authorized clip before claiming performance or quality. Where separation is unavailable, attenuate the original chiefly during speech and evaluate residual Mandarin and music on the resulting clip.

- Separation. Use cached BS-RoFormer weights and a CUDA stereo vocal extraction stage. A per-window overlap-add keeps GPU work bounded. Validate matching sample count and listen for bleed. [BS-RoFormer paper](https://arxiv.org/abs/2309.02612)

## Căn chỉnh thoại trên đoạn mẫu

Lượt đầu dùng timestamp từ nhưng cho vài mảnh câu kéo dài 12–30 giây. Thử cắt bằng VAD cải thiện mốc ở 01:05 song bỏ một số câu nhỏ giữa tiếng nền. Các cửa sổ 15 giây chồng lấn giữ đồng hồ gốc, khôi phục các mốc quanh 01:03, 01:32, 02:00 và 02:25 trong thử nghiệm. Vì Whisper có thể sinh lời quảng bá giả, chỉ cửa sổ có dấu hiệu đặc trưng mới được nhận dạng lại bằng VAD. Kết luận dựa trên ba phút đã duyệt để thử và các phụ đề đóng sẵn ở những khung hình kiểm tra.

Đối chiếu phụ đề cũng phát hiện một số từ đồng âm về cách gọi người thân, thành ngữ và gánh nước. Bước dịch sửa những trường hợp có đủ dấu hiệu ngữ cảnh, giữ zh gốc và ghi zh_corrected để QA đối chiếu.

## Phụ đề hỗ trợ dịch (2026-12-03)

RapidOCR trên CPU từng mất 41 và 52 giây trên hai đoạn 10 phút khi cắt vùng chữ biết trước. Ảnh mẫu và bảng đối chiếu cho thấy lỗi OCR có thể có điểm cao, và chữ phụ đề gốc có thể sai theo cảnh. Chọn ghép theo mốc và so chữ Hán cùng thanh với cụm trùng đủ dài, cộng xác nhận qua nhiều khung cho OCR. Phụ đề chữ không cần suy luận OCR. Không tạo thoại mới từ vùng thiếu ASR trong phiên bản thử đầu.

## Ưu tiên phụ đề

Ở Linh Hồ, phân loại CUDA trên đúng mốc phụ đề cho nữ/nữ/nam. Mốc ASR cũ bị lệch và cắt câu thành nhiều mảnh. Ưu tiên ghép câu trước khi phân loại.

## Hồi quy Liễu Khê

Đối chứng 03:39 cho thấy bỏ gợi ý Liuxi thì mô hình dùng Liễu Khê, bổ sung nghĩa vị giác thì sửa nhạt thành chát.

## Hồi quy đoạn thím mắng Nhị Cẩu Tử

Ở 05:06, ba khung OCR đúng nhưng điểm 0,929 bị ngưỡng 0,94 loại. ASR nghe sai âm đầu; hình và nhiều lượt thoại xác nhận 婶娘.

## Rà nội dung Linh Hồ

Đối chiếu 233 dòng cho thấy sai ở mảnh đọc trùng, thành ngữ và mất thoại. Giữ dấu vết hiệu đính mẫu tách khỏi mã chạy cho mọi phim.

## Rà Cóc Vàng

Cóc Vàng cung cấp ca độc lập về đại từ chỉ tượng, chất độc chu sa, mẹ–con và giao tiếp với tượng. Chọn kiểm duyệt nội dung người dùng xem từ dữ liệu đã căn cảnh.

## Mô tả toàn bộ video

Tái dùng Qwen2.5-14B-Instruct chạy cục bộ trên CUDA qua llama.cpp. Chia transcript dài theo giới hạn đầu vào và tổng hợp theo thứ tự để các đoạn đầu, giữa và cuối đều góp dữ liệu. Dùng toàn bộ lời Việt nếu vừa ngữ cảnh. Với transcript dài, tạo ghi chú từ các phần Trung–Việt theo thời gian rồi tổng hợp; giới hạn đầu ra 500 từ.

## Chọn OCR và ASR sau khi rà hai đoạn phim

PP-OCRv6-small là ứng viên nhận dạng bổ sung cho cue khó. Giữ crop và bộ phát hiện PP-OCRv4 trong lượt thử để đo việc thay riêng trọng số đọc chữ. Khi phụ đề đã sai trên hình, kết hợp ASR và ngữ cảnh vẫn cần thiết. So sánh với [tài liệu PP-OCRv6](https://www.paddleocr.ai/latest/en/version3.x/algorithm/PP-OCRv6/PP-OCRv6.html).

Ưu tiên khảo sát FireRedVAD như một nguồn phát hiện đoạn thoại bổ sung cho Qwen3-ASR và ForcedAligner. Chạy thêm FireRedVAD/AED trên âm thanh gốc để đánh dấu vùng hát có ít lời nói, giữ lượt thoại có phụ đề hoặc bằng chứng âm thanh. FireRedVAD/AED phát hiện sự kiện khác nhiệm vụ FireRedASR2-AED nhận dạng chữ. FireRedPunc cung cấp dấu câu và mốc phân câu. Lượt thử chưa đủ để đổi mặc định cả bộ ASR. Xem [báo cáo FireRedASR2S](https://arxiv.org/abs/2603.10420) và [API FireRedVAD](https://github.com/FireRedTeam/FireRedVAD).

## Cải thiện toàn diện OCR, lọc tiếng hát/ASR và dịch ghép mệnh đề (2026-12-03)

- **Nguyên nhân gốc lỗi OCR cũ**: `subtitles.py` trước đây cắt sớm vùng đáy rồi thu nhỏ 1920→960 (mất một nửa độ phân giải nét chữ) và chạy trọng số PP-OCRv4 mobile (4,75 MB / 10,86 MB). Ngoài ra, `RapidOCR 1.4.4` bỏ qua `det_limit_side_len` khi `det_limit_type="max"`, khiến detector server 84 MB chạy ở 1920×1088 (~3,5 giây/khung). Với video dọc 1080×1920 (`coc-vang`), phụ đề đóng sẵn nằm ở vùng `y ∈ [0,62H, 0,72H]`, KHÔNG phải `>= 0,85H`.
- **Kiến trúc OCR 5 bước trên CPU**: Lấy mẫu 3 fps nguyên độ phân giải, phát hiện thay đổi vùng phụ đề bằng mặt nạ chữ sáng + viền tối (giảm số khung suy luận xuống ~25%, ~60–63 giây/clip 10 phút, nằm gọn trong cửa sổ BS-RoFormer ~102 giây). Phát hiện full-frame KHÔNG crop trước (`use_cls=False`, `det_limit_type="min", det_limit_side_len=32` + thu phóng giữ tỉ lệ cho detector, rồi crop từ ảnh gốc 1080p cho recognizer). Lọc tọa độ tâm theo hướng khung (`[0,80, 1,00]H` ngang, `[0,55, 0,96]H` dọc) trước khi đọc chữ bằng `PP-OCRv6_small_rec_onnx`, tự xác minh bằng `PP-OCRv5_server_det_onnx` + `PP-OCRv5_server_rec_onnx` khi điểm `< 0,96`, chuẩn hóa Phồn→Giản bằng OpenCC `t2s` và sửa `I/l→1` sát chữ số. Trên 45 khung chuẩn 322 ký tự, cả `v5-server` và `v4+v6-small` sau `t2s` + regex số đều đạt **0/322 lỗi (45/45 khớp tuyệt đối)**.
- **Lọc nhạc hát & chuyển dấu câu ASR→OCR**: So sánh RMS `backing.wav` so với `vocals.wav` trong từng lượt thoại không có phụ đề tách sạch 19/19 đoạn nhạc hát/rò nền ở Linh Hồ (`backing_db - vocal_db >= -5,5` và `vocal_db <= median - 7,5`) mà giữ nguyên 4/4 câu độc thoại thật không có phụ đề (0,01 giây CPU). `transfer_punctuation()` chiếu dấu phẩy/chấm/hỏi/cảm thán từ ASR sang `zh_punctuated` (giữ nguyên `zh` gốc cho hợp đồng liên tục), chặn tách từ 2 chữ (`这么/那么/...`) và đẩy dấu kết câu ra cuối thay vì chèn trước 1 ký tự cuối.
- **Dịch nhóm mệnh đề & Film Bible sạch**: Giữ Film Bible của Qwen2.5-14B ở dạng Trung–Anh thuần túy (loại bỏ gloss tiếng Việt để tránh nhiễm từ bịa như `cây cổ`, `han độc`, `núi Rắn Miệng`), bật rà soát đồng âm có ngữ cảnh ASR (`refine-v6`, sửa được lỗi đóng sẵn như `老将驴→老犟驴`, `4顿→四吨`, `相控→相抗`). Gộp 2–3 thẻ phụ đề liên tiếp cùng giới tính thành một lượt dịch ` | ` trên Hy-MT2 7B (`dialogue-v20`) rồi tách trả về đúng mốc gốc, loại bỏ hầu hết dấu `?` giả trên mệnh đề điều kiện bị ngắt thẻ mà giữ thời gian dịch ~78–84 giây/clip 10 phút. Không ép đại từ theo dòng bằng Qwen (`annotate_scene_turns`) vì thiếu nhận diện từng người nói cùng giới gây gán sai vai.

Profile thể loại cung cấp cách diễn đạt và thuật ngữ, hồ sơ từng phim vẫn quyết định thực thể và quan hệ. Dùng cặp bản dịch trên cùng nguồn và cùng ngữ cảnh. Ghi lỗi theo Accuracy, Terminology, Style và mức ảnh hưởng trong cảnh. [Freitag et al., TACL 2021](https://aclanthology.org/2021.tacl-1.87/).

## Dịch bằng LLM cloud (2026-12-08)

- **Benchmark** (`work/qa-cloud-mt`, 156 câu phút 15–20 Linh Hồ P2T1, chấm mù bằng cách tự đọc): local hiện tại (Hy-MT2 + Qwen2.5) 21,2 % câu lỗi vừa/nặng, khoảng 76 s chưa tính Qwen; `deepseek-v4.1-flash` gộp 40 câu, tắt suy luận 1,3 % / 29 s; `glm-5.3-flash` gộp câu 3,2 % / 42 s; DeepSeek từng câu theo cách cũ 10,3 % / 191 s. Khi để cloud tự làm cả Film Bible, DeepSeek 5,8 %, hơn nửa do đọc sai một tên (`蛛儿`), nên app tự ghép tên Hán-Việt.
- **Quyết định của người dùng**: chuyển toàn bộ dịch sang `deepseek-v4.1-flash`, tối đa 3 request đồng thời, cấu hình API trong GUI, tự nhận diện định dạng API, lưu SQLite sau khi kiểm tra API.
- **Giới hạn**: lời thoại và tên tệp đi qua proxy bên thứ ba; proxy thử nghiệm trả 403 cho Anthropic Messages, nên nhánh Anthropic chỉ được kiểm thử bằng server giả theo tài liệu API.
