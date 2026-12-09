# Đề xuất cải tiến từ tài liệu "Hệ Thống Dịch Phim Blackwell" (2026-12-09)

Người soạn: Claude. Người đọc: Tuan. Tài liệu nguồn là bản đặc tả dài về một pipeline dịch phim Trung–Việt trên RTX 5060 Ti. Tôi coi mọi số liệu trong tài liệu là chưa kiểm chứng (chính tài liệu ghi nhiều số là "mô phỏng"), nên chỉ giữ lại những gì tôi tự đo hoặc đối chiếu được với mã và kết quả QA của project.

## Tóm tắt

1. **Phần lớn tài liệu project đã có rồi**: OCR PP-OCRv5, tách giọng bằng RoFormer, ASR đối chiếu với phụ đề, bộ phân loại nam/nữ, Film Bible, dịch tuần tự với toàn bộ lịch sử, đọc 4 dòng phía sau, vòng soát và sửa dòng. Phần dịch của project còn đi xa hơn tài liệu (giữ cả lịch sử thay vì cắt theo hồi).
2. **Một ý đáng áp dụng ngay, đã có bằng chứng**: giao cho model ngân sách âm tiết của từng dòng, tính theo khe thời gian mà bước xuất thực sự dành cho dòng đó. Trên đoạn Lưu Dân phút 10–20, với giọng đọc thật của app, tỷ lệ dòng bị tăng tốc quá 1,5 lần giảm từ 13,2 % xuống 2,8 %, quá 1,15 lần từ 33,4 % xuống 12,6 %. Đọc mù 97 dòng khác nhau, không thấy lỗi nặng mới.
3. **Tên người phương Tây trong phim hiện đại**: trước đây bị phiên Hán–Việt thành "Thang Mẫu", "Kiệt Khắc". Đã sửa, chỉ cho profile phim hiện đại (xem mục 3). Tên địa danh vốn đã đúng.
4. **Show Bible chạy có suy nghĩ**: không thấy lợi ích rõ, đề nghị giữ nguyên.
5. **Nam/nữ, ASR, OCR, tách giọng, cache**: không có lý do đổi.
6. **MetricX-24**: đã chạy trên 4.357 dòng có nhãn lỗi, kết quả yếu (AUROC 0,64), không đề nghị dùng làm bước tự hậu kiểm khi chạy (xem mục 7).

**Đã áp dụng theo quyết định của Tuan**: ngân sách âm tiết bật mặc định (`DUB_CLOUD_BUDGET=0` để tắt, `PROMPT_VERSION` v15); giữ tên Latin chỉ trong profile phim hiện đại (`BIBLE_VERSION` v7).

## Cách thử

- Đoạn thử: Lưu Dân (xuyên không) phút 10 đến 20 của transcript chuẩn `qa/gold/luu`, 326 dòng. Đây là đoạn dày thoại nhất trong sáu đoạn mẫu.
- DeepSeek `deepseek-v4.1-flash`, thinking `low`, một luồng dịch tuần tự, không đụng video mới. Cả ba lượt dùng cùng mã, khác nhau đúng một điểm nên chênh lệch có thể quy cho điểm đó (nhưng model trả lời khác nhau giữa các lần chạy, khoảng 10 % dòng, nên đừng đọc từng dòng đổi như một tác động).
- Lượt A: cách hiện tại. Lượt B: A cộng ngân sách âm tiết (dùng chung Film Bible của A). Lượt C: A nhưng Film Bible dựng có suy nghĩ `low`.
- Số liệu thô ở `work/qa-doc-test/` (ngoài Git). Mã thử nằm trên nhánh `claude/project-thread-iaroat`.

## 1. Ngân sách âm tiết theo khe đọc (tài liệu mục 4.4)

**Tài liệu nói**: gắn cho mỗi dòng một ngân sách âm tiết (mục tiêu 4,8 âm tiết/giây, trần 5,8) để lời thuyết minh không phải ép nhanh quá 1,2 lần, dòng vượt thì gửi lại rút gọn.

**Project đang làm**: prompt chỉ nói "khoảng 5 âm tiết mỗi giây" theo thời lượng thẻ phụ đề, và chỉ gửi lại khi dòng dài hơn 7 âm tiết/giây + 4. Trong khi đó bước xuất ([src/media.rs](../../src/media.rs)) tăng tốc giọng tới 4 lần để vừa khe (khe = từ đầu thẻ đến 650 ms sau cuối thẻ, không quá đầu thẻ kế tiếp).

