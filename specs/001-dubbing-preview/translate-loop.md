# Vòng kiểm thử và sửa lỗi dịch trên transcript chuẩn

Giao cho luồng chạy trên cloud. Không cần GPU, không cần video.

## Yêu cầu của Tuan (2026-12-08)

- Chạy kiểm thử và sửa lỗi dịch liên tục đến khi hết lỗi.
- Bỏ giới hạn "kiểm chứng độc lập tối đa 2 vòng" cho vòng lặp này: kiểm chứng, sửa và kiểm chứng lại đến khi đạt.
- Mức suy nghĩ của model là `low` (mặc định trong mã).

## Đầu vào

`qa/gold/<đoạn>/asr.json` và `subtitles.json` của sáu đoạn 30 phút (`p1t1 p1t2 p2t1 coc luu van`), tên video ở `qa/gold/clips.json`. Transcript là kết quả OCR + ASR của app, đã sửa những chỗ khác với khung hình (`qa/gold/corrections.json`).

- Dòng không có `subtitle_primary` chỉ nghe được từ ASR (hình không có phụ đề). Chữ nguồn của các dòng này có thể sai: đừng tính lỗi của chữ nguồn thành lỗi dịch.
- Không sửa transcript để che lỗi dịch. Nếu transcript sai thật, sửa `asr.json` của đoạn đó, thêm mục tương ứng vào `corrections.json` và ghi lý do.

## Môi trường

Python 3.12. Bước dịch chỉ cần:

```
pip install pypinyin==0.55.0 opencc-python-reimplemented==0.1.7 pillow numpy==2.2.6
```

Biến môi trường (đặt trong cấu hình môi trường, không đưa vào Git, dòng lệnh hay log):

| Biến | Giá trị |
|---|---|
| `DUB_CLOUD_BASE_URL` | Base URL của proxy đang dùng trong app |
| `DUB_CLOUD_API_KEY` | `placeholder` khi key nằm trong Network secrets (nên dùng), nếu không thì key của Tuan |
| `DUB_CLOUD_MODEL` | `deepseek-v4.1-flash` |
| `DUB_CLOUD_MAX_CONCURRENT` | `3`, không tăng (giới hạn để giữ tài khoản) |

Network secrets của môi trường: loại Bearer, website là host của proxy, giá trị là key. Key khi đó không nằm trong máy ảo.

Mạng của môi trường phải cho phép truy cập host của proxy. Nếu máy chỉ ra ngoài qua HTTP proxy, client dùng `HTTPS_PROXY`/`NO_PROXY` của môi trường.

Trước vòng đầu, kiểm tra kết nối (không in biến môi trường ra log):

```
python backend/worker.py cloud-check --output work/cloud-check.json
```

Nếu key nằm trong Network secrets mà API trả 401 hoặc 403 thì báo Tuan (tài liệu không nói proxy có thay header `Authorization` do client gửi hay không), đừng tự tìm cách khác để lấy key.

## Lệnh

```
python qa/translate_gold.py work/loop/r1              # cả sáu đoạn, hoặc thêm tên đoạn
python qa/cloud_review.py sheet work/loop/r1/luu      # bản đọc song ngữ để soát
python qa/cloud_review.py prompt work/loop/r1/luu 42  # prompt và câu trả lời của dòng 42
python -m unittest discover -s backend -p "test_cloud.py"
python -m unittest discover -s backend -p "test_postcheck.py"
python -m unittest discover -s backend -p "test_profiles.py"
```

## Một vòng

1. Dịch, rồi đọc soát toàn bộ bản dịch, ghi từng lỗi theo mức nặng / vừa / nhẹ.
2. Truy nguyên nhân bằng `prompt` trước khi sửa.
3. Sửa tổng quát cho mọi phim (không ghi cứng tên, câu thoại của một phim), thêm test hồi quy, tăng `PROMPT_VERSION` trong `backend/cloud_translate.py` khi prompt hoặc logic sửa dòng thay đổi.
4. Chạy lại test và các đoạn bị ảnh hưởng, so với vòng trước (đọc mù khi đánh giá một thay đổi prompt).
5. Kiểm chứng độc lập, ghi bằng chứng vào `qa.md`.

