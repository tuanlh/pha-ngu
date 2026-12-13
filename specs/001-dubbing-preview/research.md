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

## Sổ quyết định 2026-12-08 đến 2026-12-11

Bảng này là chỉ mục: mỗi dòng trỏ tới nơi ghi chi tiết (làm gì, vì sao, số đo, hướng bị loại). Luồng làm việc mới đọc bảng này trước khi đề xuất lại một hướng đã thử. Quyết định mới hoặc thử nghiệm mới ghi vào đây (và vào `plan.md` nếu đổi thiết kế) trong cùng thay đổi, bằng chứng đo ghi ở `qa.md`.

| Quyết định | Trạng thái | Chi tiết |
|---|---|---|
| Dịch, mô tả và đánh giá tên tệp trên cloud `deepseek-v4.1-flash`, tối đa 3 request cùng lúc (giới hạn của khóa thử lúc đó; 2026-12-11 Tuan cho biết mỗi khóa nay cho tới 500, nên 2026-12-12 giới hạn nâng lên 500 ở cả Python và Rust (giao diện cho nhập tới 500), mặc định đổi thành 8 ở cả hai phía, và giá trị đã lưu trong cài đặt app của Tuan đổi từ 3 lên 500, có sao lưu `work/pha-ngu.sqlite3.bak-20261212-maxconc`; số request thực tế vẫn do kế hoạch chia nhóm quyết định, tối đa khoảng 6 mỗi phim) | Tuan chọn 2026-12-08 | mục "Dịch bằng LLM cloud" ở trên, `qa.md` T065 |
| Mức suy nghĩ `low` cho dịch, soát và sửa; Film Bible không suy nghĩ | Tuan chọn 2026-12-08 | "Mức suy nghĩ" dưới đây |
| Dịch tuần tự, mỗi khối thấy toàn bộ lịch sử trước đó | Mặc định | "Dịch tuần tự có lịch sử" dưới đây, `qa.md` T068 |
| Lô khoảng 80 dòng | Mặc định | "Cỡ lô" dưới đây, `qa.md` T066 |
| Lô 50 dòng | **Loại** 2026-12-11 | "Cỡ lô" dưới đây |
| Lượt dịch chính không suy nghĩ (chỉ soát dùng `low`) | **Loại** | "Mức suy nghĩ" dưới đây |
| Chia phim thành các phần 10 phút dịch song song (`DUB_CLOUD_PART_MINUTES`) | **Loại** (mã còn, tắt mặc định) | "Dịch song song phần 10 phút" dưới đây |
| Tách đôi khối khi request bị cắt vì hết token (`DUB_CLOUD_SPLIT_CUT`) | Mặc định bật | "Request bị cắt" dưới đây, `plan.md` |
| Chia song song theo khối cân bằng | **Đã duyệt, bật mặc định 2026-12-12** (T081) | "Chia song song theo khối cân bằng" dưới đây |
| Một tên riêng chỉ một cách viết trong cả phim: một lượt cloud (`deepseek-v4.1-flash`, suy nghĩ `low`) chốt nhóm tên chỉ khác một chữ từ số dòng OCR và ASR, câu ngữ cảnh, Film Bible và tên đã chốt ở series (chỉ để tham khảo, tên Tuan sửa luôn thắng) | Tuan chọn 2026-12-11 (T082) | "Chốt tên riêng một cách viết" dưới đây, `qa.md` T082 |
| Kho series khóa tên của phim chạy trước | **Loại** (Tuan 2026-12-11) | "Chốt tên riêng một cách viết" dưới đây |
| Chọn lại tên theo cả series rồi sửa lại các phim đã xuất | **Loại** (Tuan 2026-12-11: không hợp lý khi phải sửa phim cũ) | "Chốt tên riêng một cách viết" dưới đây |
| Xưng hô theo bậc: xếp ai trên ai trước rồi viết cả hai chiều, từ tự xưng khiêm cho người dưới, hậu kiểm bắt ngược vai vế | Làm theo yêu cầu Tuan 2026-12-11 (T083) | "Xưng hô ngược vai vế" dưới đây, `qa.md` T083 |
| Trần luồng cloud 8 → 500 mỗi key (backend và giao diện), mặc định giao diện 3 → 8 | Tuan chọn 2026-12-11 (T084) | "Trần số request đồng thời" dưới đây |
| Nhật ký mọi request cloud `work/cloud-requests.jsonl` | Đã làm (T079) | `plan.md`, `qa.md` T079 |
| Phim trên 60 phút dịch theo phần 30 phút, phần cuối dưới 30 phút gộp vào phần trước | Đã làm (T073); **thay bằng nhóm khối từ 2026-12-13** (T085) | `plan.md`, `qa.md` T073 |
| Một giọng đọc duy nhất, mặc định Hải Đăng; đổi giọng sau khi xuất | Tuan chọn 2026-12-11 | `tts-voice.md`, `qa.md` T076 |
| Trộn 3 stem thích ứng, M&E ba dải, master -16 LUFS | Đã làm (T074) | `mix.md`, `qa.md` T074 |
| Khóa cứng việc dọn file trung gian của job đã xong | Đã làm (T075), chỉ chủ dự án đổi được | `plan.md`, `qa.md` T075 |
| Tự chạy tiếp job báo lỗi, không bao giờ chạy tiếp job người dùng đã dừng | Đã làm (T078) | `plan.md`, `qa.md` T078 |
| Phát hành bằng bộ cài mỏng, dữ liệu ở `%LOCALAPPDATA%\PhaNgu`, ký mã và tự cập nhật để sau | Tuan chọn 2026-12-09 (T071) | `de-xuat-dong-goi.md`, `qa.md` T071 |
| Ngân sách âm tiết mặc định bật; tên Latin chỉ ở profile hiện đại; MetricX loại | Tuan chọn 2026-12-09 (T069) | `de-xuat-cai-tien.md`, `qa.md` T069 |
| Film Bible tiếp tục dựng bằng `deepseek-v4.1-flash` (chưa có API V4 Pro); giữ nếu bộ chấm Bible đạt | Tuan chọn 2026-12-12, **chờ đo** (T086) | mục "Đối chiếu tài liệu Tối Ưu AI Dịch Phim" dưới đây |
| Phim trên 60 phút dịch theo nhóm khối thay cho phần 30 phút, kèm trần ngữ cảnh mỗi nhóm | **Đã làm, mặc định từ 2026-12-13** (Tuan chọn "Bật cả hai" sau E6; trần 800 dòng; `DUB_CLOUD_LONG_SEGMENTS=1` bật lại phần 30 phút) (T085) | "8. Kết quả E6" dưới đây |
| Luật bổ sung cho lượt soát (`DUB_CLOUD_REVIEW_RULES`) | **Đã làm, mặc định bật từ 2026-12-13** (Tuan chọn "Bật cả hai"; PROMPT v17; thời gian thêm không phân biệt được với 0, xem `qa.md` T087) (T087) | "7. Kết quả E2b" dưới đây |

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

Tuan yêu cầu dùng tối đa luồng ("tới 500 request mỗi API"). Trần cũ 8 mỗi key nằm ở `MAX_CONCURRENT_LIMIT` của `backend/cloud.py` và `src/cloud.rs`. Đã nâng cả hai lên 500 (`u8` thành `u16` trong Rust); mặc định backend vẫn 3, mặc định giao diện đổi từ 3 lên 8 theo luồng tăng tốc (backend sẽ theo khi nhánh `claude/parallel-parts` được merge). Đã dùng 64 mỗi key trên hai phim dài khi thử: 281 request đều thành công, không lỗi API. Dịch phim dưới 1 giờ vẫn tuần tự một luồng; phim dài hơn 1 giờ đã chia đoạn 30 phút dịch song song (`plan_segments`), nên trần chỉ có tác dụng khi chạy nhiều phim hoặc nhiều đoạn cùng lúc.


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