**Kiểm chứng trước khi thử**: từ hai bản TTS thật của Cóc Vàng (2.143 và 652 dòng), VieNeu đọc một dòng mất khoảng `0,27 s + 0,20 s × số âm tiết` (R² = 0,93), tức khoảng 5 âm tiết/giây, khớp với tài liệu. Với bản dịch hiện tại, 18–27 % dòng phải tăng tốc quá 1,2 lần và 5–11 % quá 1,5 lần. Đây là một lỗi chất lượng có thật mà prompt hiện tại không ngăn được, vì model chỉ thấy thời lượng thẻ chứ không thấy khe thực.

**Thử**: dòng nào cũng được gắn `[≤N]` với N = số âm tiết tối đa để tăng tốc không quá 1,15 lần trong khe thật; thêm một luật vào prompt (rút gọn bằng cách bỏ từ đệm, đại từ lặp, không bỏ phủ định, số, tên, ý chính; không rút được thì vượt ít nhất có thể); dòng vượt N × 1,25 + 1 thì vào vòng sửa. Mã: `DUB_CLOUD_BUDGET=1` trong [backend/cloud_translate.py](../../backend/cloud_translate.py), mặc định tắt, có test.

| Giọng đọc thật (TTS chạy trên cả hai bản) | A hiện tại | B có ngân sách |
|---|---|---|
| Dòng tăng tốc > 1,15 lần | 33,4 % | 12,6 % |
| > 1,3 lần | 20,2 % | 6,1 % |
| > 1,5 lần | 13,2 % | 2,8 % |
| > 2 lần | 2,1 % | 1,2 % |
| Tăng tốc lớn nhất | 3,60 | 2,87 |
| Tăng tốc trung bình | 1,176 | 1,071 |
| Tổng âm tiết (326 dòng) | 1.963 | 1.627 (−17 %) |
| Thời gian dịch, token ra | 417 s, 65,7 nghìn | 448 s, 70,8 nghìn |

**Nghĩa có mất không?** Tôi đọc mù (X/Y đảo ngẫu nhiên, khóa riêng) 97 dòng mà hai bản chênh từ 2 âm tiết trở lên; B ngắn hơn ở 96 dòng. Không thấy lỗi nặng mới, tên và phủ định giữ nguyên. Có khoảng 6 chỗ B mất sắc thái nhẹ: dòng 87 (我们 thành "Thuộc hạ"), 177 (凡间 còn "đồ trần"), 188 (bỏ "nhất"), 199 (bỏ "đã đào"), 312 (bỏ 速 và 你们), 89 (拖垮 đổi thành "gục"). Nhiều dòng khác B còn tự nhiên hơn (dòng 288 "Người còn thì hàng còn", dòng 6 bỏ "lão ấy" thừa). Tôi chưa tính lỗi tương ứng của A nên đây không phải so sánh đầy đủ; kết luận chỉ là "không có dấu hiệu mất nghĩa nghiêm trọng".

**Còn lại 12,6 % dòng tăng tốc quá 1,15 lần**: chủ yếu là thẻ rất ngắn (0,3–0,7 giây) mà thoại gốc dày; rút gọn không đủ. Cách xử lý khác (cho dòng đó tràn sang khoảng lặng, gộp thẻ) là việc của bước xuất, không thuộc phần dịch.

**Giới hạn**: một đoạn 10 phút, một phim, một lần chạy mỗi biến thể. Hàm ước lượng thời lượng đọc rút từ giọng VieNeu mặc định của Cóc Vàng; giọng khác hoặc tốc độ khác cần đo lại. Tôi chưa nghe thử bằng tai bản B.

**Đề xuất: ÁP DỤNG**, sau khi Tuan nghe thử vài đoạn của B (file `work/qa-doc-test/B/voice/*.wav`, ghép theo `manifest.json`). Nếu đồng ý thì bật làm mặc định, tăng `PROMPT_VERSION`, chạy lại sáu đoạn 30 phút để kiểm hồi quy, và có thể hạ `SPEEDUP_TARGET` xuống 1,1 nếu muốn tự nhiên hơn nữa.

## 2. Show Bible dựng có suy nghĩ (mục 4.1, Pass 2 "high")

**Tài liệu nói**: dựng Show Bible bằng một request, `reasoning_effort="high"`. **Project**: một request, `reasoning="none"` (hằng số cố ý trong `build_bible`).

**Thử**: dựng bible của đoạn thử ở `none`, `low`, `high` (11,8–15,6 s mỗi bible), rồi dịch lại với bible `low` (lượt C).

