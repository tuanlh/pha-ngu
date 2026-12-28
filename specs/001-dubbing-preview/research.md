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

## Quyết định phát hành v0.4.0 (2026-12-24)

| Quyết định phát hành | Lý do và bằng chứng |
| --- | --- |
| v0.4.0 cho thay đổi cấu hình dịch sang Antigravity CLI | Bắt đầu từ `origin/main` đã có PR #3. Tích hợp phần mã MSVC, T129–T134 trong một commit phát hành để phần lịch sử của ứng viên chỉ chứa tài liệu và mã công khai. Mốc đo riêng có thể nạp từ tệp ngoài Git qua `DUB_QA_BASELINE`. Xem mục v0.4.0 trong [QA](qa.md#phát-hành-v040). |
| Nghiệm thu bộ cài trên Windows runner | Runner kiểm SHA-256, cài ở profile dùng một lần, mở tới lời nhắc lần đầu với DLL x64 cạnh app và gỡ. Kịch bản GUI dùng CLI giả và video khung màu im lặng. Lượt này đo cài, mở và gỡ. Tải model, hạn mức thực và thời gian xử lý GPU cần phép đo riêng. Đường tải công khai trỏ trực tiếp tới GitHub Releases. |
| Áp dụng bảng màu Phá Ngữ cho cả hai lựa chọn giao diện Windows | Ảnh QA trên Windows nền sáng cho thấy chữ nhạt trên nút sáng trong hộp thoại tối. Cài cùng kiểu tùy chỉnh vào cả hai bảng màu của egui để lần nhận diện giao diện Windows sau khung đầu vẫn dùng đúng độ tương phản. Kiểm bằng chuyển chế độ trong unit test và chụp lại cả ba ảnh hộp thoại bị ảnh hưởng. [QA](qa.md#phát-hành-v040) |

## Sổ quyết định 2026-12-08 đến 2026-12-11

Kết quả chất lượng T129 được cập nhật ngày 2026-12-24 trong [rà độc lập](qa.md#rà-độc-lập-t129-2026-12-24). Lượt soát trực tiếp bác bỏ con số “0 lỗi nặng” của PoC và chỉ ra thời gian mỗi lượt Vision cũ gộp thời gian đợi luồng. Giữ mặc định Medium theo các ca vai vế đã đối chiếu. Thêm bảo vệ từ chỉ đơn vị ở cue OCR ổn định và chặn các trường hợp xác định được là làm nhẹ ý không thể sau lượt sửa. Bằng chứng gồm 32 câu dịch lại và 12.810 dòng ghép từ job cũ. Chưa có số đo Vision, quota hoặc thời gian toàn pipeline sau thay đổi. Chưa thử lại lịch Vision xen kẽ vì hai cặp đo trước chưa cho lợi ích và số đo cũ có lẫn thời gian đợi.

Lượt [chấm mù ba phim và đo lại T129](qa.md#t129--chấm-mù-ba-phim-và-đo-lại-trên-i5-14600kf--rtx-5060-ti) ghi nhận Medium 15/19 đạt, Low 16/19 đạt, các điểm còn lại ở mức nhẹ. Giữ lựa chọn mặc định vì mẫu chủ ý chọn ca rủi ro, cố định chữ nguồn và không có Vision hoặc ngân sách đọc. Đo lại job với OCR chồng trong tách giảm tổng 1.048,361→590,038 giây, còn thời lượng dịch gần như bằng PoC. Thử OCR riêng trên 180 giây, 4 worker nhanh hơn 8 và 12 với cùng 72 cue. Giữ 8 ở mặc định tới khi đo trên nhiều dạng nội dung hoặc thấy OCR lại nằm trên đường tới hạn. Chưa đo thay batch ASR, batch tách thoại cô lập, NVENC phụ đề Việt và lịch Vision xen kẽ.

Phát hiện bản PoC lẫn bản chạy mới cắt cùng câu cuối 11:59,667. Đã thử chia lại chỗ đọc cho hai WAV ở mép cuối, giữ thời lượng MP4 và trần 1,6×. Xuất kiểm chứng câu cuối dời 174 ms, cờ cắt giảm từ một về không. Không chọn nhánh kéo dài phim hoặc tăng trần tốc độ, vì có thể giữ nguyên hình và đọc đủ lời ở mẫu này với phần thời gian ngay trước mốc.

T130 — Lượt đo trên Linh Hồ cho thấy sinh token chiếm phần lớn thời gian ASR. Giữ thay đổi gom đoạn theo độ dài trong cửa sổ bốn lô và trả kết quả theo thứ tự gốc. Mẫu 12 phút giảm trung bình 37,05→27,46 giây trong worker, giữ nguyên đầu ra 296 dòng. Thử xen kẽ phần nhận dạng và căn mốc trên cùng model đã nạp sau khi cặp đo worker của Cóc Vàng bị nhiễu theo tải máy. Giữ batch 16, giới hạn sinh, dtype và backend hiện tại. Chưa thử đổi model, cài thêm backend hoặc chạy nhiều worker CUDA. [Bằng chứng](qa.md#t130--cô-lập-và-tối-ưu-thời-gian-asr).

Bảng này là chỉ mục: mỗi dòng trỏ tới nơi ghi chi tiết (làm gì, vì sao, số đo, hướng bị loại). Luồng làm việc mới đọc bảng này trước khi đề xuất lại một hướng đã thử. Quyết định mới hoặc thử nghiệm mới ghi vào đây (và vào `plan.md` nếu đổi thiết kế) trong cùng thay đổi, bằng chứng đo ghi ở `qa.md`.

| Quyết định | Trạng thái | Chi tiết |
|---|---|---|
| Đồ thị Graphify AST và Git post-commit cục bộ | Cài riêng cho repo Windows | [Graphify cục bộ cho repo Windows](#graphify-cục-bộ-cho-repo-windows) |
| T135: Rút ngữ cảnh hậu kiểm và tái dùng chính sách AGY khi phiên xác nhận cùng ID | Ứng viên giữ tắt mặc định. Clip 155 câu giảm 29,45% input mới, nhưng 81,369 giây vượt ngưỡng 72,757 giây | [T135](#t135--ứng-viên-rút-ngữ-cảnh-review-và-fix-agy), QA T135 |
| T135: Goal, Skills, TSV và Swarm cô lập | B Goal hoàn tất nhưng tăng 97,63% CLI so A; Swarm native chạm giới hạn. Một dịch giả gọn có 50.902 token trên một lượt và hai lỗi vừa. Giữ cổng áp dụng. | [QA clip Shipper](qa.md#agy-goal-định-dạng-gọn-và-swarm-trên-shipper) |
| T136: Sửa thẻ OCR chớp, nối nghĩa qua thẻ kề và xuất lại giữ giới hạn âm thanh | Export 236,440 giây, 0 cắt, 0 vượt cứng, giải mã toàn phần đạt. Còn chờ nghiệm thu nội dung toàn Phần 01 | [T136](#t136--quyết-định-xử-lý-export-và-nguồn-phần-01), QA T136 |
| Dịch, mô tả và đánh giá tên tệp trên cloud `deepseek-v4.1-flash`, tối đa 3 request cùng lúc (giới hạn của khóa thử lúc đó; 2026-12-11 Tuan cho biết mỗi khóa nay cho tới 500, nên 2026-12-12 giới hạn nâng lên 500 ở cả Python và Rust (giao diện cho nhập tới 500), mặc định đổi thành 8 ở cả hai phía, và giá trị đã lưu trong cài đặt app của Tuan đổi từ 3 lên 500, có sao lưu `work/pha-ngu.sqlite3.bak-20261212-maxconc`; số request thực tế vẫn do kế hoạch chia nhóm quyết định, tối đa khoảng 6 mỗi phim) | Tuan chọn 2026-12-08 | mục "Dịch bằng LLM cloud" ở trên, `qa.md` T065 |
| Mức suy nghĩ `low` cho dịch, soát và sửa; Film Bible không suy nghĩ | Tuan chọn 2026-12-08 | "Mức suy nghĩ" dưới đây |
| Dịch tuần tự, mỗi khối thấy toàn bộ lịch sử trước đó | Mặc định | "Dịch tuần tự có lịch sử" dưới đây, `qa.md` T068 |
| Lô khoảng 80 dòng | Mặc định | "Cỡ lô" dưới đây, `qa.md` T066 |
| Lô 50 dòng | **Loại** 2026-12-11 | "Cỡ lô" dưới đây |
| Lượt dịch chính không suy nghĩ (chỉ soát dùng `low`) | **Loại** | "Mức suy nghĩ" dưới đây |
| Chia phim thành các phần 10 phút dịch song song (`DUB_CLOUD_PART_MINUTES`) | **Loại** (mã còn, tắt mặc định) | "Dịch song song phần 10 phút" dưới đây |
| Tách đôi khối khi request bị cắt vì hết token (`DUB_CLOUD_SPLIT_CUT`) | Mặc định bật | "Request bị cắt" dưới đây, `plan.md` |
| Chia song song theo khối cân bằng | **Đã duyệt, bật mặc định 2026-12-12** (T081); **mở rộng cho mọi độ dài phim từ 2026-12-13** (T085b/E6, trần 800 dòng) | "Chia song song theo khối cân bằng" và "8. Kết quả E6" dưới đây |
| Cho nhóm dịch bắt đầu khi các khối Vision liên quan đã trả nhãn | Thử sau cờ, giữ mặc định | [Thử lịch Vision và dịch xen kẽ](#thử-lịch-vision-và-dịch-xen-kẽ) |
| Một tên riêng chỉ một cách viết trong cả phim: một lượt cloud (`deepseek-v4.1-flash`, suy nghĩ `low`) chốt nhóm tên chỉ khác một chữ từ số dòng OCR và ASR, câu ngữ cảnh, Film Bible và tên đã chốt ở series (chỉ để tham khảo, tên Tuan sửa luôn thắng) | Tuan chọn 2026-12-11 (T082) | "Chốt tên riêng một cách viết" dưới đây, `qa.md` T082 |
| Kho series khóa tên của phim chạy trước | **Loại** (Tuan 2026-12-11) | "Chốt tên riêng một cách viết" dưới đây |
| Chọn lại tên theo cả series rồi sửa lại các phim đã xuất | **Loại** (Tuan 2026-12-11: không hợp lý khi phải sửa phim cũ) | "Chốt tên riêng một cách viết" dưới đây |
| Xưng hô theo bậc: xếp ai trên ai trước rồi viết cả hai chiều, từ tự xưng khiêm cho người dưới, hậu kiểm bắt ngược vai vế | Làm theo yêu cầu Tuan 2026-12-11 (T083) | "Xưng hô ngược vai vế" dưới đây, `qa.md` T083 |
| Trần luồng cloud 8 → 500 mỗi key (backend và giao diện), mặc định giao diện 3 → 8 | Tuan chọn 2026-12-11 (T084) | "Trần số request đồng thời" dưới đây |
| Quy tắc prompt "chọn người nói theo nội dung" (người vừa được nhờ việc khác với người nêu nhu cầu của mình) cho lượt dịch và lượt soát | **Loại** 2026-12-12 (không sửa được ca đo) | "Nhãn người nói sai" dưới đây |
| E5: dùng giọng nói để kiểm nhãn người nói. Gán tên người nói theo cụm giọng toàn phim | **Loại** 2026-12-12 (cụm gộp nhiều người, ca 22496 không bị bắt) | "E5: giọng nói và nhãn người nói" dưới đây, `qa.md` E5 |
| E5/T091: gợi ý "đổi giọng" trong lượt soát (`DUB_CLOUD_VOICE_HINTS`, CAM++ theo dòng) | **Giữ tắt** 2026-12-12: chỉ tách được 1–3 trong 17 cặp sai, không sửa được ca Hồ đường chủ; không tách nhầm | "T091" dưới đây, `qa.md` T091 |
| T092: mã giọng `[voice X]` trên từng dòng (`DUB_CLOUD_VOICE_IDS`) | **Giữ tắt** 2026-12-13: sửa được ca Hồ đường chủ (0/10 thành 20/20) nhưng trên phim thứ hai **chưa chứng minh được lợi ích** (25 cặp hai kiểu trái nhau: 14 so với 11, p = 0,69). Thử thêm một mô hình giọng khác (wespeaker): **chưa thấy bản dịch đúng hơn**, trên 22496 để trống người nói nhiều hơn (94–95 dòng); mô hình nhúng khác nữa chưa thử. **Tuan quyết 2026-12-13: dừng hướng nhận giọng**, không thử ERes2NetV2, không đóng gói; chuyển sang hướng thêm khung hình. Quy tắc prompt, sửa Bible, suy nghĩ `high`, glm: **Loại** | "T092" dưới đây, `qa.md` T092 |
| Nhật ký mọi request cloud `work/cloud-requests.jsonl` | Đã làm (T079) | `plan.md`, `qa.md` T079 |
| Phim trên 60 phút dịch theo phần 30 phút, phần cuối dưới 30 phút gộp vào phần trước | Đã làm (T073); **thay bằng nhóm khối từ 2026-12-13** (T085b/E6, `DUB_CLOUD_LONG_SEGMENTS=1` bật lại cách cũ) | `plan.md`, `qa.md` T073 |
| Một giọng đọc duy nhất, mặc định Hải Đăng; đổi giọng sau khi xuất | Tuan chọn 2026-12-11 | `tts-voice.md`, `qa.md` T076 |
| Trộn 3 stem thích ứng, M&E ba dải, master -16 LUFS | Đã làm (T074) | `mix.md`, `qa.md` T074 |
| Khóa cứng việc dọn file trung gian của job đã xong | Đã làm (T075), chỉ chủ dự án đổi được | `plan.md`, `qa.md` T075 |
| Tự chạy tiếp job báo lỗi, không bao giờ chạy tiếp job người dùng đã dừng | Đã làm (T078) | `plan.md`, `qa.md` T078 |
| Phát hành bằng bộ cài mỏng, dữ liệu ở `%LOCALAPPDATA%\PhaNgu`, ký mã và tự cập nhật để sau | Tuan chọn 2026-12-09 (T071) | `de-xuat-dong-goi.md`, `qa.md` T071 |
| Hậu kiểm T071 qua VNC | Chọn bộ cài đã phát hành từ tag `v0.3.1` làm mốc vì bộ `0.1.0` trên máy đã cũ. Dùng snapshot `clean` do Tuan tạo và VNC chạy nền. Win11 Tiny dùng Microsoft Basic Display Adapter nên lượt này kiểm cài đặt, khởi động, phụ thuộc và thông báo thiếu GPU; nghiệm thu CUDA và hiệu năng NVIDIA cần máy có GPU thật. | `qa.md`, mục “Hậu kiểm T071 trên VMware” |
| Sửa thiếu MSVC runtime ở bộ cài | Bộ cài phát hành giải nén trong 15,013 giây nhưng Windows sạch báo thiếu `VCRUNTIME140.dll` trước khi chạy mã ứng dụng. Dùng bản x64 `vcruntime140.dll` từ thư mục Redist của Visual Studio cạnh hai executable Phá Ngữ trong payload. Cách này giữ cài theo tài khoản hiện tại và không cài runtime dùng chung vào Windows. | `release/build.ps1`, [hướng dẫn Microsoft](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files), `qa.md` |
| Tích hợp bản sửa MSVC vào main | Dựng từ snapshot HEAD với patch đã kiểm trên VMware để bin đóng gói khớp phạm vi commit. Rust và đóng gói mất 224,735 giây trên host, chưa kiểm lại bộ cài mới trong VMware. | `qa.md`, mục tích hợp T071 |
| Ngân sách âm tiết mặc định bật; tên Latin chỉ ở profile hiện đại; MetricX loại | Tuan chọn 2026-12-09 (T069) | `de-xuat-cai-tien.md`, `qa.md` T069 |
| Film Bible tiếp tục dựng bằng `deepseek-v4.1-flash` (chưa có API V4 Pro); giữ nếu bộ chấm Bible đạt | **Đã đo E1** (18 Bible, không đảo cấp bậc chính; khuyến nghị giữ Flash, chờ Tuan chốt tiêu chí) (T086) | mục "5. Kết quả E1" dưới đây, `qa.md` T086 |
| Phim trên 60 phút dịch theo nhóm khối thay cho phần 30 phút, kèm trần ngữ cảnh mỗi nhóm | **Đã làm, mặc định từ 2026-12-13** (Tuan chọn "Bật cả hai" sau E6; trần 800 dòng; `DUB_CLOUD_LONG_SEGMENTS=1` bật lại phần 30 phút) (T085b) | "8. Kết quả E6" dưới đây |
| Luật bổ sung cho lượt soát (`DUB_CLOUD_REVIEW_RULES`) | **Đã làm, mặc định bật từ 2026-12-13** (Tuan chọn "Bật cả hai"; PROMPT v17; thời gian thêm không phân biệt được với 0, xem `qa.md` T087) (T087) | "7. Kết quả E2b" dưới đây |
| T093: gửi khung hình video lên model cloud để xác định người nói (`DUB_CLOUD_VISION`, `VISION_VERSION` v2, `DUB_CLOUD_VISION_REASONING`) | **Đã duyệt, bật mặc định từ 2026-12-14** (`DUB_CLOUD_VISION=1` khi có video nguồn, `DUB_CLOUD_VISION=0` để tắt; `DUB_CLOUD_VISION_REASONING=none` mặc định): `none` đạt `vision_cut = 0` ở cả 8 lượt, gắn thẻ 91,2–98,6 %, nhanh hơn hoặc ngang `base` trên 3/4 phim, chi phí USD giảm ~40–65 % so với `low`; cặp nghe `22496` `34/6/0` cả 2 lượt `p = 0,0078`, `17992` `33/3/1` và `30/4/3` `p = 0,0156`, `X(25)` `23/1/1` và `20/3/2`; đọc mù 44 câu `xưng hô` `v2 (low)` vs `none`: `v2+ = 13`, `none+ = 10`, `= 21`, điểm phạt **`67` vs `68`** — chất lượng ngang nhau | "Khung hình video cho người nói" dưới đây, `qa.md` T093 |
| T094: bỏ chức năng dùng tên tệp video làm ngữ cảnh dịch (`use_filename_context`, `check-title`, `DUB_SOURCE_TITLE`) | **Đã làm 2026-12-14 (Tuan yêu cầu)**; bỏ hộp tích GUI, bỏ bước LLM đánh giá tên tệp khi chọn video và không đưa tên tệp vào `build_bible`; giữ `DUB_SERIES_TITLE` cho kho tên riêng theo bộ phim | `tasks.md` T094, `qa.md` T094 |
| T095: cải thiện UX giao diện tiến trình và kết quả (trần 99% khi đang chạy, spinner động ở `Đang thuyết minh`, tích xanh lớn ở `Video đã sẵn sàng`) | **Đã làm 2026-12-14 (Tuan yêu cầu)**; `stage_progress` (`src/lib.rs`) và `process_progress` (`src/ui/mod.rs`) kẹp tối đa `0.99` (`99%`) khi đang chạy (chỉ lên `1.0` khi `Status::Complete` chuyển sang trang Kết quả); `draw_loading_spinner` (vòng quay hổ phách 60 fps, căn giữa theo chiều dọc dòng tiêu đề 43px, chỉ chạy khi `self.working`) và `draw_success_check` (tròn xanh `#28C76F` + hào quang + dấu tích trắng) trong `src/ui/theme.rs` | `tasks.md` T095, `qa.md` T095 |
| T096: xử lý toàn diện các lỗi dịch thuật phát hiện trên job `00000000000001797244088334504600-23792` (lọc thẻ OCR chuyển cảnh 1 khung, giữ nickname khi tên chuẩn có chức danh, sửa chính tả `ất→ắt` & từ Hán-Việt gượng ở `finish_line`, chặn gộp số nhiều và tự xưng chức danh trong độc thoại, siết prompt Bible/dịch/soát/`[seen]`, bổ sung từ vựng/cặp đồng âm vào `co-trang`/`tien-hiep`) | **Đã làm 2026-12-15 (Tuan yêu cầu)**; `BIBLE_VERSION = cloud-bible-v9`, `PROMPT_VERSION = cloud-dialogue-v18` (giữ `co-trang@2` cho tương thích test); không patch tay file kết quả trong `work/` | mục "T096" dưới đây, `tasks.md` T096, `qa.md` T096 |
| T097: sửa lỗi nặng đảo vai vế ở câu đáp vâng lệnh (`是`/`遵命`) và ràng buộc cứng không bỏ qua lỗi nặng trong `AGENTS.md` | **Đã làm 2026-12-15 (Tuan yêu cầu)**; `PROMPT_VERSION = cloud-dialogue-v19`; `sanitize_seen` + `compliance_inversion_notes` (`cloud_translate.py`) và `compliance_role_reversed` (`postcheck_rules.py`); xuất lại `Tập 498-546` (`_thuyetminh_v2.mp4`) và chạy + soát `Tập 547-576` (`_thuyetminh.mp4`) | mục "T097" dưới đây, `tasks.md` T097, `qa.md` T097 |
| T098: lưu thời gian thực hiện từng stage (`stage_elapsed_ms`) vào `Job` và SQLite (`user_version = 3`) + thử nghiệm lại cỡ lô 25 dòng vs 80 dòng | **Đã làm 2026-12-15 (Tuan yêu cầu)**; thêm `stage_elapsed_ms` vào `src/lib.rs` và cột `stage_elapsed_ms TEXT` vào `src/store.rs` (tự backfill từ `health.log` khi mở job cũ); **loại cỡ lô 25 dòng** (chậm hơn +30%, tốn +97% output token, trôi xưng hô `ta`/`tôi` và `bà`/`ngài` giữa các nhóm), giữ mặc định 80 dòng | mục "T098" dưới đây, `tasks.md` T098, `qa.md` T098 |
| T099: hỗ trợ đọc tệp WAVE chuẩn `RF64` (>4 GB) trong `src/mix.rs` (`open_wave` cho `kweighted_energy`) | **Đã làm 2026-12-15**; thay `hound::WavReader::open` bằng `open_wave` đọc cả `RIFF` và `RF64` (`ds64` 64-bit `data_size`, `WAVE_FORMAT_EXTENSIBLE`, 16/24/32-bit PCM & 32-bit float, seek 64-bit) cho phim dài nhiều giờ có stem > 4 GB | `tasks.md` T099, `qa.md` T099 |
| T100: tối ưu Export đa nhân song song (`plan_chunks`, `chunk_premix_graph`, `Reporter::run_parallel`) và cập nhật `%` theo `out_time_us` (`Reporter::run_ranged`) | **Đã làm 2026-12-15 (Tuan chọn Phương án 2)**; chạy `stems_graph` 1 lần song song tối đa 8 nhân với preroll 2 s cắt bằng `atrim` thành `mix-chunk-XX.f32`, rồi `chunks_measure_graph` + `chunks_master_graph`; **loại** chạy lại `stems_graph` 2–3 lần đơn luồng, gộp chunk thành 1 tệp `f32le` trùng lặp 10 GB, và giao thức `concat:` Windows | mục "T100" dưới đây, `tasks.md` T100, `qa.md` T100 |
| T101: tối ưu nốt 4 nút thắt Export (song song `kweighted_energy`, đọc thẳng WAV 48 kHz mono khi `tempo=1`, xuất kép `[vo_out]`, `.m4a` + `4× alimiter` song song + 1 lần remux, và kiểm tra gói toàn phim + 3 cửa sổ CUDA) | **Đã làm 2026-12-15 (Tuan duyệt)**; bỏ `chunks_master_graph` thay bằng `chunk_limit_graph` (preroll 0,5 s `-sseof -0.5`) + `chunks_aac_concat_graph` ra `.m4a`, remux video đúng 1 lần; kiểm tra gói `-c copy` toàn phim + 3 cửa sổ 15 s CUDA (`DUB_FULL_DECODE_CHECK` ép giải mã toàn bộ nếu cần); hạ `Export` phim 7h28m từ **61m38s** xuống **34m16s** | mục "T101" dưới đây, `tasks.md` T101, `qa.md` T101 |
| T102: nén AAC 224k song song 8 nhân + ghép khung ADTS (`CHUNK_ALIGN_SECONDS = 16`, `chunk_limit_aac_graph`, `stitch_adts_chunks`, `-bsf:a aac_adtstoasc`) | **Đã làm 2026-12-15 (Tuan chọn Hướng 1)**; căn mốc chia đoạn theo bội 16 s (`750 × 1024` mẫu), gọt chính xác 1 khung priming + 2 khung preroll + khung đuôi ADTS; phần `alimiter + aac` 2 lượt giảm từ **1.370,6 s** (22m51s) xuống **510,7 s** (8m31s, **2,7×**), chất lượng `-15,7 LUFS` / `-1,7 dBTP` giữ nguyên | mục "T102" dưới đây, `tasks.md` T102, `qa.md` T102 |
| T103: OCR CPU đa luồng + sửa ngắt oan stall 120s (`DUB_OCR_WORKERS`, `DUB_OCR_STALL_SECONDS`) và quy tắc 2 lớp `Vu sư / Vu y / Đại Vu` + chặn đồng âm ASR đơn âm tiết (`BIBLE_VERSION` v10, `PROMPT_VERSION` v20) | **Đã làm 2026-12-16 (Tuan duyệt)**; `subtitles.py` thêm pool engine theo luồng (`_ocr_workers`, `_infer_keyframe`, `SubtitleStyle` lock, xả tuần tự theo đúng chỉ số khung và báo heartbeat mỗi khung), `worker.py` nâng stall mặc định lên `300 s`; `co-trang.json` (giữ `@2`), `cloud_translate.py`, `postcheck_rules.py` cấm `'thầy mo'` và tách 2 lớp `Vu sư / Vu y / Đại Vu`; **chưa chạy lại** cloud dịch / xuất cả phim 7h28m | mục "T103" dưới đây, `tasks.md` T103, `qa.md` T103 |
| T104: chống phập phồng nhạc nền M&E (`ME_GAP_MERGE_FRAMES=3,0s`, `ME_ATTACK_FRAMES=200ms`, `ME_RELEASE_FRAMES=1,2s`, hạ dải giữa `0..7,5 dB`, dải trầm/cao `0..1,875 dB`) | **Đã làm 2026-12-16 (Tuan yêu cầu)**; sửa `src/mix.rs` & `src/media.rs`; đo trên `Linh Hồ Tập 577-606`: `music_spans` `101→53`, `music_cut_mid_db` trung vị `18,38→7,36 dB` (tối đa `7,5 dB`), `-14,3 LUFS / -1,5 dBTP` | mục "T104–T106" dưới đây, `mix.md`, `tasks.md` T104, `qa.md` T104 |
| T105: tối ưu tốc độ GPU VieNeu TTS (`DEFAULT_BATCH_SIZE=16`, `SUPER_BATCH_FACTOR=4`, `journal.save()` mỗi super-batch + ghi WAV chồng lấp I/O 1 luồng) | **Đã làm 2026-12-16 (Tuan yêu cầu)**; sửa `backend/tts.py`, thêm `backend/test_tts.py`; benchmark 128 câu thật: `bs=8` `18,11 s` (`7,07 câu/s`) → `bs=16` `7,39 s` (`17,32 câu/s`, **2,45×**) | mục "T104–T106" dưới đây, `tasks.md` T105, `qa.md` T105 |
| T106: bỏ bước `Describe` (giữ tương thích ngược `#[serde(alias = "Describe")]` và `Job.description`) | **Đã làm 2026-12-16 (Tuan yêu cầu)**; sửa `src/lib.rs`, `src/media.rs`, `src/bin/qa.rs`, `src/ui/mod.rs`, `backend/worker.py` | mục "T104–T106" dưới đây, `tasks.md` T106, `qa.md` T106 |
| T107: cải thiện UX cấu hình Cloud API, chọn giọng trực tiếp và thanh Menu Bar (`File`, `Help`) | **Đã làm 2026-12-16 (Tuan yêu cầu)**; tự mở hộp thoại Cloud API kèm ghi chú bắt buộc + giải thích lý do không dùng model nhỏ local khi chưa cấu hình hoặc lỗi/hết quota (và tự chạy tiếp sau khi lưu API hợp lệ); cho phép bấm trực tiếp tên giọng đọc ở màn hình đầu; dời Cài đặt lên Menu Bar `File` / `Help` | mục "T107" dưới đây, `tasks.md` T107, `qa.md` T107 |
| Kiến trúc Project (1 Project = 1 Bộ phim, Film Bible v2, Hồ sơ & Sơ đồ Nhân vật, Ảnh chân dung cho Vision) | **Đã triển khai & kiểm chứng 2026-12-18** (SQLite `user_version = 4`, `src/project.rs`, `backend/project_bible.py`, `src/ui/{graph,project_views}.rs`; kiểm chứng thực tế trên cùng Project `Linh Hồ Tiên Duyên - QA` qua Đoạn 01 (`542/594` Vision), Đoạn 02 (`622/680` Vision), Đoạn 03 (`642/665` Vision), nhảy cóc `[Phần 2] Tập 388-417` (`574/576` Vision, MP4 `482,8 MB`) và `[Phần 2] Tập 418-447` (`570/579` Vision, MP4 `443,8 MB` qua kiểm tra CUDA): tích lũy `48` nhân vật, `40` cặp xưng hô 2 chiều, `200` thuật ngữ, `44` sửa OCR, `0` lỗi Pinyin/bỏ phủ định). **Soát ảnh chân dung tự động**: phát hiện `_extract_portraits` lấy khung `h` đầu tiên dễ dính khung quay phản ứng sai người (`Lý Bán Tiên`), khung tối/khe cửa (`Tiểu Nga Tử`), hoặc khung 2 người bị crop giữa (`Hoàng Lão Gia`, `Hồ Lão Ma`); đã nâng cấp `_score_portrait_candidate` (ưu tiên chuỗi thoại liên tiếp `>= 2` câu + câu thoại dài + độ sáng/tương phản vùng mặt) và thêm Lightbox phóng to khung gốc 16:9 kèm nút gỡ ảnh sai trong `pha-ngu` | `de-xuat-project-bible.md`, `src/project.rs`, `backend/project_bible.py` |
| Dọn file tạm nhóm 2A sau khi hoàn thành & đưa stem nhóm 2B ra `%TEMP%` tự tạo lại khi thiếu | **Đã làm 2026-12-18 (Tuan duyệt)**: mở khóa `cleanup::LOCKED = false` trong `src/cleanup.rs` để tự động dọn nhóm 2A (`original.wav`, `asr-input.wav`, `narration.pcm`, `env-*.pcm`, `mix-chunk-*`, `vo-chunk-*`, `mix-aac-*`, `mix-master-*`, `voice-*`, `vision-frames`, `*.tmp`; ~1,63 GB/tập 30p) ngay khi xuất xong bản đầy đủ; **giữ nguyên toàn bộ nhóm 1** (~0,9 MB JSON + log để debug); dời `backing.wav` + `vocals.wav` sang `%TEMP%\pha-ngu\stems\<job_id>\` (`cleanup::stem_cache_dir`, hỗ trợ `DUB_STEM_CACHE_DIR` khi test) và thêm `Runtime::ensure_stems` trong `src/media.rs` tự tách nhạc lại từ video nguồn nếu người dùng dọn thư mục Temp rồi bấm *Đổi giọng đọc* | `src/cleanup.rs`, `src/media.rs`, `src/lib.rs` |
| T108: chặn lỗi đảo vai/xưng hô từ Vision cast thiếu nhân vật, nhãn `[seen]` mâu thuẫn chữ Hán, cặp xưng hô bất đối xứng và sót `ta` ở vai `vãn bối` (`BIBLE_VERSION` v11, `PROMPT_VERSION` v21) | **Đã làm 2026-12-19 (Tuan duyệt sau khi soát job `00000000000001797594950981872000-23996`)**: `vision_speakers.cast()` thêm nhân vật chỉ có trong `relationships` và ẩn tên bị `homophone_fixes` thay thế (đã chặn `wrong != right`); `refine._prune_unattested_bible()` gộp metadata nhân vật trùng theo `homophone_fixes`; `cloud_translate.fix_asymmetric_pairs()` đổi `hiền đệ → ngươi` khi chiều ngược lại là `vãn bối`/`tiền bối` (hoặc bậc dưới tương ứng); `sanitize_seen()` mở rộng thêm 4 luật tất định (`多谢/感谢…`, `朕/寡人` gồm cả `quả nhân`, `臣/微臣/老臣` loại `臣妾`, `老前辈/前辈` gắn `Elder>?`); `address_notes()` bắt `臣 → vãn bối/tại hạ`, `老夫` mất `'lão phu'` và `vãn bối/tiền bối` dùng sót/trộn `ta`/`tôi` (`v22`). **Đã chạy lại** cloud dịch `v21` trên tập `667-696` (`work/qa-t108-retest/`, `7m53s`, xóa sạch 4 lỗi nặng #148/#175/#233–237/#401, `hiền đệ` = `0`); chưa chạy lại sau bản vá `v22`, chưa xuất lại MP4 | `tasks.md` T108, `qa.md` T108 |
| T109 — Nối lại bằng chứng OCR và âm nền cho ASR sau khi dời stem | Đã tìm thấy OCR của job mới nhất trong thư mục stem, 591 cue nhưng 0/596 dòng dùng phụ đề. Tách đường dẫn đầu ra phụ đề, truyền stem cho bộ lọc và bổ sung kiểm tra phủ định/xưng hô theo câu nguồn. | [Quyết định T109](#t109--đưa-phụ-đề-và-âm-nền-về-đúng-stage), `qa.md` T109 |
| T110 — Soát chéo phụ đề của tập 697–746 và bảo vệ cách viết trên hình | Sửa tự động ghi đè tước hiệu đã được xác nhận, thử lại thẻ ngắn gặp ASR mâu thuẫn, lọc trường hợp bài hát được ASR gộp thành ít dòng dài. | [Quyết định T110](#t110--bảo-vệ-phụ-đề-đã-đối-chiếu-khi-soát-lại-tập-697746), `qa.md` T110 |
| T111 — Đưa ảnh và tên nhân vật đã xác nhận tới Vision | Tuan xác nhận người cầm rìu là Hạ Minh Viễn. Ưu tiên ảnh xác nhận, giữ tên trong danh sách ứng viên và gửi ảnh kèm nhãn văn bản. | [Quyết định T111](#t111--ảnh-tham-chiếu-có-tên-đã-xác-nhận), `qa.md` T111 |
| T112 — Lời thoại đã xác nhận có mốc thời gian | Đưa xác nhận người nói, người nghe, cặp xưng hô và câu Việt vào lần dịch lại ngay từ worker. | `plan.md` T112, `qa.md` T112 |
| T113 — Dựng Film Bible từ lời thoại và phụ đề nguồn | Tái dùng dữ liệu theo mốc đã kiểm, quét những khoảng còn thiếu và tổng hợp cầu nối theo thứ tự phim. | `plan.md` T113, `qa.md` T113 |
| T120 — Xuất phụ đề tiếng Việt | Tuan chốt phạm vi là che chữ Trung dính trên hình và ghi chữ Việt vào MP4. Đã đo phương án NVENC trên fixture 1080p30. | [Nghiên cứu T120](#t120--xuất-phụ-đề-tiếng-việt), `qa.md` T120 |
| T127 — Thư viện Project và luồng thuyết minh theo tập | Chọn lưới ảnh bìa, xóa logic và nền kính với điều hướng Project xuyên suốt. | [Quyết định T127](#t127--rà-giao-diện-và-chọn-thiết-kế), [QA](qa.md#t127--thư-viện-project-và-giao-diện-thuyết-minh) |
| T128 — Sửa thao tác Project và kiểm thử nhanh | Đã kiểm qua Rust, UI Automation và verifier độc lập. | [Quyết định T128](#t128--tách-bản-nháp-và-bổ-sung-đường-kiểm-thử-nhanh), [QA](qa.md#t128--sửa-luồng-cài-đặt-lịch-sử-phát-và-xóa-project) |
| Sau T128 — Giữ bản nháp Bible, phục hồi job lẻ cũ, gắn lỗi đổi giọng & một lượt kiểm cloud | Đã triển khai trên mốc `723c4c3`, giữ nguyên thay đổi ngoài phạm vi; 99/99 test Rust, Clippy `-D warnings` và release build đạt. | [Sửa lỗi GUI sau T128](#sửa-lỗi-gui-sau-t128), [QA](qa.md#sửa-lỗi-gui-sau-t128) |
| Hậu kiểm tập 797–826 | Giữ bằng chứng từ các lượt liền kề để bắt câu hỏi mất tình thái, dùng giới tính nhân vật khi dựng cặp xưng hô và giữ biệt danh được giới thiệu. | [Tập 797–826](#hậu-kiểm-tập-797826) |
| Chuyển hẳn từ DeepSeek/Cloud HTTP API sang **Antigravity CLI (`agy`)** chính chủ (T129) | **Đã chốt & triển khai 2026-12-23 (Tuan duyệt)**. PoC 12 phút (`p2t1-12min.mp4`, 296 dòng) với `gemini-helium-medium` (`max_concurrent=2`, contact sheet 3×2) ghi nhận `34/34` lượt OK, `296/296` dòng có nhãn Vision, cache hit `66,1%`, quota 5h giảm khoảng 4 điểm phần trăm và quota tuần giảm khoảng 2 điểm. Lượt rà độc lập phát hiện lỗi nghĩa và lỗi ghép OCR còn sót. Medium giữ xưng hô thuộc hạ/tiền bối tốt hơn ở các đoạn đã đối chiếu và suy ra được nghĩa “kén” ở chỗ cả chữ trên hình lẫn ASR đều sai. Đối chứng `gemini-helium-low` giảm 52% thinking token, đồng thời mắc các lỗi như “năm giác quan” và “chúng ta” ở lượt thuộc hạ bẩm. Giữ mặc định Medium. Phiên `stream-json` cắt theo ngữ cảnh **200K token**. Tối ưu phần cứng bước đầu: `DUB_SEPARATOR_BATCH` tự tăng lên `4` trên GPU ≥14 GB, OCR CPU mặc định `min(8, max(2, cpu_count//2))`. | [Rà độc lập](qa.md#rà-độc-lập-t129-2026-12-24), `work/qa-agy-poc-20261223/poc-report.md`, `helium-low-vs-medium.md` |
| T131 — Đo hiệu năng QA | Đã chọn chốt đồng bộ tại Runtime và lưu riêng từng lượt. Xem [QA](qa.md#t131--đo-hiệu-năng-qa). |
| T132 — Đo AGY | Cắt hình cục bộ trong khi chờ Bible. Giữ thứ tự gọi Vision và dịch. Xem [phép đo](qa.md#t132--đo-sâu-agy). |
| T133 — Cài đặt và khôi phục AGY | Dùng quy trình CLI chính thức cho Windows, đăng nhập qua trình duyệt Google. Phân loại riêng lỗi cài đặt, tài khoản, hạn mức và model. Dừng thử lại với lỗi cần người dùng xử lý. Không đọc kho thông tin đăng nhập, không cài hoặc đăng xuất ngầm, không dùng kết quả dò cũ để cho qua preflight. [Lệnh CLI](https://antigravity.google/docs/cli/reference/), [cài đặt và xác thực](https://antigravity.google/docs/install/?tab=cli). |
| Đo lại hiệu năng sau T133 | Đo từng luồng CPU và các pha khởi tạo worker. Voice 49,178 giây cô lập giảm còn 27,624 giây khi đặt lịch trên các lõi hiệu năng, toàn bộ WAV trùng. OMP/MKL 4 và batch 32 không đạt ngưỡng. Dùng nguyên bản dịch cũ vẫn chậm với lịch CPU mặc định. [Bằng chứng](qa.md#đo-lại-hiệu-năng-sau-t133). |

Hai lượt Separate mặc định có đuôi OCR quá ngưỡng trên host. Thử 4 worker dựa trên đối chứng T129 thì nạp nhanh hơn và có tiến triển nhiều hơn, vẫn quá ngưỡng 155,153 giây. Cùng 8 worker trên lớp lõi hiệu năng đạt 123,447 giây và giữ nguyên hash 295 cue. Giữ cấu hình OCR và model, thử chung chính sách ưu tiên lõi cho hai worker Separate và Voice. Chưa kết luận tốc độ trên CPU khác hay nguyên nhân ở từng luồng ONNX. [Kiểm Separate và OCR](qa.md#lượt-toàn-pipeline-a2-dừng-tại-ocr)

Ở Vision, phát lại thời lượng phục vụ quan sát được trên bốn hàng đợi cho A2/B4/B5/T133, giả định một yêu cầu lấy chỗ trống tiếp theo. Cho các khối nhỏ xếp theo thứ tự nguồn đổi 58,47→58,35, 58,98→57,51, 67,94→63,65 và 81,47→67,94 giây. Đây là ước lượng để chọn phép thử; độ trễ dịch vụ và thứ tự các phiên dùng lại có thể thay đổi khi chạy thật. So Vision và Translate theo thời gian tường vì phần xếp hàng bên ngoài semaphore đổi vị trí lấy mốc. Giữ cùng giới hạn bốn yêu cầu, cùng khung, prompt và review. Phương án xen kẽ Vision với dịch đã có quyết định riêng và chưa thử lại. [Mô phỏng](../../work/qa-t134-performance/vision-queue-replay.json)

Rà độc lập phát hiện Vision mức vừa gán lời giải thích một mệnh lệnh cho chính người bị cáo buộc bỏ trốn. V46 giữ bằng chứng vai từ câu ra lệnh và lời tuyên bố sẽ rời đi trước đó. Giữ nhãn mạnh, xác nhận tay và không suy quan hệ từ từ khóa bỏ trốn đơn lẻ. Phát lại 39.796 dòng có nhãn Vision trong 109 tệp cho đúng một chỉnh sửa, ở lượt B3. [Phát lại](../../work/qa-t134-performance/departure-replay.json)

Bỏ hàng đợi Vision chung sau đối chứng thực. Vision 63,807→64,944 giây trên cùng ảnh, Translate 187,048→180,427 giây do thời gian pha thoại biến động. Lượt đảo thứ tự B4 dừng do hạn mức sau 203,922 giây và không sinh đủ lời. Giữ lịch hiện tại và sửa phân loại thông báo quota quan sát được. Không quy tăng tốc cho ứng viên từ thời gian thoại hoặc số token cache. [QA](qa.md#ab-cô-lập-lịch-vision-trên-cùng-296-ảnh)

V47 xử lý hồi quy xưng hô của đại từ đứng riêng ở lượt đủ thời gian 440,360 giây. Lỗi xảy ra khi hai nhãn trước và tại đại từ đều mức vừa; thêm bằng chứng hai câu đáp liền nhau cùng nhãn mạnh trước khi sửa. Giữ trường hợp V45 trước đó và loại phương án sửa từ một nhãn vừa đơn lẻ. [Replay](../../work/qa-t134-performance/short-reply-replay.json)

### Mức suy nghĩ (2026-12-08, Tuan chọn `low`)

- **Đo**: Lưu Dân phút 12–22, 325 câu, đọc mù (`qa.md` T066). Câu lỗi: tắt 11,4 %, `low` 4,5 %, `medium` 4,1 %, `high` 3,2 %. Token ra: 16 nghìn / 37 nghìn / 52 nghìn / 62 nghìn. Một đoạn 30 phút: tắt 1,5–3 phút, `high` 7–16 phút.
- **Vì sao `low`**: lỗi giảm hơn hai lần so với tắt; `medium` và `high` chỉ bớt thêm 0,4–1,3 điểm phần trăm nhưng tốn thêm 40–70 % token ra và chậm hơn nhiều.
- **Đã loại**: tắt hẳn (nhanh nhưng lỗi gấp 2,5 lần); `medium` và `high`.
- **Phạm vi**: dịch, soát và sửa dòng dùng `low` (`DUB_CLOUD_REASONING` đổi được); Film Bible, mô tả video và `cloud-check` không suy nghĩ. Thử Film Bible có suy nghĩ ở T069: không bên nào rõ ràng hơn nên không đổi.
- **Proxy có nghe tham số này** (2026-12-11, thử một prompt 40 dòng): `none` 0 token suy nghĩ / 6,7 s, `low` 2,7 nghìn / 23,6 s, `medium` 3,5 nghìn / 30 s. Token suy nghĩ nằm trong `completion_tokens` (tính tiền) và trả riêng ở `reasoning_content`; app chỉ đọc `content` nên không lẫn vào bản dịch.
- **Lượt dịch chính không suy nghĩ, chỉ soát dùng `low`** (`DUB_CLOUD_MAIN_REASONING=none`, thử trên nhánh `claude/parallel-parts`): lỗi vẫn cao khoảng gấp đôi, nên bị loại; chỗ nhanh hơn không bù lại. Số 11,4 % so với 4,5 % ở trên là số đo đọc mù gốc; số "khoảng gấp đôi" của lượt này lấy từ ghi chú của luồng thử nghiệm, chưa ghi lại bảng thô trong repo.

### Dịch tuần tự có lịch sử (2026-12-09, `qa.md` T068)

- **Làm gì**: mỗi khối 80 dòng được gửi cùng nguyên văn và bản dịch của mọi khối trước (một luồng, `DUB_CLOUD_HISTORY=0` quay về cách cũ chia khối song song với ngữ cảnh 8 dòng).
- **Vì sao**: tên và xưng hô nhất quán toàn phim. Trên p2t1 tên 蛛儿 nhất quán Chu Nhi 20 lần (trước đó ba cách viết), một chỗ gán nhầm người nói được sửa vì thấy cả đoạn trước. Tốc độ ngang cách chia khối song song (khoảng 1 dòng mỗi giây). Cache trúng 40–76 % token vào (trước đó 10 %).
- **Đã loại**: dịch cả 825 dòng trong một request (server đóng kết nối sau 6 lần thử, mỗi lần 35–40 phút); chia khối song song với ngữ cảnh ngắn (tên viết khác nhau giữa các khối); giữ bản nháp trong lịch sử để trúng cache (mô hình thấy lại chính lỗi của nó làm tiền lệ).
- **Giới hạn**: lịch sử tăng theo độ dài phim, nên phim dài dùng `history_from` và dịch theo phần (T073, `plan.md`).

### Cỡ lô (80 dòng, loại 50 dòng)

- **T066** (Lưu Dân, đọc mù): 40 dòng 11,2 %, 60 dòng 8,0 %, 80 dòng 8,0 %, 120 dòng 10,4 %, 160 dòng 11,2 % câu lỗi. Chọn 80.
- **Thử lại 2026-12-11** (tập 298–327 và 201–237 của Tạo Hóa Linh Hồ, `DUB_CLOUD_BATCH_LINES=50` với `DUB_CLOUD_SPLIT_CUT=1`): chậm hơn, 826 s và 780 s so với khoảng 575–625 s ở 80 dòng (chậm hơn 15–35 %); 11–13 khối thay vì 7–9; token vào +45–70 %, token ra +8–38 %; request bị cắt vì hết token vẫn xảy ra ở khối 38 dòng (`max_tokens` 7.516 dùng hết cho suy nghĩ). Đọc mù: lượt 80 dòng `low` tổng điểm lỗi 10, lượt 50 dòng 24 (thêm lỗi xưng hô).
- **Quyết định**: giữ khoảng 80 dòng; không đề nghị 50.

### Request bị cắt vì suy nghĩ hết token (khảo sát 2026-12-11)

- **Số đo** (chạy có `DUB_CLOUD_TRACE` trên Linh Hồ tập 201–237, 9 khối): khoảng 85–90 % token ra (89 % trong lượt này) là suy nghĩ; phần trả lời thấy được chỉ khoảng 21 token mỗi dòng. Một khối 80 dòng tốn 5–11 nghìn token suy nghĩ, tức 50–75 giây ở khoảng 160 token/giây.
- **`max_tokens`** = max(1200, 90 × số dòng) + 4096 cho suy nghĩ, khoảng 11,3 nghìn với khối 80 dòng. Trong lượt đo, 3 trên 13 request dịch chính dùng hết ngân sách mà không trả dòng nào (11,5 nghìn token, 65–75 giây mỗi request, **23 % tổng thời gian request**), 2 request nữa bị cắt giữa câu trả lời. Cách cũ hỏi lại cùng mức `low` nên lần hai y hệt lần một; cùng prompt đó lần sau có khi xong với 4,9–7,8 nghìn token.
- **Sửa** (mặc định bật, `DUB_CLOUD_SPLIT_CUT=0` để tắt): khi một request dùng hết ngân sách mà không trả dòng nào, và khối có ít nhất 24 dòng (`2 * SPLIT_MIN`), hỏi riêng từng nửa (nửa sau đọc nửa trước) thay vì hỏi lại y hệt. Khối ngắn hơn vẫn hỏi lại như cũ. Chưa đo mức tiết kiệm thời gian trên một phim đủ; số 23 % là mức trần có thể tiết kiệm trong lượt đo.
- **Đã loại**: bỏ suy nghĩ cho lượt dịch chính (xem trên); chia nhỏ hơn nữa chỉ để tránh bị cắt (lô 50 dòng, xem trên).

### Dịch song song các phần 10 phút (2026-12-11, loại)

- **Làm gì**: `DUB_CLOUD_PART_MINUTES` (mặc định 0 = tắt, nhánh `claude/parallel-parts`, đã gộp vào `main`) cắt phim dài hơn hai phần thành các phần khoảng N phút tại ranh giới khối, dịch cạnh nhau với một Film Bible chung và 40 dòng cuối của phần trước ở dạng chỉ có tiếng Trung (`DUB_CLOUD_PART_TAIL`). Công cụ: `qa/parallel_parts.py` (so tuần tự với song song trên cùng transcript và Film Bible), `qa/parallel_parts_compare.py`, `qa/parallel_parts_blind.py`.
- **Kết quả**: nhanh hơn 1,1–1,5 lần, token ra tăng 30–60 %, chất lượng ngang nhau trong phạm vi nhiễu (45 % số dòng khác nhau giữa hai lượt chạy bất kỳ của cùng một cấu hình).
- **Vì sao loại**: tăng tốc 1,1–1,5 lần không đáng với 30–60 % token ra thêm (tiền và quota), chất lượng không tốt hơn, và mỗi phần chỉ thấy lịch sử của riêng nó thay vì cả phim. Mã còn trong repo để thử lại, không bật mặc định.

### Chia song song theo khối cân bằng (T081, đã đo 2026-12-11, bật mặc định 2026-12-12)

> **Quyết định 2026-12-12 (Tuan):** bật mặc định cho phim dưới 60 phút, số nhóm = làm tròn(số khối / 3) kẹp 2 đến 6; `DUB_CLOUD_PART_GROUPS=0` tắt, `=N` ép N nhóm. Giữ `[≤N]` và khối 80 dòng.

- **Làm gì**: `DUB_CLOUD_PART_GROUPS=N` (mặc định tự tính, xem quyết định trên; 0 = tắt) chia danh sách khối thành N nhóm liền nhau có số dòng gần bằng nhau (với khối cỡ 80 dòng là cùng số khối: 7 khối thành các nhóm 2, 2, 3; 9 khối thành 3, 3, 3), mỗi nhóm có ít nhất 2 khối. Trong nhóm các khối vẫn dịch tuần tự với lịch sử riêng; khối đầu của nhóm sau đọc bản nháp tiếng Việt của 40 dòng cuối nhóm trước (một request dịch riêng, không lưu vào kết quả). Film Bible dùng chung. Phim dài hơn 60 phút vẫn dùng phần 30 phút như cũ. Công cụ: `python qa/parallel_parts.py <job> <out> groups [3]`.
- **Đo trên 2 phim mẫu** (key 1, chạy cùng lúc với đối chứng tuần tự, tách đôi khi bị cắt bật):

| | 298-327 (483 dòng, 7 khối) | 201-237 (597 dòng, 9 khối) |
|---|---|---|
| Tuần tự lượt này | 545 s, 21 request, 80k token ra | 1250 s (9 request bị cắt vì suy nghĩ chạy lố), 33 request, 177k token ra |
| Tuần tự các lượt trước | 575–707 s, 88–116k token ra | 555–738 s, 75–114k token ra |
| 3 nhóm | **371 s**, 30 request, 123k token ra, 234k token vào | **287 s**, 28 request, 91k token ra, 256k token vào |
| Nhanh hơn | 1,5 lần (1,65 lần so với trung vị các lượt trước) | 2,3 lần so với trung vị các lượt trước (4,4 lần so với lượt tuần tự gặp suy nghĩ chạy lố) |

- **Chất lượng (đọc mù 3 phiên bản, chỉ các dòng khác nhau; điểm trọng số, càng thấp càng tốt)**: tuần tự 10, 3 nhóm 12, bản gốc của job 3. Không có lỗi nặng; lỗi vừa chủ yếu là xưng hô của cấp dưới. Không chênh lệch rõ trong phạm vi nhiễu. Không có người nói nào đổi cách tự xưng giữa các nhóm, lỗi kiểm tra được bằng máy giống nhau ở cả ba phiên bản.
- **Kết luận tạm**: nhanh hơn 1,5 đến 2,3 lần (thấp hơn ước tính 2,5 đến 3 lần: đường găng là nhóm dài nhất cộng request nháp và các request bị cắt), token ra từ ngang đến +50 %, token vào giảm vì lịch sử ngắn hơn, cache dùng lại giảm một nửa. Tuan đã duyệt bật mặc định cho phim dưới 60 phút (2026-12-12).
- **Giới hạn của phép đo**: mỗi phim một lượt cho mỗi cấu hình; nhiễu giữa hai lượt chạy khoảng 45 % số dòng và ±20 % thời gian; điểm đọc mù do một người đọc, chỉ các dòng khác nhau, nên thiên về nhẹ tay.

### Vì sao suy nghĩ quá dài và bị cắt: do model hay do prompt (điều tra 2026-12-11/12, `qa/thinking_probe.py`)

Dữ liệu: 401 request trong các file trace (`DUB_CLOUD_TRACE`), phát lại có kiểm soát hai khối hay bị cắt, và 4 lượt chạy khối 60 dòng. Dùng khóa API thứ nhất, `reasoning_effort=low`, nhiệt độ 0,2.

**Chuẩn đã gửi đúng.** `reasoning_effort` được proxy áp dụng (thăm dò trước: none 0 token suy nghĩ, low 2,7k, medium 3,5k). Tốc độ provider bình thường (khoảng 140–155 token/s) khi các request bị cắt, nên không phải provider chậm. Phần suy nghĩ nằm trong `completion_tokens`, nên trần `max_tokens = max(1200, 90*dòng) + 4096` quyết định có bị cắt hay không.

**Phân bố độ dài suy nghĩ rất rộng và lệch.** Lượt dịch chính, token ra mỗi dòng: phân vị 10/25/50/75/90 là 23/75/112/141/162. Trần ngân sách là khoảng 140–160 token mỗi dòng, nên 22% lượt dịch chính (29/133, khối từ 20 dòng, bỏ các lượt tắt suy nghĩ) chạm trần. Cùng một khối phát lại nhiều lần cho kết quả khác hẳn: khối 57 dòng ở phim 298-327 (dòng 58) ra 0,85k, 5,2k, 6,2k, 8,9k, 11k token trong 5 lần liên tiếp; khối 81 dòng ở phim 201-237 (dòng 204) ra 6,4k đến 14,8k. Ngay cả prompt tối giản cũng ra 2,7k–3,9k trong 5 lần, khoảng 1,7–2,9k là suy nghĩ cho 57 dòng.

**Một phần là model, một phần là prompt của mình.** Đã đo trung vị token suy nghĩ khi bỏ từng phần của prompt (5 lần mỗi biến thể):

| Biến thể | Khối 57 dòng (298-327) | Khối 81 dòng (201-237) |
|---|---|---|
| gốc | 5,0k | 10,3k |
| bỏ ngân sách âm tiết `[≤N]` và quy tắc của nó | 2,6k | 3,6k (một lần lẻ 13k) |
| bỏ gợi ý `ASR heard` | 0,7k (3 lần cho đáp án thiếu dòng) | 5,9k |
| bỏ nhãn người nói | 4,2k | 4,5k |
| bỏ cả ba | 1,8k | 7,5k |
| bỏ ngữ cảnh các dòng trước | 8,1k | 10,1k |
| prompt tối giản (không quy tắc) | 1,8k | 3,1k |

Kết luận có chứng cứ: (1) độ dài suy nghĩ là ngẫu nhiên nặng của model, không thể loại hẳn bằng prompt hay cỡ khối; (2) ngân sách âm tiết `[≤N]` mỗi dòng bắt model đếm âm tiết khi nghĩ, và bỏ nó giảm khoảng một nửa đến hai phần ba token suy nghĩ ở cả hai khối; (3) nhãn người nói `người nói>người nghe` cũng làm dài thêm, bỏ nó giảm 15% ở khối 57 dòng và 55% ở khối 81 dòng (nhưng mất thông tin xưng hô, nên không đề xuất bỏ); (4) bỏ ngữ cảnh làm suy nghĩ dài hơn, nên ngữ cảnh các dòng trước có lợi; (5) bỏ `ASR heard` làm model hay trả lời sớm với vài dòng (xem bên dưới), nên không đáng.

**Hai kiểu hỏng khác nhau, cùng nguồn ngẫu nhiên.** Ngoài chạm trần (0 dòng ra), có 21/133 lượt dịch chính trả về dưới 80% số dòng mà không bị cắt, thường chỉ vài dòng đầu sau 0,6k–2k token (probe: 850 token, 270 ký tự cho 57 dòng). Lượt này được xử lý bằng bước thử lại dòng thiếu hiện có; đáng đo xem có nên gửi lại sớm hơn.

**Cache và độ dài lịch sử không liên quan.** Trên 133 lượt dịch chính: hệ số tương quan giữa tỷ lệ token cache và token suy nghĩ là 0,04, giữa token vào và suy nghĩ là −0,09, giữa số dòng và suy nghĩ là 0,15. Tỷ lệ bị cắt theo nhóm cache: 0% cache (8 mẫu) 50%, 1–30% là 25%, 30–60% là 15%, trên 60% là 20% (không có xu hướng). Theo token vào: dưới 5k 9%, 5–10k 35%, 10–20k 26%, trên 20k 4%. Lịch sử dài không làm model nghĩ lâu hơn; cache chỉ giúp tốc độ đầu vào.

**Khối 60 dòng không giảm cắt (so với 80 và 50).** Tỷ lệ bị cắt theo cỡ khối trong trace: dưới 45 dòng 12%, 56–70 dòng 21%, 70–81 dòng 22%, từ 81 dòng 32% (tăng chậm theo cỡ khối vì trần theo dòng gần như không đổi, nhưng đuôi dài của suy nghĩ vẫn chạm). Các khối 38–43 dòng bị cắt ở lượt 50 dòng vẫn xảy ra vì trần của khối nhỏ cũng nhỏ (1200 + 4096 cố định) mà suy nghĩ có đuôi tới 7,5k token. Bốn lượt chạy `DUB_CLOUD_BATCH_LINES=60`: 298-327 mất 615 s và 633 s (10 khối, 31 và 29 request, 1 request bị cắt không ra dòng), 201-237 mất 1255 s và 1075 s (13 khối, 43 và 37 request, 7 và 4 request bị cắt không ra dòng, 156k và 130k token ra). So 80 dòng: 298-327 mất 545–707 s, 201-237 mất 555–738 s (trước khi chia nhóm), token ra thường 80–124k và 75–177k. Khối 60 dòng không nhanh hơn và không ít cắt hơn; cắt tập trung ở một số khối cụ thể (dòng 58, 115, 204, 285 và 436 bị cắt lặp lại giữa các lượt) chứ không theo cỡ khối.

Chất lượng đọc mù (khối 60 dòng đối chiếu hai lượt 80 dòng; trọng số 3·nặng + 2·vừa + nhẹ, điểm thấp tốt hơn): 298-327: hai lượt 80 dòng 8 và 15, lượt 60 dòng 13; 201-237: hai lượt 80 dòng 4 và 15, lượt 60 dòng 9. Không có sai nặng ổn định theo cỡ khối; chênh lệch nằm trong nhiễu giữa các lượt (lỗi lặp lại chủ yếu là xưng hô thuộc hạ với cấp trên). Một người đọc, nhiều dòng giống nhau, chỉ là chỉ dẫn.

**Đề xuất (chưa làm, cần Tuan duyệt).**
1. Thử dịch chính không có `[≤N]` và quy tắc âm tiết, rồi để một bước sau (review hoặc kiểm tra tất định) rút gọn các dòng vượt ngân sách. Giảm khoảng một nửa token suy nghĩ ở dịch chính; cần đo chất lượng và độ vừa thời lượng đọc trước khi đổi.
2. Không đổi cỡ khối (giữ 80): giảm xuống 60 hoặc 50 làm tăng số request và token vào mà không giảm cắt.
3. Giữ chia đôi khi bị cắt (đã mặc định bật): đây là phương tiện đúng vì cắt là chuyện ngẫu nhiên theo từng khối.
4. Cân nhắc nâng trần suy nghĩ cho khối đã bị cắt lần đầu thay vì chia, hoặc đặt trần suy nghĩ thấp hơn nhưng kiên quyết hơn; chưa thử.

### Số nhóm 3 trong chia song song theo khối (T081)

Số 3 không gắn cứng trong thuật toán: `plan_block_groups(batches, count)` nhận `count` bất kỳ, tự giới hạn `count ≤ số khối // 2` (mỗi nhóm có ít nhất 2 khối) và cân bằng số dòng của nhóm dài nhất bằng quy hoạch động. Giá trị 3 chỉ là giá trị thử qua `DUB_CLOUD_PART_GROUPS=3`, chọn để bắt chước "3 phần khoảng 10 phút" mà Tuan đã nêu; mặc định từ 2026-12-12 là số nhóm tự tính (xem quyết định ở đầu mục). Hai phim thử (7 và 9 khối) cho 3 nhóm 2–3 khối. Đã đo 2 và 4 nhóm ngày 2026-12-12 (xem dưới). Quy tắc đã bật: `groups = clamp(round(số khối / 3), 2, 6)` (khoảng 3 khối mỗi nhóm), tự co theo độ dài; đánh đổi: nhiều nhóm hơn thì đường găng ngắn hơn nhưng mỗi nhóm thêm một bản nháp (khoảng +10% token cho mỗi cặp nhóm) và lịch sử mỗi nhóm ngắn hơn (xưng hô giữa các nhóm dễ lệch hơn); phim 60 phút (khoảng 15 khối) sẽ có 5 nhóm; phim trên 60 phút vẫn dùng đoạn 30 phút hiện có.

### Hai thí nghiệm chạy song song (2026-12-12): bỏ `[≤N]` ở dịch chính, và 2 hoặc 4 nhóm

Chạy cùng lúc, khóa API thứ nhất, hai phim mẫu (298-327: 7 khối, 201-237: 9 khối), hai nhánh tách biệt. Tốc độ provider như thường (trung vị 159–170 token/s), không lỗi API.

**Nhánh A: dịch chính không có `[≤N]`** (`DUB_CLOUD_MAIN_BUDGET=0`: lượt dịch chính và lượt xin nhãn không có quy tắc và thẻ `[≤N]`; review và sửa vẫn có, kiểm tra "quá dài" tất định vẫn chạy). 2 lượt mỗi phim, tuần tự.

| | Thời gian | Request | Token ra | Bị cắt (lượt dịch chính ≥20 dòng) |
|---|---|---|---|---|
| 298-327, nb1 / nb2 | 576 s / 659 s | 24 / 24 | 96k / 108k | 1 / 2 chia đôi |
| 201-237, nb1 / nb2 | 665 s / 673 s | 26 / 30 | 111k / 112k | 1 / 2 chia đôi |
| 80 dòng đã có | 545–707 s và 555–738 s | | 80–124k và 75–177k | |

Gộp 38 lượt dịch chính: token ra mỗi dòng trung vị 92 so với 114 (giảm 19%, ít hơn nhiều so với 50–65% thấy khi phát lại một khối), tỷ lệ bị cắt 26% so với 23% (không giảm). Thời gian và tổng token không giảm. Chất lượng độ vừa thời lượng xấu đi: số dòng vượt ngân sách âm tiết của khe đọc sau cả review là 29–30 (298-327) và 18–33 (201-237), so với 10–15 và 6–18 ở các lượt 80 dòng; tổng âm tiết tăng khoảng 6%. Kết luận: **loại**. Phát lại một khối cho thấy bỏ `[≤N]` giảm thinking của khối đó, nhưng cả khối phim thật thì tác dụng bị hòa vào độ nhiễu và phần được tiết kiệm ở dịch chính bị trả lại ở review/sửa, trong khi câu dài hơn làm giọng đọc phải tăng tốc.

**Nhánh B: số nhóm** (`DUB_CLOUD_PART_GROUPS`).

| Số nhóm | 298-327 | 201-237 |
|---|---|---|
| 1 (tuần tự, các lượt đã có) | 545–707 s | 555–738 s (một lượt 1250 s có 9 request bị cắt) |
| 2 | 385 s, 108k token ra, 1 cắt | 494 s, 140k, 3 cắt |
| 3 (đã có) | 371 s, 123k | 287 s, 91k |
| 4 | (7 khối chỉ cho tối đa 3 nhóm) | 336 s, 156k, 3 cắt |

Từ 1 lên 2 nhóm: nhanh hơn (khoảng 1,1–1,8 lần). Từ 2 lên 3: thêm khoảng 4% (298-327) đến 40% (201-237). Từ 3 lên 4: không thêm, và nằm trong nhiễu cắt (4 nhóm 336 s so với 3 nhóm 287 s). Token ra tăng theo số nhóm khi cắt không đổi chủ đạo (4 nhóm 156k, 2 nhóm 140k, 3 nhóm 91k: nhiễu cắt lớn hơn tác động của nhóm). Đọc mù phim 201-237 (điểm thấp là tốt; lượt 80 dòng 13, 2 nhóm 16, 4 nhóm 17; 3 nhóm đã đo trước đó 12 so với lượt 80 dòng 10): chênh nằm trong nhiễu; số lỗi xưng hô thuộc hạ với cấp trên hơi tăng khi nhiều nhóm hơn (6 và 5 lỗi mức vừa hoặc nhẹ so với 0 và 10 nhẹ ở lượt 80 dòng).

Kết luận: số nhóm hợp lý nằm khoảng 2–3 cho phim 7–9 khối, nên quy tắc tự động `nhóm = kẹp(làm tròn(số khối / 3), 2, 6)` (7 khối ra 2, 9 khối ra 3, 15 khối ra 5) là hợp lý và không cần số cố định. Tuan đã duyệt bật mặc định (2026-12-12). Số nhóm không vượt `max_concurrent` của client (mặc định 8 từ 2026-12-12, trước đó 3; giá trị đã lưu trong cài đặt app được ưu tiên hơn mặc định, của Tuan là 500): nhiều nhóm hơn số request chạy cùng lúc chỉ chờ nhau; `max_concurrent = 1` thì không chia nhóm. Chưa đo 5 và 6 nhóm. Phim trên 60 phút vẫn dùng phần 30 phút; nếu tắt phần 30 phút (`DUB_CLOUD_SEGMENT_SECONDS=0`) thì phim dài cũng được chia nhóm theo cùng quy tắc. Checkpoint của lượt chạy tuần tự dở dang không dùng lại được sau thay đổi này (khóa kế hoạch khác).

## Chốt tên riêng một cách viết (T082, 2026-12-11)

**Vấn đề đo được.** Đọc cả 9 video Linh Hồ Tiên Duyên (trong đó hai phim khoảng 10 nghìn dòng) cho 314 dòng dịch sai (5 nặng, 174 vừa, 135 nhẹ). Khoảng 90 dòng là cùng một địa danh, tên đan hay tông môn viết nhiều cách (安昌县/安城县/安平县/安阳县…, 培元固本丸/固宝丸/固补丸, 道玄宗/道元宗). Phụ đề cứng của loạt phim này do nhận dạng giọng nói tạo ra, nên OCR và ASR cùng sai giống nhau và `ocr_repair.reconcile_variants` (T070) không có chỗ nào để đối chiếu. Film Bible có ghi "variant" nhưng app chưa bao giờ gộp bản dịch của chúng.

**Đã làm.** `backend/name_variants.py` tìm nhóm tên kết thúc bằng một hậu tố địa danh/vật phẩm/tông môn (danh sách đóng `NAME_SUFFIXES`), dài 3 đến 5 chữ, khác nhau đúng một chữ ở giữa; mỗi cách viết có số dòng OCR, số dòng ASR, số dòng mà hình và tiếng viết khác nhau cho cùng một câu nói, vài câu ngữ cảnh kèm câu trước. `cloud_translate.review_names` gửi các nhóm đó cùng tóm tắt truyện, mục Bible và tên series cho `deepseek-v4.1-flash` suy nghĩ `low` (một request, 4 đến 9 giây trên hai phim dài). Model trả `canonical`, `variants`, `keep` (từ thường hoặc nơi khác), `confidence`. Chỉ lời đáp `high` được dùng; khi model không đáp, đáp sai kiểu hay không chắc thì quy tắc đếm của `find_variants` quyết định, từng nhóm tên một, và không bao giờ gộp thêm tên mà quy tắc đếm không gộp. Tên Tuan sửa trong series (`source = user`) luôn là tên chuẩn và không bị viết lại. Một dòng chứa hai cách viết của nhóm thì không gộp. Kết quả lưu ở `translation.json.cloud-names.json` (khóa gồm phiên bản prompt, model, nội dung gửi). `DUB_CLOUD_NAME_REVIEW=0` quay về quy tắc đếm.

**Đo (Film Bible đã dựng sẵn của 9 phim, chưa dịch lại cả phim).** 7 phim ngắn: 0 nhóm cần gộp. 16736: gộp 安川/安义/安延 vào 安昌县, 蛇离山→蛇口山, 道神宗→道玄宗, 培元固宝丸→培元固本丸, giữ riêng 安阳县 và 还有丹. 4588 (không gợi ý series): nhóm huyện model đánh `low`, quy tắc đếm gộp về 安城县; giữ riêng 鸿雁楼/鸿福楼 và 鸿安堂/鸿福堂. Có gợi ý series: 4588 theo 安昌县 khi 16736 chạy trước; 16736 vẫn chọn 安昌县 khi 4588 chạy trước, nên cả hai thứ tự đều ra 安昌县 cho cả hai phim.

**Hướng bị loại.** (1) Kho series khóa tên của phim chạy trước: một tên sai sẽ khóa cả series. (2) Kho series lưu bằng chứng, chọn lại tên theo cả series rồi dịch lại các phim đã xuất: Tuan loại vì không hợp lý khi phải sửa phim cũ. (3) Chỉ dùng n-gram không neo vào Bible: 248 biến thể giả, bị loại. (4) Gộp chuỗi nào là từ thường (还有丹 trong 还有丹药): bản prompt đầu để model coi là "misreading", đã thêm mục `keep` riêng và bảo vệ bằng từ điển trong quy tắc đếm.

**Giới hạn.** Model có thể đổi ý giữa các lần chạy; kết quả lưu cạnh output nên chạy lại cùng phim không đổi. Chưa đo bằng một lần dịch lại cả phim (lượt dịch kiểm chứng bị dừng theo yêu cầu của Tuan trước khi xong), nên chưa có số lỗi dịch giảm bao nhiêu.

## Xưng hô ngược vai vế (T083, 2026-12-11)

Trong 314 dòng sai có 5 dòng nặng (đảo vai: người dưới nói "ta", bề trên nói "thuộc hạ") và khoảng 88 dòng sai xưng hô. Ở phim 4588, 34 trên 44 dòng sai xưng hô không có cặp xưng hô nào trong Bible (trần cũ 40 cặp cho phim 10 nghìn dòng), và có cặp bị ngược (tự xưng "ta" mà gọi người nghe "trần ca"). Đã sửa: prompt v16 (`PROMPT_VERSION = cloud-dialogue-v16`) xếp ai trên ai trước rồi viết cả hai chiều từ một bảng xếp bậc, từ khiêm (属下/卑职/小人/末将) và từ bậc trên (老夫/本座/本官/朕), trần 60 cặp, liệt kê cả cặp phụ; `_bible_update` giữ cặp gọi người nghe là huynh/ca/tỷ/tướng quân/đường chủ nhưng đổi tự xưng thành đệ (muội với tỷ) hoặc thuộc hạ; lượt soát (REVIEW_REQUEST) hỏi riêng chuyện đảo vai. `postcheck_rules.py` thêm `self_register_inverted`, `pair_self_register`, `pair_self_inverted`, `pair_both_defer`. Bộ hậu kiểm bắt được khoảng 50/314 dòng đã sửa, tăng từ 37 (chưa đo lại trên cả 314 dòng sau lần siết cuối để bớt báo oan). Kiểm chứng độc lập hai vòng tìm ra năm lỗi (gộp nhầm khi model không chắc, model trả sai kiểu, báo oan trên 我小的时候/他的属下/"anh ta", "đệ" cho nữ, nhóm tên khác nhau bị gộp một tên chuẩn), đã sửa và có test. Chưa đo: số lỗi xưng hô giảm bao nhiêu khi dịch lại cả phim bằng prompt mới.

## Trần số request đồng thời (T084, 2026-12-11)

Tuan yêu cầu dùng tối đa luồng ("tới 500 request mỗi API"). Trần cũ 8 mỗi key nằm ở `MAX_CONCURRENT_LIMIT` của `backend/cloud.py` và `src/cloud.rs`. Đã nâng cả hai lên 500 (`u8` thành `u16` trong Rust); mặc định giao diện đổi từ 3 lên 8 theo luồng tăng tốc, và backend cũng là 8 từ khi gộp `claude/parallel-parts` (2026-12-12). Đã dùng 64 mỗi key trên hai phim dài khi thử: 281 request đều thành công, không lỗi API. Phim dưới 1 giờ chia 2 đến 6 nhóm khối chạy song song (T081, bật mặc định 2026-12-12); phim dài hơn 1 giờ chia đoạn 30 phút (`plan_segments`).

## Nhãn người nói sai: quy tắc prompt không đủ (2026-12-12)

**Ca.** Phim 298-327 (job 22496), 1:30 đến 1:32, dòng 34 `我已经凑齐4种`: Tuan xác nhận cả đoạn 1:27 đến 1:40 (dòng 33 đến 37) là Hồ đường chủ nói, nhưng model dịch gán `张二狗>胡堂主` và dùng cặp xưng hô của Bible (Nhị Cẩu tự xưng "thuộc hạ") nên ra "Thuộc hạ đã gom đủ bốn loại". Cặp xưng hô đúng; nhãn người nói sai. ASR chỉ cho giới tính (cả hai nam), app không có nhận dạng người nói từ âm thanh, và giữa dòng 32 và 33 không có khoảng nghỉ (khoảng 0,3 giây) để thấy đổi người nói.

**Thử.** Thêm vào prompt (`cloud-dialogue-v17`) và lượt soát quy tắc: sau khi một người nhờ người kia việc gì, các dòng kể nhu cầu hay đồ của chính mình là của người nhờ, và người bậc trên không nói "thuộc hạ". Dịch lại 70 dòng đầu của phim với `deepseek-v4.1-flash`, `low`, so với prompt v16 (một lần chạy mỗi bên, chưa lặp). Kết quả: dòng 34 vẫn là "Thuộc hạ đã gom đủ bốn loại" ở cả hai bản, và bản v17 còn gán nhãn sai ở dòng 23 và 24 (Nhị Cẩu thành người nói câu của Hồ đường chủ). Không thấy cải thiện nên **bỏ**, giữ v16. Chưa lặp nhiều lần nên chưa kết luận mọi thử nghiệm prompt đều vô ích, chỉ là hướng này không sửa được ca đo.

**Đo số dòng liên quan.** Trên 9 phim có 137 dòng dịch dùng "thuộc hạ" hoặc "tại hạ", trong đó 70 dòng chữ Hán không có từ chỉ cấp bậc (属下, 卑职, 末将, 小人…): đó là các dòng có thể sai theo cách này (22496: 1, 17992: 4, 13300: 1, 4588: 25, 16736: 17, 28452: 9, 12452: 10, 21052: 3). Chưa kiểm hết 70 dòng đó.

**Sửa output (Tuan duyệt 2026-12-12).** Trong `translation.json` của 22496, dòng 33 đến 37 đổi nhãn thành `胡堂主>张二狗`, dòng 34 thành "Ta đã gom đủ bốn loại." Bản gốc ở `translation.json.pre-speaker-fix`.

**Hậu kiểm `self_humble_unmarked` và đọc lại 65 dòng nghi vấn (T085, 2026-12-12, Tuan duyệt).** `postcheck_rules.check_unmarked_humble` đánh dấu (cảnh báo) mọi dòng dịch có "thuộc hạ/tại hạ/hạ quan/mạt tướng/ti chức" mà chữ Hán không có từ chỉ cấp bậc, để kiểm lại ai nói. Chạy trên bản dịch hiện tại của 9 phim: 65 dòng (22496: 1, 13300: 1, 17992: 4, 12452: 8, 28452: 8, 21052: 3, 4588: 21, 16736: 19, 21372: 0). Claude đọc từng dòng cùng 3 dòng trước và sau: không có thêm ca đảo vai hay nhãn người nói sai; 22496 dòng 33 đến 37 (đã sửa) là ca duy nhất. Hậu kiểm không bắt được lỗi cùng loại theo chiều ngược (bề trên bị dịch thành "ta" còn người dưới mới đúng là "ta") ngoài các mã vai vế đã có. Còn một ca nhỏ đọc thấy khi soát: 16736 dòng 369, 373, 375 (Tư Mã Nghĩa nói với Tề Vương) tự xưng "ta" sau khi dòng 367 là "tại hạ", Bible không có cặp 司马义 → 姬仓; chờ Tuan duyệt mới sửa.

## E5: giọng nói và nhãn người nói (2026-12-12, chỉ đo, chưa nối vào app)

**Vì sao.** Model đoán nhãn người nói từ chữ nên sai ca 22496 dòng 34 đến 38 (xem mục "Nhãn người nói sai"), và quy tắc prompt không sửa được. Câu hỏi: âm thanh có cho tín hiệu mà bản dịch chưa có không. Đo trên máy Tuan, GPU RTX 5060 Ti, đọc `vocals.wav` đã tách nền. Mã và cách chạy: `qa/e5_voice/`.

**Dữ liệu.** Ba đoạn Linh Hồ có `speaker_guess` của lượt dịch cloud và `vocals.wav`: 22496 (tập 298–327, 21 phút, 483 dòng, nhãn gốc lấy từ `translation.json.pre-speaker-fix` để còn nguyên lỗi), 17992 (tập 269–297, 21 phút, 505 dòng), 4588 (Phần 1 Tập 1, 30 phút đầu, 617 dòng). `qa/gold/{luu,p2t1,coc}` chỉ có `asr.json`; các job tương ứng trong `work/` chưa có `speaker_guess` của cloud nên không dùng. Số nhân vật có tên nói từ 3 dòng: 7, 17, 8.

**Mô hình đã chạy.**
- **pyannote `speaker-diarization-community-1`** (pyannote.audio 4.2, CC-BY-4.0): GPU 42,3 s / 33,1 s / 47,0 s cho 1262 / 1252 / 1800 s âm thanh, VRAM đỉnh 2,7 GB, nạp 4–6 s; CPU 460 s cho 1262 s. Ra 4 / 6 / 7 người nói. Bản 3.1 và `segmentation-3.0` bị khóa (403, tài khoản HF của Tuan chưa nhận điều khoản), nên chưa chạy; community-1 là bản mới hơn của cùng tác giả.
- **3D-Speaker CAM++ pipeline** (`iic/speech_campplus_speaker-diarization_common`, Apache-2.0, VAD + CAM++ + HDBSCAN): 204 s cho 1262 s, VRAM khoảng 100 MB, nhưng ra **1 người nói** cho cả đoạn 22496 (gộp hết). **Loại.**
- **CAM++ nhúng theo từng dòng** (`damo/speech_campplus_sv_zh-cn_16k-common`, 192 chiều, cắt đúng `[start_ms, end_ms]` của dòng ASR, bỏ dòng ngắn hơn 0,8 s): 23,8 / 24,1 / 27,1 s cho ba đoạn (cả phần nạp model), VRAM khoảng 100 MB. Có vector cho 457/483, 484/505, 550/617 dòng (dòng ngắn không có: 5,4 %, 4,2 %, 10,9 %). Số DER 4,7 % và 8,0 % trong tài liệu nghiên cứu là của tác giả mô hình, không phải số đo của dự án.

**Kết quả đo được.**
- **Cụm đặt tên người nói không dùng được.** Gán cụm cho dòng theo thời gian rồi so với nhãn model: độ tinh khiết cụm (cụm từ 8 dòng) 0,68 / 0,44 / 0,83 với pyannote và 0,76 / 0,58 / 0,98 với CAM++ theo dòng ở ngưỡng cosine 0,5; ở 17992 thấp vì nhiều nhân vật (17) mà chỉ có 6 cụm. Dòng "bất đồng" (cụm nói người khác) ở 22496: 136 (pyannote), 39 và 94 (CAM++ ở ngưỡng 0,5 và 0,6); 17992: 31 và 29; 4588: 67 và 6 (ngưỡng 0,5) và 12 (ngưỡng 0,6). Số nhãn model sai nằm lẫn trong tử số nên độ tinh khiết thấp chưa nói được ai sai.
- **Ca 22496 dòng 34 đến 38**: cả hai cách đều tách dòng 33 (Nhị Cẩu) khỏi dòng 34–38 (Hồ đường chủ). Độ giống cosine CAM++ giữa dòng 33 và 34 là 0,28; giữa các dòng 34–38 là 0,62–0,77. pyannote xếp dòng 33 vào cụm khác với dòng 34–38. Nhưng **cụm của dòng 34–38 có nhãn đa số là 张二狗** (122 trong 167 dòng ở ngưỡng 0,6), nên cách "cụm đặt tên người nói" không bắt được ca này ở cả hai ngưỡng. Tính tâm giọng theo nhãn model cũng không phân biệt: dòng của 王将军 giống tâm 张二狗 tới 0,73, cao hơn dòng thật của 张二狗 (trung bình 0,63). Giọng nói chỉ có ích **cục bộ** (hai dòng liền nhau cùng hay khác người), không ích cho nhận dạng người nói toàn phim, có vẻ vì giọng các nhân vật nam trong vocals gần nhau (suy luận từ số đo, chưa kiểm riêng).
- **Tín hiệu hai dòng liền nhau** (khoảng nghỉ dưới 3 s, cả hai dòng có vector, cả hai có nhãn): độ giống trung vị khi nhãn model nói cùng người 0,58 / 0,60 / 0,61, khi nói khác người 0,37 / 0,34 / 0,28. Với ngưỡng "khác giọng" ≤ 0,40 mà model gán cùng người: 30 / 18 / 22 cặp; "cùng giọng" ≥ 0,65 mà model gán khác người: 2 / 0 / 3 cặp. Cặp 33→34 của ca đo (0,275) nằm trong nhóm 30 cặp của 22496. pyannote đồng ý "khác người" ở 10 / 5 / 2 trong số đó. 

**Chấm mù (2026-12-12).** Một luồng Claude khác đọc 3 bảng, mỗi bảng 40 cặp dòng (tổng 120 cặp: toàn bộ 70 cặp bị cờ "khác giọng mà cùng nhãn" (30 + 18 + 22); 5 cặp "cùng giọng mà khác nhãn"; 45 cặp đối chứng đồng ý), chỉ đọc chữ Hán và Film Bible, không nghe âm thanh, không mở khóa đáp án. Kết quả:
- **Cờ "khác giọng mà cùng nhãn"**: người chấm nói "khác người" ở 3/30 (22496), 2/18 (17992), 0/22 (4588) cặp, tức 5/70 (7 %); 2 cặp "không rõ"; 63 cặp "cùng người". Trong 5 cặp đó, 3 cặp chắc chắn (độ tin 0,95 / 0,95 / 0,70), tức model đã gán cùng nhãn cho hai người khác nhau. Điều kiện nối đề nghị ("cờ đúng nhiều hơn sai ở ít nhất 2 trong 3 đoạn") **không đạt**.
- **Cờ "cùng giọng mà khác nhãn"**: người chấm nói "cùng người" ở 5/5 cặp (độ tin 0,55–0,90), tức nhãn model khác nhau nhưng chữ cũng cho thấy là một người. Mẫu quá nhỏ để kết luận.
- **Vì sao không thể coi 7 % là độ chính xác của cờ**: người chấm đồng ý với nhãn model ở 34/40, 36/40, 34/40 cặp và **bỏ sót ca đã biết**: cặp 33→34 của 22496 (Tuan xác nhận là hai người khác nhau, cosine giọng 0,275) bị chấm "cùng người" độ tin 0,70. Người chấm và model dịch cùng đọc chữ nên cùng điểm mù: hai dòng liền nhau do hai người nói nhưng không có dấu hiệu trong chữ. Cho nên kết quả chấm chỉ cho cận dưới (ít nhất khoảng 3 lỗi thật trong 70 cờ, cộng ca 22496 đã biết) và **không** chứng minh cờ vô ích. Muốn đo đúng cần nghe âm thanh (Tuan hoặc chuẩn do người nghe gán), chưa làm.
- **Đối chứng**: 45 cặp mà nhãn model và giọng cùng một phía. Người chấm đồng ý với nhãn model ở 41/45; 4 cặp lệch đều là cặp model gán khác người và giọng cũng khác (cosine 0,215–0,349) mà người chấm nói "cùng người" (ví dụ 4588 cặp 狗子哥 / 快开门). Điều này cũng cho thấy người chấm thiên về "cùng người".

**Người nghe chấm (2026-12-12, Tuan nghe và xem clip của 22496).** 40 cặp: 30 cờ "khác giọng mà cùng nhãn" (toàn bộ cờ loại này của đoạn), 2 cờ "cùng giọng mà khác nhãn", 8 đối chứng; không hiện nhãn model. Đáp án và khóa: `qa/e5_voice/listen-22496-answers.txt`, `listen-22496-key.json`.
- **Cờ "khác giọng"**: Tuan nghe ra khác người 17/30 (57 %). Mỗi cờ đúng là ít nhất một nhãn người nói của model bị sai. Ca đã biết (dòng 33→34) được Tuan chấm "khác người".
- **Cờ "cùng giọng mà khác nhãn"**: 2/2 Tuan nghe là cùng người, tức giọng đúng, nhãn model sai.
- **Đối chứng**: 8/8 đúng như giọng và nhãn model (4 cùng, 4 khác).
- **Người đọc chữ bỏ sót**: trong 17 cặp Tuan nghe là khác người, người đọc chữ chỉ thấy 3; 14 cặp còn lại nó chấm "cùng người". Vậy âm thanh cho thông tin mà chữ không có, và chấm mù bằng chữ không dùng được để đo cờ này.
- **Ngưỡng (xem lại sau khi có đáp án, mẫu nhỏ, chưa kiểm trên phim khác nên có nguy cơ khớp quá)**: cosine ≤ 0,40: 17/30 (57 %); ≤ 0,35: 14/21 (67 %); ≤ 0,30: 10/13 (77 %); ≤ 0,25: 7/8 (88 %). Cả hai dòng dài từ 1,2 s: 10/12; từ 1,5 s: 6/7. pyannote cũng nói khác người: 9/10; pyannote nói cùng người: 7/14.

**Đề xuất (Tuan quyết, chưa làm).** Nối thử **sau cờ tắt mặc định**, chỉ ở lượt soát: với cặp dòng liền nhau có cosine CAM++ ≤ 0,40, ghi vào prompt soát "âm thanh nghe như đổi người giữa dòng N-1 và N, có thể sai"; không đặt tên, không tự sửa nhãn. Đo bằng chính 40 cặp đã nghe: trong 17 cặp khác người, bao nhiêu cặp được tách nhãn đúng (hiện 0); trong 13 cặp cờ sai, bao nhiêu cặp bị tách nhầm; và dòng 34–38 có sửa được không. Trước khi bật mặc định, cần người nghe thêm một đoạn nữa (17992, 18 cờ) để đạt điều kiện "đúng nhiều hơn sai ở ít nhất 2 trong 3 đoạn"; hiện mới có 1 đoạn. CAM++ (Apache-2.0) được chọn hơn pyannote vì không bị khóa tải và nhẹ hơn (khoảng 100 MB so với 2,7 GB VRAM). Cách đóng gói vào app (thêm thư viện hay xuất ONNX) chưa khảo sát.

**Chưa đo.** Chạy CAM++ theo dòng trên CPU; ngưỡng 0,40 và 0,65 mới xem lại trên 32 cặp của một đoạn; chưa nghe đoạn 17992 và 4588; chưa biết bỏ sót bao nhiêu (lỗi người nói mà giọng không cờ); chưa thử cắt lấy mẫu giọng từ khoảng im lặng để nhúng các dòng dưới 0,8 s; chưa đo trên Lưu Dân, Tạo Hóa Linh Hồ p2t1 và Cóc Vàng (chưa có nhãn người nói của cloud); chưa chạy pyannote 3.1 (bị khóa). Chưa đo trong sáu job Linh Hồ còn lại (13300, 21372, 28452, 12452, 16736, 21052); đã cắt âm thanh sẵn ở `work/e5-diarization/audio/`.

## T091: thử gợi ý "đổi giọng" trong lượt soát (2026-12-12, Tuan duyệt nối thử, mặc định tắt)

**Làm gì.** `DUB_CLOUD_VOICE_HINTS=<file JSON {"voice_change": [start_ms]}>` (không đặt là tắt, lượt soát không đổi). Tệp do `qa/e5_voice/make_hints.py` tạo từ vector CAM++ theo dòng (cosine ≤ 0,40 với dòng liền trước, khoảng nghỉ ≤ 3 s; 22496: 77/483 dòng). Trong lượt soát, chỉ dòng được gợi ý **mà model đang gán cùng người nói với dòng trước** mới được đánh dấu "voice check" (đúng điều kiện Tuan đã nghe: 17/30 cờ đúng), kèm câu nhắc rằng phép đo âm thanh sai khoảng 4 trên 10. Model được sửa riêng nhãn người nói khi câu tiếng Việt không đổi (bình thường lượt soát chỉ nhận thay đổi khi câu dịch đổi), chỉ cho hai dòng được đánh dấu. Số cờ và số nhãn sửa ghi vào `cloud-stats.json` (`voice_checks`, `voice_relabels`). Mã nhúng giọng chưa đóng gói vào app: app chỉ đọc tệp gợi ý.

**Vì sao không đổi mặc định.** Chưa đo xem gợi ý có làm bản dịch tốt hơn không, và cờ mới kiểm bằng người nghe trên một phim.

**Cách đo.** (a) Chạy lại toàn bộ 22496, 2 lượt tắt và 2 lượt bật, cùng Film Bible (`work/e5-diarization/run_e2e.sh`). (b) Chỉ soát lại trên bản dịch đã lưu, 3 lượt mỗi bên (`qa/e5_voice/replay_review.py`, chỉ request soát đi lên cloud nên khác biệt giữa hai bên là do gợi ý). Chấm bằng `qa/e5_voice/score_listen.py`: trong 17 cặp Tuan nghe là khác người, bao nhiêu cặp được tách nhãn; trong 13 cặp cờ sai, bao nhiêu cặp bị tách nhầm; dòng 34–38 có ra 胡堂主 không. Bản dịch gốc: 0 cặp tách được, đúng 21/40, dòng 34–38 đúng 0/5.

**Kết quả (2026-12-12, sau khi đổi sang khóa còn gói; 22496).** Chấm theo 40 đáp án nghe của Tuan; "tách" nghĩa là hai dòng được gán hai người nói khác nhau.

| Lượt | Tách được (trong 17 cặp khác người) | Tách nhầm (trong 13 cặp cùng người) | Đúng trên 40 cặp | Dòng 34–38 đúng 胡堂主 |
|---|---|---|---|---|
| Bản dịch gốc | 0 | 0 | 21 | 0/5 |
| Chỉ soát lại, tắt (3 lượt) | 0, 0, 0 | 0, 0, 0 | 21, 21, 21 | 0/5 cả ba |
| Chỉ soát lại, bật (3 lượt) | 2, 1, 3 | 0, 0, 0 | 24, 22, 25 | 0/5 cả ba |
| Dịch lại cả phim, tắt (1 lượt) | 2 | 0 | 24 | **5/5** |
| Dịch lại cả phim, bật (1 lượt) | 3 | 0 | 25 | 0/5 |

- **Gợi ý có tác dụng nhỏ và không gây tách nhầm**: khi chỉ soát lại (cách đo có đối chứng), bật gợi ý tách được trung bình 2 trên 17 cặp, tắt thì 0. Mỗi lượt bật đánh dấu 30 dòng và model chỉ sửa 1–2 nhãn đơn lẻ (phần còn lại đổi kèm câu dịch).
- **Không sửa được ca đo**: dòng 34 có được đánh dấu nhưng model giữ nhãn 张二狗 trong cả 3 lượt soát bật. Model quyết theo chữ; khi chữ không cho thấy đổi người thì nó bỏ qua gợi ý.
- **Dịch lại cả phim dao động lớn hơn tác dụng của gợi ý**: hai lượt dịch mới đổi 76 và 133 nhãn người nói so với bản gốc; lượt tắt tình cờ ra đúng 胡堂主 ở dòng 34–38 ("Ta đã gom đủ bốn loại"), lượt bật thì không. Một lượt mỗi bên không đo được gì về gợi ý; lỗi ở ca này là ngẫu nhiên theo lượt chạy, không phải lần nào cũng sai.
- **Chi phí**: 105 request, khoảng 1,29 triệu token vào (355 nghìn từ cache) và 436 nghìn token ra cho cả 8 lượt. Lượt dịch cả phim bật chậm và tốn token hơn lượt tắt (453 s so với 281 s), nhưng một lượt mỗi bên và số request bị cắt khác nhau (4 so với 2) nên không quy cho gợi ý.
- **Chưa đo**: câu tiếng Việt do lượt soát bật đổi có tốt hơn không (chỉ đếm số dòng đổi: tắt 14–21, bật 17–23); chỉ một phim.

**Quyết định đề nghị: giữ tắt, không nối mặc định.** Lợi ích quá nhỏ so với việc phải đóng gói thêm mô hình giọng. Đã loại: bật mặc định. Chưa thử: hỏi riêng từng cặp bị cờ "ai nói từng câu" (bắt model quyết), đưa gợi ý vào lượt dịch thay vì lượt soát.

**Ghi nhận khi đọc mã (chưa sửa).** Lượt soát bị lỗi cloud (`CloudError`) được bỏ qua im lặng (`fixes = {}`) và vẫn đếm vào `reviews`, nên nếu chỉ request soát lỗi thì phim ra bản chưa soát mà không có cảnh báo.

## T092: vì sao dòng 34–38 sai người nói, và mã giọng theo từng dòng (2026-12-13)

**Vì sao.** Tuan yêu cầu đào sâu ca Hồ đường chủ (22496 dòng 34–38) để bộ dịch chính xác hơn về sau, chấp nhận chi phí.

**Cách đo.** `qa/e5_voice/draft_probe.py` dựng đúng request dịch nháp của khối 1 (dòng 1–57) bằng mã của app (chạy `translate_batch` đến request đầu tiên rồi giữ lại), gửi khoảng 10 lần cho mỗi biến thể, giữ lại phần suy luận (`reasoning_content`). "Đúng" là cả 5 dòng 34–38 được gán 胡堂主; mẫu số chỉ tính câu trả lời có đủ dòng (số còn lại bị cắt vì hết token suy nghĩ). `speaker_probe.py` hỏi riêng chuyện ai nói, không dịch.

| Request dịch nháp | Đúng |
|---|---|
| Nguyên trạng | 0/10 |
| Bỏ câu "Zhang Ergou gom linh dược" khỏi tóm tắt trong Film Bible | 0/10 |
| Bỏ cả tóm tắt | 0/9 |
| Bỏ các cặp xưng hô | 0/5 |
| Thêm quy tắc "người nói có thể đổi mà không nghỉ, xét từng dòng" (`probe_rules/turns.txt`) | 0/7 |
| Thêm cả "người nhờ tìm là người cần" (`probe_rules/turns-need.txt`) | 0/8 |
| Suy nghĩ mức `high` | 0/10 |
| Model `glm-5.3-flash` | 0/10 |
| Đánh dấu chỗ "đổi giọng" ngay ở lượt dịch | 1/9 |
| Film Bible của lượt chạy r2-off / r2-on | 3/9 / 0/10 |
| **Mã giọng từng dòng, ngưỡng 0,55 / 0,60** | **10/10 / 10/10** |

| Hỏi riêng ai nói (không dịch) | deepseek-v4.1-flash | glm-5.3-flash |
|---|---|---|
| Chia lượt lời dòng 22–45 | 0/8 | 0/10 |
| Như trên, ghi thêm "dòng 34 nghe khác người" | 0/10 (dòng 34 đúng 10/10 rồi các dòng sau lại quay về 张二狗) | chưa chạy |
| Dòng 33 và 34 cùng người không | 0/10 | chưa chạy |
| Như trên, có nhắc phép đo giọng nghe khác | 6/10 | 1/10 |

Số 1/10 của glm tính theo dòng kết luận đầu tiên (nó viết thêm lý do bên dưới); `run_probes3.log` in 6/10 vì bản đầu của `speaker_probe.py` đếm cả phần lý do, nay đã sửa.

**Nguyên nhân (đọc phần suy luận).**
1. Chữ không cho biết ai nói: cả hai giọng nam, không có khoảng nghỉ giữa dòng 33 và 34.
2. Model gán người nói theo cả đoạn một lúc ("28–38: Zhang báo cáo cho Hu") chứ không xét từng dòng.
3. Khi do dự, nó theo hiểu biết về truyện: người gom linh dược luyện Trúc Cơ Đan là nhân vật chính. Vài lượt có đánh dấu đổi giọng đã nghĩ tới Hồ đường chủ rồi vẫn quay về "người cần đan là Zhang".
4. Film Bible của từng lượt dịch khác nhau nên tỷ lệ đúng khác nhau (0/10 đến 3/9). Lượt r2-off đúng 5/5 ở mục T091 là một lần may, không phải cách sửa. Câu "lỗi ở ca này là ngẫu nhiên theo lượt chạy" trong T091 vì vậy nói chưa đủ: với Bible của job thì gần như lần nào cũng sai.

**Cách sửa đã tìm được.** Dòng 23–25 (不必客气, 你如今已有金丹实力…) đọc chữ là biết của Hồ đường chủ, và CAM++ cho chúng cùng giọng với dòng 34–38 (cosine 0,4–0,8), còn so với dòng 26–33 chỉ 0,1–0,4. Ghi `[voice E]` cạnh từng dòng (cụm average-linkage cosine trong khối) thì model chuyển được danh tính từ dòng dễ sang dòng khó. Gợi ý "đổi giọng" của T091 chỉ nói chỗ đổi, không nói đổi **sang ai**, nên không đủ.

**Đã đưa vào app sau cờ tắt mặc định.** `DUB_CLOUD_VOICE_IDS=<file .npz: start_ms, embs, ok>` (tạo bằng `qa/e5_voice/make_voice_ids.py` từ vector CAM++ theo dòng). `cloud_translate.voice_letters` phân cụm trong từng khối (numpy thuần, khớp `sklearn` trên cả 457 dòng có vector), thẻ `[voice X]` nằm ở các dòng đang dịch và soát, thêm một quy tắc trong prompt hệ thống, thẻ model chép lại bị gỡ. Dòng ngắn hơn 0,8 s không có thẻ. Tệp phải chứa ít nhất 95 % dòng của phim, không thì báo lỗi trước request đầu tiên (kiểm chứng độc lập phát hiện bản đầu chỉ từ chối khi không khớp dòng nào, mà giờ bắt đầu dòng trùng giữa các phim: tệp của 22496 gắn thẻ 62/505 dòng của 17992). `make_voice_ids.py` hiện chỉ lấy 30 phút đầu (giới hạn của `jobs.py`) và chỉ biết chín job Linh Hồ, nên với phim dài hơn khoảng 31 phút tệp bị từ chối; phải bỏ giới hạn này trước khi dùng cho phim dài.

**Chỗ hở đã sửa khi đo.** Lượt ids2 chỉ đúng 1/5 vì khối 1 bị cắt đôi (hết token suy nghĩ): dòng 34–38 ở nửa sau, dòng 23–25 ở nửa trước lại nằm trong "Earlier lines" không có thẻ. Sửa: dòng ngữ cảnh **cùng khối** giữ thẻ. Đo lại nửa sau (dòng 29–57), 10 lượt mỗi kiểu: có thẻ ở ngữ cảnh 10/10, không có 0/10, không dùng mã giọng 0/10. Dòng khối khác không mang thẻ nên phần đầu chung để cache không đổi.

**Dịch cả phim 22496** (chấm bằng `score_listen.py` theo 40 đáp án nghe của Tuan):

| Lượt | Tách đúng (17 cặp khác người) | Tách nhầm (13 cặp cùng người) | Đúng trên 40 cặp | Dòng 34–38 đúng | Dòng người nói "?" |
|---|---|---|---|---|---|
| Bản gốc | 0 | 0 | 21 | 0/5 | 22 |
| Không mã giọng: r2-off, r3-off, r4-off | 2, 3, 4 | 0, 0, 0 | 24, 25, 25 | 5/5, 0/5, 0/5 | 9, 9, 3 |
| Mã giọng: ids1, ids2 (trước khi sửa chỗ cắt đôi), ids3 | 7, 9, 12 | 2, 0, 1 | 25, 30, 31 | 5/5, 1/5, 5/5 | 48, 31, 31 |

**Mặt trái và giới hạn.**
- Khi có mã giọng, model ghi "?" nhiều hơn (31–48 dòng so với 3–22). Cặp có "?" tính là không đúng ở cột 40 cặp.
- Tên nhân vật phụ (鼻涕包) thay đổi mạnh giữa các lượt ở cả hai kiểu (10 đến 81 dòng), nên chưa quy được cho mã giọng.
- **Chưa đo chất lượng câu tiếng Việt** (chưa có người đọc mù); số dòng khác bản gốc 294–331 ở cả hai kiểu.
- Ngưỡng 0,60 chọn trên chính phim này (riêng cụm giọng theo khối đúng 31/40 cặp đã nghe; 0,55 đúng 27/40), **có nguy cơ khớp quá**; chưa có phim thứ hai có đáp án.
- Danh tính chỉ truyền trong một khối (ở phim này 57–90 dòng), chưa truyền giữa các khối.

**Chi phí.** Theo `work/cloud-requests.jsonl` từ 12:00 ngày 13/12 (giờ VN) đến hết lượt dịch cả phim: khoảng 357 request (gồm cả 30 request đo nửa khối), 2,13 triệu token vào (0,91 triệu từ cache), 1,70 triệu token ra. Thẻ giọng chỉ thêm vài token mỗi dòng.

**Quyết định.** Giữ cờ tắt mặc định. **Đề xuất, chờ Tuan:** đóng gói mô hình giọng vào app để chạy tự động (thêm thư viện hoặc xuất ONNX, chưa khảo sát; CAM++ đo được khoảng 24 s cho 21 phút âm thanh, VRAM khoảng 100 MB), sau khi có Tuan nghe chấm thêm một phim (17992). **Đã loại** (đo ở trên): quy tắc prompt, sửa tóm tắt Bible, tăng mức suy nghĩ, đổi sang glm, chỉ đánh dấu chỗ đổi giọng.

### T092: kiểm trên phim thứ hai (17992, tập 269–297) (2026-12-13)

**Vì sao.** Mã giọng mới được đo trên một phim, ngưỡng 0,60 lại chọn trên chính phim đó. Tuan đồng ý nghe chấm thêm phim này.

**Đã làm.** Dịch 17992 bốn lượt bằng mã của commit T092, hai lượt có mã giọng (`p3-ids1`, `p3-ids2`) và hai lượt không (`p3-off1`, `p3-off2`), vào `work/e5-diarization/runs/` (job gốc không đổi), đúng tên phim như app truyền (`DUB_SERIES_TITLE`; job này không dùng tên tệp làm gợi ý nên không đặt `DUB_SOURCE_TITLE`). Cách chạy: `qa/e5_voice/run_job.sh`. Trang nghe: `qa/e5_voice/make_compare_page.py` chọn 37 cặp dòng liền nhau: 25 cặp **X** là toàn bộ chỗ hai kiểu trái nhau về "cùng người hay khác người" (23 cặp mọi lượt đều nhất quán, 2 cặp chỉ tính lượt có nêu tên), nên mỗi đáp án của người nghe đúng cho một kiểu và sai cho kiểu kia; 12 cặp **V** lấy ngẫu nhiên, một nửa cụm giọng nói cùng người, một nửa nói khác, để đo cụm giọng trên phim không dùng để chọn ngưỡng. Trang không hiện nhãn model; khóa ở `qa/e5_voice/listen-17992-key.json`.

**Đợt chạy đầu bị hỏng, không dùng (`p2-*`).** Bản đầu của `run_job.sh` đọc tên phim trước khi đặt `PYTHONIOENCODING`, Python lỗi mã hóa cp1252 và `export X=$(...)` nuốt lỗi, nên cả bốn lượt chạy với tên rỗng: không nạp sổ thuật ngữ bộ phim, không có tên tệp. Kiểm chứng độc lập phát hiện trước khi Tuan nghe. Nay script đặt mã hóa trước và dừng nếu tên rỗng. Trang và khóa của đợt đó giữ ở `work/e5-diarization/probe/listen-17992*-notitle.*`, output ở `runs/p2-*`.

**Số đo có sẵn (chưa phải độ đúng).** Dòng người nói "?": có mã giọng 3 và 10, không mã giọng 0 và 10, tức trên phim này mã giọng không làm "?" tăng rõ như ở 22496. Token: có mã giọng 349/313 nghìn vào, 142/121 nghìn ra; không mã giọng 353/265 nghìn vào, 157/130 nghìn ra. Số khối bị cắt đôi 3 và 2 so với 4 và 1. Thời gian 547/512 s so với 551/575 s. Hai lượt mỗi kiểu nên chưa thấy khác biệt về chi phí.

**Cách chấm khi có đáp án.** Trên cặp X: đếm đáp án của Tuan trùng với kiểu nào. Cặp X được chọn từ chính bốn lượt này nên chỉ dùng để so hai kiểu, không phải độ đúng chung của bản dịch. Hai điểm lệch cần nhớ khi đọc kết quả: 20/25 cặp X là "có mã giọng nói khác người, không mã giọng nói cùng người" (5 cặp ngược lại), nên người hay đoán "khác" khi không chắc sẽ nghiêng điểm về phía mã giọng (chọn "Không rõ" khi không chắc); ô "Hiện bản dịch" dùng bản dịch gốc của job (làm không có mã giọng), nên để tắt. Trên cặp V: cụm giọng đúng bao nhiêu trên 12.

**Kết quả (Tuan nghe 37/37 cặp, không cặp nào "không rõ"; 19 cùng người, 18 khác).** Đáp án ở `qa/e5_voice/listen-17992-answers.txt`, chấm bằng `python qa/e5_voice/score_compare.py` (không gọi cloud).

| Đo | Có mã giọng | Không mã giọng |
|---|---|---|
| 25 cặp X (hai kiểu trái nhau) | đúng 14 | đúng 11 |
| Từng lượt, mọi cặp lượt đó có nêu tên | 24/36, 22/35 | 21/37, 21/36 |

- Có mã giọng nhỉnh hơn ở mọi lượt (tính cả cặp không nêu tên là sai: 24 và 22 so với 21 và 21 trên 37), nhưng chênh 14 so với 11 không phân biệt được với may rủi (kiểm định dấu p = 0,69). Trên 25 cặp này có 15 cặp thật sự khác người, nên trả lời "khác" cho mọi cặp được 15/25, hơn cả hai kiểu. Kết luận đúng mức: **chưa thấy lợi ích** trên phim này, không phải đã chứng minh là vô ích.
- **Cụm giọng trên các cặp đã nghe**: đúng 21/37 (cụm nói "cùng" đúng 7/11, nói "khác" đúng 14/26). Mẫu này **không ngẫu nhiên**: 25/37 là đúng chỗ hai kiểu trái nhau (khoảng 6 % số cặp liền nhau của phim), tức các cặp khó. 31/40 của 22496 cũng là mẫu chọn theo cách khác (30 cặp cờ giọng, 2 cặp loại khác, 8 đối chứng), nên hai con số **không so được với nhau**.
- Phần duy nhất lấy ngẫu nhiên là 12 cặp V (lấy ngoài 25 cặp X, một nửa cụm nói cùng, một nửa nói khác; vì đã bỏ chỗ hai kiểu trái nhau nên phần bản dịch trên đó không so được hai kiểu): cụm đúng 7/12 (nói cùng 5/6, nói khác 2/6). Trên chính 12 cặp đó bản dịch đúng 10/11 và 9/12 khi có mã giọng, 10/12 và 10/11 khi không (mẫu số là số cặp lượt đó có nêu tên). Mẫu quá nhỏ để kết luận.
- Model có mã giọng đi theo cụm trên 32/36 cặp. Khi cụm sai, nó sai theo cụm ở 12/15 cặp; chiều ngược lại, trên 23 cặp X mà model theo cụm, theo cụm đúng 13 lần và sai 10 lần. Ví dụ sai theo cụm, cặp 18 (dòng 442–443): dòng 443 là Hồ Lão Ma (Tuan ghi chú); hai lượt không mã giọng đều ghi 胡老魔, hai lượt có mã giọng đều ghi hoàng đế (người nói dòng 442).
- **Ngưỡng cụm**: trên các cặp đã nghe, cosine giữa hai dòng có trung vị 0,47 khi cùng người và 0,42 khi khác người (22496: 0,37 và 0,24); số này chỉ nói về các cặp đã nghe, không phải mọi cặp liền nhau. Tám ngưỡng từ 0,4 đến 0,8 cho 17–23/37 trên 17992; mẫu lại được dựng quanh ngưỡng 0,60 nên lượt quét không trung lập. Ở 22496 ngưỡng 0,60 là tốt nhất (31/40) và chính phim đó đã dùng để chọn nó.
- Âm thanh nhúng đã là `vocals.wav` đã tách nền. Cụm giọng trên phim này có yếu hơn trên 22496 hay không thì **chưa đo được** (hai mẫu không so được).

**Giới hạn của phép đo.** 25 cặp X được chọn đúng chỗ hai kiểu trái nhau; số đúng ở đây không phải độ đúng chung của bản dịch. Mỗi kiểu mới hai lượt. Chỉ đo "cùng hay khác người", không đo tên người nói đúng hay câu tiếng Việt hay hơn.

**Đề xuất, chờ Tuan.** Giữ `DUB_CLOUD_VOICE_IDS` tắt mặc định và **chưa đóng gói CAM++ vào app**: lợi ích thấy ở 22496 chưa được chứng minh trên 17992. Đề xuất đóng gói ở mục trên được rút. Hướng còn lại, **chưa thử**: đo một mô hình nhúng giọng khác trên chính 77 cặp đã nghe của hai phim (chạy trên máy, không tốn token, cần tải thêm mô hình); chỉ đáng dịch thử lại nếu nó tách cùng/khác người rõ hơn CAM++ trên **cả hai** phim.

### T092: thử mô hình nhúng giọng khác, wespeaker (2026-12-13)

**Vì sao.** CAM++ tách giọng kém trên 17992. `pyannote/wespeaker-voxceleb-resnet34-LM` (đi kèm pyannote) đã có sẵn trong cache Hugging Face nên đo được mà không tải gì. ERes2NetV2 **chưa tải**, chờ Tuan đồng ý. Mục trên đặt điều kiện chỉ dịch thử lại nếu mô hình mới tách rõ hơn CAM++ trên **cả hai** phim; wespeaker **không đạt** ở AUC của 22496 (0,83 so với 0,87) nhưng vẫn được dịch thử vì hơn ở phân cụm với ngưỡng lấy chéo, là cách app dùng giọng.

**Đo riêng phần giọng** trên 77 cặp Tuan đã nghe (`qa/e5_voice/embed_lines_wespeaker.py`, khoảng 9 s CPU mỗi phim; `compare_embeddings.py`, không gọi cloud). AUC là xác suất cặp cùng người có cosine cao hơn cặp khác người (0,5 là không có thông tin).

| Đo | CAM++ | wespeaker | Trung bình hai cosine |
|---|---|---|---|
| AUC 22496 / 17992 | 0,87 / 0,59 | 0,83 / 0,67 | 0,87 / 0,64 |
| Phân cụm trên 17992, ngưỡng chọn trên 22496 | 21/37 | 27/37 | 20/37 |
| Phân cụm trên 22496, ngưỡng chọn trên 17992 | 26/40 | 28/40 | 28/40 |

Phần hơn của wespeaker trên 17992 **chưa rõ về thống kê**: trong 37 cặp, chỉ wespeaker đúng ở 8 cặp, chỉ CAM++ đúng ở 2 cặp (McNemar p = 0,11); chênh AUC có khoảng tin cậy 95 % từ −0,07 đến +0,24 (hai số này do lượt kiểm chứng độc lập tính). Hai số trên 22496 còn phụ thuộc cách phá hòa: nhiều ngưỡng cùng tốt nhất trên 17992, script lấy ngưỡng nhỏ nhất; các ngưỡng hòa cho CAM++ 26–28/40 và wespeaker 28–31/40.

**Dịch cả phim** với thẻ giọng wespeaker, hai lượt mỗi phim, ngưỡng lấy từ phim kia (22496 dùng 0,65; 17992 dùng 0,675). App không đổi: `worker_distance.py` chỉ đặt lại `VOICE_DISTANCE` khi chạy đo; `run_job.sh ... wespeaker:<ngưỡng>`. Output `work/e5-diarization/runs/w{1,2}-{22496,17992}/`, chấm bằng `python qa/e5_voice/score_wespeaker.py`.

| Đo (cặp không nêu tên tính là chưa đúng) | Không mã giọng | CAM++ | wespeaker |
|---|---|---|---|
| 22496, đúng trên 40 cặp | 24, 25, 25 | 25, 30, 31 | 21, 23 |
| 22496, đúng trên số cặp có nêu tên | 24/40, 25/40, 25/40 | 25/33, 30/37, 31/36 | 21/26, 23/28 |
| 22496, dòng 34–38 đúng người | 5, 0, 0 /5 | 5, 1, 5 /5 | 5, 5 /5 |
| 22496, dòng người nói "?" (trên 483) | 9, 9, 3 | 48, 31, 31 | 94, 95 |
| 17992, đúng trên 37 cặp | 21, 21 | 24, 22 | 21, 25 |
| 17992, dòng người nói "?" (trên 505) | 0, 10 | 3, 10 | 33, 9 |

Ba lượt CAM++ trên 22496 là `ids1`, `ids2`, `ids3`; `ids2` chạy trước khi sửa chỗ khối bị cắt đôi (ca 34–38 đúng 1/5 là do đó).

- So sánh trên 22496 **lệch ngưỡng**: CAM++ chạy ở 0,60 là ngưỡng chọn trên chính 22496, còn wespeaker chạy ở 0,65 lấy từ 17992. Trên 17992 cả hai đều dùng ngưỡng lấy chéo.
- wespeaker đúng cao trên các cặp **có nêu tên** ở 22496 (21/26 và 23/28) nhưng bỏ trống 12–14 trong 40 cặp và để "?" khoảng 20 % số dòng. Vì sao nhiều "?" hơn thì **chưa kiểm**.
- Trên 17992, giọng tách tốt hơn khi đo riêng (27/37 so với 21/37) nhưng bản dịch không đúng hơn rõ: 21 và 25 so với 21 và 21 khi không mã giọng.
- Ca Hồ đường chủ đúng cả 2/2 lượt.

**Giới hạn.** 77 cặp được chọn theo chính kết luận của CAM++ và của các lượt dịch có CAM++ (bất lợi cho CAM++ khi đo riêng phần giọng, và không phải mẫu ngẫu nhiên). Mỗi kiểu hai lượt. Câu tiếng Việt hay hơn hay không chưa đo.

**Đề xuất, chờ Tuan.** Giữ cờ tắt và chưa đóng gói mô hình giọng nào: **chưa thấy bản dịch đúng hơn** với wespeaker. Điều này không chứng minh mô hình nhúng khác cũng vô ích: mới thử một mô hình, hai lượt mỗi phim, ngưỡng chọn theo phân cụm chứ không theo bản dịch, và các lượt cùng cấu hình chênh nhau nhiều (17992: 21 và 25 cặp đúng, 33 và 9 dòng "?"). Lựa chọn cho Tuan:

- **Dừng ở đây**: không tốn thêm gì; bỏ ngỏ khả năng một mô hình giọng khác giúp được.
- **Đo ERes2NetV2**: phải tải mô hình; đo riêng phần giọng không tốn token, còn muốn biết bản dịch có đúng hơn thì thêm bốn lượt dịch (các lượt wespeaker tốn khoảng 1,1 triệu token vào và 0,43 triệu ra).

### T092: kết luận, dừng hướng nhận giọng (Tuan quyết, 2026-12-13)

Tuan đồng ý dừng hướng nhận giọng và tiếp tục hướng thêm khung hình. Không tải và không thử ERes2NetV2, không đóng gói CAM++ hay wespeaker vào app. Đề xuất "chờ Tuan" ở các mục T092 bên trên đã được trả lời bằng quyết định này.

- **Đã đạt:** biết nguyên nhân ca Hồ đường chủ (chỉ đọc chữ thì không thấy đổi người nói), và mã giọng theo dòng sửa được ca đó.
- **Lý do dừng:** lợi ích không thấy rõ trên phim thứ hai, với cả CAM++ lẫn wespeaker; wespeaker còn để trống người nói nhiều ở 22496.
- **Chưa biết:** mô hình nhúng khác có khá hơn không (chưa thử).
- **Còn lại trong repo:** cờ `DUB_CLOUD_VOICE_IDS` và `DUB_CLOUD_VOICE_HINTS` tắt mặc định, app chạy như trước khi có hai cờ. 77 cặp dòng Tuan đã nghe (`qa/e5_voice/listen-22496-answers.txt`, `listen-17992-answers.txt`, kèm tệp khóa) dùng được làm mốc đo cho hướng khác về gán người nói: cùng người hay khác người giữa hai dòng liền nhau; mẫu không ngẫu nhiên.

## Đối chiếu tài liệu "Tối Ưu AI Dịch Phim" (2026-12-12)

Người soạn: Claude. Người đọc: Tuan. Nguồn: tệp `Tối Ưu AI Dịch Phim.txt` (khoảng 480 dòng, đề xuất quy trình 5 request trên DeepSeek-V4.1-Flash). Đối chiếu với `origin/main` (PROMPT v15, Bible v8) và với bản đang sửa dở trên máy của Tuan (chưa vào Git, đọc ở chế độ chỉ đọc: PROMPT v16 có quy tắc cấp bậc, `review_names` chốt tên bằng cloud, Bible `address` hai chiều theo một thứ hạng). Nhánh `claude/parallel-parts` (nhóm khối, chưa đẩy lên GitHub) đọc qua commit `e8132e3`.

**Cách đọc tài liệu**: nhiều số trong tài liệu là mô phỏng hoặc từ nguồn tôi chưa mở (bảng chi phí tự ghi "mô phỏng", một nguồn ghi `unknown_url`, các nghiên cứu năm 2026 tôi không kiểm chứng được). Tôi chỉ coi là chứng cứ những gì đo trong repo; còn lại là giả thuyết cần đo. Điểm yếu lớn nhất: tài liệu mô tả một pipeline *dịch xong rồi mới hỏi người nói, bật suy nghĩ mặc định, nhồi cả khối trước, tự sửa hai vòng*; app hiện tại không làm như vậy (bảng dưới), nên phần lớn "điểm nghẽn" của tài liệu không áp dụng.

### 1. Năm điểm nghẽn của tài liệu so với app

| Điểm nghẽn tài liệu nêu | Thực tế trong app | Kết luận |
|---|---|---|
| 1. Thinking bật mặc định làm tăng 2,5 lần chi phí, nên tắt ở lượt dịch chính | App đã đặt mức tường minh `low` (Tuan chọn 2026-12-08). Đo đọc mù Lưu Dân 325 câu: tắt 11,4 %, `low` 4,5 %, `medium` 4,1 %, `high` 3,2 % câu lỗi; lượt chính không suy nghĩ thử lại 2026-12-11 vẫn lỗi gấp khoảng hai | **Giữ**. Không thử lại (đã loại, số đo ở mục "Mức suy nghĩ"). Chưa kiểm: proxy có bỏ qua `temperature` khi suy nghĩ bật như API chính thức không (app gửi 0,2 / 0,35) |
| 2. Bible một request trên Flash bị Context Rot, nên Map-Reduce bằng V4-Pro | Bible một request không suy nghĩ, tách phần khi quá 60.000 ký tự (`BIBLE_PART_CHARS`), phần sau chỉ trả cái mới (`BIBLE_PRIOR`); sau đó có lớp app: `reconcile_names`, `clean_aliases`, kho tên series, và (bản đang sửa) `review_names`. Tuan chưa có API V4 Pro | **Chưa đổi**; xem T086: phải đo xem Bible Flash có chuẩn không, không giả định |
| 3. Khối 80 dòng cố định, nhồi cả khối trước | Khối cắt theo khoảng lặng cảnh (48 đến 96 dòng, `plan_batches`), lịch sử *đã sửa* của mọi khối trước, đọc trước 4 dòng. Đo T066 trên DeepSeek: 40 dòng 11,2 %, 60 dòng 8,0 %, 80 dòng 8,0 %, 120 dòng 10,4 %; 50 dòng thử lại 2026-12-11 tệ hơn. Số liệu của tài liệu về 10 đến 100 dòng là của Qwen2.5 7B/72B trên phụ đề không có ID | **Giữ 80**, không đề nghị 35 (cửa sổ ±5 thay lịch sử cũng đã bị loại: Tuan ưu tiên chất lượng, model thấy toàn bộ lịch sử) |
| 4. Hỏi nhãn người nói *sau* khi dịch | Mỗi dòng trả lời `số|người nói>người nghe|tiếng Việt`; luật prompt buộc quyết định ai nói với ai trước khi chọn xưng hô; thiếu cột nhãn thì hỏi lại (`label_retries`); `speaker_notes` và `address_notes` đưa nghi ngờ về cho model dưới dạng gợi ý | **Không áp dụng**. Phần đáng lấy từ ý này là *tín hiệu giọng nói thật* (T088) |
| 5. Tự soát toàn khối rồi sửa hai vòng bằng cùng model | Một lượt soát cả khối (chỉ trả dòng cần đổi, không giải thích), chỉ nhận khi số vấn đề tất định không tăng và không mất tên/thuật ngữ của Bible; các vòng sau chỉ gửi lại dòng có lỗi *tất định* kèm ghi chú, tối đa hai vòng | **Phần lớn đã có**. Chưa biết lượt soát giúp hay hại: xem T087 |

### 2. Những ý khác của tài liệu, đã có hoặc không đáng làm lúc này

- **Ngân sách âm tiết `[≤N]`, trần 1,15 lần, dòng vượt bị gửi lại**: đã làm và bật mặc định (T069). Tài liệu đặt hệ số theo 4,8 âm tiết/giây; app đo trực tiếp giọng đọc thật. Việc chưa làm: kéo dài khe đọc theo khoảng lặng phía sau (T089).
- **Cổng cứng / cờ mềm**: `line_problems` (cứng: dòng rỗng, chữ Hán, Pinyin, từ ngoại, mất phủ định, mất số lượng, `ngươi` với bề trên, quá dài) và `speaker_notes`/`address_notes` (mềm, hỏi lại một lần rồi theo model) đã tách đúng như tài liệu khuyên. Cổng phủ định cố ý hẹp (chỉ 不是 trần thuật) để tránh báo oan (不得不 nằm trong danh sách miễn của `postcheck_rules`; 差点没 và 好不容易 tôi chưa thấy trong danh sách đó, chưa kiểm xem luật cứng nào của app có báo oan chúng). Còn thiếu rất nhỏ: nghĩa của `打X折` (打八折 là giảm 20 %); số 万/亿 đã có `missing_numbers`. Chỉ đáng thêm kèm test khi có phim hiện đại (hiện chưa có mẫu).
- **Bible theo thể loại, cặp xưng hô có hướng, tên chuẩn một cách viết, kho tên theo series**: đã có (`profiles/*.json`, `address`, `series_glossary.py`). Bản đang sửa dở bắt thêm lỗi đảo cấp bậc, đúng loại lỗi tài liệu coi là nghiêm trọng nhất; không đề xuất gì thêm ở đây.
- **Bảng bẫy "convert" (把, 被, trật tự định ngữ, viết tắt như 北大)**: một phần nằm trong luật prompt và profile; các bẫy viết tắt và `被` chủ yếu nảy sinh ở phim hiện đại mà repo chưa có mẫu để đo. Không thêm luật vào prompt khi không đo được (prompt dài thêm là rủi ro đã được chính tài liệu cảnh báo).
- **Giờ thấp điểm giảm 50 %**: khớp với bảng giá trong bộ nhớ dự án (peak 0,30 / 0,006 / 1,20; off-peak 0,15 / 0,003 / 0,60 mỗi 1 triệu token). Tuan ưu tiên chất lượng trước chi phí nên chưa làm.
- **MetricX, đo bằng BLEU, giám khảo LLM làm điểm tuyệt đối**: đã loại hoặc không dùng (T069). Ý hay là cho **code** cộng điểm phạt cố định (nặng −10, vừa −5, nhẹ −1) thay vì để LLM cộng; áp dụng vào cách chấm thí nghiệm (T090).

### 3. Đề xuất, xếp theo ưu tiên

Tất cả đều cần đo trước khi đổi mặc định. Chưa đề xuất nào trái quy tắc dự án; cái nào chạm vào hướng đã bị loại hoặc đã đo thì ghi rõ.

**T085 (ưu tiên 1) Nhóm khối cho phim trên 60 phút, kèm trần ngữ cảnh** (Tuan đồng ý hướng này 2026-12-12, điều kiện: giữ chất lượng và không chạm giới hạn đầu vào của model).
- *Làm gì*: bỏ cách cắt phần 30 phút (`plan_segments`, đuôi 40 dòng chỉ có tiếng Trung, phần cuối gộp tới khoảng 63 phút) và dùng chung `plan_block_groups` với phim ngắn, tức nhóm cân theo số dòng và đuôi 40 dòng có bản nháp tiếng Việt. Số nhóm = max(làm tròn(số khối / 3) giới hạn 2 đến 6, ⌈số dòng / `DUB_CLOUD_GROUP_MAX_LINES`⌉), với trần mặc định đề nghị **800 dòng mỗi nhóm**; các nhóm vượt `max_concurrent` thì xếp hàng. `history_from` giữ làm lưới an toàn thứ hai.
- *Vì sao có trần*: mỗi dòng lịch sử tốn khoảng **46 token** đầu vào (đo từ `work/cloud-requests.jsonl`, 17 lượt chạy khối đầu đến khối cuối, 42 đến 49 token/dòng, phần cố định khoảng 3.000 đến 3.700). Với `blocks/3` giới hạn 6 nhóm, phim 6 giờ (khoảng 7.200 dòng, 20 dòng/phút) sẽ có nhóm 1.200 dòng, khối cuối đọc khoảng 58.000 token; phim 10.000 dòng thành 6 nhóm 1.700 dòng, khoảng 82.000 token, **lớn hơn đỉnh 70.086 token** có trong log hiện tại và lớn hơn mọi nhóm của cách 30 phút (tối đa khoảng 1.300 dòng, 63.000 token). Trần 800 dòng ≈ 40.000 token, thấp hơn cả hai. Giới hạn 1 triệu token của model (theo tài liệu và bài báo, tôi chưa kiểm) không phải ràng buộc; ràng buộc là chất lượng đọc hiểu khi ngữ cảnh dài (tài liệu dẫn LongBench-V2 45,2 của Flash, chưa kiểm chứng), nên 800 là điểm xuất phát để đo chứ không phải hằng số đã chứng minh.
- *Dữ liệu sẵn có*: trên máy Tuan có hai lượt dịch của phim 3.712 dòng (rất có thể cùng một phim, chưa kiểm): tuần tự 12,6 triệu token vào / 4.500 s, và theo phần 30 phút 4,1 triệu token vào / 1.497 s, cả hai 49 khối. Chưa ai đọc so hai bản. Phim 3.859 dòng một luồng: 14,1 triệu token vào / 3.459 s.
- *Rủi ro chính*: các nhóm không thấy lịch sử của nhau, nên nhân vật phụ hoặc vật phẩm không có trong Bible có thể bị dịch khác nhau giữa các nhóm; số ranh giới nhiều hơn cách 30 phút khi phim 1 đến 2 giờ (6 nhóm thay vì 2 đến 4 phần). Đây là lý do 10 phút song song từng bị loại (`DUB_CLOUD_PART_MINUTES`, token ra +30 đến 60 %, mỗi phần chỉ thấy lịch sử riêng).
- *Đo (E6)*: xem mục 4.

**T086 (ưu tiên 1) Bộ chấm Bible, để quyết định giữ Flash**
- *Làm gì*: Claude tự đọc transcript chuẩn của sáu đoạn (`qa/gold`) *trước khi mở Bible*, ghi đáp án (nhân vật có tên nói từ 3 lần trở lên, bí danh, giới tính, cặp xưng hô hai chiều có cấp bậc, thuật ngữ riêng); rồi chấm Bible do app dựng. Ba lần dựng cho mỗi đoạn để đo độ ổn định (ghi nhận hiện nay: dựng lại Bible có thể đổi tên).
- *Tiêu chí đề nghị cho "chuẩn"* (Tuan xác nhận hoặc đổi): 0 cặp đảo cấp bậc; 0 mục `fixes` làm hỏng một từ đúng; nhân vật nói nhiều bị bỏ sót hoặc bị gộp nhầm không quá 1 mỗi đoạn; mục thuật ngữ sai không quá 3 % số mục; ba lần dựng không khác nhau ở cặp xưng hô hoặc tên nhân vật chính. Nếu đạt thì giữ Flash và không cần V4 Pro. Nếu không đạt thì ghi rõ lỗi nằm ở loại nào (điển cố, cấp bậc, tên) rồi mới quyết định thêm bước hay xin API Pro.
- *Chuẩn bị sẵn*: tách biến môi trường model riêng cho Bible (`DUB_CLOUD_BIBLE_MODEL`, mặc định bằng model chính) để khi có API Pro chỉ cần đặt một biến; chưa đổi hành vi nào. Thử Bible có suy nghĩ đã đo ở T069 (không bên nào rõ ràng hơn, một đoạn 326 dòng); đo lại bằng bộ chấm mới vì cỡ mẫu trước nhỏ.

**T087 (ưu tiên 2) Đo xem lượt soát hiện tại giúp hay hại, rồi mới thiết kế lại**
- *Dữ kiện*: lượt soát đổi khoảng 3 đến 14 % số dòng (thường quanh 6 %: 246/3.859, 203/3.712, 729/10.713, 69/505; từ `*.cloud-stats.json` trong thư mục job, ngoài Git). Chưa có số nào cho biết các thay đổi đó đúng hay sai.
- *Làm gì*: ghi mọi cặp (nguồn, trước soát, sau soát) của lượt chạy cơ sở; Claude đọc mù từng thay đổi: tốt hơn, ngang nhau, hay tệ hơn (sai nghĩa, mất phủ định, đảo xưng hô). Chỉ khi tỷ lệ "tệ hơn" đáng kể (đề nghị > 10 % số thay đổi) hoặc có lỗi nặng còn sót mà soát bỏ qua thì thử biến thể nhẹ hơn của tài liệu: lượt critic chỉ trả `id|loại|mức|lý do ≤ 15 từ`, rồi một lượt vá chỉ chạm đúng các dòng được nêu (app ghép lại). Biến thể này thêm một request cho khoảng một nửa số khối.
- *Cảnh báo về chứng cứ*: tài liệu dẫn các con số (31,5 %, +2,63 xCOMET, +3,04 COMET) từ các bài tôi không kiểm; chúng đo trên tác vụ khác (dịch văn bản, không phải thuyết minh Trung–Việt), nên không dùng làm lý do đổi.

**T088 (ưu tiên 2) Nhãn giọng nói [S1]/[S2] từ tách người nói (diarization)**
- *Vì sao*: app chỉ biết nam/nữ của từng câu, không biết hai người nam là một hay hai người. Lỗi "sai chủ thể" và gán nhầm người nói là loại còn sót trong T068 (p2t1 dòng 743, 745) và là loại lỗi nặng ở lượt đọc 07-12 (92 trên 922 câu lỗi). Bản dịch hiện suy ra người nói từ ngữ cảnh và nam/nữ; một nhãn cụm giọng ổn định (cùng giọng = cùng người) là tín hiệu mà prompt chưa có, và app đã có sẵn `vocals.wav` đã tách nền.
- *Làm gì (chỉ khả thi, chưa nối vào pipeline)*: chạy CAM++ (3D-Speaker) hoặc pyannote trên `vocals.wav` của 2 đến 3 đoạn gold, gán cụm cho từng dòng, so với nhãn người nói của model và với đọc của Claude ở những dòng hai bên bất đồng. Đo độ tinh khiết cụm và số dòng sửa được. Số DER trong tài liệu (4,7 % hai người, 8,0 % nhiều người) là số của tác giả mô hình, chưa kiểm trên phim của dự án. Chỉ nối vào Request nếu đo cho thấy cụm giúp thật; phải chạy GPU nối tiếp (một GPU duy nhất) và là luồng chạy trên máy Tuan.
- *Ghi chú*: bước này thêm một mô hình cần tải; Tuan đã cho phép tải tài nguyên tự do cho dự án.

**T089 (ưu tiên 3) Khe đọc dài hơn khi có khoảng lặng**
- `SLOT_TAIL_MS` cố định 650 ms (`reading_slots` và bước xuất `fit` phải giống nhau). Khi khoảng lặng sau thẻ dài (vài giây), cho khe dài tới một trần (đề nghị 1,5 s) để dòng ngắn bớt phải rút gọn. Còn lại 6,4 % dòng bị tăng tốc quá 1,15 lần ở Cóc Vàng (T069), chủ yếu là thẻ rất ngắn; đây là phần có thể cải thiện mà không đụng vào lời dịch. Đổi cả `backend/cloud_translate.py` và `src/media.rs`, nên cần test hai bên cùng khe; hiệu quả cần đo bằng báo cáo `qa/speedup_report.py`.

**T090 (ưu tiên 3) Cách chấm thí nghiệm có thể so sánh**
- Dòng mô hình trả lời khác nhau giữa hai lượt chạy cùng cấu hình khoảng 45 % (đo ở thí nghiệm phần song song), nên một so sánh trên một đoạn 300 dòng không phân biệt nổi chênh 2 điểm phần trăm: với tỷ lệ lỗi khoảng 8 % và 600 dòng mỗi nhánh, sai số chuẩn khoảng 1,6 điểm; trên cả sáu đoạn (4.357 dòng) khoảng 0,6 điểm. Vì vậy: mỗi nhánh chạy cả sáu đoạn; Claude chỉ đọc mù các dòng hai nhánh khác nhau (`qa/blind_pairs.py`); mỗi lỗi ghi `loại`, `mức` như `errors.csv`; code tự cộng điểm phạt (nặng −10, vừa −5, nhẹ −1 trên 100 dòng); lỗi đảo cấp bậc xưng hô luôn tính nặng. Kiểm định đảo vai (đảo cấp trên và cấp dưới thử xem câu còn xuôi không) của tài liệu dùng làm quy tắc khi đọc xưng hô.

### 4. Vòng thí nghiệm gộp (một lượt, theo yêu cầu của Tuan)

Chạy được trên cloud (không GPU) trừ E5. Ước tính chi phí: phim 602 dòng tốn 0,10 đến 0,20 USD (đo 2026-12-09), nên mỗi nhánh sáu đoạn khoảng 1 đến 1,5 USD, cả vòng dưới 10 USD nếu không tính E6 dài (một phim khoảng 3.700 dòng cỡ 2 đến 4 USD mỗi nhánh).

| Mã | Câu hỏi | Nhánh | Đo | Quyết định phụ thuộc |
|---|---|---|---|---|
| E1 | Bible Flash có chuẩn và ổn định không (T086) | 6 đoạn × 3 lần dựng, `none` so với `low` | bộ chấm Bible ở trên; độ lệch giữa ba lần dựng | Giữ Flash, hay bổ sung bước, hay xin API Pro |
| E2 | Lượt soát giúp hay hại (T087) | lượt cơ sở có ghi diff soát | Claude đọc mù từng thay đổi | Có thiết kế lại soát hay không |
| E3 | Critic nhẹ + vá tối thiểu (chỉ chạy nếu E2 cho thấy cần) | cơ sở so với critic | điểm phạt, số request, token | Có bật biến thể không |
| E5 | Nhãn cụm giọng có giúp không (T088) | khả thi trên 2 đến 3 đoạn, máy Tuan | độ tinh khiết cụm; số dòng sửa được | Có nối vào Request không |
| E6 | Nhóm khối cho phim dài giữ được chất lượng và an toàn ngữ cảnh không (T085) | phim 3.712 dòng: tuần tự (có sẵn), phần 30 phút (có sẵn), nhóm 6, nhóm 2 (đẩy ngữ cảnh lên khoảng 85.000 token để thấy giới hạn) | số cách viết khác nhau của cùng tên và thuật ngữ giữa các nhóm; lệch `ta`/`tôi` theo cặp; vấn đề tất định; Claude đọc mù mẫu quanh ranh giới nhóm và các dòng khác nhau; token vào tối đa mỗi request; thời gian | Có thay `plan_segments`; giá trị trần 800 dòng |

E4 (khe đọc dài hơn, T089) chạy riêng bằng `qa/speedup_report.py` sau khi nhánh có số dòng của E1 đến E3 ổn định. Không thử lại: lô 35 hoặc 50 dòng, tắt suy nghĩ ở lượt chính, `[≤N]` bỏ, cửa sổ ±5 thay lịch sử, Bible Map-Reduce bằng V4 Pro (không có API), MetricX.

**Chưa đo ở lượt này**: toàn bộ số trong mục 3 về lượt soát (3 đến 14 %) lấy từ file thống kê của job, chưa kiểm chất lượng; 46 token/dòng đo trên 17 lượt chạy từ log gần đây; chưa chạy lại bất kỳ nhánh nào từ tài liệu.

### 5. Kết quả E1: Film Bible bằng Flash (2026-12-12, T086)

Chi tiết số đo và hạn chế ở `qa.md` T086. Tóm tắt: sáu đoạn × ba lần dựng (18 Bible), chấm mù bởi các luồng Claude đọc.

- **Điểm chính**: không có lần dựng nào đảo cấp bậc của nhân vật chính, không có mục `fixes` nào làm hỏng chữ đúng, tên nhân vật chính giống nhau ở cả sáu đoạn, thể loại gần như luôn đúng. Hai lần dựng ở p1t2 có `司马义→姬仓: ta/ngươi`, nhưng đó là mục người chấm tự thêm sau khi mở Bible, và quan hệ ấy đổi giữa đoạn (lộ thân phận) nên một cặp tĩnh không biểu diễn đúng.
- **Chỗ không đạt**: thiếu nhân vật chỉ có danh xưng (婶娘, 大伯, 三姐, 县令), cặp có người nghe là nhóm vô danh, vài thuật ngữ sai hình thức hoặc nghĩa (1 đến 4 mục mỗi đoạn), sắc thái xưng hô lệch ở cặp phụ (trẻ gọi người lớn `con/cháu`), và **độ ổn định thấp giữa các lần dựng** (cặp xưng hô giống nhau 0,63, glossary 0,62, `fixes` 0,75).
- **Khuyến nghị**: **giữ Flash cho Bible, chưa cần V4 Pro.** Lỗi quan sát được là độ phủ và nhiễu, không phải sai cấp bậc hay sai tên chính; chưa có bằng chứng V4 Pro sửa được loại lỗi này (loại lỗi "thiếu người chỉ có danh xưng" là hệ quả của chính luật prompt hiện tại). Tiêu chí đề nghị cần chỉnh để dùng được: `term_wrong` tính "không quá 1 mục mỗi đoạn" thay vì 3 %; nhân vật chỉ có danh xưng không tính vào `char_missing` (hoặc đổi luật prompt, xem dưới). Tuan quyết.
- **Chưa kiểm**: mức ảnh hưởng của các thiếu sót lên bản dịch (chưa so Bible với bản dịch thật; E2 cho các thay đổi của lượt soát, không cho Bible); bước `review_names` (T082) có bù lỗi `fixes` không; model trả `proper` ở bao nhiêu mục.
- **Thử tiếp, rẻ và đo được trên đúng bộ chấm này** (xếp theo kỳ vọng, đều chạy cloud, mỗi lần dựng khoảng 15 đến 60 giây): (a) dựng ba lần song song rồi gộp (hợp của nhân vật, glossary và `fixes` đã lọc theo tần suất, bỏ phiếu đa số cho từ xưng hô của cặp, cặp chỉ có ở một lần dựng thì giữ nếu có thoại làm chứng) để giảm nhiễu; (b) thêm một luật vào `address` cho trẻ và người nhỏ tuổi gọi người lớn (哥/姐 là em/anh/chị, không phải con/cháu) và cho người nghe là nhóm; (c) cho phép cặp nhân vật chỉ có danh xưng vào `characters` nếu nói từ 5 lượt. Chưa làm: chưa có chứng cứ rằng (a) hay (b) tốt hơn trước khi chạy lại bộ chấm; việc chạy lại tốn thêm công của các luồng đọc (ba lần dựng × sáu đoạn).

### 6. Kết quả E2: lượt soát của một khối giúp hay hại (2026-12-12, T087)

- **Làm gì**: dịch lại sáu đoạn vàng (`van`, `coc`, `p1t1`, `p1t2`, `p2t1`, `luu`; 4 483 dòng) bằng mã v16 (PROMPT v16, BIBLE v8, `deepseek-v4.1-flash`, `low`, dịch tuần tự có lịch sử), ghi mọi thay đổi lượt soát đã nhận vào `translation.json.review-diffs.json` (gốc, trước, sau, nhãn người nói). Sáu luồng Claude đọc mù (A/B xáo ngẫu nhiên, đáp án để riêng), mỗi mục chấm A, B, `=` hoặc cả hai đều sai, và cờ `sev` 1 nếu bản được chọn vẫn sai nghĩa nặng. Gói đọc ở `translate-research/e2-review/`, đáp án ở `qa.md` T087.
- **Số đo** (361 thay đổi trên 4 483 dòng, 8,1 %): sau soát **tốt hơn 218 (60 %)**, ngang 77 (21 %), **tệ hơn 64 (18 %)**, cả hai sai 2. Theo đoạn, tệ hơn: van 3/37, p1t1 6/39, p1t2 6/73, luu 16/79, p2t1 14/60, coc 19/73. Tăng ròng khoảng 154 dòng tốt hơn (3,4 % số dòng). Cờ `sev` 1: 5 mục, đều là dòng nguồn hỏng (ASR/OCR) hoặc cả hai bản cùng mất một mệnh đề điều kiện.
- **Nguyên nhân chính của phần tệ hơn**: 37/64 là câu **ngắn đi** (trung bình −0,94 âm tiết; câu tốt hơn dài ra +0,42). 27 trong số 37 là dòng đã vượt ngân sách `[≤N]` (19 dòng vượt ngưỡng cứng 1,25N+1 nên có ghi chú "too long", 8 dòng vượt mềm), và bản soát bỏ chữ để vừa ngân sách: mất `若/既然/至少/再/又/也/连日`, mất chủ ngữ, bỏ thành ngữ. Chỉ 3 thay đổi ngắn đi quá ngân sách là tốt hơn. Nhóm khác: thêm họ vào tên khi gốc gọi tắt (coc: mẹ gọi con "小满" thành "Lâm Tiểu Mãn"), đổi xưng hô (属下 bị bỏ chủ ngữ), thuật ngữ chuẩn bị thay bằng cách nói chung (淬火, 硅酸盐, 九族).
- **Giới hạn của phép đo**: dòng "Trước/Sau" đưa vào gói là bản cuối, nên với các mục liền nhau người đọc thấy bản sau của mục kề bên; cả sáu người đọc đều báo. Mù từng phần. Chỉ đo dòng bị đổi: lỗi nặng mà lượt soát bỏ sót ở dòng không đổi chưa đo (cần E3 mới biết).
- **Kết luận tạm**: lượt soát vẫn có lợi (3,4 % dòng ròng) nhưng phần tệ hơn vượt ngưỡng 10 % đặt trước, nên theo kế hoạch cần thử cách giảm hại. Hướng thử trước E3 (rẻ hơn một critic): sửa chỉ dẫn lượt soát để ngân sách là giới hạn mềm, cấm bỏ điều kiện, phủ định, chủ ngữ và trạng từ, cấm thêm họ vào tên gốc gọi tắt (xem E2b ở `tasks.md` T087). Chưa đụng vào ngân sách `[≤N]` (quyết định T069 của Tuan: cần hỏi nếu muốn nới).
- **Chưa đo lại**: số liệu cũ của batch size, thinking, ngân sách T069 giữ nguyên; trên sáu đoạn này mỗi cấu hình chỉ chạy một lần (chạy lại cùng cấu hình đổi ~45 % dòng), nên tỷ lệ 18 % có sai số vài điểm phần trăm.
- **Lỗi app phát hiện khi chạy (2026-12-12, đã sửa)**: khi request soát của một khối lỗi (`CloudError`, ví dụ 429 hết gói), khối đó được giữ nguyên bản chưa soát và vẫn bị đếm là `reviews`, không có dòng log nào. Nay đếm riêng `review_errors` trong `cloud-stats.json`, ghi một dòng vào stderr (errors.log) với khoảng dòng, và báo tiến độ cuối lượt "N khối không soát được". Chưa đổi hành vi (vẫn chạy tiếp thay vì dừng job); dừng job hay soát lại khi chạy tiếp là quyết định cần hỏi Tuan. Test: `test_review_corrections_are_kept_only_when_no_worse`.

### 7. Kết quả E2b: luật bổ sung cho lượt soát (2026-12-12, T087)

Chạy trên máy của Tuan (Windows), mã ở commit `c973c0e`. Bằng chứng và bảng theo đoạn ở `qa.md` T087/E2b.

- **Làm gì**: dịch lại sáu đoạn vàng (dịch tuần tự, `DUB_CLOUD_PART_GROUPS=0`, PROMPT v16, `deepseek-v4.1-flash`, `low`) với `DUB_CLOUD_REVIEW_RULES=1`. Chạy thêm một lượt **đối chứng** cùng Film Bible và cùng lượt chốt tên nhưng tắt luật, vì mốc 18 % của E2 chấm bằng người đọc và hướng dẫn khác (E2 chấm "ngang" 21 %, hai lượt này 7 đến 9 %) nên không so thẳng được. Mỗi đoạn của mỗi lượt do một subagent Claude Sonnet đọc mù, cùng một hướng dẫn; dòng ngữ cảnh ghi bản **trước soát**, hết lỗ rò của E2.
- **Đối chứng**: lượt đầu dừng lúc 13:25:45 vì API trả `429 TOKEN_PACKAGE_EXHAUSTED` (xong 90 % số dòng); sau khi Tuan lưu key mới, năm đoạn dở chạy tiếp từ checkpoint bằng mã `fc4eb57` (`review_errors` 0). Thay đổi của phần dịch trước khi dừng được dựng lại từ trace và checkpoint; cách dựng này thử trên lượt E2b khớp 424/429 thay đổi thật, không dựng thừa mục nào.

| Sáu đoạn, 4.483 dòng | Đối chứng (không luật) | Có luật |
|---|---|---|
| Số thay đổi của lượt soát | 338 | 429 |
| Tốt hơn | 214 (63,3 %) | 323 (75,3 %) |
| Ngang | 32 (9,5 %) | 29 (6,8 %) |
| **Tệ hơn** | **91 (26,9 %)** | **74 (17,2 %)** |
| Cả hai sai | 1 | 3 |
| Tốt hơn trừ tệ hơn (dòng ròng) | 123 (2,7 % số dòng) | 249 (5,6 %) |
| Thay đổi cắt ngắn ở dòng đã vượt `[≤N]` (đếm bằng code) | 37 | 18 |
| Bản tệ hơn là câu ngắn đi | 42/91 | 18/74 |
| Không tính đoạn `luu`: tệ hơn | 61/257 (23,7 %) | 66/316 (20,9 %) |

- **Đọc kết quả thế nào**: trên cả sáu đoạn, tỷ lệ tệ hơn giảm khoảng 10 điểm phần trăm (khoảng 3 lần sai số chuẩn nếu coi các mục độc lập). Phần lớn mức giảm đó đến từ `luu` (37 % xuống 7 %); năm đoạn còn lại chỉ giảm khoảng 3 điểm, chưa phân biệt được với nhiễu. Để loại khả năng do hai người đọc khắt khe khác nhau, một người đọc thứ ba chấm lại `luu` với thay đổi của cả hai lượt trộn chung (193 mục, không biết mục nào thuộc lượt nào): tệ hơn 35,0 % (đối chứng, phần đã dịch trước khi dừng) so với 8,8 % (có luật).
- **Phần tệ hơn còn lại khi có luật**: lượt soát đổi xưng hô sai ("thảo dân", "bổn quan" khi nói với bạn hoặc kêu cứu; bỏ "thuộc hạ"), thay biệt danh bằng tên riêng (小五 thành "Chu Nhi"), đổi giọng 老娘 thành "ta", thêm "lão trượng", đảo trật tự từ gượng.
- **Kết luận**: luật có lợi (nhiều thay đổi tốt hơn, dòng ròng gấp đôi, cắt ngắn để vừa ngân sách giảm một nửa) và không thấy đoạn nào xấu đi. Phần tệ hơn (17 %) vẫn vượt ngưỡng 10 % đặt trước, nên theo kế hoạch bước sau vẫn là E3 (critic nhẹ) hoặc thêm luật cho xưng hô và biệt danh. **Đề nghị bật `DUB_CLOUD_REVIEW_RULES` mặc định; chờ Tuan quyết, hiện vẫn tắt.**
- **Chưa đo**: mỗi cấu hình một lượt (hai lượt cùng cấu hình khác nhau khoảng 45 % số dòng); người đọc khác nhau giữa hai lượt (cùng mô hình và hướng dẫn), trừ lần trộn ở `luu`; không chấm các dòng lượt soát không đổi.

### 8. Kết quả E6: nhóm khối cho phim dài (2026-12-12, T085)

- **Làm gì**: phim 3.712 dòng, 146 phút, 49 khối (job `…-21052`, chỉ đọc; đầu vào là `translation.json` bỏ `vi` và `speaker_guess`, chữ Hán trùng `asr.json`). Cả ba nhánh dùng chung Film Bible và lượt chốt tên của nhánh (a). `DUB_SOURCE_TITLE` đặt bằng tên tệp (job gốc tắt gợi ý theo tên tệp). Nhánh: (a) 6 nhóm khối; (b) 2 nhóm, bỏ trần; (c) phần 30 phút (mặc định hiện tại). Ba nhánh chạy cùng lúc, mỗi nhánh một lượt, `max_concurrent` 8.

| | (a) 6 nhóm | (b) 2 nhóm | (c) phần 30 phút |
|---|---|---|---|
| Số dòng mỗi nhóm | 591 đến 645 | 1.844 và 1.868 | 728 đến 1.386 |
| Thời gian dịch | **612 s** | 1.698 s | 1.258 s |
| Request | 171 | 147 | 153 |
| Token vào tối đa một request | **41.121** | 92.231 | 70.359 |
| Token vào / trúng cache | 3,29 triệu / 63 % | 6,94 triệu / 84 % | 4,46 triệu / 74 % |
| Token ra | 677k | 667k | 650k |
| Request hết `max_tokens` (suy nghĩ, được tách hoặc hỏi lại) | 13 | 11 | 12 |
| Chi phí theo giá 0,30 / 0,006 / 1,20 USD | 1,19 | 1,17 | 1,14 |
| Dòng còn vấn đề tất định | 17 | 12 | 11 |
| 990 lượt nhắc 76 tên/thuật ngữ Bible: đúng dạng / viết khác / không nêu | 980 / 2 / 8 | 978 / 2 / 10 | 976 / 4 / 10 |
| Cặp người nói đổi ta/tôi/mình giữa các vùng (trên số cặp đủ dữ liệu) | 0/5 | 1/7 | 0/7 |

- **Đọc mù quanh ranh giới**: 40 dòng đầu sau mỗi ranh giới của (a) (200 dòng), so với cùng dòng ở (c), hai subagent đọc độc lập. Điểm phạt (nặng 10, vừa 5, nhẹ 1): người 1: (a) 12, (c) 82; người 2: (a) 29, (c) 106. Không khối nào (c) được chấm hơn (a). Phần lớn chênh lệch là khối 5 (dòng 3094 đến 3133): (c) để một đoạn độc thoại xưng "thuộc hạ" 6 dòng. Bỏ khối 5: (a) 10 và 27, (c) 14 và 38.
- Đoạn "thuộc hạ" nằm cách đầu phần của (c) khoảng 770 dòng, nên không phải lỗi ranh giới; coi là lỗi ngẫu nhiên của một lượt (cùng loại lỗi gán nhầm người nói đã gặp ở Linh Hồ 22496). Hậu kiểm `self_humble_unmarked` (nhánh `claude/project-thread-7pgrj2`, chưa có ở nhánh này) bắt 4/6 dòng (3097, 3100, 3103, 3128), sót 3108 và 3126 vì luật bỏ qua cụm "của thuộc hạ". Số dòng nó gắn cờ: (a) 11, (b) 23, (c) 24, chưa ai chấm đúng sai.
- **Giới hạn ngữ cảnh**: không request nào chạm giới hạn đầu vào của model, kể cả 92 nghìn token.
- **Lỗi 429 và lượt soát bị bỏ im**: E2b và cả ba nhánh E6 chạy bằng mã cũ (chưa có `review_errors`); kiểm lại log request và trace thì mọi khối đã lưu đều có lượt soát được trả lời, tức `review_errors` = 0.
- **Lỗi phát hiện trong mã**: trần `DUB_CLOUD_GROUP_MAX_LINES` không được giữ khi `max_concurrent` nhỏ, vì `plan_parallel_parts` cắt số nhóm xuống bằng `max_concurrent` thay vì cho nhóm dư xếp hàng như thiết kế ở mục 3. Với `max_concurrent` 3 (mặc định backend), phim này ra 3 nhóm 1.210 đến 1.254 dòng; phim 10.000 dòng với 8 luồng ra nhóm 1.250 dòng. **Chưa sửa.**
- **Kết luận**: nhóm khối 6 nhóm (khoảng 620 dòng) nhanh gấp 2 lần phần 30 phút, ngữ cảnh mỗi request nhỏ hơn (41k so với 70k token), chi phí và độ nhất quán tên ngang, đọc mù quanh ranh giới không thấy kém. **Đề nghị thay `plan_segments` bằng nhóm khối trần 800 dòng, sau khi sửa lỗi trần ở trên; chờ Tuan quyết.** Trần 800 chưa được dò tối ưu (chỉ đo khoảng 620 và 1.850 dòng).
- **Chưa đo**: (b) không đọc mù; chỉ một phim; mỗi nhánh một lượt; đọc mù 200 dòng quá ít để phân biệt chênh nhỏ; tên ngoài Bible chỉ quét bằng hậu tố địa danh/vật phẩm (không thấy lệch thật); thời gian bị ảnh hưởng bởi việc chạy chung.
- **Lưu ý khi gộp nhánh**: `claude/parallel-parts` (đã đẩy, chưa vào `main`) ghi Tuan duyệt ngày 2026-12-12 việc bật nhóm khối mặc định cho phim dưới 60 phút (T081, commit `e8132e3`); dòng "Đề xuất, chưa duyệt" ở sổ quyết định của nhánh này chưa phản ánh điều đó. Phần chia nhóm của hai nhánh giống nhau; nhánh này thêm trần dòng và cho ép nhóm ở phim dài; `parallel-parts` có thêm `DUB_CLOUD_MAIN_BUDGET`, `qa/thinking_probe.py` và mặc định 8 luồng.
- **Sửa lỗi trần dòng của nhóm khối (2026-12-12, sau E6)**: E6 thấy khi chỉ cho 3 request đồng thời thì nhóm lên ~1 250 dòng vì số nhóm bị cắt theo số request. Nay trần `DUB_CLOUD_GROUP_MAX_LINES` thắng: số nhóm = max(min(nhóm, request), ceil(dòng / trần)); mọi nhóm đều có luồng riêng và khe request của client giữ số request đang bay trong giới hạn (trước đây nhóm thừa phải đợi cả nhóm khác xong). Test `test_groups_follow_concurrency_but_keep_the_line_cap`. Thời gian chạy khi request thấp chưa đo lại.

### 9. Quyết định sau E2b và E6 (2026-12-13)

Tuan chọn "Bật cả hai" trên thẻ quyết định: luật soát (`DUB_CLOUD_REVIEW_RULES`, nay mặc định bật, PROMPT lên v17 vì lời nhắc soát đổi) và nhóm khối thay phần 30 phút cho phim trên 60 phút (trần 800 dòng, đã sửa lỗi trần bị cắt theo số request). Hướng còn để ngỏ: E3 critic nhẹ (chỉ khi đo thấy lỗi nặng lọt), dò giá trị trần tối ưu (mới đo khoảng 620 và 1.850 dòng), đo lặp để thu hẹp nhiễu của E2b (phần lớn mức giảm đến từ đoạn `luu`), có dừng job khi lượt soát lỗi API hay không (hiện chỉ đếm `review_errors` và cảnh báo). Chưa đo lại sau khi đổi mặc định.

### 10. Khung hình video cho người nói (2026-12-13, đang nghiên cứu)

- **Vì sao**: lỗi xưng hô ngược vai vế (lỗi nặng) phần lớn do gán nhầm người nói; chỉ chữ và âm thanh không đủ (thử giọng nói CAM++ ở T092 chưa thấy lợi). Người xem phân vai bằng hình. Tuan yêu cầu nghiên cứu đưa khung hình chọn lọc vào API DeepSeek đang dùng.
- **Tài liệu (đọc 2026-12-13)**: model đang dùng là DeepSeek-V4.1-Flash; ID chính thức nay là `deepseek-flash`, nhận ảnh (JPEG/PNG/GIF/WebP) qua Chat Completions, `/messages` kiểu Anthropic và Responses; tối đa 600 ảnh/request, mỗi ảnh tối đa 1.024 token, tính giá Flash; `detail: low` thu về 512×512; ảnh không được đặt trong tin `assistant` (lỗi 400). Không nói gì về video. Nguồn: https://api-docs.deepseek.com/guides/vision, https://api-docs.deepseek.com/quick_start/pricing.
- **Thử thật** (`qa/vision_probe.py`, cloud client của app, key mới trong cài đặt máy Tuan, endpoint trung gian, model `deepseek-v4.1-flash`, định dạng openai, suy nghĩ `low`): phim 22496, dòng 19 đến 37, một khung 768×432 ở giữa mỗi dòng (ffmpeg), danh sách nhân vật ghi cứng 2 tên; 3 lượt có ảnh, 3 lượt chỉ chữ. Endpoint nhận ảnh, không lỗi, không thử lại. Mỗi ảnh khoảng 229 token (4.961 so với 609 token vào cho 19 dòng); 11 đến 32 giây mỗi lượt có ảnh, 5 đến 8 giây chỉ chữ.
- **Kết quả phân vai** (cảnh rừng dòng 21 đến 37, đáp án do Claude xem khung hình 12 dòng và đọc thoại 5 dòng): có ảnh đúng 17/17 cả ba lượt và ba lượt giống hệt nhau; chỉ chữ đúng 14, 17, 16. `speaker_guess` của bản dịch hiện có sai dòng 25; bản trước hậu kiểm có dòng 34 "我已经凑齐4种" dịch "Thuộc hạ" (đúng ra người tóc bạc, bề trên, nói), có ảnh thì gán đúng.
- **Chưa giải quyết**: tên nhân vật. Chữ trên màn hình ở khung 22 ("胡老魔 / 幻形二狗子") cho thấy người tóc bạc có thể là Nhị Cẩu biến hình thành Hồ đường chủ, nhân vật đầu ngựa có thể là 驴将军; chưa xác nhận. Script chỉ cho 2 tên nên model không thể trả tên khác. Dòng 19 đến 20 (cảnh khác) model vẫn gán người nghe là 胡堂主 và bịa lý do "khớp khẩu hình" (một ảnh tĩnh không cho thấy khẩu hình). Mới một cảnh dễ (hai người, ngoại hình khác hẳn); chưa đo tác động lên xưng hô của bản dịch.
- **Tuan xác nhận 2026-12-13**: người tóc bạc là Nhị Cẩu biến hình thành Hồ đường chủ (chữ 胡老魔 / 幻形二狗子 trên màn hình); nhân vật đầu ngựa là Mã Tinh (马精), thuộc hạ của Hồ đường chủ, không phải Lư tướng quân (con lừa). Vai vế (cấp dưới xưng "thuộc hạ", bề trên xưng "ta") trong lượt có ảnh là đúng; chỉ tên sai, vì Film Bible không có 马精 và không ghi việc đóng giả. Lượt nhận vai (T093) vì vậy cho phép trả lời bằng vai khi người nói không có trong danh sách.
- **Thiết kế đề nghị (chưa làm)**: một lượt "nhận vai bằng hình" riêng, chạy trước lượt dịch, theo khối dịch hiện có: gửi khung của mọi dòng trong khối kèm danh sách nhân vật từ Film Bible (có lựa chọn "người khác"/"?"), mốc chuyển cảnh, và yêu cầu đọc chữ giới thiệu nhân vật trên màn hình; trả `id|người nói>người nghe|độ chắc`. Kết quả vào prompt dịch dưới dạng ghi chú người nói như `speaker_notes`. Không đưa ảnh vào lịch sử dịch tuần tự (lịch sử gửi lại mỗi khối, ảnh sẽ nhân lên). Ước tính (chưa đo): phim 30 phút khoảng 600 dòng, thêm khoảng 140 nghìn token vào, khoảng 0,04 USD giờ cao điểm; chạy song song theo khối nên thêm khoảng 30 giây. Phương án chỉ gửi khung ở dòng mơ hồ (đổi người nói, câu tự xưng 属下/我/本座) rẻ hơn nhưng bỏ mất ngữ cảnh "ai là ai" từ các dòng xung quanh; vì Tuan ưu tiên chất lượng nên đề nghị gửi mọi dòng trước, đo rồi mới cắt.
- **Phương án thay thế (chưa cần)**: model vision riêng tạo ghi chú cảnh; không cần vì model đang dùng đã nhận ảnh.


#### T093 lượt đo đầu (2026-12-13, dừng giữa chừng vì hết token)

- **Làm gì**: `DUB_CLOUD_VISION` (lượt nhận vai theo khối dịch 80 dòng, một khung mỗi dòng, cộng 6 dòng ngữ cảnh) và `qa/vision_replay.py` dịch lại bằng Film Bible có sẵn của job. Mỗi phim 2 lượt base, 2 lượt vision: 22496 và 17992 (toàn phim), 4588 (dòng 1 đến 600), 21052 (dòng 2950 đến 3300, có đoạn "thuộc hạ"). Kết quả ở `work/qa-vision/runs/` trên máy Tuan. Chấm theo đáp án nghe của Tuan (77 cặp cùng/khác người của T092, chép vào `qa/vision/`) bằng `qa/vision/score_pairs.py`.
- **Dừng**: gói token hết lúc 22:02:54 (HTTP 429 `TOKEN_PACKAGE_EXHAUSTED`). Xong 11/16 lượt (8 base, vision-1 của 22496, 21052, 4588). Dở: 17992 vision-1 (4/7 khối), 4588 vision-2 (2/10), 21052 vision-2 (1/5), 22496 vision-2 (0/7); 17992 vision-2 chưa chạy. T093 đã dùng khoảng 4,24 triệu token vào, 1,71 triệu ra.
- **Lỗi của lượt nhận vai, không phải của ảnh**: 27/50 request ảnh bị cắt vì hết `max_tokens` trong lúc suy nghĩ (`finish_reason=length`), 23 request không trả nhãn nào; code bỏ qua cờ bị cắt. Dòng có nhãn dùng được: 22496 159/483, 21052 151/351, 4588 560/600. Endpoint không từ chối ảnh lần nào.
- **Số đo (không công bằng cho vision vì thiếu nhãn)**: thời gian lượt vision 1,4 đến 1,9 lần base (22496: 1.122 s so với 626 và 651 s), vì lượt nhận vai chạy trước lượt dịch. Hai lượt base đã khác nhau 44 % đến 62 % số dòng, base so với vision 45 % đến 65 %.
- **Chấm cặp nghe** (đúng/sai/không rõ; bản đầu của `score_pairs.py` đọc đáp án lệch một dòng vì trang nghe đánh số từ 1, đã sửa; số dưới đây là số sau khi sửa). Người nói trong bản dịch: 22496 base 20/17/3 và 24/15/1, vision 28/12/0; 17992 base 24/13/0 và 24/13/0. Nhãn khung hình: 22496 13/0/27, 17992 (lượt dở) 9/1/27. Ở 22496, trên 13 cặp có nhãn khung hình: base 6/4/3 và 8/5/0, vision 13/0/0; 27 cặp không nhãn ngang nhau (14/13/0, 16/10/1, 15/12/0). Ở 17992, trên 10 cặp có nhãn, base đã đúng 9. Đọc tay 10 cặp của 22496 (khung và lời) xác nhận cả 10 nhãn đúng; cặp sai duy nhất là 17992 dòng 424 đến 425 (hoàng đế nói cả hai, model gán câu sau cho 陈弘业, độ chắc m). Giới hạn: 23 cặp có nhãn, một lượt vision trọn vẹn, chỉ đo cùng/khác người, chưa đo chất lượng bản dịch; khối có trả lời có thể là khối dễ hơn.
- **Đã sửa sau lượt này** (VISION_VERSION v2, chưa đo): mỗi request tối đa 24 dòng (`CHUNK_LINES`), các phần của một khối chạy song song; request bị cắt được chia đôi và hỏi lại, giữ nhãn đã về; đếm `vision_cut`; hạn mức `800 + 60 × số dòng`.
- **Việc tiếp khi có token**: chạy lại chỉ các lượt vision (giữ 8 lượt base), rồi chấm cặp nghe và đọc mù xưng hô.
- **Cache của T093** (Tuan hỏi 2026-12-13; từ `work/cloud-requests.jsonl`, nhãn `run` = `vision-replay-*`): cả thí nghiệm 822.784/4.236.292 token vào trúng cache (19,4 %), 130/376 request cache 0. Request ảnh: 49/50 cache 0 (2,5 % token). Lý do: phần đầu chung giữa các khối chỉ là hướng dẫn, tóm tắt và danh sách nhân vật (khoảng 1 đến 2 nghìn token); phần còn lại là ảnh khác nhau ở mỗi khối, nên theo thiết kế gần như không có gì để dùng lại. Các request ảnh của một lượt gửi cùng lúc (lệch dưới 0,3 s) nên cache chưa kịp có. Gửi lại y hệt sau 12 đến 18 phút (vision-2) chỉ trúng 1/21 (21052 khối 1-91, 23.040/23.201), tức ảnh có cache được nhưng thất thường phía nhà cung cấp. Request dịch (main) không bị nhãn ảnh làm giảm cache (base 6 % đến 27 %, vision 14 % đến 30 %). Log chỉ ghi số liệu, không ghi prompt; từ commit a0ef76b `qa/vision_replay.py` đặt `DUB_CLOUD_TRACE` để lưu toàn bộ prompt và câu trả lời của mỗi lượt vào `<lượt>/trace.jsonl` (ảnh ghi bằng kích thước và mã băm, không có key).
- **Vì sao chạy lại lượt không ảnh (Tuan hỏi 2026-12-13)**: bản dịch có sẵn của các job không dùng làm mốc được: chúng dịch bằng code cũ (trước PROMPT v17, luật soát và nhóm khối mặc định) và `translation.json` đã được sửa tay sau hậu kiểm, nên chênh lệch sẽ lẫn cả khác code lẫn sửa tay. Nhưng 4 lượt không ảnh của 17992 từ T092 (`work/e5-diarization/runs/p3-off1`, `p3-off2`) và các lượt E6 lẽ ra đã phải được kiểm xem có cùng code, prompt và Bible không trước khi chạy lại; tôi không kiểm. Quy tắc từ nay (Tuan yêu cầu): trước khi chạy một nhánh đối chứng, tìm kết quả cũ cùng điều kiện (cùng commit hoặc cùng `PROMPT_VERSION`, cờ, Film Bible, model, mức suy nghĩ) và dùng lại; chỉ chạy lại khi điều kiện khác, và ghi rõ khác ở đâu.

#### T093 lượt đo hoàn chỉnh với `VISION_VERSION` v2 (2026-12-14)

- **Làm gì**: Sáng 2026-12-14 hoàn tất toàn bộ 8 lượt `v2-1`, `v2-2` trên cả 4 phim (`22496`, `17992`, `21052`, `4588`) trong `work/qa-vision/runs/`, đối chứng với 8 lượt `base-1`, `base-2`. Công cụ đo đọc-chỉ: `qa/vision/analyze_v2.py`, `qa/vision/make_xungho_blind.py`, `qa/vision/score_xungho_blind.py`.

**1. Chấm cặp nghe của Tuan (`22496`: 40 cặp; `17992`: 37 cặp):**

| Phim | Lượt | Đúng/Sai/Không rõ (bản dịch) | Nhãn khung hình | So `both-v2` vs `both-base` |
|---|---|---|---|---|
| 22496 (40) | `base-1` / `base-2` | `20/17/3` / `24/15/1` | — | `v2_only = 9`, `base_only = 0` (**`p = 0,0039`**) |
| 22496 (40) | `v2-1` / `v2-2` | **`34/6/0`** / **`35/5/0`** | `33/4/3` / `36/4/0` | `v2-1` vs `base-1`: `+14/-0` (`p=0,0001`) |
| 17992 (37) | `base-1` / `base-2` | `24/13/0` / `24/13/0` (`X(25)`: `14/11`, `13/12`) | — | `v2_only = 5`, `base_only = 2` (`p = 0,4531`) |
| 17992 (37) | `v2-1` / `v2-2` | **`29/8/0`** / **`30/4/3`** (`X(25)`: **`19/6`**, **`20/2/3`**) | `27/6/4` / `31/1/5` | (T092 mã giọng trước đây chỉ đạt `14 vs 11` trên `X`) |

- **Ca trọng điểm `22496` dòng 34–38 (`我已经凑齐4种...`)**: `base-1` và `base-2` đều gán nhầm `张二狗>胡堂主` (`0/5` đúng Hồ đường chủ; `base-2` dịch dòng 35 `"Thuộc hạ đã gom đủ bốn loại."`). Cả `v2-1` và `v2-2` gán đúng `胡堂主>驴将军` ở 3/5 dòng (`34–36`), `张二狗>驴将军` ở dòng `37–38` (đúng người thật bên dưới lớp ngụy trang), và **cả 5/5 dòng** giữ đúng vai bề trên (`"Ta đã gom đủ bốn loại."`, `0` `"thuộc hạ"`).
- **Ca `21052` dòng 145–184** (khúc độc thoại từng sai `"thuộc hạ"` ở E6): nhờ PROMPT v17, cả `base` và `v2` đều đạt `0` lỗi `"thuộc hạ"` ở đoạn này (`1` dòng `[19]` trên toàn lát ở cả 4 lượt).

**2. Đọc mù `xưng hô` trên 30 câu khác biệt nhất quán (Tier 1: cả 2 `base` cùng một bộ đại từ ≠ cả 2 `v2` cùng một bộ đại từ):**

| Phim | Số câu | `v2` hơn | `base` hơn | Ngang (`=`) | Cả hai sai | Điểm phạt `base` / `v2` (`10·nặng + 5·vừa + 1·nhẹ`) | Lỗi nặng `base` / `v2` |
|---|---|---|---|---|---|---|---|
| 17992 | 5 | **4** | 0 | 1 | 0 | 12 / **0** | 0 / 0 |
| 21052 | 5 | 0 | 1 | 4 | 0 | 0 / 5 | 0 / 0 |
| 22496 | 8 | 2 | 6 | 0 | 0 | 11 / 10 | **1** / 0 |
| 4588 | 12 | 2 | 6 | 4 | 0 | 2 / **24** | 0 / **2** |
| **Tổng** | **30** | **8** | **13** | **9** | **0** | **25 / 39** | **1 / 2** |

- **Điểm sáng**: `v2` sửa được lỗi nặng `22496-L198` (`"Con ruột mắng con là phế vật"` → `"Con ruột mắng ta là phế vật"`), giữ tốt `17992` (`L336` `"lão lừa ta"`, `L367` `"chúng ta"`).
- **Mặt trái phát hiện khi đọc mù**: ở `4588-L297/298`, khung hình gán nhầm bác `张有信` thành `张有良` (`[seen 张有良>张二狗]`), kéo bản dịch đổi cách gọi cháu từ `"ngươi"` sang `"đệ"` (2 lỗi nặng). Ngoài ra ở `22496-L319..379` và `4588-L261..288`, nhiều câu `base` thắng chỉ vì sắc thái tự nhiên (`"Hoàng thượng"` vs `"Bệ hạ"` khi nói ngôi thứ ba, `"bà đây"` vs `"ta"`), không liên quan nhãn người nói.
- **Hậu kiểm tất định**: `self_register_inverted = 0` và `pair_* = 0` trên cả 16 lượt; `check_unmarked_humble` ở `17992` giảm từ `7, 7` (`base`) xuống `4, 5` (`v2`).

**3. Chi phí, thời gian và chẩn đoán lỗi cắt `vision_cut`:**

| Phim (dòng) | `base` (giây / USD) | `v2` (giây / USD) | Gắn thẻ `seen` | `vision_cut` / `vision_requests` | Token vào (`base` → `v2`) | Token ra (`base` → `v2`) |
|---|---|---|---|---|---|---|
| 22496 (483) | 626–651 s / \$0,19–0,21 | **581–633 s** / \$0,48–0,49 | 91,7 % / 96,9 % | 16/45, 15/47 | 306–310k → 618–620k | 103–115k → 277–293k |
| 17992 (505) | 659–734 s / \$0,22–0,27 | **614–711 s** / \$0,48–0,49 | 91,5 % / 93,7 % | 14/43, 14/45 | 301–378k → 570–644k | 125–148k → 285–291k |
| 21052 (351) | 459–492 s / \$0,12 | 769–799 s / \$0,45–0,52 | **69,2 % / 75,5 %** | **34/53, 25/41** | 135–145k → 452–505k | 72–78k → 283–320k |
| 4588 (600) | 520–646 s / \$0,24–0,28 | **572–582 s** / \$0,43–0,45 | **97,8 % / 96,8 %** | 4/36, 6/40 | 338–344k → 716–719k | 132–170k → 220–238k |

- **Vì sao `21052` bị cắt `vision_cut` nặng (`34/53` và `25/41`)**: kiểm tra `work/cloud-requests.jsonl` cho thấy `max_tokens = 800 + 60 × dòng + 4096` (chỉ `5.196–6.336` token cho 5–24 dòng). Ở đoạn dày thoại như `21052`, `deepseek-v4.1-flash` (`reasoning="low"`) tiêu sạch toàn bộ `5.196–5.496` token suy nghĩ ngay cả trên các mảnh đã tách xuống **5–10 dòng** (`ans_chars = 0`), vượt qua ngưỡng không thể tách tiếp (`< 2 × SPLIT_MIN = 12`). Kết quả `21052` chỉ gắn thẻ được 69–76 % dòng và tốn ~4× chi phí USD.
- **Giới hạn phép đo**: mỗi nhánh 2 lượt; bộ đọc mù `xưng hô` chỉ lọc 30 câu mà cả hai lượt `base` và cả hai lượt `v2` tự nhất quán với nhau (không bao trùm các câu `base` dao động như `22496-L35`); chưa đo lại trên toàn bộ phim dài 146 phút hay xuất video kiểm tra tốc độ TTS.
- **Lựa chọn cho Tuan (chưa đổi mặc định, `DUB_CLOUD_VISION=0`)**:
  1. **Giữ tắt mặc định / sửa `vision_cut` trước**: nâng trần `max_tokens` cho request ảnh (hoặc thử `reasoning="none"` cho bước ảnh) để giải quyết `21052` trước khi chạy đo lại;
  2. **Bật mặc định `DUB_CLOUD_VISION=1` và gộp `claude/vision-frames` vào `main`**: chấp nhận chi phí token tăng ~2× (~0,45–0,50 USD cho đoạn 20–30 phút) để đổi lấy độ đúng người nói cao hơn hẳn trên cặp nghe (`22496` `p = 0,0039`, `17992` `X` `19–20/25` so với `13–14/25`) với thời gian chạy ngang hoặc nhanh hơn trên 3/4 phim.

#### T093 thử nghiệm `reasoning="none"` cho bước ảnh (`DUB_CLOUD_VISION_REASONING=none`, 2026-12-14)

- **Làm gì**: Thêm cờ `DUB_CLOUD_VISION_REASONING` (mặc định giữ `"low"`, cách ly cache `.cloud-vision.json` khi khác `"low"`). Thử trước 1 khối 24 dòng trên `21052` (`smoke-none`: đọc đủ **24/24 dòng**, `truncated = false`, `reasoning_tokens = 0`, `output_tokens = 256`, `5,56 giây`), chứng minh proxy tắt suy nghĩ thật trên request kèm ảnh. Sau đó chạy đủ 8 lượt `none-1`, `none-2` trên cả 4 phim (`work/qa-vision/runs/<phim>/none-{1,2}`), giữ nguyên bước dịch và soát ở `low`, tái dùng nguyên vẹn 8 lượt `base` và 8 lượt `v2 (low)` đã có.

**1. So sánh cặp nghe của Tuan (`base` vs `v2 (low)` vs `none`):**

| Phim | `base-1` / `base-2` | `v2-1` / `v2-2` (`low`) | `none-1` / `none-2` | `none` vs `base` (`none_only` / `base_only`) | `none` vs `v2` (`none_only` / `v2_only`) |
|---|---|---|---|---|---|
| 22496 (40 cặp) | `20/17/3` / `24/15/1` | `34/6/0` / `35/5/0` | **`34/6/0`** / **`34/6/0`** (khung `35/5/0` cả 2) | `8` / `0` (**`p = 0,0078`**) | `0` / `1` (`p = 1,0000`) |
| 17992 (37 cặp) | `24/13/0` / `24/13/0` | `29/8/0` / `30/4/3` | **`33/3/1`** / **`30/4/3`** (khung `34/1/2`, `33/2/2`) | `7` / `0` (**`p = 0,0156`**) | `2` / `1` (`p = 1,0000`) |
| 17992 `X(25)` | `14/11/0` / `13/12/0` | `19/6/0` / `20/2/3` | **`23/1/1`** / **`20/3/2`** | — | — |

- **Ca `22496` dòng 34–38 (`我已经凑齐4种...`)**: cả `none-1` và `none-2` gán đúng **`5/5` `胡堂主>驴将军`** (nhỉnh hơn `v2`'s `3/5`) và giữ `0/5` `"thuộc hạ"`.
- **Độ trùng nhãn khung hình giữa `v2-1` và `none-1`**: `22496` `89,1 %` (`394/442`), `17992` `81,4 %` (`359/441`), `4588` `85,6 %` (`463/541`), riêng `21052` `58,1 %` (`129/222` vì ở `v2-1` nhiều đoạn bị cắt `vision_cut`).

**2. Đọc mù `xưng hô` giữa `v2 (low)` và `none` trên 44 câu khác biệt nhất quán (Tier 1):**

| Phim | Số câu | `none` hơn | `v2` hơn | Ngang (`=`) | Điểm phạt `v2` / `none` (`10·nặng + 5·vừa + 1·nhẹ`) | Lỗi nặng `v2` / `none` |
|---|---|---|---|---|---|---|
| 17992 | 9 | 2 | 4 | 3 | 20 / 17 | 2 / 1 |
| 21052 | 10 | 2 | 2 | 6 | 10 / 6 | 0 / 0 |
| 22496 | 6 | 1 | 2 | 3 | 1 / 20 | 0 / 2 |
| 4588 | 19 | 5 | 5 | 9 | 36 / 25 | 3 / 0 |
| **Tổng** | **44** | **10** | **13** | **21** | **67 / 68** | **5 / 3** |

- **Nhận xét chất lượng**: `v2` và `none` cho chất lượng xưng hô **ngang nhau** (`67` vs `68` điểm phạt); `none` ít lỗi nặng hơn (`3` vs `5`, tự sửa được lỗi `4588-L297/298` `đệ→ngươi` và `4588-L503` `Ông→Con`), trong khi `v2` giữ tốt hơn cặp `22496-L438/440` (`管家` vs `胡堂主`).

**3. Chi phí, thời gian và sửa triệt để `vision_cut`:**

| Phim (dòng) | `base` (giây / USD) | `v2 (low)` (giây / USD / cắt) | `none` (giây / USD / cắt) | Gắn thẻ `none` | Token ra `v2` → `none` |
|---|---|---|---|---|---|
| 22496 (483) | 626–651 s / \$0,19–0,21 | 581–633 s / \$0,48–0,49 / 15–16 cắt | 539–804 s / **\$0,25–0,27** / **0/23** | **98,6 %** | 277–293k → **106–125k** |
| 17992 (505) | 659–734 s / \$0,22–0,27 | 614–711 s / \$0,48–0,49 / 14 cắt | **419–730 s** / **\$0,24–0,28** / **0/25** | **94,7–95,8 %** | 285–291k → **104–127k** |
| 21052 (351) | 459–492 s / \$0,12 | 769–799 s / \$0,45–0,52 / 25–34 cắt | **357–445 s** / **\$0,16–0,17** / **0/17** | **93,2 %** | 283–320k → **69–74k** |
| 4588 (600) | 520–646 s / \$0,24–0,28 | 572–582 s / \$0,43–0,45 / 4–6 cắt | **412–574 s** / **\$0,32–0,36** / **0/30** | 91,2–91,7 % | 220–238k → **148–159k** |

- **Kết luận T093**: Dùng `reasoning="none"` cho bước ảnh giải quyết triệt để lỗi cắt `vision_cut` (`0` lần cắt trên cả 8 lượt), rút ngắn thời gian chạy xuống **ngang hoặc nhanh hơn `base`** ở cả 4 phim, giảm chi phí xuống chỉ còn nhỉnh hơn `base` khoảng `0,02–0,08 USD` mỗi đoạn 20–30 phút (so với `+0,20–0,40 USD` ở `low`), mà độ đúng người nói trên cặp nghe (`p = 0,0078` và `p = 0,0156`) và điểm đọc mù xưng hô (`67` vs `68`) vẫn **tương đương `low`**.
- **Quyết định của Tuan (2026-12-14)**: Chọn hướng 1 — bật mặc định nhận vai người nói bằng khung hình khi có video nguồn (`DUB_CLOUD_VISION=1`, `DUB_CLOUD_VISION=0` để tắt), đặt mặc định `DUB_CLOUD_VISION_REASONING="none"`, nối `DUB_SUBTITLE_FFMPEG` + `DUB_CLOUD_VISION_VIDEO` trong `src/media.rs` và gộp `claude/vision-frames` vào `main`.


### T096: sửa toàn diện lỗi dịch thuật phát hiện trên job `00000000000001797244088334504600-23792` (2026-12-15)

- **Nguyên nhân gốc đo được từ artifact của job `00000000000001797244088334504600-23792`** (932 dòng, `deepseek-v4.1-flash`, 84 `review_changes`, 25 `tail_review_changes`):
  1. **Thẻ OCR chuyển cảnh 1 khung**: ở `#80`, một khung chuyển cảnh dính phụ đề trước + sau (`带领全村人来到平原县他们原本求咱们去打县城`) cướp quyền sở hữu đoạn ASR của `#81`, khiến lượt soát cắt `#81` xuống chỉ còn `"Xin chúng ta đánh huyện thành"` và `#80` cụt thành `"Họ vốn"`.
  2. **`unify_nicknames` ghi đè cả biệt danh suồng sã của nhân vật có chức danh**: các nhân vật có tên chuẩn kèm chức danh (dạng `X将军` có alias `老X`) bị ép thành `X tướng quân` cả trong câu tự xưng hoặc gọi thân mật.
  3. **Hồi quy của lượt soát và chính tả tiếng Việt**: `review-diffs.json` cho thấy lượt soát tự đổi đúng thành sai ở `#54` (`Sẽ tự trả lại` → `Ất sẽ trả lại`), `#216` (`Lúc ta nói` → `Lúc bổn tướng nói` dù đang độc thoại `?`), `#788` (`Ta nói với ngươi` → `Tại hạ nói với ngài` theo nhãn `seen` sai), `#912` (`chúng ta` → `ta`).
  4. **Lệch vai từ `[seen]`, số nhiều, chủ/bị động, ngữ nghĩa, dấu `?` theo ASR và từ vựng hiện đại trong profile**: `#539–#542` gán ngược gia chủ thành thuộc hạ; `#425` đảo chủ động thành bị động; `#564` mang dấu `?` từ ASR sang câu khẳng định; `#124`/`#822`/`#867` dính đồng âm/số lượng OCR+ASR; `co-trang.json` thiếu một số danh từ cổ trang (`育婴馆`, `摊派`, `矿脉`, `作坊`, `高姓大名`).
- **Thay đổi tổng quát (không chứa tên riêng phim)**:
  - `backend/subtitle_timeline.py`: thêm `_drop_transition_overlaps` trong `fuse` để loại thẻ OCR ≤ 500 ms ghép đầu/cuối hai thẻ liền kề trước khi chia quyền sở hữu ASR.
  - `backend/cloud_translate.py`: nâng `BIBLE_VERSION = "cloud-bible-v9"`, `PROMPT_VERSION = "cloud-dialogue-v18"`; `unify_nicknames` bỏ qua nhân vật có `zh` kết thúc bằng chức danh; `finish_line` thêm `_fix_common_typos` (`ất`→`ắt` trước vị từ, `mỏ mạch`→`mạch khoáng`, `cao danh đại tính`→`cao tính đại danh` ở setting `historical`); `line_problems` thêm `_plural_collapsed` bắt lỗi gộp `我们/咱们/我等` thành số ít; `address_notes` thêm kiểm tra độc thoại tự xưng chức danh khi nguồn không có `本将/本官/本座/...`; siết `BIBLE_INSTRUCTION`, `DIALOGUE_SYSTEM`, `REVIEW_REQUEST`, `REVIEW_RULES`.
  - `backend/vision_speakers.py`: cập nhật `RULE` nêu rõ phải ghi đè `[seen A>B]` khi nội dung/cấp bậc/câu đáp ngắn của cấp dưới cho thấy người nói khác.
  - `backend/profiles/co-trang.json` (giữ `version: 2`) và `backend/profiles/tien-hiep.json`: bổ sung các thuật ngữ cổ trang và cặp đồng âm (`界石/届时`, `逐张/逐章`, `炼气/炼天`).
- **Kết quả đo thực tế (2026-12-15)**: chạy lại bước dịch cloud trên `work/qa-t096-retest/` (931 dòng sau khi lọc `#80`, tái dùng `vision-frames/` gốc) hoàn tất trong **6m27s** (`101` request, `977.619` input / `177.419` output, `retries = 0`); `0` lỗi rỗng/chữ Hán/câu cụt/`ất`, `9/9` `两成` nhất quán `hai thành`, sửa được hầu hết các lỗi ngữ nghĩa, từ cổ trang, đồng âm, số nhiều và độc thoại (chi tiết ở `qa.md` T096; còn `#539–#542` vẫn giữ nhãn người nói cũ và `#822` giữ `4万` theo nguồn OCR/ASR). Chưa chạy lại các bước tách nhạc/ASR/TTS/xuất video.


### T097: sửa lỗi nặng đảo vai vế ở câu đáp vâng lệnh (`是`/`遵命`) và ràng buộc cứng lỗi nặng (2026-12-15)

- **Nguyên nhân gốc**: Ở cảnh `#536–#541` của `Tập 498-546`, khung hình kết thúc bằng câu đáp ngắn `是` của cấp dưới nhưng `[seen]` gán ngược thành `夏明远>夏青山` (do khung hình vẫn quay mặt người ra lệnh hoặc đổi cảnh trễ), còn các câu ngay trước đó (`他若出手 / 我自会出手 / 他若不出手 / 我也不出手`) bị gán nhãn phản ứng `夏青山>夏明远`, khiến cả đoạn bị đảo vai: gia chủ xưng `"Thuộc hạ"`, còn câu `是` bị dịch thành `"Được."`.
- **Thay đổi tổng quát (không chứa tên riêng phim)**:
  - `AGENTS.md`: thêm Quy tắc 6 — lỗi dịch thuật nghiêm trọng (đảo vai vế, sai người nói làm lật quan hệ, rớt phủ định, sai nghĩa lớn) là hard blocker, phải báo ngay cho Tuan và sửa tận gốc trong app trước khi báo hoàn tất hay xuất bản.
  - `backend/cloud_translate.py` (`PROMPT_VERSION = "cloud-dialogue-v19"`): thêm `is_superior_over`, `sanitize_seen` (chạy ngay sau `vision_speakers.seen_tags` trong `run()` để lật lại `[seen A>B]` → `B>A` trên câu đáp vâng lệnh `BARE_COMPLIANCE_RE` khi `A` ở bậc trên `B`, đồng thời gỡ nhãn `[seen B>A]` ở các câu phản ứng liền trước trong cửa sổ 3 giây nếu không có dấu hiệu khiêm xưng) và `compliance_inversion_notes` (chạy trong `translate_batch()` để ép vòng sửa sửa lại cả câu đáp và các câu liền trước nếu vẫn còn đảo vai).
  - `backend/postcheck_rules.py`: `check_register` phát hiện và gắn `severity="error"` (`compliance_role_reversed`) nếu người ở vai trên bị gán nói câu vâng lệnh `BARE_COMPLIANCE_RE` với người dưới.
- **Kết quả đo**:
  - Unit test: **302/302 OK** (`independent-verifier` verdict `PASS`).
  - `Tập 498-546` (`work/qa-t097-retest/` + job `00000000000001797300000000000000-99097`): `#536–#541` sửa sạch (`Ta tự sẽ ra tay`, `Ta cũng không ra tay.`, `#541: Vâng.`), `postcheck_rules` **0 lỗi**, xuất hoàn tất `..._thuyetminh_v2.mp4` (TTS + Describe + Export: 4m48s).
  - `Tập 547-576` (job `00000000000001797308924050236300-21940`, 364 dòng): chạy đủ pipeline 16m36s ra `..._thuyetminh.mp4`; `postcheck_rules` **0 lỗi, 0 cảnh báo**; soát đủ 364/364 dòng không còn lỗi nặng.


### T098: lưu thời gian từng stage vào SQLite và thử nghiệm cỡ lô 25 dòng vs 80 dòng (2026-12-15)

- **Lưu `stage_elapsed_ms` vào `Job` và SQLite**:
  - `src/lib.rs`: thêm `stage_elapsed_ms: BTreeMap<String, u64>` vào `Job`, ghi nhận `stage_elapsed_ms.insert(stage.slug(), stage_ms)` và gọi `self.save(job)?` ngay khi mỗi stage kết thúc trong `execute_inner`; tách `parse_stage_elapsed(log)` dùng chung với `estimate_elapsed`, tự backfill từ `health.log` trong `load_checkpoint` cho job cũ.
  - `src/store.rs`: nâng `user_version` lên `3`, thêm cột `stage_elapsed_ms TEXT` vào bảng `jobs`, lưu JSON `stage_elapsed_ms` ở `write_job`.
  - Kiểm thử Rust: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test --all-targets` (**58/58** `lib` + **1/1** `main` = **59/59 OK**), `independent-verifier` kết luận **PASS**.
- **Thử nghiệm cỡ lô 25 dòng vs 80 dòng (`Tập 547-576`, 364 dòng, cùng Film Bible và Vision)**:
  - **80 dòng** (6 khối, 40 request): `translate_seconds = 270,6 s`, `320.307` input / `80.501` output (`73.728` cached), `cut_requests = 1`, `review_changes = 18`; hậu kiểm thực chất **0 lỗi nặng**, xưng hô nhất quán hoàn toàn (`张有信→狼母`: `ta`/`bà`).
  - **25 dòng** (`DUB_CLOUD_BATCH_LINES=25`, 15 khối, 5 nhóm, 76 request): `translate_seconds = 353,0 s` (**+30%**, wall 6m19s), `476.660` input (**+49%**) / `158.342` output (**+97%**), `cut_requests = 2`, `review_changes = 41`; chất lượng **kém hơn** do cắt nhiều nhóm ngắn làm trôi xưng hô (`#272` đổi `bà`→`ngài`, `#335/#355/#357` trôi `ta`→`tôi`), sót ý (`#271` `没问题` → `Được thôi`), `term_not_followed` tăng `2 → 4`.
  - **Kết luận**: Giữ mặc định **80 dòng/khối**, loại hướng giảm xuống 20–30 dòng.


### T099–T100: đọc `RF64` (>4 GB) và tối ưu Export trộn âm thanh đa nhân + tiến độ `out_time_us` (2026-12-15)

- **T099 (`RF64` reader trong `src/mix.rs`)**:
  - Phim 7 giờ 28 phút (`YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4`, `26.892,1 s`) tạo `original.wav`, `backing.wav`, `vocals.wav` đều ~4,74 GB (`RF64`), khiến `hound::WavReader::open` báo lỗi `Ill-formed WAVE file: no RIFF tag found` ở `kweighted_energy`.
  - Thay bằng `open_wave` hỗ trợ cả `RIFF` và `RF64` (đọc chunk `ds64` 64-bit `data_size`, `0xFFFFFFFF`, `WAVE_FORMAT_EXTENSIBLE`, 16/24/32-bit PCM & 32-bit float, seek 64-bit). Không cần gọi FFmpeg phụ để cắt WAV.
- **T100 (Trộn song song đa nhân + tiến độ `out_time_us`)**:
  - **Vấn đề cũ**: `Runtime::export` chạy toàn bộ `stems_graph` (3-band `acrossover`, `acompressor`, 4× `aresample`, 5× `amultiply`, `amix`, `vo_chain`) **đơn luồng 2–3 lần** (`measure`, `encode` attempt 0, và `attempt 1` nếu vượt đỉnh thực), ở ~11,9× (~38 phút cho `measure` + ~40 phút cho `encode` trên phim 7h28m) và truyền `time_scale = None` nên thanh `%` đứng yên ở `95,1%` / `96,0%` và báo giả `"Chưa có tiến độ mới"`.
  - **Giải pháp chọn**:
    1. `src/process.rs`: thêm `map_out_time`, `Reporter::run_ranged` (ánh xạ `out_time_us` vào dải `[start, end]` cho mọi bước `measure`, `voice`, `encode`, `qc`, `mono`) và `Reporter::run_parallel` (chạy `std::thread::scope`, mỗi worker gắn `ProcessTree` Windows riêng để hủy sạch khi pause/lỗi, tổng hợp `out_time_us` toàn cục, ghi log từ luồng điều phối).
    2. `src/mix.rs`: thêm `plan_chunks` (tách phim `>= 120 s` thành tối đa 8 đoạn theo mốc giây nguyên, mỗi đoạn sau đoạn đầu có preroll 2 s và tổng số khung khớp chính xác `frames`), `chunk_premix_graph` (`stems_graph` + `atrim=start_sample=...`), `chunks_measure_graph` (`concat` + `ebur128`) và `chunks_master_graph` (`concat` + `volume` + `4× alimiter` + `apad`).
    3. `src/media.rs`: với phim `>= 120 s` và `export_workers() >= 2` (hoặc `DUB_EXPORT_WORKERS`), chạy `chunk_premix_graph` song song 1 lần duy nhất ra `mix-chunk-XX.f32` (stereo `f32le` 48 kHz, kiểm tra khớp kích thước `frames * 8` byte, giữ lại trong `work/<id>/` theo Quy tắc 5), rồi dùng lại cho `measure` và mọi lượt `encode`. Phim ngắn giữ nhánh đơn luồng.
  - **Phương án đã loại**: chạy `stems_graph` đơn luồng 2–3 lần; gộp các `mix-chunk-*.f32` thành thêm một tệp `10 GB` nữa; hoặc dùng giao thức `concat:` trên đường dẫn Windows dài.
  - **Kết quả đo thực tế trên `YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4` (26.892,1 s / 7h28m)**:
    - Trộn trước `stems_graph` song song 8 nhân: **137,8 s** (~2m18s, nhanh gấp ~16× so với ~38 phút đơn luồng).
    - `chunks_measure_graph`: **76,2 s**; `narration_measure_graph`: **486,4 s**; `encode` (2 lượt vì `correction` chỉnh đỉnh thực, copy video 7,2 GB + AAC + `+faststart`): **666,2 s** + **674,7 s**; `qc`: **90,3 s** + **91,7 s**; `mono`: **58,8 s**; kiểm tra giải mã CUDA: **839,2 s**.
    - Tổng stage `Export`: **3.697,5 s** (61m38s cho cả 2 lượt encode + CUDA decode check); thanh `%` cập nhật liên tục (`no_progress=0s`, `stale=false`).
    - `mix-report.json`: `output.lufs = -15,7 LUFS` (mục tiêu `-16,0`), `true_peak_db = -1,7 dBTP` (`<= -1,0`), `mono_fold_extra_loss_lu = -2,91 LU`.


### T101: tối ưu 4 nút thắt còn lại của stage Export (2026-12-15)

- **Thay đổi đã làm (được Tuan duyệt)**:
  1. `src/mix.rs`: song song hóa `kweighted_energy` (`kweighted_energy_slice` trên `std::thread::scope`, tối đa 8 luồng khi `spans.len() >= 64`); `chunk_premix_graph` xuất đồng thời `[out]` (stereo mix) và `[vo_out]` (mono narration sau `vo_chain`); thêm `chunks_vo_measure_graph`, `chunk_limit_graph` (4× `alimiter` song song với preroll 0,5 s `-sseof -0.5` cho chunk > 0), `chunks_aac_concat_graph`.
  2. `src/media.rs`:
     - `render_narration`: thêm `read_wav_f32_direct` đọc thẳng WAV 48 kHz mono không cần gọi `ffmpeg` khi `tempo ≈ 1.0`.
     - `mix_and_encode`: dùng `vo-chunk-XX.f32` đo loudness giọng thuyết minh (thay `narration_measure_graph` đơn luồng); chạy vòng `attempt` (`4× alimiter` song song → `mix-master-{attempt}.m4a` → `qc` → `mono`) hoàn toàn trên audio, chỉ remux video 7,2 GB đúng **1 lần duy nhất**.
     - `Runtime::export`: với video `> 300 s` (`-c:v copy`), chạy kiểm tra toàn vẹn gói `-c copy -f null` toàn phim + **3 cửa sổ 15 s giải mã CUDA song song** (`decode_check_windows`; đặt `DUB_FULL_DECODE_CHECK=1` để ép giải mã toàn bộ như cũ).
- **Kết quả đo đối chứng trên cùng phim 7h28m (`YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4`, job `00000000000001797399999999999900-102`)**:
  - Tổng `Export`: **2.055,9 s (34m16s)** so với **3.697,5 s (61m38s)** ở T100 (**nhanh hơn 1,80×**; nhanh hơn ~4,4× so với trước T100).
  - Số tiến trình con sinh ra trong `export.log`: `18.017` → **`1.359`** (nhờ `read_wav_f32_direct`).
  - `chunks_vo_measure_graph`: **77,0 s** (trước `486,4 s`, **6,3×**).
  - `chunk_limit_graph` 8 nhân: **25,9–38,5 s**/lượt; remux cuối 1 lần: **47,4 s**; kiểm tra gói + 3 cửa sổ CUDA: **7,0 s + 1,25 s = 8,3 s** (trước `839,2 s`, **100×**).
  - `mix-report.json`: `mix_before_master = -16,8`, `narration_before_master_lufs = -20,6`, `output.lufs = -15,7`, `true_peak_db = -1,5`, `mono_fold_extra_loss_lu = -2,91`.
  - Phần còn lại không song song được bằng một encoder AAC FFmpeg duy nhất là `aac` 224k đơn luồng (~654 s/lượt × 2 lượt ≈ 21,8 phút).


### T102: nén AAC 224k song song 8 nhân + ghép khung ADTS (2026-12-15)

- **Thiết kế (Hướng 1)**:
  - `src/mix.rs`: căn các mốc chia đoạn ở `plan_chunks` theo bội số `CHUNK_ALIGN_SECONDS = 16` (`16 × 48.000 = 768.000 = 750 × 1024` mẫu — bội nguyên của khung MDCT AAC 1024 mẫu, WAV 44,1 kHz và envelope 2 kHz). Gộp `4× alimiter` + `aac 224k -f adts` vào `chunk_limit_aac_graph` (preroll `2.048` mẫu = 2 khung AAC cho đoạn `k > 0`, tail `1.024` mẫu = 1 khung cho đoạn `k < K - 1`). Thêm `parse_adts_frames` và `stitch_adts_chunks` giữ 1 khung priming + đúng số khung payload ở đoạn 0, bỏ `1 + 2` khung đầu ở các đoạn sau.
  - `src/media.rs`: chạy `chunk_limit_aac_graph` song song 8 nhân → `stitch_adts_chunks` → bọc `.m4a` không nén lại bằng `-c:a copy -bsf:a aac_adtstoasc`.
- **Kết quả đo trên `YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4` (job `00000000000001797399999999999900-103`)**:
  - **Phần `alimiter + aac` 2 lượt**: `205,8 s + 48,8 s` (lượt 0) và `206,1 s + 50,0 s` (lượt 1) = **510,7 s (8m31s)** so với **1.370,6 s (22m51s)** ở T101 (**nhanh hơn 2,68×**).
  - **Chất lượng âm thanh**: `output.lufs = -15,7 LUFS`, `true_peak_db = -1,7 dBTP`, `mono_fold_extra_loss_lu = -2,91 LU` (khớp T100/T101, không đứt đoạn ở mối nối).
  - **Ghi nhận trung thực về tổng thời gian lượt đo `103`**: tổng `Export` ở lượt đo này là `2.386,9 s` (`39m47s`) do bước `chunk_premix_graph` (`704,6 s` vs `137,8 s`), `qc` (`197,2 s` vs `87,0 s`) và `mono` (`127,8 s` vs `58,2 s`) bị chậm ~2–5× bởi nghẽn I/O đĩa `C:` / cache khi chạy liên tiếp 3 lần phim 7,5 giờ.


### T103: sửa ngắt oan OCR + OCR CPU đa luồng và quy tắc 2 lớp `Vu sư / Vu y / Đại Vu` (2026-12-16)

- **Nguyên nhân gốc phát hiện trên `YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4` (job `00000000000001797320302751288900-9928`)**:
  - Phim có phụ đề đóng sẵn trên khung hình nhưng `separate.log` báo `"Đọc phụ đề không tiến triển. Tiếp tục bằng ASR."` ở khung `55.980` (~5h11m / 7h28m) và hủy `subtitles.json`, vì `scan_frames` chỉ gọi `on_frames(index)` mỗi 45 khung còn `worker.py` cắt sau 120 giây. Toàn bộ 8.997 dòng rơi về ASR thuần (`subtitle_primary = 0`), làm `巫` bị nghe lệch thành `乌`/`屋`/`五` (`133` dòng `thầy mo`, `61` dòng `Năm`, `45` dòng `Ô`, `4` dòng `ông U`).
- **Thay đổi đã làm**:
  1. `backend/subtitles.py`: thêm `_ocr_workers()` (`DUB_OCR_WORKERS`, mặc định `min(4, max(1, cpu_count // 4))`, giới hạn `[1, 8]`), `_load_ocr_engines(threads=...)`, `SubtitleStyle` có `threading.Lock`, `_infer_keyframe` dùng `queue.Queue` pool, `scan_frames` chạy `ThreadPoolExecutor` + xả tuần tự theo đúng `index` khung và gọi `on_frames` ở **mỗi khung** (kể cả nhánh 1 luồng).
  2. `backend/worker.py`: nâng ngưỡng stall bảo vệ lên `DUB_OCR_STALL_SECONDS` (mặc định `300 s`, giới hạn `[60, 1800]`).
  3. `backend/profiles/co-trang.json` (giữ `version: 2`, kế thừa sang `xuyen-khong` và `tien-hiep`), `backend/cloud_translate.py` (`BIBLE_VERSION = "cloud-bible-v10"`, `PROMPT_VERSION = "cloud-dialogue-v20"`), `backend/postcheck_rules.py`: bổ sung thuật ngữ `大巫 → Đại Vu`, `巫师 → Vu sư`, `巫医 → Vu y`, `巫术 → vu thuật`, `巫位 → ngôi Đại Vu`; cấm `'thầy mo'` trong prompt Bible/dịch/soát + `line_problems` + `postcheck_rules` (`thay_mo_in_historical`); hướng dẫn tránh dịch mặt chữ danh xưng đơn âm tiết đồng âm từ ASR (`乌`/`屋`/`五` ↔ `巫`).
- **Số đo trên đoạn mẫu 3 phút (`work/qa-t103-ocr-3min/sample.mp4`)**:
  - `DUB_OCR_WORKERS=1`: `67` cue, `19,42 s`.
  - `DUB_OCR_WORKERS=4`: `67` cue, `18,53 s` (khớp 100% từng cue với 1 luồng; có ~5–6 s chi phí nạp 4 pool engine nên trên clip 3 phút gần bằng nhau, lợi ích song song thể hiện ở phim dài nhiều nghìn khung). Trích xuất chuẩn cả 4 cue `巫` từ phụ đề đóng sẵn (`127333`, `130000`, `164333`, `177000`).
- **Chưa đo**: tốc độ OCR đa luồng trên trọn phim 7h28m và bản dịch cloud thực tế với `cloud-dialogue-v20` (chưa chạy lại trên `YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4`).
- **Bổ sung `split_on_cut` cho nhánh `fix` và chạy lại trọn phim `YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4` (`00000000000001797400000000000000-103`, 2026-12-16)**:
  - Mở rộng `translate_wanted` trong `backend/cloud_translate.py` cho cả nhánh `fix` (`req_notes`) khi request sửa dòng bị cắt vì hết token suy luận (`max_tokens=9226`, `answer_chars=0` ở khối `8195-8257`), kèm unit test `test_a_cut_off_fix_request_is_split_too` (`309/309` test Python OK, `independent-verifier` xác nhận logic & test đạt chuẩn).
  - **Kết quả chạy trọn phim 7h28m** (tái dùng `original.wav`, `backing.wav`, `vocals.wav` qua hard-link, xuất `YuanGuQiuShengLu_P1-3_Original_ZH_1080p_thuyetminh_v2.mp4`, `7.536.916.203` byte, CUDA decode OK):
    - `OCR` 4 luồng CPU: **`2.038,8 s` (`33m59s`)**, trích xuất **`9.173` cue** (qua hẳn mốc `55.980` từng bị ngắt).
    - `ASR`: **`911 s` (`15m11s`)**, `9.060` dòng, **`8.923/9.060` (`98,5%`) `subtitle_primary`** (trước đó `0%`).
    - `Translate` (`cloud-dialogue-v20` + Vision): `0` lỗi nặng, `0` `'thầy mo'`, `0` `'Ô'`/`'ông U'`/`'Năm'`, `516` `Vu sư`, `2` `Đại Vu`, `巫奶奶 → Vu bà bà`, sửa được lỗi đảo vai `L8151`; `L7340` (`ocr=不能吃`, `asr=['能吃。']` → `"Ăn được."`) đúng theo lời thoại nghe được; `铁手 → Đồng Thủ` (6 dòng) theo ngữ cảnh đổi tên trong Bible (`铜手`).
    - `Voice`: **`1.511,4 s` (`25m11s`)**; `Describe`: **`122,1 s` (`2m02s`)** (sạch hoàn toàn, không còn `'thầy mo'`/`'ô'`/`'Năm'`); `Export`: **`1.153,7 s` (`19m14s`)**, `mix-report.json`: `output.lufs = -16,4 LUFS`, `true_peak_db = -1,3 dBTP`, `mono_fold_extra_loss_lu = -3,01 LU`, `truncated = 0`.


### T104–T106: chống phập phồng nhạc nền M&E, tối ưu GPU VieNeu TTS và bỏ bước `Describe` (2026-12-16)

- **T104 (Chống phập phồng nhạc nền M&E trong `src/mix.rs` và `src/media.rs`)**:
  - Trước đây: `ME_TARGET_DBR = 12,0`, `ME_MAX_CUT_DB = 26,0`, `ME_EDGE_MAX_DB = 20,0`, nối khoảng hở `1,0 s`, nhả `550 ms` khiến nhạc nền (ví dụ `Linh Hồ Tập 577-606`) bị kéo lên xuống tới `18–26 dB` giữa các câu thoại.
  - Sửa: chỉ khoét nhẹ dải giữa `300–4500 Hz` (`ME_TARGET_DBR = 8,0`, `ME_MIN_CUT_DB = 0,0`, `ME_MAX_CUT_DB = 7,5`, `ME_CUT_FACTOR = 0,85`), giữ dải trầm/cao gần như nguyên vẹn (`ME_EDGE_SHARE = 0,25`, `ME_EDGE_MIN_DB = 0,0`, `ME_EDGE_MAX_DB = 2,0`), nối khoảng ngắt thoại tới `3,0 s` (`ME_GAP_MERGE_FRAMES = 144_000`), vào mượt `200 ms` (`ME_ATTACK_FRAMES = 9_600`) và nhả mượt `1,2 s` (`ME_RELEASE_FRAMES = 57_600`). Hạ giọng gốc (`vocals.wav`) giữ nguyên.
  - Đo trên `Linh Hồ Tập 577-606` (`work/00000000000001797400000000000000-577`): `music_spans` `101 → 53`, `music_cut_mid_db` trung vị `18,38 dB → 7,36 dB` (tối đa `7,5 dB`), `output.lufs = -14,3 LUFS`, `true_peak_db = -1,5 dBTP`.
- **T105 (Tối ưu tốc độ GPU VieNeu TTS trong `backend/tts.py`)**:
  - Nguyên nhân chậm cũ: `DEFAULT_BATCH_SIZE = 8` chưa lấp đầy GPU (`peak VRAM = 0,46 GB`), và vòng lặp ghi WAV + gọi `journal.save()` (viết lại toàn bộ `checkpoint.json` `O(N²)`) chạy tuần tự từng dòng ngay trên luồng chính giữa các lượt GPU.
  - Sửa: tăng `DEFAULT_BATCH_SIZE = 16`, dùng `SUPER_BATCH_FACTOR = 4` (đưa `64` câu/lượt vào `model.infer_batch(..., batch_size=16)` để VieNeu gom nhóm theo độ dài phoneme), chuyển `journal.save()` ra mỗi super-batch, và chồng lấp việc ghi WAV + `checkpoint.json` trên `ThreadPoolExecutor(max_workers=1)` song song với lượt GPU tiếp theo.
  - Đo end-to-end trên 128 câu thật (`work/qa-t105-tts-bench/`): `bs=8` mất **`18,11 s` (`7,07 câu/s`)** → `bs=16` mất **`7,39 s` (`17,32 câu/s`)**, nhanh hơn **2,45×**.
- **T106 (Bỏ bước `Describe`)**:
  - Gỡ `Stage::Describe` khỏi `Stage::ALL` (`src/lib.rs`, còn 6 bước), thêm `#[serde(alias = "Describe")]` trên `Stage::Export` và giữ `Job.description: Option<String>` để đọc job cũ không lỗi; gỡ `Stage::Describe` & `read_description` khỏi `src/media.rs`, `src/bin/qa.rs`, `backend/worker.py`, và gỡ phần hiển thị/popup `"Mô tả video"` khỏi `src/ui/mod.rs`.


### T107: cải thiện UX cấu hình Cloud API, chọn giọng trực tiếp và thanh Menu Bar (2026-12-16)

- **Vấn đề UX cũ**: Khi chưa cấu hình Cloud API (hoặc API hết quota / lỗi xác thực), bấm *Thuyết minh video* hoặc *Tiếp tục* chuyển sang trang xử lý rồi báo dòng chữ đỏ kêu người dùng tự đi tìm `"Cài đặt nâng cao"`; nhãn giọng đọc ở màn hình đầu chỉ là text tĩnh; nút `"Cài đặt nâng cao"` đặt ở đáy trang chọn video.
- **Thay đổi đã làm**:
  1. **Tự mở hộp thoại Cloud API khi thiếu cấu hình hoặc lỗi/hết quota (`src/ui/mod.rs`, `src/ui/voices.rs`, `src/ui/worker.rs`, `src/auto_resume.rs`)**:
     - `Request::Start` kiểm tra `runtime.ensure_cloud_ready()` trước khi tạo thư mục job mới trong `work/`.
     - Thêm `is_cloud_config_or_quota_error` / `is_missing_cloud_config` (`src/ui/mod.rs`) và mở rộng `PERMANENT` không phân biệt hoa/thường (`src/auto_resume.rs`) cho các lỗi `chưa cấu hình dịch cloud`, `HTTP 402`, `TOKEN_PACKAGE_EXHAUSTED`, `insufficient_quota`, `insufficient balance`, `hết hạn mức`, `quota` để không chờ retry vô ích.
     - Khi gặp lỗi thiếu cấu hình hoặc lỗi/hết quota lúc bắt đầu/tiếp tục hoặc khi job dừng vì lỗi cloud, giữ người dùng ở trang phù hợp, lưu `pending_start` và mở thẳng `VoiceDialog` ở tab `Dịch bằng cloud` với khung cảnh báo nổi bật (bắt buộc cấu hình hoặc hiển thị nguyên văn lỗi API để đổi key) + khung giải thích lý do không dùng model nhỏ chạy local (~21% lỗi nặng/trung bình ở 7B–14B so với ~1,3% trên cloud với Film Bible & đọc khung hình, ~0,22–0,28 USD/tập 30 phút). Khi bấm `Lưu & tiếp tục`, `worker.rs` ép kiểm tra kết nối cloud (`force_cloud_check = true`) và tự động chạy tiếp `pending_start` ngay sau khi lưu thành công.
  2. **Chọn giọng trực tiếp ở màn hình đầu (`src/ui/mod.rs`)**: thay nhãn text tĩnh `Giọng đọc: ...` bằng nút bấm có biểu tượng sóng âm mở thẳng popup chọn giọng.
  3. **Menu Bar (`File`, `Help`) (`src/ui/mod.rs`, `src/ui/theme.rs`)**: thêm `TopBottomPanel::top("menu_bar")` dùng `egui::MenuBar::new()` với `File` (`Mở video…`, `Cài đặt…`, `Cấu hình API dịch cloud…`, `Lịch sử`, `Thoát`) và `Help` (`GitHub — tuanlh/pha-ngu`, `Bản phát hành (Releases)`, `Trang giới thiệu`); bỏ nút `"Cài đặt nâng cao"` ở đáy màn hình chọn video và dọn `Icon::Settings` không còn dùng.
- **Hướng bị loại**: giữ dòng chữ đỏ hướng dẫn người dùng tự mở cài đặt (UX kém, dễ gây bỡ ngỡ khi API hết quota giữa chừng).

## T109 — Đưa phụ đề và âm nền về đúng stage

- Lượt `…-13336` dùng thư mục tạm cho `backing.wav`. Worker suy ra nơi lưu `subtitles.json` từ đường dẫn này. Trong khi đó, `Asr` và `Translate` đọc tại thư mục job, còn `Asr` tìm `backing.wav` cạnh `asr-input.wav`. OCR chạy thành công trong 148,97 giây và lưu 591 cue ở thư mục stem, nhưng 596/596 câu đi theo ASR thuần.
- Chọn truyền riêng đích của phụ đề từ Rust và cấp đúng stem âm nền từ `ensure_stems`. Giữ khả năng đọc OCR đã nằm trong thư mục stem của job cũ. Loại phương án chạy OCR lại bằng mặc định mới vì dữ liệu cần dùng đã có và lỗi nằm ở đường dẫn.
- So hai phiên bản nhận dạng của đoạn biển trên stem đã lưu và mẫu cắt mới. Bộ lọc từng câu bỏ được 6/8 mẩu ở bản cũ, nhưng một số mẩu hát to hơn mốc lọc. Mẫu cắt nhận ra năm mẩu liền nhau và có khoảng hở 2,56 giây sau mẩu đầu. Chọn cụm từ bốn mẩu yếu, cách nhau tối đa 3 giây, khi có từ năm câu phụ đề làm mốc và ít nhất hai phần ba mẩu thấp hơn trung vị thoại 6 dB, đồng thời âm nền cao hơn giọng ít nhất 3 dB. Giữ ngưỡng lọc từng câu và bảo vệ thoại nổi rõ hoặc có phụ đề. Loại hạ ngưỡng toàn cục vì có thể bỏ thoại nhỏ hoặc thoại ngoài khung ở mọi video.
- `cloud-dialogue-v26` phát hiện mất phủ định `V + 不下去`, bỏ gợi ý người nói tự gọi tên mình khi tên dùng để gọi ở đầu lượt, và soát lại khi nhãn dịch đảo cả người nói lẫn người nghe so với gợi ý Vision mức cao ở một câu độc lập. Khoảng nghỉ từ 350 ms có thể kết thúc một câu OCR thiếu dấu câu. Lượt soát được sửa nhãn khi câu nguồn hoặc gợi ý thị giác đủ rõ và lời Việt vẫn phù hợp. Nếu hai hướng còn mâu thuẫn sau soát, ghi `?>?` và tăng `vision_unresolved`. Chọn giữ trạng thái chưa xác định thay vì tự đảo vai theo một khung hình. Loại đại từ tự xưng khỏi danh sách biệt danh và khôi phục `老夫` khi lời Việt tự chèn tên nhân vật vào đầu câu. Hậu kiểm số lượng nhận được đơn vị `triệu`. Chưa chốt lại tên riêng cho cả Project từ một mẫu.
- Bằng chứng và phạm vi đo lại ở [qa.md](qa.md#t109--soát-tập-697746-trong-lịch-sử). Chưa đo lại chất lượng, token, thời gian hoặc mix trên trọn tập 697–746.
- Tuan xác nhận quận thủ Trương Nhị Cẩu nói câu 73 (02:47) và chọn cặp **huynh–đệ** với Tư Mã Ý trong cảnh 02:45–02:55 vì hai người thân thiết. Ghi chiều xưng hô và lời Việt làm chuẩn đối chiếu ở [qa.md](qa.md#xác-nhận-của-tuan-cho-cảnh-kho-lương). Xác nhận có phạm vi một cảnh. Chưa đo lại kết quả tự động sau xác nhận.

## T110 — Bảo vệ phụ đề đã đối chiếu khi soát lại tập 697–746

- `忠勇伯` ghi rõ ở nhiều thẻ. Kho Project có sửa tự động `忠勇伯 → 钟永伯` nên lần chạy cũ mất tước hiệu Trung Dũng Bá. Tái hiện được việc ghi đè ngay cả trên câu đã có ưu tiên OCR. Chọn coi ít nhất hai thẻ có nội dung khác nhau và cùng cách viết là bằng chứng mạnh hơn cách viết thay thế vắng mặt trên hình. Áp dụng cho cả sửa đồng âm và gộp tên riêng, giữ điểm vượt của tên hoặc sửa đổi do người dùng khóa. Gộp các thẻ giống hệt nhau trước khi đếm để không dùng hai khung của cùng một thẻ như hai bằng chứng. `cloud-dialogue-v27` còn nhắc giữ tước được nói trong câu. Loại phương án cài tên hoặc tước cố định cho bộ phim.
- Ở mẫu đánh nhau 170 giây, ASR lúc thì nhận `不负`, lúc thì gộp một câu hát dài đè cue `不能死`. Với track thoại đã xác nhận, cho thẻ ngắn 2–12 chữ không chứa số, có ít nhất 3 khung và độ tin cậy ít nhất 0,98 được nghe lại khi mâu thuẫn về nghĩa. Chỉ giữ qua nhánh này khi lời nhận dạng khớp. Sáu cửa sổ nghe lại ở mốc 05:41 chỉ cho các đoạn lời nhạc khác nhau. Chữ trên hình vẫn là bằng chứng nội dung, âm thanh thoại ở mốc đó chưa được xác nhận. Loại phương án tự đọc mọi chữ rõ xuất hiện trong cảnh hành động.
- Mở rộng lọc cụm khi có ba dòng kéo dài tổng khoảng ít nhất 8 giây tính từ đầu đến cuối cụm. Điều kiện âm lượng và tỷ lệ dòng bị nhạc lấn giữ như T109. Mẫu CUDA giảm từ 31 xuống 30 dòng, cùng 29 dòng có OCR. Dòng lời hát ở 05:38 biến mất. Đo lại thời gian trên toàn tập, phiên dịch hết 596 câu và xuất lại MP4 vẫn chưa thực hiện.

## T111 — Ảnh tham chiếu có tên đã xác nhận

- Tuan xác nhận Hạ Minh Viễn là người cầm rìu ở 28:36–29:22. Trong Project hiện tại, nhân vật nằm thứ 28, ngoài giới hạn chín ảnh tự chọn, và bảng cũ dùng phông thiếu ký tự Hán và dấu tiếng Việt. Một đoạn cắt cũng có thể làm mất tên khỏi danh sách ứng viên vì tên không xuất hiện trong lời thoại.
- Ưu tiên ảnh đã xác nhận và giữ ứng viên đó trong ngữ cảnh của Vision. Chỉ thêm ảnh đã xác nhận vào bảng gộp hoặc chỉ giữ thêm tên trong ngữ cảnh đều cho 0/5 lượt có tên cụ thể ở cảnh kiểm chứng. Chọn gửi ảnh đã xác nhận riêng, kèm đúng tên nhân vật bằng văn bản. Ảnh tự chọn vẫn đi theo bảng gộp, tên trên bảng dùng phông chữ tương ứng. Cách này đạt 5/5 lượt có đúng tên trong bản dịch mẫu.
- Chọn ảnh từ khung 29:22,600 của chính job, bổ sung dưới nguồn `manual` cho Project theo xác nhận của Tuan. Giữ bản sao trước khi cập nhật Project. Ảnh tham chiếu và nhãn đã kiểm tra được lưu ở [qa.md](qa.md#t111--xác-nhận-người-cầm-rìu). Chưa chạy lại toàn tập hoặc đo lại chất lượng ở các cảnh khác.

## T112 — Chạy lại tập 697–746 với dữ liệu đã duyệt

- Chọn tái sử dụng hai stem và 591 cue OCR đúng nguồn. Chạy lại ASR, dịch từ Project tách riêng và giữ bằng chứng ở thư mục lần chạy. Mục xác nhận có câu nguồn, mốc thời gian, nhãn hai vai và câu Việt tùy chọn. Ghép đúng một dòng trước khi dịch. Loại việc thay đại từ cả phim, gán lại người nói từ một khung hình đơn lẻ và sửa trực tiếp MP4 đã xuất.
- Ở 01:26–02:45, các khung gặp mặt và nói chuyện kho lương phát hiện lượt lời bị đảo cùng nhãn `李哥` suy sai từ `义哥`. Giữ cách gọi Tư Mã Ý đã dùng trong cảnh được duyệt. Tách xác nhận của Tuan khỏi các câu lân cận đối chiếu thêm bằng phụ đề, khung hình và nội dung nối tiếp. Chưa chốt việc hợp nhất các mục `司马义` và `司马懿` trong Project chung.
- Ở 23:20, OCR nhấp nháy nguyên thẻ, đoạn cuối và nguyên thẻ lần nữa. ASR chỉ nghe tiếng đệm. Gộp thẻ OCR dài trùng nhau khi sát thời gian và thiếu bằng chứng thoại, kể cả khi chen đuôi ngắn của chính thẻ. Giữ riêng hai lượt khi một lượt có bằng chứng thoại. Tránh lọc toàn bộ lời lặp và tránh xóa tất cả lời dẫn chỉ vì một chỗ lặp.
- Cloud toàn tập phân tích Bible trong 21,4 giây và dịch thoại trong 468,7 giây, tổng 95 request cho cả bước dịch gồm Vision. Lượt soát nghĩa riêng đánh dấu 14 dòng trong 10,31 giây. Đã đối chiếu từng ứng viên trước khi dùng. Lượt áp dụng 69 câu xác nhận đi qua worker dịch, gộp 2 cue lặp và dùng 0 request cloud. Kiểm tra 10 bộ ASR cũ cho 0 dòng bị thay đổi bởi bộ gộp. Xem `qa.md` T112.

## T113 — Film Bible từ dữ liệu nguồn theo thứ tự

- Trong 19 video gốc (22:17:49,781), tìm được 8 transcript đủ thời lượng và 5 đoạn thuộc 3 video khác. Kiểm tra metadata cả 19 video không có track phụ đề rời. Tuan cho quét khoảng còn thiếu trong 11 video, đọc chữ trên hình và nhận dạng lại âm thanh có chọn lọc. Ghép cảnh theo thời gian nguồn, giữ nhật ký theo từng cửa sổ để tiếp tục từ điểm đã xong.
- Đọc và phân tích ngoài GUI. Giữ riêng hồ sơ ứng viên và ví dụ nguyên văn có mốc. Gender, vai, quan hệ và cách viết lệch do mô hình suy ra chưa được nhập làm sự thật. Giữ xác nhận của Tuan bằng mục khóa trong bản dựng riêng. Loại cách lấy nguyên Bible từ lịch sử chạy rời đoạn và cách dịch, tạo giọng hoặc xuất lại để lấy ngữ cảnh.
- Kiểm tra lại ba đoạn cắt Phần 1 tập 1 bằng 9 cửa sổ ảnh đối chiếu với video gốc. Đầu và cuối đoạn khớp offset 0, 1.739,867 và 3.492,700 giây. Dùng phần đầu 5.209 giây đã có. Kiểm chứng hai mẫu 20 phút còn lại tại đầu và cuối cửa sổ bằng đối chiếu OCR.
- Bản nháp lạnh từ 13 hiện vật mất 68,83 giây, 13 request. Khôi phục và dựng lại từ cache mất 0,52 giây và 0 request. Thử OCR với ONNX Runtime CUDA riêng trên cùng mẫu 3 phút của T103. Khớp chữ ở 67 cue, mất 174,72 giây so với 18,53 giây của lần đo CPU cũ và có lỗi kế hoạch cuDNN. Giữ OCR CPU, không thay runtime của app.

## T114 — Chống ghi đè và đếm trùng Project Bible (2026-12-20)

| Quyết định | Trạng thái | Chi tiết |
|---|---|---|
| Khóa chung bible.lock, phiên bản và bản trước | Áp dụng | Đổi tên tệp nguyên tử đơn lẻ vẫn cho phép ghi bản cũ. Không giữ khóa trong lúc gọi cloud. |
| Bằng chứng riêng từng cách sửa theo tập | Áp dụng | Loại cách đếm chỉ theo chữ sai. Chạy lại A→C của tập 2 từng tăng A→B từ 1 lên 3, nay B và C mỗi bên 1. |

Chỉ tạo hồ sơ trống khi chưa có tệp. Từ chối hồ sơ hỏng, sai Project hoặc sai cấu trúc. V2 cũ chưa có revision dùng mốc legacy. Worker đọc lại khi ghi, giữ tóm tắt người dùng sửa đồng thời và chuyển đề xuất đổi tên mâu thuẫn sang hàng duyệt. GUI lưu bản sửa bị từ chối ở snapshots/unsaved-*.json. Bản hợp lệ trước lần ghi ở snapshots/previous.json. Bản dựng QA theo dõi phiên bản đích độc lập với hồ sơ nguồn.

Mỗi cặp sai và đúng chỉ nhận một phiếu cho mỗi episode_id (job.id trong app). Giữ số đếm cũ khi chưa có danh sách bằng chứng, không suy đoán các tập đã đếm trước đây. Dùng mới chuyển cả số đếm và bằng chứng của phương án đồng âm được duyệt. Hai worker cùng ghi vẫn giữ hai tập. Đã chạy 436 kiểm thử và phát lại dữ liệu 171 hồ sơ, 2.335 mục sửa. Không đo lại chi phí cloud, tốc độ GPU hay chất lượng bản dịch. Xem qa.md T114.

## T115–T117 — Phục hồi đồng bộ, kiểm tra nhiều tập và đo chi phí (2026-12-20)

| Quyết định | Trạng thái | Bằng chứng |
|---|---|---|
| T115 Ghi project-sync.json trước khi hợp nhất, lưu mã đã áp dụng ngay trong Bible | Áp dụng | Một lần ghi nhận khi thử hai lần. Chỉ báo tiến độ dễ bỏ sót lỗi, chạy lại dịch tốn thêm API. |
| T116 Đối chiếu theo mã tập, mốc và câu gốc, không dùng câu trả lời của model làm chuẩn | Áp dụng | 16/16 câu chọn từ bốn job. Đây là mẫu hồi quy đã xem đầu ra, chưa phải phép đo mù. |
| T117 Ghi thống kê API tối thiểu theo job, đọc lại dữ liệu cũ nếu thiếu | Áp dụng | 677 yêu cầu thành công trong 10 job có thống kê, ước lượng 3,222571 USD theo bảng giá cũ ở §8. |

T115 giữ khả năng phát video đã xuất. Tự thử lại sau xuất, trước tập tiếp theo và theo yêu cầu bằng GUI hoặc CLI. Khi hồ sơ chưa đồng bộ thì giữ vision-frames cho lần thử tiếp theo. Tránh ghi trùng khi đã thay bible.json nhưng mất xác nhận. Thêm trạng thái Chờ đồng bộ màu hổ phách thay cho nhãn Xong gây hiểu nhầm.

T116 phát hiện bản cũ dùng “cô” gọi người nam ở câu 二狗子你死哪去了. Phân biệt giới tính người nghe với giới tính giọng nói. Với cấu trúc tên gọi trực tiếp kèm 你 hoặc 您 và tên Việt khớp duy nhất, yêu cầu dịch lại khi đại từ trái giới tính, sau đó bỏ đại từ thừa trong mẫu động từ rõ nghĩa. Tránh sửa danh xưng, tên mơ hồ, số nhiều và sở hữu. Tăng phiên bản checkpoint dịch lên v28. Kiểm thử đối chứng còn phát hiện bỏ sót 不敢 khi dịch thành “dám”, bổ sung phát hiện câu trả lời trực tiếp và loại trừ câu hỏi, phủ định kép. Không sửa tệp đầu ra cũ. Hồi quy 81.497 dòng chỉ thay đổi 5 bản sao của câu xưng hô nêu trên.

T117 không suy giá từ tên model hay gán 0 khi thiếu dữ liệu. Tách chi phí cache theo định dạng OpenAI và Anthropic. Tổng thời gian request có thể lớn hơn thời gian thực do chạy song song. Không đo lại GPU, chi phí thực trên hóa đơn hoặc tốc độ xuất phim mới. Xem qa.md T115–T117.

## T118 — Tách module và chuẩn hóa kiểm thử

Tách theo trách nhiệm hiện có để giữ nguyên điểm gọi, tệp lưu và tham số dịch. Giữ định dạng checkpoint, không đổi phiên bản prompt. Kiểm tra nhãn người nói đã lưu theo độ dài lô để dữ liệu hỏng không tràn sang lô kế tiếp. Giữ API Project Bible làm điểm gọi chung, tách lưu trữ và ảnh tham chiếu khỏi logic hợp nhất.

Windows và CI dùng chung qa/test.ps1 với Python UTF-8. Giữ cổng rustfmt và Clippy, sửa các lỗi định dạng và lint sẵn có để cổng kiểm tra chạy được. Chế độ kiểm tra đồng bộ qua UI Automation dùng InvokePattern, vì nhấp theo tọa độ thất bại khi ứng dụng bị cửa sổ khác che. Hai unit test mới, 450 phép thử qua. Không đo lại thời gian GPU, chi phí cloud hoặc chất lượng dịch bằng lượt gọi mới. Bằng chứng trong qa.md.

## T119 — Lỗi phát hiện khi thử release trên mẫu cắt

- Lượt đầu T103 có 22 nhãn Vision lặp cùng người ở cả hai vế. Bỏ nhãn tự mâu thuẫn và đối chiếu cả bí danh trước khi cung cấp gợi ý dịch hoặc dùng ảnh cho hồ sơ phim. Vẫn cho phép đánh dấu người chưa rõ và giữ nhãn người dùng xác nhận. Tăng phiên bản Vision lên v3 và phiên bản bản dịch lên v29 để tránh tái dùng dự đoán cũ.
- OCR ghi đúng cụm 块茎 ở 02:20. ASR nghe thành 快，棕 nên bước ghép chèn sai dấu phẩy giữa hai chữ. Chặn dấu phẩy đầu dòng khi âm hai bên không khớp liên tiếp, giữ các lời gọi và tiếng đệm ngắn. Thử bỏ dấu phẩy ở mọi chỗ không khớp tác động 667 dòng lưu sẵn và làm mất dấu ngắt hợp lý, nên thu hẹp quy tắc.
- Ở 00:06, phụ đề nguồn ghi 该三, thiếu mảnh ASR ghép. Bản Việt tự thêm “Ba người”. Bổ sung hướng dẫn và yêu cầu sửa khi một mẩu OCR thiếu căn cứ tự trở thành số đếm kèm đối tượng. Không chốt nguyên văn lời gốc khi nguồn chữ và ASR chưa đủ bằng chứng.
- Khe cuối thực tế còn 709 ms, trong khi ngân sách dịch tính dư 650 ms. Bản giọng đọc đầu dài 1.280 ms và bị cắt sau khi tăng tới 1,6 lần. Dùng thời điểm kết thúc video từ FFprobe để tính ngân sách. Giữ thời lượng video và giới hạn tốc độ đọc đã duyệt.
- Lượt xác minh từ checkpoint giữ ASR/OCR đã kiểm. Nếu hậu kiểm vẫn thấy số đếm từ mẩu OCR dạng động từ tình thái đứng cạnh một chữ số trơ, lưu dấu lửng và phát WAV im lặng ngắn cho riêng câu này để giữ nguyên âm gốc. Với đại từ 我 đứng riêng trên một thẻ, không giữ cách tự xưng hàm ý thân phận khi đầu vào chỉ có đại từ đó. Dùng Tôi ở đường hoàn thiện. Lời thoại xác nhận bằng tay đi qua đường ưu tiên có sẵn.
- Thêm biên dự trữ 40 ms khi lời đọc thực sự cần tăng tốc ở điểm cuối video, vì atempo xử lý theo khối. Không đổi giới hạn tốc độ. Báo cáo bản trộn ghi thêm mốc đầu câu bị giới hạn mẫu âm thanh để phân biệt nguyên nhân. Không đo nhận dạng Nam/Nữ có đáp án hoặc chất lượng nghe qua người.
- Lượt thứ ba phát hiện kết quả nghe lại “死。” từng vô tình mở khóa số “ba”. Bằng chứng phải chứa cùng số sau chuẩn hóa số Trung, với ranh giới số đầy đủ để 14 không khớp 4. Kiểm tra cả sau khi đọc kết quả dịch đã lưu để bảo vệ đầu ra từ checkpoint cũ. Không ghi đè nội dung do người dùng xác nhận.

## T120 — Xuất phụ đề tiếng Việt

Phụ đề nguồn theo FR-007 là đầu vào hỗ trợ dịch. Phụ đề Việt đầu ra có thể lấy từ `translation.json` đã qua kiểm tra, dùng `vi`, `start_ms` và `end_ms`. Giữ mốc thoại trên timeline video. Câu Việt hiện cũng phục vụ TTS và có thể đã được rút gọn theo ngân sách phát âm. Bản đầu nên dùng chung câu chữ để người xem đọc đúng lời thuyết minh. Có thể ngắt dòng tại khoảng trắng để dễ đọc.

| Cách xuất | Lợi ích | Đánh đổi |
|---|---|---|
| Track tiếng Việt trong MP4 (`mov_text`, mã `vie`) | Một tệp, có thể bật/tắt trên trình phát hỗ trợ, giữ nguyên dữ liệu hình và tiếng khi ghép | Hiển thị và tự bật tùy trình phát. Chữ Trung đã dính vào hình có thể đè lên chữ Việt |
| SRT UTF-8 rời | Dễ sửa, dùng lại cho video đã xuất, hoặc nhập vào công cụ biên tập | Đi kèm MP4 thành hai tệp. Khả năng tự nhận tùy trình phát |
| Đóng chữ vào hình bằng ASS/libass | Chữ luôn hiện, có thể chọn vị trí trên vùng chữ Trung hoặc đặt nền che | Phải mã hóa lại hình, cần kiểm tra phông tiếng Việt, hiệu năng CUDA/NVENC và vị trí trên nguồn dọc/ngang |
| Track SRT hoặc ASS trong MKV | Có thể giữ phụ đề văn bản hoặc kiểu trình bày ASS | Thêm định dạng xuất ngoài MP4 hiện có. Để sau nếu phát sinh nhu cầu |

**Phạm vi Tuan xác nhận.** Che chữ Trung đã dính vào hình bằng vùng phủ đặc và ghi chữ Việt trực tiếp vào MP4. Track MP4, SRT đầu ra và MKV đã loại vì không thay pixel chứa chữ Trung. Làm mờ cũng có thể để lộ nét chữ. Khôi phục nền bằng inpainting chưa đo và chưa cần cho mục tiêu che chữ. Phương án đã đo dùng FFmpeg drawbox + ASS/libass, giải mã NVDEC và mã hóa H.264 NVENC. Xem [bằng chứng](qa.md#t120--đo-ghi-chữ-việt-lên-khung-hình).

Nguồn: [FFmpeg streamcopy và mapping](https://ffmpeg.org/ffmpeg.html), [FFmpeg subtitles/libass](https://www.ffmpeg.org/ffmpeg-filters.html#subtitles-1), [The Language Bank of Finland: MP4, MKV và phụ đề đóng vào hình](https://www.kielipankki.fi/support/subtitling-videos-with-ffmpeg-and-opensmile/).

Trên mẫu cắt 180 giây T119, [thử nghiệm thực tế](qa.md#t120--mẫu-phim-cắt-180-giây) xác nhận cách che theo biên OCR và ghi chữ lên hình. Thời gian tăng ở mux cuối 8,79 giây, còn quét tọa độ riêng mất 116,83 giây. Nên lưu tọa độ ngay trong OCR đang chạy để tránh quét lại. Chưa đo chi phí tăng thêm của cách lưu tọa độ. Dải cố định đã thử che kín chữ ở các khung đối chứng nhưng che cả khi im lặng. Cấu hình CQ 21 làm dung lượng gần gấp đôi trên mẫu. Chưa đo cấu hình bitrate gần nguồn, vùng che theo thời gian hoặc video có chữ di chuyển.

**Cập nhật theo yêu cầu Tuan.** Thay dải đen cố định bằng làm mờ cục bộ theo hộp và thời gian phụ đề Trung, dùng lại tọa độ OCR đã lưu. So khớp mẫu nét chữ gần biên cue để điều chỉnh mốc bật/tắt và mã hóa VBR gần bitrate nguồn. Dải đen luôn hiện đã loại vì che cảnh khi không có phụ đề. Bản thử mới gần dung lượng nguồn, có vệt mờ sáng nơi nguyên bản có chữ. [Số đo và kiểm tra trên mẫu](qa.md#t120--làm-mờ-theo-thời-gian-giữ-dung-lượng-gần-nguồn).

Tuan chọn đặt chữ Việt ngay trên vùng chữ Trung đã làm mờ để dùng cùng một dòng hiển thị. Vị trí dưới vùng mờ trong thử nghiệm trước đã loại vì tạo cảm giác hai dòng. [Kết quả xuất và kiểm tra](qa.md#t120--đặt-chữ-việt-ngay-trên-vùng-mờ).

Tuan yêu cầu xem thử chữ đen trên nền trắng ôm câu Việt. Đã xuất biến thể theo vị trí chồng vùng mờ và kiểm tra bằng mắt trên mẫu, [bằng chứng T120](qa.md#t120--thử-nền-trắng-chữ-đen). Kiểu nền đang ở mức thử, chưa chọn mặc định.

Đã thử chữ trắng và nền đen 60% độ đục theo yêu cầu Tuan. [Bằng chứng và MP4](qa.md#t120--thử-nền-đen-60-và-chữ-trắng). Kiểu nền vẫn ở mức xem thử.

**Tuan chọn tích hợp** chữ trắng nền đen 60%, đặt chồng trên đúng vùng OCR đã làm mờ. Bản app lưu hộp cùng cue OCR, giới hạn mask theo thời gian của cue, giữ đường dịch hiện tại khi có track chữ. Sau khi ghép AAC, nhánh tùy chọn thêm lượt mã hóa NVENC với VBR gần nguồn. Đường tắt tiếp tục sao chép hình. [Xác nhận T120 trên mẫu](qa.md#t120--tích-hợp-xuất-mp4).

### T121 — Thử mã hóa hình đồng thời với trộn âm

So với export T120 tuần tự trên cùng mẫu T119, giữ nguyên nguồn, TTS, stem và OCR. Chỉ một tiến trình NVDEC/NVENC chạy cạnh trộn PCM/AAC trên CPU. Chưa bật mặc định trước khi có kết quả.

Kết quả trên một mẫu: Export giảm từ 24,26 xuống 18,11 giây theo trung vị ba lượt mỗi chế độ. Lệnh hình chạy lâu hơn khi chồng tải, nhưng tổng thời gian giảm 25,4%. Bản có phụ đề song song giữ đúng dữ liệu và mốc của cả hai luồng so với bản có phụ đề tuần tự. Giữ cờ thử nghiệm mặc định tắt, chưa đo chồng với TTS hoặc ngoại suy phim dài. [Bằng chứng T121](qa.md#t121--đo-xuất-phụ-đề-song-song-với-trộn-âm).

### T122 — Rà biên chữ Trung theo khung nguồn

Mốc OCR 3 fps để chữ lóe ở biên dù hai chế độ xuất giống nhau. Dò lại quanh các cue đã có hộp bằng mẫu nét chữ và timestamp khung thật. Giữ mốc dịch/TTS riêng với mốc mask.

Cách dùng nguyên mốc OCR để kích hoạt mask đã gây lóe ở đầu cue. Cách cắt mask theo thời lượng MP4 danh nghĩa gây lộ chữ ở khung cuối có timestamp lớn hơn giá trị báo. T122 dùng biên theo khung với đệm ngắn khi thiếu bằng chứng và giới hạn theo khung được giải mã, giữ riêng thời gian mask. [Bằng chứng và chi phí đo lại](qa.md#t122--xác-nhận-biên-mặt-nạ-trên-từng-khung).

### T123 — Chồng cả dò biên với trộn âm

So với T122, thử đưa bộ dò biên vào cùng worker mã hóa hình. Giữ nguyên thuật toán, kiểu chữ và dữ liệu đầu vào để đo ảnh hưởng của lịch chạy trên đúng mẫu T119.

Kết quả T123 trên mẫu 180 giây: đưa bộ dò biên vào worker hình giảm trung vị Export 1,354 giây so với T122. Nhánh hình vẫn phải dò biên xong mới bắt đầu mã hóa, nên chỉ phần thời gian trùng với nhánh âm được che lấp. Giữ cấu hình thử `DUB_PARALLEL_CAPTION_EXPORT=1`; chưa có số đo trên phim dài. [Bằng chứng](qa.md#t123--đo-dò-biên-và-mã-hóa-hình-chạy-cùng-trộn-âm).

### T124 — Áp dụng lịch xuất song song mặc định

Tuan duyệt sau số đo T123 trên mẫu T119. Bỏ yêu cầu đặt cờ `=1` để dùng lịch song song khi đã chọn ghi phụ đề Việt. Giữ đường tuần tự qua `=0` và khi job không đủ dữ liệu trộn. Chưa có số đo bổ sung trên phim dài.

### T125 — Lỗi kiểm FPS sau stream copy

Tệp VP9 sau khi ghép AAC có cùng 188.103 khung và FPS danh định 30, nhưng hai giá trị avg_frame_rate lệch khoảng 0,0000015 fps. Đối chiếu chuỗi phân số cũ báo lỗi. Dùng chênh số khung dự kiến theo thời lượng và số khung thực do FFprobe báo, giữ các điều kiện hiện có về hình/tiếng và thời lượng.

### T126 — Bật sẵn xuất phụ đề và rà bản dịch

Tuan chọn bật sẵn phụ đề Việt cho job mới. Rà bản dịch T125 bằng hậu kiểm và đối chiếu câu nguồn, giữ bản MP4 và bản dịch hiện có trong khi kiểm.

T126 xác nhận ba nguyên nhân: rút sai câu trải nghiệm phủ định thành lệnh cấm, bỏ nghĩa phục kích khi dịch động từ ghép và áp vai được nêu ở tương lai vào đại từ hiện tại. Chọn bổ sung các kiểm tra theo cấu trúc chung và cặp nói/nghe liền kề, không sửa bản dịch của một job bằng ngoại lệ theo tên phim. [Bằng chứng](qa.md#t126--bật-sẵn-phụ-đề-việt-và-hậu-kiểm-job-phục-hồi).

### Kiểm tra token API dịch DeepSeek

Giữ định dạng văn bản phân cách bằng `|` khi thiết kế thử nghiệm. Lượt dịch yêu cầu mã dòng, nhãn người nói/người nghe và câu tiếng Việt. Lượt soát yêu cầu các dòng cần sửa hoặc `OK`. Cả hai dùng nhãn vai trong các kiểm tra xưng hô. `translation.json` ghép lại trường nguồn tại máy để phục vụ hậu kiểm. Chưa có căn cứ để bỏ nhãn vai, bỏ mã dòng hoặc đổi sang JSON cho các lượt thoại.

Ưu tiên thử riêng hợp đồng phản hồi của lượt soát. System hiện yêu cầu một dòng cho mỗi dòng nguồn, còn chỉ thị soát ở cuối user yêu cầu chỉ xuất dòng thay đổi. Thử dùng chung tiền tố quy tắc chất lượng và đặt đúng một hợp đồng đầu ra theo từng lượt ở cuối prompt. Phân biệt `OK`, danh sách sửa hợp lệ và phản hồi rỗng/bị cắt sau phục hồi. Giữ suy luận `low`, Vision, cỡ lô mặc định và lịch sử bản đã sửa trong đối chứng. Việc làm rõ hợp đồng có thể giảm sinh lại nhưng chưa có số A/B.

Hướng tăng tốc tiếp theo là lập lịch để nhóm dịch được bắt đầu khi đủ nhãn Vision cho ngữ cảnh nó cần, với cùng dữ liệu ảnh và trần request chung. Hướng giảm token đầu vào là đo phần lặp trong prompt sửa và giữ tiền tố tĩnh cho cache. Chưa đưa phương án nào vào runtime. Thử nghiệm cần dùng mẫu cắt đã có, lặp các lượt ghép cặp, báo thời gian tường, token cache/miss, token suy luận/nội dung, khối soát thất bại và lỗi nặng khi đọc mù. Kết quả lịch sử T066, T068 và T098 là căn cứ giữ cấu hình hiện tại làm đối chứng. [Bằng chứng kiểm tra log](qa.md#kiểm-tra-token-api-dịch-deepseek).

### Kết quả thử hợp đồng đầu ra lượt soát DeepSeek

Giữ thay đổi hợp đồng sau `DUB_CLOUD_STRICT_REVIEW=1`. `OK` và danh sách dòng sửa là hai dạng phản hồi hợp lệ. Hết ngân sách thì chia đoạn theo cơ chế có sẵn khi đủ dòng. Phản hồi rỗng hoặc không hợp lệ được thử lại có giới hạn, sau đó ghi lượt soát thất bại. Cấu hình thử có khóa checkpoint riêng. Các sửa đầu ra độc lập dùng phiên bản `cloud-dialogue-v32` và căn cứ vào đại từ, cụm sở hữu, cấu trúc hỏi đáp và quan hệ vai, áp dụng với cả A và B.

B chưa đạt điều kiện đổi mặc định. Trên T119, trung bình cả bước dịch 128,66 giây ở A và 128,09 giây ở B, với hai lỗi kết nối ở A1. Riêng các request soát thành công của B mất 40,21 giây và 7.032 token ra trung bình, so với 26,81 giây và 3.341 token của A. Hai phép soát trên cùng bản nháp cho một cặp cùng chạm trần và một cặp B tốn thêm 8,95 giây, 1.755 token. Rà tay và phát lại xác nhận một số lỗi xưng hô/đổi ngôi đã sửa, đồng thời còn nhãn người nói sai ở đoạn đội săn bàn đưa người lạ về. Chưa đo lại trên phim dài, nhánh Vision lập lịch xen kẽ hoặc mức suy luận khác. [Bằng chứng A/B và hậu kiểm](qa.md#ab-hợp-đồng-đầu-ra-lượt-soát-deepseek).

### Danh tính dựa vào ảnh của lượt tự giới thiệu

Giữ mặc định lượt soát theo yêu cầu Tuan. T119 tái hiện việc Film Bible gán người tự giới thiệu là thành viên dẫn đội săn, dẫn đến Vision gán tên đó cho cả người hỏi và người đáp. Siết quy tắc nhất quán Film Bible (`cloud-bible-v13`), nhưng lượt dựng mới vẫn có metadata sai và sửa prompt Vision theo thứ tự ưu tiên bằng chứng chưa đủ. Các lượt đầy đủ v4, v5, v6 còn 6, 10, 10 trên 10 câu gán nhầm vai đội săn cho người lạ. Lấy thẳng một khung lời tự giới thiệu làm chân dung cũng có thể chọn nhầm khung cắt cảnh.

Dùng lời tự giới thiệu để gắn tên với vai ngoại hình sau khi Vision phân biệt nhân vật. Khi có lượt đáp ngôi thứ nhất liền trước, dùng ảnh lượt đáp làm tham chiếu và yêu cầu Vision xuất mô tả ngoại hình trước. Không gửi vai suy diễn hoặc ảnh tham chiếu tự động vào request kiểu này. Giữ đường dùng ảnh xác nhận thủ công. Qua khoảng ngắt chỉ nối tên khi vai ảnh khớp và cả tham chiếu lẫn nhãn hiện tại có độ tin cậy cao. V7 hết nhầm người lạ ở đoạn đầu nhưng mất danh tính sau khoảng ngắt. V8 khôi phục danh tính sau ngắt nhưng rơi mất nhãn ở một câu vì hai thợ săn có mô tả ngoại hình giống nhau. V9 giữ vai người nói ở dạng chung khi chỉ người nghe còn mơ hồ, kết hợp kiểm câu thuật lại lời người khác, tự giới thiệu và mâu thuẫn giữa mô tả ngoại hình với giọng đã nhận dạng. Phiên bản `vision-speakers-v9` và `cloud-dialogue-v35` tách checkpoint cũ.

Mẫu T119 cuối 0/10 câu gán đội săn cho người lạ, đạt kiểm lỗi nặng trên mẫu và kiểm hồi quy cục bộ. Chưa xác nhận danh tính cá nhân ở mọi khung hoặc tốc độ trên phim dài. Chưa đổi lịch chạy Vision hay triển khai hướng 2. [Kết quả và giới hạn](qa.md#t119--kiểm-lại-danh-tính-theo-ảnh-và-lời-tự-giới-thiệu).

### Hậu kiểm tập 747–796

Hậu kiểm ban đầu báo nhầm hai dạng phủ định hàm ý và số có chữ số Ả Rập kèm đơn vị vạn. Đọc toàn bộ bản lưu còn phát hiện mất tình thái khả năng, tách nhóm có cấp tu luyện và gán tên người vừa đến cho người đang tường trình. Bổ sung hai kiểm tra nghĩa vào cả lượt sửa và hậu kiểm (`cloud-dialogue-v36`). Cho Vision dùng khung của lượt kể ngôi thứ nhất sau câu báo đến, phân biệt vai ngoại hình rồi mới ghép tên (`vision-speakers-v11`). Thử v10 ghép tên cả vào các lượt trước câu báo đến nên có thể gán nhầm người nghe khi hai người mặc giáp. V11 chỉ ghép tên từ lúc nhân vật bắt đầu phát ngôn. Câu thông báo không thể gán cho chính nhân vật được báo đến nếu danh tính được xác định duy nhất. Giữ MP4 và bản dịch cũ làm bằng chứng. [Kiểm chứng](qa.md#hậu-kiểm-linh-hồ-tiên-duyên-tập-747796).

Để xuất bản v2 theo yêu cầu Tuan, dùng đường T112 để đưa 67 câu hoặc nhãn đã xác nhận qua worker, bảo toàn 502 mốc và các câu đã soát. Không sinh lại ngẫu nhiên toàn bộ lời dịch đã xác nhận. Thêm hướng dẫn cảnh giả vai, nghĩa mới lạ và chủ thể chịu tác động (`cloud-dialogue-v37`), cùng kiểm tra số ghép đơn vị và phủ định hàm ý ở hậu kiểm. Giữ hai bản MP4 cạnh nguồn và xác minh hash bản cũ. [Bằng chứng xuất](qa.md#bản-xuất-v2-tập-747796).

### Thử lịch Vision và dịch xen kẽ

Thử sau `DUB_CLOUD_VISION_OVERLAP=1`. Dùng các nhóm dịch hiện có và cùng một trần request của client. Chờ cả nhãn lân cận mà bản nháp hoặc lượt lọc vai có thể dùng. Dịch khi dữ liệu của nhóm đã ổn định và giữ checkpoint theo nhóm. Lượt chạy một nhóm tiếp tục qua lịch cũ. Loại cách cho chạy ngay khi đủ nhãn bên trong riêng các dòng chính, vì nhóm còn đọc bản nháp, các dòng đi trước và sau, và lượt nhận diện đáp lệnh có thể xoá nhãn của các dòng lùi tối đa sáu câu. [Thiết kế](plan.md#thử-cho-vision-và-dịch-chạy-xen-kẽ).

Cặp đầu trên P2T1 cho 263,7 giây ở A và 252,8 giây ở B với 34 request mỗi nhánh. B chỉ bắt đầu trước khi Vision hoàn tất khoảng 0,1 giây. Chênh lệch thời gian chưa chứng minh lợi ích của lịch mới. Rà phát hiện lỗi đổi vai ở cảnh mạo danh và sai xưng hô khi cấp dưới đáp lời tiền bối ở cả hai nhánh. Thử bổ sung câu dẫn và lời hé lộ trong cảnh có hai danh tính tranh chấp (`vision-speakers-v12`), giữ riêng danh tính thực với danh xưng được nói, và đối chiếu lời xin lui với lượt xin lỗi cùng cặp (`cloud-dialogue-v38`). [Số đo và lỗi đối chiếu](qa.md#thử-lịch-vision-và-dịch-xen-kẽ).

Giữ lịch hiện tại làm mặc định. Trên cặp đo thứ hai dùng V12/V38, A mất 393,2 giây, B mất 407,9 giây. Mỗi nhánh gửi 39 request. Hai cặp đo có phần Vision và API dịch chồng tối đa khoảng 0,06 giây, phần chênh thời gian do các lượt dịch, soát và phục hồi biến động. T119 một lô giữ đường chạy hiện tại. V39 thêm kiểm tra đối thoại sau danh tính thi thể, chiều lời đáp lệnh và điều kiện tiếp ngay hành động. Chưa đo lại toàn mẫu trên V39, toàn bộ phim dài, hay chi phí và chất lượng kết xuất MP4. [Bằng chứng và giới hạn](qa.md#thử-lịch-vision-và-dịch-xen-kẽ).

### T127 — Rà giao diện và chọn thiết kế

Ảnh QA cũ cho thấy trang xử lý tách hẳn khỏi Project; trang Tập phim lặp lại số nhân vật và xưng hô trên đầu trang, các ô chỉ số và ô chọn video. Thiết kế dùng ảnh 16:9 và chừa một vùng nội dung chính. Giữ màu nhấn ấm của logo trên nền kính xanh tím. Loại hướng màu hồng đậm của mẫu Feature-Rich Showcase do thư viện là màn làm việc và cần ưu tiên ảnh phim. Dùng gradient thay cho blur toàn cửa sổ để giảm tải khi mô hình chạy. Xóa bằng đánh dấu SQLite vì checkpoint, hồ sơ và sản phẩm cần được giữ.

Ảnh bìa nội bộ chuẩn hóa thành JPEG 640×360. Gợi ý lấy hai khung ở mỗi vùng của bốn vùng dọc thời lượng, chấm theo độ rõ và độ sáng phần hình chính để chọn một khung mỗi vùng. Cách này có thể bỏ sót cảnh đáng chọn giữa các mốc. Giới hạn lấy khung theo mốc thay cho quét toàn video để tránh đọc cả tập khi mở hộp thoại. Ảnh dùng một mình trên máy. Hiệu ứng được dừng khi tạm dừng hoặc tắt tùy chọn nền. Mặc định theo thiết lập hiệu ứng Windows. Chưa đo lại chi phí dịch hoặc mức sử dụng GPU của hiệu ứng giao diện.

### Rà tiếp luồng thư viện T127

Ưu tiên tách bản nháp cài đặt khỏi Project đã lưu để job luôn lấy cấu hình đã xác nhận. Giữ điểm quay về khi mở lại Lịch sử. Hiển thị lỗi mở video tại nơi người dùng bấm và gắn tên hỗ trợ đọc màn hình cho nút chỉ có icon. Việc lưu checkpoint của Project đã xóa được xác nhận, còn luồng khôi phục hoặc nội dung cảnh báo cần chốt khi sửa. Các số đo và trường hợp tái hiện nằm trong [QA](qa.md#rà-lại-t127-ngày-2026-12-21).

### T128 — Tách bản nháp và bổ sung đường kiểm thử nhanh

Chỉ đổi Project đang dùng sau xác nhận của worker và khóa nút bắt đầu trong lúc chờ lưu. Loại cách sửa trực tiếp đối tượng được dùng để khởi tạo job. Giữ điểm quay về cho Lịch sử, báo lỗi tệp thiếu tại Tập phim và đưa nhãn nút icon vào AccessKit. Khi mở hộp xóa, đọc số job chưa hoàn tất từ SQLite trước khi cho xác nhận. Giữ nguyên cách xóa logic và dữ liệu xử lý. Kiểm thử hai lớp gồm Rust không cửa sổ và Windows UI Automation trên dữ liệu thử. Chụp ảnh tách khỏi chế độ xác minh nhanh. Chưa đo lại pipeline. [Bằng chứng](qa.md#t128--sửa-luồng-cài-đặt-lịch-sử-phát-và-xóa-project).

### Rà độc lập sau T128

`independent_verifier` toàn cục rà hai commit GUI và ưu tiên bảo vệ bản nháp Film Bible trước khi chuyển Project, phục hồi đường vào cho job lẻ cũ và ràng buộc lỗi bắt đầu/đổi giọng với đúng job. Kiểm lại trên fixture cũng xác nhận tùy chọn phụ đề bị mang sang Project tiếp theo và bộ kiểm thử nhập liệu qua tiêu điểm chưa ổn định. Hướng thử tiếp là worker giả cho lỗi và lưu chậm, fixture v4/khôi phục checkpoint, và kiểm bằng ID thay cho chỉ nhận tiêu đề trang. Chưa đo lại thời gian pipeline, số request hoặc chất lượng dịch. [Biên bản QA](qa.md#rà-độc-lập-toàn-bộ-gui-sau-t128).

### Sửa lỗi GUI sau T128

Triển khai trên mốc `723c4c3` và giữ nguyên các thay đổi ngoài phạm vi đang có trong worktree (`backend/*`, `src/media*`, `src/publish.rs`, `src/bin/qa.rs`, `marketing/*`, hunk `recover_mixed_export` có sẵn):

- **Bản nháp Film Bible**: mọi thao tác rời Project (`Thư viện`, `Project mới… → Tạo & Mở`, `OpenProject`) đều đi qua hàng chờ `PendingProjectTransition`, chỉ thực thi sau khi `Event::ProjectBibleSaved` trả `Ok(())` cho đúng `(project_id, revision)` và không có sửa mới; khi lưu lỗi thì khôi phục `revision` cũ, giữ bản nháp và hiển thị nút `Thử lưu lại` / `Hủy chuyển`.
- **Job lẻ cũ**: thêm `Store::adopt_legacy_jobs()` chạy lặp lại an toàn ngay sau `import_checkpoints()` trong `Runtime::discover()` để gắn mọi job `project_id IS NULL` vào Project `legacy` (giữ nguyên ID, checkpoint, nguồn/đầu ra và lịch sử; không tự mở lại Project `legacy` đã xóa nếu không có job mồ côi mới). Dùng `COALESCE(excluded.project_id, jobs.project_id)` trong `write_job` để nhập lại checkpoint cũ không xóa liên kết Project.
- **Lỗi đổi giọng và tùy chọn phụ đề**: kiểm `project_is_visible` và gọi `start_with_voice` trước khi đổi `active_project`; thêm `Event::StartError { job_id, error }` và `PendingRun` để xóa snapshot cũ của tập B, vô hiệu hóa `Tiếp tục` và đưa người dùng về đúng trang gọi (`History`/`Result`). Đặt lại `burn_subtitles = true` mỗi khi chọn MP4 mới, đổi Project hoặc rời Project; giữ nguyên giá trị đã lưu của job khi `Resume`/`Revoice`.
- **Kiểm cloud một lượt có thể hủy**: thêm `Runtime::start_prechecked()` và chạy `run_start_preflight()` trên luồng riêng với cờ hủy `AtomicBool` để `Request::Pause` hủy được ngay khi đang kiểm cloud; phát `Event::Snapshot(Ready)` ngay sau khi tạo job để `active_project_jobs` và `last_start` giữ đúng ID nếu bước sau lỗi.
- **Các mép còn lại**: gắn `ShellOrigin` cho `Event::ShellError`; chặn `--open-project`, `Resume`, `Revoice` trên Project đã xóa trong khi Lịch sử vẫn phát/mở thư mục được; đọc lại `system_animations()` theo thời gian thực (mỗi 2 giây và khi lấy lại tiêu điểm) với `animate_override` cho phiên hiện tại.
- **Kiểm thử UI Automation**: bổ sung `-Exact` (cắt khoảng trắng biểu tượng), `Get-ElementValue`, `Format-UiaDiagnostics` và `Set-EditText` có thử lại trong `qa/screenshots-lib.ps1`; mở rộng `qa/screenshots-project-regression.ps1` kiểm bản nháp Bible khi tạo Project mới, lọc tìm kiếm thư viện, chặn `--open-project` đã xóa và khôi phục job lẻ checkpoint-only hai lần không trùng lặp.

Chưa đo lại chất lượng dịch, chi phí API hay hiệu suất GPU trong lượt sửa GUI này.

### Hậu kiểm tập 797–826

- Câu nguồn sau giả thiết ở 23:01 bị ASR đặt dấu chấm. Lượt thử V40 đọc cảnh và vẫn dịch như lời khẳng định. V41 yêu cầu đọc lại khi lượt trước đưa giả thiết, câu kế hỏi tính khả thi bằng một vế ngắn và người đối thoại đổi lượt rồi khuyên không nên thử. Với câu có dấu hỏi rõ, tín hiệu ngữ pháp phải xác nhận trước khi gửi lại vì dấu câu ASR có thể đặt sai. Lượt V41 trên 11 câu mất 10,78 giây và trả câu hỏi. Giữ mặc định mức suy nghĩ và cách chia lô.
- Chuẩn hóa cách tự xưng của nhân vật nam khi đối thoại với anh/chị trong Film Bible và cả lời nhắc dịch trên Bible đã lưu. Không thay biệt danh vừa được nhân vật nói rõ thành tên chính. V40 phục hồi đúng hai ca này trên hai đoạn 5 và 4 câu, mất 27,12 và 20,27 giây. Dùng cách phủ định tiếng Việt “làm gì có” trong hậu kiểm.
- Hai hệ ASR đọc “二十三十” ở 18:17. Chữ gắn trên hình lại ghi “二千零三十”. Hai tiếng rao trước đó có hai giá 20 và 30, nên lấy lời nói làm căn cứ cho bản xuất ở duy nhất ca đã đối chứng này, giữ chữ ảnh gốc trong hồ sơ QA. Ở 19:18 và 19:22, chữ “龙行石” và các lần sau “龙晶石” chỉ cùng vật phẩm tự luyện dùng để mua bí kíp trong một cuộc đối thoại. Dùng Long Tinh Thạch xuyên suốt bản xuất. Giữ nguyên hồ sơ Project và đưa lựa chọn đã đối chiếu vào job xuất qua luồng xác nhận T112.
- Dùng lại mốc thoại và stem của job đã chạy. Xuất riêng bằng Hải Đăng, phụ đề Việt dính hình. Kiểm định dạng, SHA-256 bản cũ, giải mã và các câu sửa. Chưa đo lại tỷ lệ lỗi trên lượt dịch cloud toàn tập hoặc nghe liên tục toàn bản lồng tiếng. [Bằng chứng QA](qa.md#hậu-kiểm-và-xuất-lại-linh-hồ-tiên-duyên-tập-797826).

## Ảnh bàn tay cầm bút cho video kỹ thuật (2026-12-22)

Dùng ImageGen tạo ảnh bàn tay phải cầm bút xanh đen. Bỏ bản đầu vì khớp ngón tay cao hơn ngòi bút và có thể che nét vẽ phía trên. Bản thứ hai đặt bút dốc về góc trên trái và toàn bộ bàn tay về phía dưới phải. Giữ độ phân giải gốc 1536 × 1024, loại nhiễu alpha ngoài viền và chọn pixel có độ đục lớn nhất trên hàng đầu tiên của ngòi làm tọa độ neo. Bằng chứng ở mục cùng tên trong `qa.md`.

## T131 — Cách nhận diện chậm bất thường

Không suy ra ranh giới bước bằng stdout cách 500 ms vì có thể bỏ sót Preview, gán Voice thành Translate và phát hiện chậm sau khi GPU đã chạy bước sau. Dùng thời gian tường từng lần gọi Runtime. Dùng tệp SHA-256 và trạng thái cache để tránh suy diễn từ lượt khác tải. Không chạy lại phương án tăng batch ASR đã loại ở T130. Mốc 125% và tăng trên 5 s là quy ước cảnh báo bảo thủ cho một máy và ít lượt đo, chưa đủ dữ liệu để tuyên bố khoảng tin cậy. Dịch dùng Project với Bible, 4 luồng, khác T129 2 luồng không Project nên chỉ dùng mốc cũ để phát hiện cần điều tra. Không đổi cài đặt cá nhân. Số liệu và các lượt dừng xem [QA](qa.md#t131--đo-hiệu-năng-qa).

T131 đã bác việc so hash toàn bộ tệp OCR vì lẫn elapsed_ms. Hai lần đo có 295 cue giống nhau nhưng OCR mất 61,047 và 57,406 s. Giữ mọi trường khác, gồm độ tin cậy và tọa độ. Không dùng cpu_percent độc lập từ hai luồng vì cách này tính chồng phần thời gian CPU. Bộ đo cuối lấy bộ đếm cộng dồn ở từng mốc. Mốc cá nhân phải lấy từ lượt đã đạt với cùng thiết lập, tải và cache. Kiểm tải dịch theo số luồng và model, kiểm số dòng đầu vào cho Voice và Export. Không thay đổi thuật toán nhận dạng hay dịch trong T131.

### T131 — Giữ chiều nghĩa khi nói về việc kiểm tra

V43 nhắc model xác định chủ thể không chịu được sự kiểm tra. Khi câu nguồn khẳng định 经不起, 经不住 hoặc dạng có 禁 đi với động tác kiểm tra mà bản dịch bảo hành động kiểm tra khó thực hiện, dùng đường kiểm mức chắc chắn hiện có để gửi lại cả câu và chặn sau hai lượt sửa thất bại. Loại câu hỏi và phủ định kép. Không ép một cách diễn đạt tiếng Việt cụ thể. Không đổi cách đọc tên series do không có căn cứ thay tên đã duyệt.

V44 bổ sung kiểm vai khi tự nhận là người giả mạo. Lượt soát có thể làm sai bản nháp ở câu ngắn cần chia lại theo thời lượng. Không giữ nguyên bản nháp một cách máy móc vì có thể thiếu vế điều kiện trên thẻ trước. Loại đề xuất đảo vai, gửi lại để dịch và chặn nếu vẫn còn. Mốc hiệu năng cho lượt 6 lấy từ 6 bước hoàn tất của lượt 5 sau kiểm độc lập. Chỉ sử dụng thời gian, tải, cache và hash OCR/ASR đã xác nhận. Lời Việt ở lượt 5 bị loại, không dùng làm chuẩn nội dung.

T131 chốt kết quả [lượt 6](qa.md#lượt-6-v44-trên-linh-hồ-tiên-duyên---qa) 430,668 s so với 448,088 s cùng Project. Không có bước vượt ngưỡng. Mức GPU trung bình 89,1% ở Separate, 0,7% ở Translate. Chưa kết luận tác động riêng của prompt hay tối ưu ASR từ hai lượt. Rà độc lập bổ sung chặn sở hữu “kẻ mạo danh này của…” khi nguồn là lời tự nhận. Đối chiếu lại 109.089 dòng, 6 lỗi lịch sử, không thay đổi câu hiện tại. Không chạy lượt GPU mới cho phần bổ sung chỉ áp dụng biến thể cũ. Chi tiết so cache, giới hạn và số chưa đo trong QA.

### T132 — Tách thời gian CLI và tận dụng lúc chờ Bible

A1 đo 19,518 giây chuẩn bị Bible, sau đó 18,836 giây cắt ảnh. Cắt ảnh chỉ phụ thuộc video và mốc câu. Cho một tác vụ cắt ảnh chạy trong khi chuẩn bị Bible, không thay model, số phiên, prompt, review hay thời điểm Vision nhận Bible hoàn chỉnh. B1 chồng 17,500 giây, B3 chồng 18,405 giây. Không tăng số phiên để giảm hàng đợi. Tổng thời gian chờ của 15 yêu cầu Vision A1 gần 291 giây nhưng gộp theo thời gian thực chỉ khoảng 48 giây và gần như luôn có yêu cầu khác hoạt động. Giữ quyết định cũ không bật xen kẽ Vision với dịch. Không dùng tổng giây yêu cầu hoặc số token cache phía dịch vụ làm mốc tốc độ toàn lượt.

B1 và B3 có cùng lỗi vai với Vision mức vừa. Một đại từ gọi người đối diện sau khoảng ngắt dài bị gắn nhãn như câu trước, dù nó nối liền lời phản ứng ngôi thứ nhất của người kia. Đã đối chiếu âm gốc và ba khung hình. Bản v45 chỉ suy luận khi hai phía có nhãn mạnh ngược chiều, giới tính liền sau trùng, sau khoảng trống ít nhất 2 giây và khoảng cách tới câu phản ứng tối đa 200 ms. Dùng cặp xưng hô đối ứng trong Bible, không nâng độ chắc của Vision. Bỏ qua nếu có lời xác nhận của người dùng ở bất kỳ câu nào trong bộ ba. Giữ nguyên ảnh và nhãn Vision thô để hậu kiểm. Không sửa đầu ra cũ. Không dùng tên, mốc phim hay số thứ tự câu để sửa.

T132 đo hai cặp A/B, giảm 39,768 giây ở cặp riêng stage và 8,462 giây ở cặp toàn pipeline. Riêng giao giữa cắt ảnh và Bible đo được 17,500 và 18,451 giây. Trên cùng v45 A2/B4 tổng thực 417,621 và 409,065 giây. Giữ cắt ảnh sớm vì cùng ảnh, cùng số lần review, không phụ thuộc thời gian dịch vụ. Không lấy B3 nhanh nhất vì sai vai. Verifier và hậu kiểm thủ công B4 phát hiện xưng hô không theo quan hệ Project đã khóa. Bổ sung kiểm đại từ trực tiếp sau review khi người nói và người nghe khớp Vision mạnh. Không suy đoán cặp còn thiếu hoặc thay lời người dùng xác nhận.

B5-full mất 414,993 giây, Translate 194,732 giây, giao cắt hình với Bible 19,092 giây. Chậm hơn A2 ở Translate 1,468 giây dù tổng giảm 2,628 giây. Giữ phép tối ưu nhờ khoảng chồng lấp đo trực tiếp lặp lại và không thay đổi nội dung ảnh. Thời gian chờ CLI dao động, nhất là Vision và review, vẫn là giới hạn. Áp dụng đại từ Project khóa sau review có kiểm số nhiều, đại từ ngôi ba, từ đa nghĩa và xác nhận thủ công. B5 đạt sáu câu trước đó lệch Bible. Không khẳng định hoàn hảo mọi cách xưng hô hoặc nghe liên tục 12 phút.


## Graphify cục bộ cho repo Windows

Chọn gói [graphifyy](https://pypi.org/project/graphifyy/0.9.133/) từ Graphify Labs và [CLI AST chính thức](https://github.com/Graphify-Labs/graphify/blob/v0.9.133/README.md). Dùng venv riêng vì máy đã có một bản Graphify dùng chung. Chọn [hook cấu hình Git](https://git-scm.com/docs/git-hook) vì Git 2.56.1 đã hỗ trợ đồng thời hook cấu hình và hook trong `core.hooksPath`. Không dùng `graphify hook install` vì lệnh tích hợp thêm nhiều sự kiện ngoài post-commit. Không chọn scan trực tiếp worktree hoặc semantic extraction vì đầu vào có thay đổi chưa commit, dữ liệu và tài sản ngoài phạm vi. Giới hạn đầu vào bằng danh sách mã Rust/Python được phép và lọc đường dẫn, blob nhị phân, Git LFS và mẫu thông tin xác thực trước khi trình phân tích được đọc dữ liệu.

Lượt tạo graph có 66 tệp, 2.101 node và 5.052 cạnh trong khoảng 8,16 giây. Hai commit có mã trong repo cô lập mất 2,41 và 2,34 giây, tính cả Git và hook. Hai commit tiếp theo kiểm xóa hết mã đủ điều kiện và commit rỗng. Chưa đo overhead qua từng Git client, hiệu năng ứng dụng và GPU nằm ngoài phạm vi.

## T135 — Ứng viên rút ngữ cảnh review và fix AGY

Phần 01 có 3.817 câu và 31.708 ký tự theo các dòng nguồn duy nhất. Lượt Hiện đại qua Translate trong 1.459,159 giây, 324 yêu cầu thành công gồm 176 Vision, 3 Bible, 51 dịch, 51 review, 43 sửa. Review và fix dùng 3.432.744 input mới, 46,25% của 7.422.371 input mới. Hai lượt dừng hồ sơ tiêu tốn thêm 626,683 giây ở Translate. Ưu tiên loại ngữ cảnh lặp của review/fix và xác định hồ sơ bằng nội dung trước khi dịch. Giữ lượt dịch chính đầy đủ vì T068 từng thấy tên trôi khi cắt ngắn ngữ cảnh dịch. Giữ Vision và hậu kiểm đầy đủ. Không tái thử đổi model, cỡ lô nhỏ hoặc lịch Vision đã bị loại. Đo A/B trên duy nhất một đoạn 5 phút cùng nguồn và Film Bible. Không chạy lại toàn Phần 01 để nghiên cứu.

## T136 — Quyết định xử lý Export và nguồn Phần 01

Tái hiện đúng một mẫu bị cắt tại 1:54,000 bằng phép đổi từ giây trở lại 48 kHz. Làm tròn sang mẫu gần nhất và vẫn chặn cứng theo số frame còn lại của video. Ba OCR chớp ở 1:07:04 thiếu bằng chứng thoại, có tốc độ hơn 20 ký tự/giây và cả ba lượt ASR thu hẹp chỉ trả âm đệm. Dùng chốt hẹp cho cụm ít nhất ba cue OCR liền kề, tốc độ cao, thời lượng ngắn, nội dung khác nhau và retry âm đệm; giữ nguyên ASR thô, dấu vết OCR và âm nguồn. Dùng ngữ cảnh cặp thẻ cho đơn vị tử huyệt và câu suy đoán, không ép sang phủ định đơn.

Lượt AAC đầu của nguồn này đo −0,5 dBTP, lượt hiệu chỉnh dùng limiter 0,70666 và đạt −2,0 dBTP. Thử dùng cùng hệ số hiệu chỉnh làm lề ngay lượt đầu khi peak trộn sau gain dự báo từ +6 dB trở lên, vẫn giữ toàn bộ QC, chuẩn loudness và quyền mã hóa lại. Mức +6 dB là ngưỡng thử có tính bảo thủ cho mix nóng, chưa suy từ một nguồn rằng tổng thể luôn nhanh hơn. Loại nới peak, bỏ QC và nới ngưỡng thời gian. Kết quả chạy lại sẽ ghi ở QA T136.

## Item 15 — Nhận diện thẻ chớp lặp và thử Hybrid cô lập

Chỉ loại thẻ OCR lẻ khi nó khớp nội dung của một thẻ thuộc cụm chớp đã bị loại, đồng thời bản thân nó ngắn, dài về chữ, không có ASR khớp và retry chỉ là âm đệm. Giữ thẻ có lời khớp. Quy tắc cha–con nhận thêm hai biệt danh kế nhau nếu cả hai cùng chỉ một người trong Bible, và dạng tên người con đứng đầu thẻ trước. Không mở mẫu cho chức danh mơ hồ hay biệt danh chưa được xác định.

Dùng kết quả đường găng request đã ghi để tránh lặp lấy một lượt nhanh. Prompt cold giống nhau vẫn tăng từ 19,547 lên 32,734 giây, còn response sau first_step tăng 13,488 giây. Hai lượt dùng lại policy đều trượt ngưỡng dù giảm token. Thử Hybrid theo cảnh với app tra Bible, phiên giữ ngữ cảnh, kiểm tra cục bộ và review có chọn điểm. CLI sandbox chỉ mô tả hạn chế lệnh terminal; giữ workspace rỗng trong lúc gọi AGY, chỉ truyền dữ liệu đã chọn và kiểm loại step. Cách này chưa chứng minh quyền đọc tệp bị giới hạn. Không bật prototype mặc định, không gộp lợi ích Vision chưa đo. [Bằng chứng](qa.md#item-15--rà-tuần-tự-và-thử-hybrid).

Lượt rà tuần tự còn phát hiện hai dạng OCR trùng ngoài cụm chớp. Dạng thẻ hậu tố ngắn và thẻ mở rộng trích đúng một đoạn ASR giữ chữ được ASR xác nhận, hợp thời điểm trong giới hạn và không thêm chủ thể từ phần mở rộng chưa xác nhận. Dạng thẻ sớm lặp hai thẻ liên tiếp chỉ hủy khi cả hai phần sau có xác nhận âm, câu ghép trùng chính xác và lượt retry của chính thẻ sớm trả chữ khác. Phản hồi trống hoặc chỉ dấu câu không phải bằng chứng. Điều này giữ câu có lời nếu cùng chữ thực sự được nói hai lần. Phần 01 xác nhận bằng hai nguồn Whisper cục bộ, không nhận dạng lại toàn phim. Chưa đo tác động lên tốc độ ASR toàn phim, chỉ kiểm phạm vi và thời gian replay.

## Hybrid Vision trên clip Shipper đã khóa

Thử lọc khung gần trùng trong năm cue và gắn nhóm cảnh từ sai khác ảnh hoặc khoảng trống, dùng lại đại diện trong cùng nhóm và giữ ảnh tham chiếu. Giữ cùng luồng gói hiện hành để tránh gán giảm token cho thay đổi số phiên. A/B thật giảm 13,71% phần ảnh nhưng tăng 1,44% tổng CLI, thời gian tường có tiền xử lý chênh 0,188 giây. Chấm mù phát hiện ứng viên đảo hai lượt 21–22 dù sửa đúng cảnh 49–53. Không triển khai. Tín hiệu xung đột giới tính có độ tin cậy cao từ ASR có thể mở lượt kiểm lại, chưa được chứng minh bằng live Vision; không thay tên tự động vì cảnh phản ứng và ASR mẩu ngắn còn bất định. Không chạy lặp để chọn lượt thuận lợi. [Kết quả](qa.md#hybrid-vision-ab-cô-lập-trên-155-cue).

## Thử đối chiếu chuyển động miệng, cảnh và cụm giọng ở clip Shipper

Giữ bằng chứng cục bộ theo cue và chỉ gửi AGY ảnh, văn bản cùng tín hiệu tóm tắt ẩn danh. YuNet thay detector Haar do OpenCV hiện tại thiếu hàm. Song song hai nhánh CPU cho đầu ra giống hệt. Đóng nhóm ảnh theo chuẩn AGY giảm tổng CLI 28,23% so Full nhưng lượt live bỏ sót nhãn người nói có căn cứ ở 74–75. Không áp dụng biến thể nào. Giữ kiểm coverage thật và cue đã được phục hồi bằng chứng là cổng nhận xét, chưa suy riêng tác động từng tín hiệu. [Kết quả](qa.md#ab-tín-hiệu-âm-thanh-và-hình-ảnh-cục-bộ).

## Phục hồi cue thiếu bằng ảnh riêng từ checkpoint AV

Nhánh bổ sung có ngân sách một request và tối đa tám cue, tự sắp ưu tiên thiếu người nói, mâu thuẫn bằng chứng và độ chắc thấp. Hai người nói được phục hồi ở nguồn thử và phép gộp bảo thủ offline cho đầu ra giống hệt live. Tổng 140.889 CLI sau bổ sung thấp hơn Full nhưng tường tối thiểu 72,602 giây vượt cổng 65,606. Dừng ở kết quả đã đo. Chưa đo phương án thay lượt review bảng cũ bằng ảnh riêng ngay từ lần đầu. [Bằng chứng](qa.md#phục-hồi-cue-thiếu-bằng-ảnh-riêng).

## Goal, Skills và Swarm trong phiên AGY cô lập

Probe stream-json xác nhận marker Goal và một skill chỉ có trong fixture. B đo thật chọn ba cảnh bằng model nhưng app vẫn chọn packet, chạy lịch và kiểm ngưỡng. B có bốn phiên và nhiều input đầu phiên hơn A dù tổng ký tự prompt ít hơn. Không chọn làm mặc định vì tăng token và chưa vượt trội khi chấm mù. Xây cổng không xuất nếu còn lỗi hay chạm giới hạn. Lần đo lại cho thấy sửa một cue riêng có thể làm rơi tên ở một câu trải hai cue, nên giữ nhóm câu và chặn mất thuật ngữ đã xác nhận.

Thử object, mảng schema và TSV escape cùng dữ liệu. Mảng giảm 30,44% và TSV có schema giảm 38,50% byte ở packet nguồn. Không quy đổi bytes thành token. Swarm native thật chạy hai worker song song, không chốt trong giới hạn và thiếu usage toàn cây. Hai phiên do app điều phối và một phiên gọn có cùng định dạng để đối chiếu. Chưa đo lặp, chưa thử workflow cần duyệt script, chưa đo live các guard sau cùng, chưa đủ điều kiện thay mặc định. [QA và số đo](qa.md#agy-goal-định-dạng-gọn-và-swarm-trên-shipper).

## Phạm vi dọn dữ liệu tạm Project Shipper ngày 2026-12-25

Dọn theo danh sách tệp của Project `proj-1798161411813012800-34728`. Chọn bốn tệp bytecode có mã nguồn Python tương ứng và ba WAV PCM cùng SHA-256, trích được từ clip 5 phút còn đúng SHA-256 đã khóa. Giữ hai stem trên D:, clip 5 phút và bốn bản xuất lưu trong hồ sơ vì tất cả đường dẫn nguồn và bản xuất chính ghi trong manifest đã vắng trước khi kiểm kê. Giữ các WAV giọng trong hồ sơ có hardlink giữa những lần sửa, cũng như ảnh và mẫu dùng làm bằng chứng. Phạm vi và số đo ở [QA](qa.md#dọn-dữ-liệu-tạm-project-shipper) và [checklist](checklists/shipper-cleanup.md).
## Quyết định QA Phần 01 Mang Siêu Thị Về Cổ Đại Xưng Bá

Chọn profile xuyên không theo thiết lập riêng của Project. So A/B/C trên cùng 27.326 khung đầu, dừng ở 00:15:10,867 giữa hai lượt thoại. Mốc dự kiến tiếp theo 00:30:05,700 và 00:44:59,900. Mốc cắt dựa trên chuyển cảnh, khoảng nghỉ âm và chữ hiện trên hình. Loại điểm 00:15:03,633 vì phụ đề cùng một câu xuất hiện ở hai phía. Khóa một Bible chữ chung để loại biến thiên do dựng Bible lặp. Tách usage Vision khỏi các lượt dịch và rà TSV, ghi lần rà sửa cùng phiên dịch. Chưa đo so sánh A/B/C.

A đầu rà đủ cấu trúc nhưng giữ một lỗi đảo vai đã xác nhận ở cue 241. Chọn bổ sung kiểm tra chung cho lượt nói bị ngắt, dựa trên ba nhãn tin cậy và hình dạng thoại. Giữ A nguyên vẹn và tái dùng Vision đã khóa cho lượt đo lại thoại để cô lập thay đổi. Không dùng kết quả của A làm đầu vào B. [QA](qa.md#qa-phần-01-mang-siêu-thị-về-cổ-đại-xưng-bá).

B đầu rơi về việc gửi ảnh cho cả 337 cue khi phép suy vai tại chỗ không đủ căn cứ. Giữ lần thử để đối chiếu, bỏ nhánh gửi hết. Lượt đo lại giới hạn bốn cue ảnh mỗi 16 cue, ưu tiên cụm mặt có mẫu lặp, đổi cảnh hay giọng và lượt chen ngắn. Cho phép AGY xin ảnh bổ sung theo ID đã gửi. Chỉ lan vai người nghe khi hai mốc độc lập cùng cảnh, cụm mặt, giọng và cặp vai. Cô lập lượt sửa bằng cách dùng lại ảnh, dấu vết và vector cục bộ. Không đọc nhãn AGY cũ khi đo lại B. C bỏ hẳn trường gợi ý vai trong gói đầu vào, giữ OCR, ASR và Bible chữ.

Trong C, người vừa nghe một câu hỏi có thể nhắc lại câu ấy để hỏi người thứ ba. Bản nháp và rà ban đầu gán câu đáp ngôi một cho người chuyển câu hỏi. Thêm tín hiệu rà cô lập cho cặp câu hỏi lặp theo chữ, xuất hiện liền nhau, có đổi vai ở câu chuyển và câu đáp ngôi một bị gán trở lại cùng người. Rà cả lượt đáp và cue kề nhau, cho phép giữ vai chưa biết và lời Việt trung tính khi chữ không đủ căn cứ. Không tự gán tên người thứ ba bằng quy tắc và không đưa hình vào C.

Lượt rà tập trung một cue chỉ bỏ được gán sai tại cue đầu. Mở lại phạm vi bằng điều kiện liền thời gian, cùng người nói trong nháp và chưa hết câu, rồi yêu cầu rà cả lượt đáp. Lượt đo lại sửa đủ hai cue. Giữ bảng mù ban đầu để so A/B/C. Với A, thêm rà nguồn về đơn vị, thời lượng và thành ngữ theo bối cảnh. Kiểm lần đầu sửa ba trong bốn lỗi vừa. Kiểm lại thành ngữ dựa trên lý do được nhân vật nhắc lại trong cùng cảnh sửa lỗi còn lại. Bản ứng viên A dùng các sửa đã rà từ hai lượt và giữ nguyên vai, chữ nguồn và timecode. B, C giữ làm đối chứng, không thay mặc định của ứng dụng.

Chọn A Full Vision cho các đoạn kế bằng kết quả chấm mù và hậu kiểm. A có 22/322 cue có lỗi trong số đủ căn cứ trước sửa bốn lỗi vừa. B có 74/324 cue có lỗi và chuẩn bị cục bộ khiến thời gian pha Vision cộng dồn tăng. C nhanh hơn nhưng có một lượt đáp bị đảo vai ở hai cue. Nạp bản A đã hậu kiểm vào đúng job Project bằng cổng kiểm liên tục của CLI QA. Đồng bộ Bible đã khóa bằng cơ chế lưu revision và snapshot có sẵn, dùng đuôi TSV đã duyệt và giữ mỗi cue ở đúng job của nó.

Vision đoạn hai chậm ở bước seek từng ảnh. Thử một lượt giải mã với danh sách chỉ số khung theo đúng mốc seek cũ trên clip 30 fps. Nhóm biểu thức vì biến thể cộng phẳng vượt độ sâu bộ lọc. 415 JPEG trùng SHA-256 từng ảnh. Giảm chuẩn bị từ 94,141 còn 37,721 giây. Giữ cache nhãn Vision nguyên và không gọi AGY lần nữa. Chọn cờ QA tường minh cho lượt Full Vision mới trên clip có tốc độ khung hình cố định, giữ mặc định app và không suy rộng mức giảm sang clip chưa đo.

Đoạn hai có lỗi nhãn trong lượt mời cơm dù lời Việt giữ được ngôi. Bản nháp đổi người nói giữa hai thẻ khít nhau dù ba ảnh liên tiếp cùng nhãn tin cậy và thẻ đầu của câu ngôi một khớp giới tính cue dẫn. Cổng hậu kiểm yêu cầu trả lại các cue xung đột cùng người nói đã đối chiếu. Giữ kiểm tra sau khi ghép kết quả rà. Với cụm chỉ người gắn địa điểm ở cue 75, giữ cả cụm như một đối tượng và tránh gán giới tính khi OCR/ASR không đủ rõ. Các điều chỉnh nằm trong workflow TSV thử nghiệm.

Đoạn ba ASR vượt cổng dù đầu vào có ít đoạn VAD và ít tiếng hơn đoạn hai. Giữ kết quả batch 16 đã khóa. Loại batch 8 và batch 12 vì không vượt cổng tốc độ và thay SHA. Xác định lô 512 bước vì một chu kỳ token lặp kéo dài. Hạ trần toàn lô dùng để chẩn đoán, dễ ảnh hưởng câu dài hợp lệ. Guard QA theo dõi đuôi 64 token, chỉ xét sau 128 bước và dừng riêng từng hàng lặp. Kiểm lại trên cùng đầu vào cho hai SHA khớp, 40,729 giây. Giữ mặc định app, chưa suy rộng tác động sang nguồn chưa đo.

D thử chọn ảnh sau khi dịch và rà chữ độc lập, để ca khó theo nguồn quyết định ảnh nào cần đọc. Khóa cả cờ gốc lẫn vùng ảnh mở rộng trước Vision để có thể kiểm độ phủ riêng. Dùng lại ba bản đối chứng đã lưu cho chấm mù, giữ lịch sử phép đo và lựa chọn mặc định.

D lượt đầu vượt cổng ở rà liên tục, 107,012 giây so với 105 giây. Giữ kết quả các pha đã qua cổng. Lượt sửa dùng sáu cửa sổ tối đa 60 cue, vẫn giữ bốn cue kề mỗi mép, cùng chữ nguồn và nháp sau sửa ảnh. Gửi nhãn, cặp vai và độ chắc ở dạng TSV gọn, dùng chỉ dẫn ngắn tập trung mạch thoại. Đo lại trên cùng mốc 105 giây. Không gọi lại Vision hoặc dịch nháp.

E thử quyền tự quyết trong một lượt agent AGY với công cụ đọc/ghi giới hạn, khác với lịch prompt theo lô của A/D. Chọn stream-json vì có thể đo sự kiện và giữ kết quả từng thao tác. Tách thư mục agent khỏi repo để không nạp đối chứng theo đường workspace. Cấm shell và web thay vì dùng chế độ tự duyệt mọi quyền. Chưa kết luận mức độ hỗ trợ skill, ảnh hay usage nội bộ trước khi có log.

Lượt E duyệt shell giữ cổng tiền kiểm. Tài liệu Antigravity mô tả Windows cho đọc các đường dẫn ngoài hồ sơ người dùng và cho ghi vùng tạm hoặc cache mặc định. Thử WSL bubblewrap với dữ liệu giả thành công ở ranh giới hệ điều hành, nhưng không có AGY trong Ubuntu để xác minh đúng đường chạy dự kiến. Docker engine chưa chạy. Chọn dừng trước quota thay vì coi cwd hay cờ sandbox đủ chứng minh cách ly.

**E Windows ngày 25/12.** Tuan cho phép tự duyệt theo phiên để loại cả deny lệnh và điều kiện dừng khi dùng shell đã chặn lượt trước. Không đổi quyền mặc định. Giữ nguyên nguồn và giới hạn một mục tiêu. Kết quả 337/337 dòng hợp lệ trong 151,355 giây agent, 104.917 token CLI. Tái dùng A 278,006 giây tổng pha, 372.390 token CLI và điểm đã khóa. Không đo lại A hoặc các phương án khác. Phạm vi thời gian khác nhau do E dùng lại ảnh. [Bằng chứng](qa.md#e-windows-tự-duyệt-theo-phiên).
Chấm độc lập E có thêm 13 cue đạt và giảm 7 cue chưa đủ nguồn so với A khóa. Còn 3 lỗi vừa và 13 nhẹ. Chưa nghe trực tiếp và độ phủ bằng chứng khác nhau nên chưa kết luận ưu thế cho phim khác hay thay đổi sản xuất.

## Bảng chuẩn Codex

Ngày 25/12/2026 quyết định khóa đáp án trước khi người lập chuẩn xem ứng viên. Các bảng cũ ghép phán quyết với đầu ra, nên không dùng điểm, lời dịch, đa số hoặc nhãn ứng viên làm chuẩn. Chọn khóa riêng theo phạm vi, SHA-256 và biên nhận phát từng ứng viên, bỏ trình tạo gói nhiều đối chứng của compact_trial_report. Giữ công cụ thống kê. Không dùng lại ảnh, không chạy lại đối chứng. Chuẩn hồi cứu đoạn đã chấm chỉ là bản dựng từ chữ, có chỉ rõ vai lấy từ ghi chép nguồn cùng lượt chấm. Không thể chứng nhận độc lập trước A–E. [Độ phủ và chi phí](qa.md#bảng-chuẩn-codex).

Sau rà độc lập, giữ nhãn retrospective trong từng dòng gói để verifier biết giới hạn của chuẩn và từ chối dùng ký hiệu trống thay bằng chứng cho khẳng định chắc chắn. Hai fixture liên quan đạt, không mở lại điểm cũ.

**E Low chấm chữ hồi cứu.** Giữ chặn xuất do 5 cue nặng ở hai cụm gán sai vai. Trên 241 ID cùng có kết luận và bỏ partial, Low đạt 224 so với 231 Medium. Số đo đã khóa cho thấy Low giảm 57,2% thời gian agent (64,734 so với 151,355 giây), 53,0% tổng (77,223 so với 164,311 giây) và 41,1% token CLI (61.829 so với 104.917). Chưa chọn Low thay Medium vì lỗi vai. Một lượt mỗi preset, chấm chữ hồi cứu khác cách chấm cũ có ảnh. [QA](qa.md#e-low-chấm-chữ-hồi-cứu-ngày-2512).

**Ngoại lệ Medium cùng chuẩn chữ.** Chỉ chấm lại Medium để bỏ khác biệt về nguồn chứng cứ của so sánh trước. Trong 242 cue đủ trường, Medium đạt 239 (98,76%), Low 224 (92,56%). Giữ kết luận chưa chọn Low thay Medium. Low tiết kiệm 57,2% thời gian agent và 41,1% token CLI theo số đo cũ nhưng có 5 cue nặng, gồm 2 partial. Một mẫu hồi cứu và hai verifier khác nhau chưa cho phép suy rộng. [QA](qa.md#e-medium-và-low-cùng-chuẩn-chữ-hồi-cứu).

## Đọc hướng dẫn theo việc

Theo yêu cầu Tuan, dùng AGENTS.md làm đầu mối, Claude nhập trực tiếp. Giữ quy trình trong .specify/memory/workflow.md và mẫu .specify/templates/handoff.md. Tra mục theo ID và chủ đề để tránh bắt đọc cả lịch sử hoặc nhân đôi quy tắc. Giữ nguyên quyết định cũ, không coi ngoại lệ từng phiên là quyền chạy lại. So sánh lượng đọc trong [QA](qa.md#đọc-hướng-dẫn-theo-việc).

**Low rà vai ngày 26/12.** Thử bổ sung kiểm vai phụ, độc thoại, lượt đáp và ảnh hai phía trong skill riêng để xử lý lỗi gán vai. Giữ nguyên watcher Low cũ. Phiên dừng sau 48,453 giây agent do ghi scratch ngoài out. Phục hồi tĩnh đủ 337 dòng nháp, không coi là bản đã tự rà. Không chạy lại, không đo lại đối chứng, không kết luận đã sửa lỗi. [QA](qa.md#e-low-bổ-sung-rà-vai-ngày-2612).

## Quyền E Windows ngày 26/12

Get-ChildItem từng bị chặn theo loại lệnh, write_file scratch bị chặn theo đường dẫn dù launcher Low đã mở shell. Theo Tuan, thay cả hai giới hạn và chỉ dẫn cũ bằng quyền phiên như lượt Windows đã thử, không dùng cấu hình toàn máy. Cùng tài khoản không tạo ranh giới bảo mật. Không chạy lại đối chứng hay đánh giá chất lượng dịch.

### Kiểm quyền phiên E ngoại tuyến 26/12

Graphify khớp d1ae8e0. query và affected check_tool_scope không có nút đúng vì runner chưa theo dõi. Đối chiếu Git và đọc qa/autonomous_project_trial.py, test và launch.py Low lưu trong hồ sơ. Giữ nguyên các lượt cũ. Đã bỏ check_tool_scope và cấu hình chặn công cụ khỏi runner E. Không kiểm cách ly OS, chạy AGY, script, media hay chấm.

[Đo 4 test giả](../../work/e-session-check/1798240651986419500-2b0cc0391357/summary.json) đạt. Pha công cụ 0,270 giây gồm nạp module, chốt dừng 0,075, hợp đồng TSV 0,022. Tổng 1,185 giây gồm đo, CPU/GPU trung bình 9,85%/7%, RAM/VRAM đỉnh 11,91 GiB/1.164 MiB, đọc/ghi 230.400/1.273.856 byte. Get-ChildItem, write_file scratch, tệp ngoài workspace, MCP và web đi qua. Đếm đúng bốn thao tác với chỉ số đầu bằng 0, dừng lần năm, quá giờ, STOP và lệch phiên. Sau khi bổ sung kiểm STOP ngay lúc nhận event, [kiểm lại phần watcher](../../work/e-session-check/1798240668967762100-3dd5eaba4928/summary.json) đạt 3 test gồm dừng giữa phiên, tổng 0,847 giây. Hai hồ sơ giữ số đo phần cứng từng pha và tổng, không có baseline cùng tải trước lần đầu.

**Low rà vai sau sửa quyền Windows 26/12.** Lượt trước dừng vì watcher chặn scratch. Tuan duyệt chạy sạch sau sửa. Giữ hướng dẫn rà vai, không dùng lại nháp. Trên 242 cue đủ trường, đạt 225 so với 224 Low cũ và 239 Medium. Không chọn thay Medium vì phát sinh lỗi nặng 88, còn 245–247. Tổng 70,219 giây, 66.678 token CLI. Không đo lại đối chứng, không kết luận nhân quả từ một lượt. [QA](qa.md#e-low-rà-vai-với-runner-windows-đã-sửa-2612).

**Medium biên tập Low ngày 26/12.** Kiểm liệu dùng nháp có giảm tải so với dịch trực tiếp. Không chọn ghép hai lượt. Chỉ 8 dòng thực đổi, sửa 208–210 nhưng còn 5 cue nặng. Riêng biên tập 139,138 giây và 125.080 token CLI. Cộng Low gốc thành 216,361 giây và 186.909 token, cao hơn Medium trực tiếp 31,68% và 78,15%. Hai phiên lặp chuẩn bị, đọc nguồn và kiểm đầu ra. Không đo lại đối chứng hay pipeline dùng chung cache. [QA](qa.md#medium-biên-tập-nháp-low-gốc-ngày-2612).

**E Medium trực tiếp đoạn 02.** Tuan chọn thử Medium độc lập sau khi ghép Low và Medium không giảm chi phí và còn lỗi vai. Dùng lại nguồn khóa và ảnh giữa cue, thay ngữ cảnh nối bằng tám cue E Medium đoạn 01. Một phiên 144,383 giây agent, tổng 159,822 giây, 185.095 token CLI. Có 305 đạt, 18 nhẹ, 6 vừa, 4 nặng và 82 thiếu nguồn. Không chọn giao vì lỗi ngôi chú cháu và gán nhầm người đáp. Không đo lại các lượt cũ. [QA](qa.md#e-medium-trực-tiếp-đoạn-02-ngày-2612).

Ngày 26/12, chủ duyệt ngoại lệ sửa riêng bốn cue ở autonomous-e-medium-02-fix4 bằng chữ. Giữ người nghe chưa rõ ở 349–351 để tránh áp đặt hình thức đối đáp. Chỉ sửa đầu ra, chưa xử lý nguyên nhân ở app. Số đo và giới hạn trong [QA](qa.md#bản-sửa-riêng-bốn-câu-đoạn-02-ngày-2612).

## Rà lượt thoại ngày 26/12

Log E đoạn 02 bước 29 đã đọc ảnh ghép 331–364. Bước 32 tạo script, 35 chạy, 37 sửa, 40 chạy lại. Hợp đồng TSV chỉ chứng minh cấu trúc. App kiểm xưng hô chủ yếu ta/tôi và có thể bỏ sửa chỉ đổi nhãn khi thiếu bằng chứng giọng, hình hoặc mâu thuẫn tên. Không ép đổi người sau mọi dấu hỏi.

Tự rà 28 dòng mất 66,223 giây và 43.650 token. Thêm reviewer native trên cùng nháp gốc trong workspace riêng mất 90,183 giây và 81.730 token cộng cha con. Hai luồng bắt cả bốn vị trí, cùng điền người nghe chưa chắc chắn. Reviewer nêu thêm một lỗi không tồn tại, không đổi nội dung câu đó. Giữ native ở QA, không tự đảo vai theo dấu hỏi. Quy tắc cuối yêu cầu ? nếu chưa phân biệt được đáp với nghĩ thầm, chỉ kiểm offline sau bổ sung. [Số đo, khóa và giới hạn](qa.md#rà-lượt-thoại-trên-nháp-gốc-đoạn-02-ngày-2612).

Ngày 26/12, [lượt tự kiểm đoạn 02](qa.md#e-medium-trực-tiếp-tự-kiểm-đoạn-02-ngày-2612) sửa được ngôi 342 nhưng còn nguyên lỗi chuyển lượt 349–351 dù mở ảnh trong cụm. Token CLI giảm, thời gian tăng, 25 câu xuống mức so với 5 câu lên trên phần cùng chấm được. Giữ chặn giao, chưa có bằng chứng lợi ích chung từ một lượt.

## Giao thức một nhiệm vụ và năm hướng nghiên cứu ngày 26/12

AGY Windows 1.6.4 có -p là bí danh --print. TASK.md giúp tách mục tiêu dài, Unicode và ký tự shell khỏi argv. Mô hình vẫn cần đọc tài liệu và có thể phát sinh thêm lượt công cụ. Chưa có số đo suy luận cho giao thức này. Không suy ra giảm token hay tăng chất lượng. Giữ phiên cache nhiều lượt cho chat. Chỉ đổi giao thức trong lần sửa này.

Bằng chứng cũ ở [r28](../../work/projects/proj-1798201050037097700-5264/part01/autonomous-e-medium-02-r28/) gồm draft.tsv, translation.tsv, events.jsonl và review.txt. Nháp lẫn quan hệ cha con ở 342, tự kiểm sửa cha thành lão tử. Sau câu hỏi 348, cả nháp và bản cuối giữ người hỏi suốt 349–351 rồi mới đổi vai ở 352. Đã mở ảnh 348, 350 ở bước 105–106 sau đọc nháp, chưa chứng minh dùng đúng diễn biến. Giữ nguyên điểm khóa. Các số câu chỉ phục vụ phân tích tại đây.

### Ưu tiên thử sau khi được duyệt

1. Kỹ thuật phân tích trong skill, chi phí chữ thấp. AGENTS đã nhắc thử góc người được hỏi nhưng chưa có bằng chứng đã so hai cách đọc ở cụm còn sai. Thử riêng một bảng ngắn cho lượt mơ hồ gồm người nói, người nghe, người thứ ba, hành vi hỏi hay đáp và dấu hiệu từ lượt sau. Để ? ở trường thiếu căn cứ. Đo sai chủ thể và số đảo nhầm trên những câu vốn đúng.
2. Vai biên dịch cổ trang Việt, chi phí prompt thấp. Cách xưng mạnh và quan hệ ruột thịt có thể bị trộn, trong khi từ Hán Việt khó nghe cũng có thể tăng. Thử chỉ thay một câu định vai, giữ nguyên skill. Đo tự nhiên, sắc thái, sai ngôi và tên theo Bible. Chưa có bằng chứng định vai tự nó sửa chuyển lượt.
3. Tự kiểm độc lập hơn, chi phí tăng theo ngữ cảnh. [Thử 28 dòng](../../work/projects/proj-1798201050037097700-5264/part01/dialogue-audit-02/costs.json) dùng cùng nháp gốc, tự rà 66,223 giây và 43.650 token, native cha con 90,183 giây và 81.730 token. Cả hai phát hiện bốn vị trí nhưng cùng đoán người nghe, native còn báo thừa. Nháp và quy tắc ở thử nhỏ khác r28. So lần lượt tự rà trong phiên với phiên mới tự xác định vai từ nguồn trước khi xem nháp, rồi mới cân nhắc native cùng dữ liệu, tính cả chi phí cha con. Tách phiên không bảo đảm độc lập nếu đã thấy nháp. Không bật native mặc định.
4. Diễn biến hình, chi phí giải mã và token ảnh. vision_speakers.frame_name chỉ dùng giữa cue. Thử yêu cầu theo cụm mơ hồ, thêm khung trước và sau trong cùng cảnh có mốc, giữ ảnh giữa làm đối chứng. So đúng lượt, số lần gọi, thời gian và tổng usage, ghi các khung đã mở. Cảnh phản ứng hoặc lời ngoài hình không đủ gán người nói. Chưa tách được chi phí từng ảnh.
5. Phân biệt giọng ngoài giới tính, chi phí triển khai và GPU cao. gender.classify_lines chỉ cho giới tính và độ tin cậy. Thử cục bộ embedding giọng trên đoạn thoại sạch rồi gom cụm ẩn danh, đánh dấu đổi giọng hoặc chưa chắc, không tự gán tên, không gửi âm thanh. Kiểm riêng độ tin cậy khi cùng giới, câu ngắn, lồng tiếng hoặc chồng lời trước khi thử thêm một cột cụm vào nguồn.

Mỗi phép thử giữ model, nguồn, Bible, dữ liệu nối, công cụ, hợp đồng và giao thức cố định, chỉ thay biến đang xét. Khóa chuẩn trước, dùng lại điểm trùng, chỉ chấm mù chữ phần đổi và ảnh hưởng trực tiếp, ghi riêng trường thiếu và chi phí. Chưa thực hiện các phép thử này.

### Mặc định theo job

Theo quyết định tiếp theo của chủ, thay đổi giao thức được đưa vào đường dịch mặc định của job mới. Chụp cấu hình khi tạo job để lần tiếp tục không vô tình đổi model hoặc trộn E với chat. Khi không có trường cấu hình trong job cũ, giữ chat. Không tự chuyển khi E lỗi. App giữ cấu hình model đã chọn, giới hạn song song áp dụng cho chat. E chạy tuần tự từng đoạn tối đa 415 dòng và khoảng 900 giây, chuyển tám câu đã dịch gần nhất. Đây là chính sách chia đoạn sản xuất mới, chưa đo chất lượng chỗ cắt trên phim thật.

E dùng dữ liệu Project Bible đã có, các mục khóa, glossary và profile chọn tại máy. Không chạy bước lập Bible bằng chat trong nhánh E. Tệp summary.txt cập nhật tóm tắt nếu có. Không dùng lại prior làm bằng chứng mới để ghi tên, quan hệ hay chân dung vào Project. Luồng E chưa tự mở rộng dàn nhân vật và chân dung như chat. Hướng cụm giọng có thể dùng lại voice_embeddings và voice_letters của cloud_translate.py với dữ liệu DUB_CLOUD_VOICE_IDS, chưa bật trong E. Không có kết luận chất lượng từ thay đổi giao thức hay kiểm giả.

Đoạn 02 qua job mặc định. Chủ duyệt bỏ riêng probe sinh chữ để giới hạn một lượt suy luận. QA sao có chọn lọc Project, cấu hình và job 01 vào SQLite riêng, giữ user_version để tránh migration trùng. Đồng bộ glossary vào vùng thử. Kiểm đăng nhập, danh sách model và quota riêng. Không suy rộng sang GUI, tách nguồn hay nối job tự động.

Trong lượt thật đoạn 02, thư mục init mang tiền tố Windows \\?\ còn read_file trả đường dẫn ổ đĩa thường. So trực tiếp khớp 0/7, samefile khớp 7/7. Chỉ chấp nhận khác tiền tố khi cùng đường dẫn đã chuẩn hóa và cùng tệp thật, giữ kiểm ID phiên và trạng thái DONE. Không dùng mỗi tên tệp hay suy đọc từ lời báo của agent. Phát lại sự kiện đã lưu bằng backend trên bản sao để kiểm logic, chưa kiểm lại trực tuyến sau sửa.

## Audit 29

Tại d1ae8e0, mã E và QA còn nằm ngoài Git. Cây src và backend của c520dda khớp 897e95c dù không có cặp commit cùng patch-id. Sau khi đưa mã E vào Git, giữ các thay đổi E trên nền mã chung, nhận theme sáng, ảnh, script chụp, telemetry và bộ cài của upstream. Hợp nhất cả hai phần ghi chú QA và tasks. Không đưa tệp đáp án hoặc thay đổi marketing vào commit.

Chọn truyền model từ một tham số qua settings SQLite trước khi tạo job. Không sửa hằng riêng trong Rust, backend và CLI giả. Kiểm SQLite ở chế độ chỉ đọc trước Runtime::discover vì khâu mở tự chạy migration. Verifier tái hiện cấu trúc chỉ đúng tên cột vẫn lọt, nên so thứ tự, kiểu, NOT NULL, mặc định và khóa chính. Khóa cả tệp lệnh lẫn mã Python đích. Chốt hash chịu trách nhiệm phát hiện thay đổi sau chuẩn bị, không xác minh danh tính tác giả manifest.

Lượt thử đầu với Neon cho thấy cmd.exe đổi đường dẫn mở rộng sang C:\Windows. Chỉ đổi tiền tố cho batch trên ổ cục bộ sau khi kiểm samefile, dừng khi UNC hoặc quá dài. Lượt tối giản phát hiện import torch ở mức module trong công cụ chọn khung. Đưa vào hai hàm thực sự chạy CUDA để kiểm thuật toán chọn cue mà không cần mô hình. Số đo và giới hạn trong [QA](qa.md#audit-29).

## Film Bible tích lũy trong E
Thay giới hạn chỉ lấy summary của Audit 29 cho E thường. Không thêm phiên chat và không lấy tên tệp nối Project vì dễ trộn bộ. Giữ QA khóa riêng để bảo toàn giao thức và điểm đã có. Dùng chung phép hợp nhất trong bộ nhớ và khi có khóa ghi. Khi quan hệ đổi, giữ quan hệ cũ cùng đề xuất có mốc để duyệt thay vì tự đảo vai. Đã kiểm 8 test cục bộ, chưa đo chất lượng thật hay quota.

Rà độc lập tìm thấy cập nhật muộn, mất mốc chuyển về, xung đột tên và danh xưng, tóm tắt lỗi thời và chính sách cũ sau khi chờ. Chọn biên nhận trước nháp, giữ lịch sử cặp có dẫn nguồn và lưu đề xuất riêng vì GUI chỉ áp dụng đồng âm. Tách project_overview khỏi diễn biến tự động. Không dựa riêng vào việc trùng tên để khẳng định vai hoặc nội dung đúng. Không dùng mô hình phụ để chấm. 15 test tập trung đạt sau sửa, chưa đo thoại thật.

Vòng rà chữ xác nhận ba cấu hình đã dùng cùng bản rút gọn ở đoạn kiểm tra, kết quả khác nhau. Tách việc có đủ quan hệ khỏi việc gán vai đúng cho câu, bổ sung yêu cầu tự kiểm lượt đáp, nội tâm và quan hệ với người thứ ba ngay trong phiên. Chưa thử lại trên phim, không suy chất lượng từ CLI giả. Nếu cần định lượng sau này, chỉ thay Bible với các điều kiện khác giữ nguyên và xin duyệt trước. Ước tính từ hồ sơ cũ khoảng 139–185 nghìn token CLI cho một lượt, chưa gồm chấm thay đổi.

## AGY tự quyết quy trình dịch

Lượt 337 câu ở work/bible-e-3a610eb/metrics-01.json cho thấy biên nhận trước nháp loại Medium sau hai lần sửa, đồng hồ toàn phiên loại High dù có hoạt động ở giây 345,7. Cả hai mất quan hệ vợ chồng khi mô phỏng vì ghi chú trùng cue. Thay lựa chọn cũ bằng kiểm kết quả và đồng hồ mất tiến triển. Không suy mức tiết kiệm so với chat. Một phiên dài phụ thuộc quản lý ngữ cảnh của harness và mất checkpoint từng khối nếu bị ngắt. Không tự chạy lại phim.

Kết quả tổng hợp qua CLI giả ghi ở [QA](qa.md#agy-tự-quyết-quy-trình-dịch). Hai job E thường mất tổng 4,59 giây gồm chuẩn bị. Kiểm QA khóa mất 3,04 giây. Không dùng các thời gian này để dự báo tốc độ AGY thật. Dùng phụ đề gốc làm chứng cứ và chỉ tính biến thể OCR cũ để nhận xác nhận tay. Cách này tránh ghi đè nguồn hoặc bỏ mất xác nhận khi hai cách viết khác nhau.

## Vai trò biên dịch phim trong E

Nêu chuyên môn, đối tượng khán giả và mục tiêu chất lượng ngay trong nhiệm vụ. So hai nhánh với cùng nguồn và hồ sơ khởi tạo rỗng. Không quy khác biệt với lượt cũ riêng cho vai trò vì luồng E cũng đã thay đổi.

Medium đoạn 02 kết thúc thành công ở CLI nhưng app từ chối do lời xưng hô không lặp tên chính. Đối chiếu vai do AGY bàn giao chỉ là kiểm nhất quán, không chứng minh vai đúng về nghĩa. Không dùng nhãn để tự xác nhận tên không có nguồn.

High đoạn 01 dẫn tên và biển hiệu từ hình. Không suy diễn các chữ đó là đúng. Giữ nguyên đề xuất ở lịch sử và cung cấp gợi ý tách biệt, không ghi vào các mục đã có căn cứ chữ.

Thử nghiệm chuyên gia dùng 261.144 token Medium và 434.998 High. Điểm Bible 45 và 50 trên 68. App đã chặn hai lượt vì căn cứ không trùng nguyên tên và một lượt do giới hạn 160 ký tự cho vai. Kiểm lại nguyên tệp offline. Không thể tách tác động prompt khỏi thay đổi luồng tự chủ và xử lý bằng chứng. Không suy điểm dịch từ Bible.

## QA Helium High 4×4

Ngày 26/12 Tuan chọn Helium High sau so sánh tuần tự bốn model trên 337 câu. Trên 313 câu chung, số đạt của Helium Medium, High, Neon Low và Medium là 298, 300, 288 và 301. High không có lỗi vừa hoặc nặng và rẻ hơn Neon Medium theo đơn giá API quy đổi. Bỏ so quota chung. Thiếu đối chứng ảnh đơn cùng cấu hình High. Giữ tên từ phim dù nghi có lỗi kịch bản.

## Mặc định E 4×4 cho job mới

Chọn cách đã thử trên 337 + 415 câu, tổng 473,51 giây cho hai phiên. Không áp đặt thêm lượt gọi, phân vai hay lập hồ sơ. Đánh đổi là thiếu bộ nhớ tên và xưng hô liên tập. Chưa đo lại phim khi tích hợp.

## Cố định phụ đề Việt khi xuất phim

Tuan yêu cầu bỏ công tắc sau khi cả ba bản Linh Hồ 827–1000 qua qa project-run đã trộn giọng nhưng không có chữ Việt. GUI truyền true còn hàm tạo job Project mặc định truyền false. Đặt điều kiện theo phạm vi phim ở tầng xử lý chung để cả job cũ có cờ false khi xuất lại cũng được ghi chữ. Không thay đổi phim đã công bố. Giữ dấu vết của bản trộn cũ để tránh ghi đè chữ hai lần khi phục hồi.

Số đo xuất thêm phụ đề trên bản trộn có sẵn theo T131 trong work/qa-lh827-review/captions1–3/profiles. Export lần lượt 467,66 / 624,19 / 123,96 giây. Không có baseline đồng điều kiện. FFmpeg cảnh báo Late SEI, xác thực giải mã và số khung đạt. Còn nét ngang ngoài vùng OCR ở vài khung, cần kiểm tra riêng độ bao phủ hộp. Chưa thay đổi OCR. Chấm mù bản AGY gốc và trace trong work/qa-lh827-review/bao-cao.md, không dùng tỷ lệ sửa tay làm điểm dịch.

## Video độc lập từ 27/12/2026

Sau khi chuyển sang dịch và biên tập bằng bảng 4×4, không còn cần hồ sơ tích lũy. Tuan chọn bỏ cả màn hình Project thay cho giữ thư viện. Giữ nguyên hồ sơ trên đĩa và liên kết SQLite cũ để bảo toàn dữ liệu. Không chạy lại phim hay chấm lại.

- Giữ E mặc định với Helium High, bảng ảnh 4×4, dịch và biên tập trong một phiên. Mỗi video tự xác định tên và xưng hô theo nguồn, không tự kế thừa cách dùng giữa các tập.
- Giữ nguyên các bảng và liên kết cũ để người dùng không mất dữ liệu. Không tạo nhóm thay thế và không đồng bộ ngược khi tiếp tục job cũ.
- Khóa 4×4 mới dựa trên nội dung và model. Trong cùng job có thể đọc kết quả v1 nếu khóa đầu vào khớp và kiểm tra toàn vẹn đạt. Chat dùng tệp riêng có hậu tố .chat-checkpoint để tránh trộn với phần dịch dở theo quy tắc cũ. Có thể cần chạy lại bước dịch đang dở, các bước đã hoàn tất vẫn giữ nguyên.

## Biên tập độc lập bằng chữ trong E

Thử nghiệm work/qa-lh827-p03-names ghi nhận một lỗi vừa thay vì năm trên 240 câu chung nhưng nhiều hơn sáu lỗi nhẹ, 202.475 token so với 144.908. Tuan chọn hai Helium High. Không chuyển tên hay ngữ cảnh tập trước vào video độc lập. Không chấm lại đối chứng. Đo lại dịch Phần 01 trong vùng riêng, dùng ảnh đã ghép.

Phần 01 tốn 347.812 token, 746,77 giây AGY so với 187.064 token và 368,61 giây cũ. Chỉ số không cộng cache. Biên tập đổi 42/1.142 câu. Nháp đã xử lý đúng điểm đổi người nghe và chi mọc lại nên chưa tách được tác động riêng của subagent. Giữ lựa chọn của Tuan. invoke_subagent DONE xuất hiện trước lúc biên tập thật sự xong, vì vậy dùng tiến độ và phản hồi cuối phiên con, giữ token hai phiên riêng. Xem qa.md và work/qa-lh827-p01-high-high/bao-cao.md.

## E tự biên tập A + B + C từ 28/12/2026

Tuan chọn A + B + C và bỏ subagent. Theo điểm khóa trong work/qa-lh827-p01-abc-high/tong-hop-3-phan.md, trên 2.332 câu tính điểm, số câu đạt tăng từ 2.312 lên 2.319, lỗi nặng giảm từ 5 còn 1. Phần 02 câu 842 vẫn sai. Tổng token giảm từ 569.773 còn 567.281, tổng thời gian tăng từ 968,93 lên 1.057,13 giây. Mỗi phần chỉ có một lượt cho từng phương án. Giữ nguyên điểm và đầu ra.

## Giao diện dịch và phát hành 0.5.0 · 28/12/2026

Tên E là ký hiệu thử nghiệm. Người dùng cần nhận ra thao tác và cách dịch đã lưu trước khi bắt đầu. Đổi nhãn thành Dịch và tự biên tập, đưa thông tin đang nằm trong tooltip ra ngoài. Bản 0.4.0 còn dùng Helium Medium. Tăng phiên bản phụ vì thay cả phương thức dịch và quản lý video.