Tham số đã thử thì không cần đo lại: lô 80 dòng; mức suy nghĩ trên Lưu Dân phút 12–22 cho tỷ lệ lỗi tắt 11,4 %, `low` 4,5 %, `medium` 4,1 %, `high` 3,2 %.

## Điều kiện dừng

Model trả lời khác nhau giữa các lần chạy, nên "0 lỗi ở mọi lần chạy" không bảo đảm được. Dừng khi hai vòng đủ sáu đoạn liên tiếp không còn lỗi nặng và không còn kiểu lỗi vừa nào lặp lại, rồi báo Tuan tỷ lệ lỗi còn lại và loại lỗi.

### T131 — Ràng buộc chiều nghĩa

V43 kiểm lỗi đổi chủ thể chịu kiểm tra thành hành động khó thực hiện ở cả câu đơn và câu ghép, dùng chung với hậu kiểm. Cùng cơ chế sửa lại và dừng của T129. Phiên bản prompt mới tách checkpoint bản dịch cũ. Xem [QA T131](qa.md#t131--đo-hiệu-năng-qa).

### T131 — Tự nhận vai trong câu ngắn

V44 giữ chủ thể ngôi thứ nhất khi lược cụm tự mô tả. Nếu nguồn cho biết chính người nói là kẻ mạo danh mà lượt soát lại biến họ thành người bị mạo danh, không nhận đề xuất và gửi lại để dịch. Chặn khi vẫn đảo vai sau các lượt sửa. Dùng chung bộ kiểm khi hậu kiểm. Không áp đặt nhân vật hay cách dịch cố định.

### T132 — Chuẩn bị ảnh trước Vision

Chỉ thời điểm cắt ảnh thay đổi. Dùng cùng mốc giữa lời, lệnh FFmpeg và đường dẫn ảnh. Việc sửa tên sau Bible không đổi mốc thời gian. Vision vẫn rà lại các tệp thiếu và dùng đúng Bible đã hợp nhất với Project. Dịch, sửa và review giữ nguyên điều kiện, giới hạn phiên và số yêu cầu đồng thời. Dùng `DUB_AGY_PREFETCH=0` để đối chứng tuần tự.

V45 xử lý đại từ đứng riêng nối ngay câu phản ứng khi Vision mức vừa mâu thuẫn với hai câu lân cận và Bible có cặp đối ứng. Sau review áp dụng cặp xưng hô Project đã khóa cho đại từ số ít rõ nghĩa khi nhãn dịch trùng Vision mạnh. Giữ nguyên lời đã xác nhận, nhãn yếu, độc thoại và trường hợp không rõ người nghe. Không ghi đè checkpoint cũ hay sửa tệp dịch thủ công.

### Rà vai sau T133

V46 giữ cùng người nói giữa lệnh ngăn người thứ ba bỏ đi và lời giải thích nối ngay rằng người đó toan bỏ trốn. Chỉ sửa khi người bị gán nhầm vừa nói sẽ rời đi, hai câu có cùng người nghe, đại từ khớp và không có xác nhận tay hoặc nhãn Vision mạnh mâu thuẫn. Áp dụng khi chuẩn bị gợi ý Vision và lúc chốt nhãn từ lượt thoại. Phát lại nhãn đã lưu xác nhận ca lỗi, không ghi lại bản dịch cũ. [QA](qa.md#ab-cô-lập-lịch-vision-trên-cùng-296-ảnh)

V47 mở rộng ca đại từ đứng riêng của V45 cho góc nhìn trước đó có nhãn mức vừa. Cần thêm một câu tiếp nối với nhãn mạnh của cùng người đáp, giọng tương hợp và cách nhau tối đa 900 ms. Không sửa nếu có xác nhận tay. [QA](qa.md#kiểm-thật-v46-sau-khi-hạn-mức-mở-lại)

## E tự chủ Windows

Dùng launcher E trong qa cho phiên mới. Không giới hạn công cụ, shell, scratch hoặc đường dẫn. Chỉ giao nguồn được duyệt, không tiết lộ kho chuẩn. Cùng quyền Windows không cách ly được đáp án. Giữ cổng dừng, đo và kiểm out/final.tsv theo [kế hoạch](plan.md#bảng-chuẩn-codex).

## Rà lượt thoại ngày 26/12

Tách người nói, người nghe và người được nhắc. Kiểm lời đáp qua nhiều thẻ, kể cả câu tự hỏi. Giữ ? cho vai thiếu căn cứ. Thử reviewer chỉ trong QA.

Phiên tự chủ một nhiệm vụ dùng [hợp đồng tệp](contracts/stages.md#hợp-đồng-tự-chủ-một-nhiệm-vụ). Chat nhiều lượt vẫn trao đổi NDJSON. Năm hướng nghiên cứu tách khỏi thay đổi vận chuyển mục tiêu.

GUI mặc định chọn E cho job mới. AGY tự quyết định có ủy quyền hay không. Sai ID, thời gian hoặc cấu trúc bàn giao làm dừng job. Chỉ chuyển sang chat cho job mới khi người dùng chọn, hoặc giữ chat cho job cũ.

## Audit 29

Dùng qa/locked_smoke.py với tham số --model để kiểm E trên Windows. Luôn tạo Project thử riêng, một câu và ảnh giữ chỗ. Không dùng giá trị dịch giả để đánh giá chất lượng. Chỉ kiểm luồng, cấu hình, biên nhận và điểm dừng.

### E thường
Xem [hợp đồng hiện hành](contracts/stages.md#agy-tự-quyết-quy-trình-dịch).

## AGY tự quyết quy trình dịch

E thường thay các bước bắt buộc ở trên bằng mục tiêu toàn job và hợp đồng tệp cuối. AGY có thể xem lại mọi câu, dùng công cụ hoặc agent con, sửa Bible kể cả sau bản dịch. App không tự sửa câu của AGY ngoài xác nhận tay. Không dùng phiên chat để dịch thử trước job E.

## Vai trò biên dịch phim trong E

Giao vai trò chuyên gia điện ảnh, giữ độ tự nhiên, cảm xúc, ngữ cảnh văn hóa, quan hệ và dụng ý nguyên tác xuyên suốt. Cách thực hiện do AGY chọn.

Khi xưng hô thay tên riêng, kiểm cặp vai tại câu dẫn quan hệ và tên chính từ hồ sơ có chứng cứ chữ. Nhãn không thay cho dẫn chứng tên.

Giữ phân biệt chứng cứ tên bằng chữ và gợi ý dựa trên ảnh. Không bịa xưng hô ngược chiều.

## QA Helium High 4×4

Chạy QA riêng khi có phê duyệt. Đặt PYTHONPATH=backend;qa và dùng python qa/grid4_trial.py --help. Mỗi phiên tự chọn công cụ và cách biên tập. Đo mức sửa từ những phiên bản final.tsv quan sát được, không coi đó là bằng chứng đã đọc từng dòng. So USD theo đơn giá riêng cho input, output gồm suy luận và cache đọc. Không suy chi phí từ phần trăm quota.

## Mặc định E 4×4 cho job mới

Job E mới dùng gemini-helium-high theo mặc định. Một phiên tự chủ cho cả job, đọc lại và biên tập trước khi giao. Không cần phân vai, Bible hay ảnh đơn. Cấu hình đã lưu và snapshot job cũ vẫn có hiệu lực.

## Video độc lập từ 27/12/2026

Dịch và biên tập theo từng video. E dùng hợp đồng 4×4 kể cả khi bước dịch của job cũ chưa xong. Không dùng Bible trong bất kỳ chế độ nào.

## E tự biên tập A + B + C từ 28/12/2026

Một phiên Helium High dịch và tự biên tập. Khi bật Vision, agent tự chọn bảng 4×4 cần xem. Đọc câu hỏi, lời đáp và phản ứng theo cảnh. Kiểm ý tự thêm (A), thử cách hiểu khác (B), đọc trọn lời rồi phân bổ về từng dòng (C). Giữ mâu thuẫn có thật của phim và các xác nhận tay. Bàn giao bản cuối, không yêu cầu bảng vai hay ghi chú ảnh.

## Giao diện dịch và phát hành 0.5.0 · 28/12/2026

Trong giao diện, Dịch và tự biên tập tương ứng E một phiên. Chat nhiều lượt hiển thị số luồng và lựa chọn thể loại. Mặc định áp dụng khi chưa có lựa chọn riêng.