- Bible: ba bản giống nhau ở nhân vật và cặp xưng hô; `low` có hơn 30 thuật ngữ (so với 18) và 14 sửa chính tả (so với 9). `high` ít thuật ngữ hơn cả `none`. Các sửa chính tả của bible đều không đo được trên transcript chuẩn vì dạng sai chỉ còn trong gợi ý ASR.
- Dịch: 171/326 dòng khác lượt A (mức nhiễu thông thường). Đọc hết các dòng khác: C tốt hơn ở một chỗ đáng kể (投名状 thành "lời thề nhập bọn", A là "lễ đầu danh", lỗi còn tồn tại trong T068); C kém hơn ở dòng 44 (陈某 bị dịch "Lý mỗ" vì bible `low` ghi 陈先生 là bí danh của 李先生), 264 (二氧化硅 thành "thạch anh"), 245 ("khoáng chất cát" cho 硅酸盐). Không bên nào rõ ràng hơn.

**Đề xuất: KHÔNG ĐỔI.** Thêm một request suy nghĩ chưa cho lợi ích đo được và có thêm một kiểu lỗi mới (bí danh gán sai người).

## 3. Tên phương Tây trong phim hiện đại (mục 4.3, nhóm lỗi 3)

**Tài liệu nói**: phim hiện đại giữ tên Tây ở dạng La-tinh (New York, Washington), cấm phiên âm ngược Hán–Việt (Nữu Ước, Hoa Thịnh Đốn).

**Thử** (không phải clip phim, chỉ 16 dòng thoại hiện đại tự viết để dò, vì không có phim hiện đại trong sáu mẫu): app đã giữ đúng địa danh: New York, Washington, Los Angeles, Paris, Disney, iPhone, Thâm Quyến, Trùng Khánh, Luân Đôn (cách viết quen thuộc). **Nhưng tên người bị phiên Hán–Việt**: 汤姆 thành "Thang Mẫu", 杰克 thành "Kiệt Khắc", 詹姆斯 thành "Chiêm Mẫu Tư", 海伦 thành "Hải Luân". Nguyên nhân: chỉ dẫn bible bắt `vi` là "Hán–Việt, một âm tiết viết hoa cho mỗi chữ Hán".

**Quyết định của Tuan**: giữ tên Tây (La-tinh) chỉ trong profile phim hiện đại; các phim khác (cổ trang, tiên hiệp, xuyên không...) giữ nguyên cách Hán–Việt đã sửa chuẩn.

**Đã cài**: bible có cờ `"foreign": true` kèm tên La-tinh gốc cho người ngoài Trung Quốc mà chữ Hán ghi theo âm (chỉ đặt khi chắc chính tả). Với profile `hien-dai` và tên La-tinh hợp lệ (`LATIN_NAME_RE`), `foreign_names` đặt `vi_source="foreign"` nên `app_names`, `finalize_bible_names` và `check_bible` không ghi đè hay cảnh báo; với profile khác cờ bị bỏ và tên vẫn Hán–Việt. Profile `hien-dai.json` (version 2) có thêm quy tắc giữ nguyên Tom, Helen, New York, iPhone. Thử lại bằng 16 dòng thoại hiện đại: Tom, Jack, Helen, James giữ La-tinh; tên người Trung vẫn Hán–Việt; địa danh vẫn đúng. Test: `ForeignNameTests` (hiện đại giữ La-tinh, profile khác vẫn Hán–Việt, gộp bible giữ cờ).

**Còn cần Tuan**: nghe thử VieNeu đọc "Tom", "Jack", "Helen", "James" (`work/qa-doc-test/modern2/voice/`) và một clip phim hiện đại thật để kiểm chứng (tôi không tự lấy video mới). Vì chỉ dẫn bible đổi nên bible của các phim khác có thể lệch nhẹ khi dựng lại.

## 4. Những phần project đã có, không cần đổi

| Ý của tài liệu | Hiện trạng và bằng chứng | Kết luận |
|---|---|---|
| OCR PP-OCRv5_server, lọc trùng khung | Đã dùng (`OCR_DET_SERVER_MODEL`, `OCR_REC_SERVER_MODEL`, thêm PP-OCRv6 small). So khung hình T067: transcript cuối lệch 0,195 % ký tự | Không đổi |
| Tách giọng Mel-Band RoFormer, giữ nền M&E | Dùng BS-RoFormer SDR 12,98 (tài liệu nêu 10,98 cho Mel-Band) và đã giữ `backing.wav` để trộn | Không đổi |
| FireRedASR2 + SeACo-Paraformer | T049 đã so: Qwen3-ASR sai 13, FireRedASR2 sai 15 trên 29 lát cố định. Ghi nhận riêng của project: Qwen + FireRedVAD sai/thiếu 22 so với 61 của Qwen + Silero (chưa đổi mặc định) | Giữ Qwen3-ASR. Có thể xem lại FireRedVAD, nhưng đó là ý của T049, không phải của tài liệu |
| Đối chiếu OCR–ASR bằng Needleman–Wunsch, pinyin, tự dạng | Project có bộ ghép riêng (`subtitle_timeline.py`); sau khi ghép chỉ còn 38 chỗ lệch trên 4.473 | Không còn dư địa đo được |
| Pass 1 LLM phân xử + ảnh ROI qua Vision | Cùng lý do: 38 chỗ lệch còn lại phần lớn là tiếng ho, cười, bảng hệ thống | Bỏ qua |
| Dịch tuần tự nhiều lượt, bộ nhớ đệm, đọc trước 5 dòng, Pass 4 chỉ sửa dòng bị gắn cờ | Đã có và nhiều hơn: giữ cả lịch sử, đọc 4 dòng sau, vòng soát cả khối rồi sửa dòng lỗi (T068) | Không đổi |
| Khối 60 dòng | Đã đo khối 40, 60, 80, 120, 160 trên Lưu Dân (T066); chọn 80 | Không đổi |
| Hit cache 91,8–92,5 % và khởi động cache "lượt 0" | Lượt thử này: cache trúng 26,4 % (A), 39,7 % (B), 36,7 % (C) token vào; T068 đo 40–65 %. Số của tài liệu không tái hiện. Lý do đã biết: bản review đã sửa khác bản gửi đi. Tài liệu đề nghị nối nguyên văn bản gửi đi, nhưng như vậy model thấy lại lỗi của chính mình | Chỉ ảnh hưởng chi phí, bạn ưu tiên chất lượng: bỏ qua |
| Bible cố định xưng hô theo thể loại, tên đa âm, từ điển khóa | Đã có (bible v6, profiles theo thể loại, `reconcile_names`, `historical_register`, kiểm kiểu `ta/tôi`) | Không đổi |
| Danh sách cấm văn "dịch convert", Aho–Corasick | Đã có kiểm tên, thuật ngữ, đại từ, từ ngoại lai trong `line_problems` và `postcheck_rules.py` | Không đổi |
| Chuẩn hóa văn bản đọc (số, viết tắt) | VieNeu có bộ chuẩn hóa riêng; chỉ 7/4.357 dòng cũ có chữ số, 1 dòng có chữ viết tắt (PVC) | Chỉ xem lại khi có phim hiện đại nhiều số liệu |
| Lập lịch giờ thấp điểm, ngoại lệ phần cứng, WSL2, Linux | Chỉ về chi phí hoặc nền tảng; app chạy native Windows và bạn ưu tiên chất lượng | Bỏ qua |

## 5. Phân loại nam/nữ (mục 3.4)

**Tài liệu nói**: dùng ECAPA-TDNN, dòng độ tin cậy dưới 0,85 để LLM quyết theo ngữ cảnh, tách dòng có hai giọng.

**Đo trên sáu bản dịch 30 phút có sẵn** (`work/qa-cloud-30/v3think`, không gọi lại API): bộ phân loại hiện tại có độ tin cậy dưới 0,9 ở 0,5–2,7 % số dòng mỗi đoạn. So nhãn âm học với giới tính của người nói mà LLM đoán: bất đồng chỉ 0 đến 8 dòng mỗi đoạn (tổng 23/3.635 dòng có người nói rõ). Các dòng bất đồng tập trung vào vài nhân vật (狗剩子 trong p1t2, 姜月初 trong Vạn Yêu, 张二苟 trong p2t1), và độ tin cậy âm học của chúng gần 1,0; nhiều khả năng bible hoặc đoán người nói sai chứ không phải giọng. Tôi chưa xác minh từng chỗ bằng nghe.

**Đề xuất: KHÔNG ĐỔI.** Đổi mô hình hay cho LLM ghi đè nhãn âm học tạo thêm nguy cơ mà không có dư địa cải thiện đo được. Việc đáng làm nhỏ hơn: nếu nhãn âm học và giới tính nhân vật bất đồng ở độ tin cậy cao, ghi cờ để Claude đọc lại nhân vật đó trong bible. Tách dòng hai giọng: chưa thử.

## 6. Ý nhỏ chưa thử

- **Chơi chữ đồng âm (双关) gắn cờ trong bible**: dễ thêm vào chỉ dẫn bible, nhưng sáu mẫu không có chơi chữ để chứng minh. Chưa đề xuất.

## 7. MetricX-24 làm bước tự hậu kiểm khi chạy (mục 4.5)

**Câu hỏi của Tuan**: bình thường Claude đọc bản dịch lúc phát triển, nhưng MetricX có thể giúp app tự hậu kiểm và tự sửa khi chạy trên phim mới chưa ai đọc. Vậy tiêu chí là: điểm QE (không cần bản tham chiếu) có chỉ ra đúng các dòng lỗi để app dịch lại không?

**Thử**: `google/metricx-24-hybrid-large-v2p6-bfloat16`, chấm nguồn "zh" và bản dịch "vi" cho 4.357 dòng của sáu đoạn 30 phút, đối chiếu với nhãn lỗi do Claude đọc (`work/qa-claude-review/errors.csv`). Mã: `qa/metricx_flag_test.py`; điểm thô: `work/metricx/scores.json` (ngoài Git).

**Kết quả** (điểm càng cao càng nghi lỗi):

| Nhãn | AUROC |
|---|---|
| Có lỗi (mọi mức) | 0,640 |
| Lỗi vừa trở lên | 0,654 |
| Lỗi nặng | 0,697 |
| Đường cơ sở chỉ dùng độ dài câu | khoảng 0,58 |

- Chỉ hơn đường cơ sở độ dài một chút. Trong 10 % dòng điểm cao nhất, lỗi xưng hô chiếm 10 % và lỗi phủ định chiếm 0 %: đúng hai loại lỗi gây hại nhất cho bản lồng tiếng thì mô hình không thấy.
- Với 10 % dòng bị gắn cờ, app sẽ dịch lại nhiều dòng đúng mà vẫn bỏ sót phần lớn dòng sai, tốn request cloud mà không cải thiện tin cậy.

**Đề xuất: KHÔNG dùng MetricX làm bước tự hậu kiểm khi chạy.** Bộ hậu kiểm theo luật (`postcheck_rules.py`), kiểm tra từng dòng và vòng soát có sẵn vẫn là lớp bảo vệ chính khi chạy trên phim mới. Nếu sau này muốn thử lại, cần mô hình lớn hơn (MetricX-24 XL/XXL) hoặc huấn luyện thêm bằng nhãn xưng hô và phủ định.

## 8. Về độ tin cậy của tài liệu

Tài liệu mô tả một phần mềm khác (Linux/WSL2, FireRed, subprocess-per-stage), nhiều số đo là mô phỏng, và đưa ra các con số như hit cache 92 % mà chạy thử của chúng ta không đạt. Ý hay nhất của nó nằm ở mục 4.4 (ngân sách âm tiết) và nhóm lỗi tên phương Tây trong mục 4.3; phần còn lại project đã có hoặc không liên quan đến chất lượng bản dịch.

## Kết quả theo quyết định của Tuan

1. Ngân sách âm tiết: bật mặc định. Chạy lại trên Cóc Vàng phút 10–20 (188 dòng) với mã mới: dòng bị tăng tốc quá 1,15 lần là 6,4 % (bản v3think cũ 13,5 %), quá 1,5 lần là 0 % (cũ 2,8 %), tăng tốc tối đa 1,47 lần (cũ 1,87), số âm tiết trung bình 5,58 (cũ 6,39). Claude đọc cả 188 dòng: không thấy mất nghĩa, mất phủ định hay sai xưng hô do giới hạn.
2. Tên Tây chỉ cho phim hiện đại: đã cài (mục 3).
3. MetricX: đã chạy, không đề nghị (mục 7).

## Thay đổi trên nhánh `claude/project-thread-iaroat`

- Chốt trạng thái cũ: sửa tiền tố `\\?\` trước khi mở cơ sở dữ liệu cài đặt, cùng các công cụ `qa/` đang dở dang.
- `backend/cloud_translate.py`: ngân sách âm tiết mặc định bật (`DUB_CLOUD_BUDGET=0` để tắt), `PROMPT_VERSION` v15; cờ `foreign` và `foreign_names`, `BIBLE_VERSION` v7. `backend/refine.py`, `backend/postcheck_rules.py`: cho qua nguồn `foreign`. `backend/profiles/hien-dai.json` version 2.
- Công cụ `qa/`: `speedup_report.py`, `blind_pairs.py`, `bible_effort.py`, `metricx_flag_test.py`.
- `python -m unittest discover -s backend` 166/166 đạt (chạy với `PYTHONUTF8=1`).
