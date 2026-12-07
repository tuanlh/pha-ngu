# Hậu kiểm OCR, ASR và dịch theo thể loại

## Thiết kế thí nghiệm ngày 06/12/2026

Năm đoạn 00:00–10:00 đại diện cho năm tệp nguồn khác nhau. Cóc Vàng, Linh Hồ P1T1 và Lưu Dân cũng xuất hiện trong thư mục samples. Mỗi MP4 cắt bằng stream copy dài 600,033 giây theo ffprobe. Thí nghiệm lấy những lượt thoại kết thúc trong 600 giây đầu. Ba tập Linh Hồ cùng một loạt phim nên không thể xem năm đoạn là năm thế giới truyện độc lập.

So sánh cặp dùng cùng Hy-MT2, seed, câu nguồn, các câu bên cạnh và hồ sơ phim đã lưu. Mỗi đoạn chia ba khoảng 200 giây, trong từng khoảng ưu tiên thuật ngữ thể loại, sau đó đến câu chứa xưng hô, rồi câu gần trung điểm. Bộ này chủ ý tìm lỗi. Hồ sơ đối chứng có thể đã học thông tin ngoài phút thứ mười từ lần chạy 20–30 phút trước. Lượt chạy worker đầy đủ ở thí nghiệm riêng xây dựng hồ sơ mới, chỉ từ transcript 10 phút, bật profile cổ trang. Hai phép đo trả lời hai câu hỏi khác nhau.

## Cách quy lỗi

1. Lấy mốc theo thời gian trước khi xem đầu ra, kể cả đoạn im lặng, chuyển cảnh và lời nói không có chữ. Lấy thêm mẫu theo rủi ro như phủ định, tên gần âm, chức danh, số lượng, chủ thể bị lược và đổi người nghe. Báo riêng hai nhóm.
2. Đọc chữ trên ảnh gốc và chép lời nghe được độc lập. Giữ cả hai bản nếu phụ đề viết khác lời nói. Đánh dấu không rõ khi tiếng bị lấn hoặc chữ không đọc được. Chấm OCR so với chữ nhìn thấy, ASR so với lời nghe. Với mẫu đủ lớn, tính CER theo tổng số lần thêm, xóa, thay ký tự chia tổng số ký tự tham chiếu. Công bố cách chuẩn hóa dấu câu, chữ số và giản/phồn. Đo riêng bỏ sót cả câu, câu thừa và sai biên thời gian.
3. Đối chiếu nguồn sau ghép, kết quả sửa đồng âm và câu Trung cuối đưa vào dịch. Nếu ASR sai nhưng ghép đã khôi phục đúng thì lỗi nhận dạng đã được chặn. Nếu cả hai nguồn đúng mà bước ghép bỏ mất chủ thể thì ghi lỗi tại bước ghép. Giữ mốc bắt đầu, kết thúc, ảnh và audio trong cùng hồ sơ.
4. Trước khi đọc hai bản Việt, ghi ý bắt buộc của cảnh: ai nói với ai, ai thực hiện hành động, khẳng định/phủ định, số lượng, tên, chức danh, nơi chốn và mệnh đề lệ thuộc. Đọc cả lời đáp hoặc xem tiếp đến lúc xác định được đối tượng. Khi so sánh, giấu tên profile và hoán đổi vị trí hai bản. Chấm theo ý nghĩa, cho phép nhiều cách diễn đạt. Người thứ hai xử lý các ca bất đồng có thể đổi nghĩa. Tách lỗi nguồn, lỗi nghĩa/thuật ngữ và lỗi văn phong. Đây là cách áp dụng hậu kiểm theo ngữ cảnh từ [Freitag và cộng sự](https://aclanthology.org/2021.tacl-1.87/).
5. Sai nhân vật, đảo chủ thể/đối tượng, rớt phủ định hoặc đổi sự kiện là lỗi nghĩa nặng. Lỗi mất chi tiết phụ hoặc văn nói gượng ghi riêng. Tên nhất quán nhưng gán sai nhân vật vẫn là lỗi. Lưu câu tham chiếu và mức chắc chắn. Khi âm thanh hoặc ngữ cảnh chưa đủ, để trạng thái chờ. Hàng đợi cảnh báo chỉ ưu tiên chỗ cần xem. Chỉ tính kết quả trên câu đã được chấm, báo số câu chưa chấm.

## Bằng chứng trên hình và các mảnh ASR

Đã đọc 15 ảnh tại trung điểm câu. OCR lưu đúng phần chữ và chữ số trên cả 15 ảnh sau khi bỏ dấu câu/khoảng trắng. Cóc Vàng khung dọc có chữ ở khoảng hai phần ba chiều cao, cần xem cả khung để tránh bỏ sót. Thử thêm 00:37 và 07:33 độc lập với danh sách câu trên mỗi phim. Bảy mốc có chữ khớp và hai mốc không thấy phụ đề, dữ liệu cũng trống. Riêng Linh Hồ P1T2, cue bắt đầu ở 07:33,000 khi ảnh còn trống; 07:33,100 đã hiện “就驻扎在远处”. Đây là lệch biên khi lấy mẫu, chưa có căn cứ đổi mô hình nhận chữ.

| Mẫu và mốc | Bằng chứng | Kết luận |
|---|---|---|
| Linh Hồ P1T1 08:21 | Hình ghi 煮食、清圈, phần ASR ghép ghi 主食清泉. | Nguồn OCR giữ được nghĩa nấu ăn và dọn chuồng. “Nấu nướng dọn dẹp” còn làm mất chi tiết chuồng ở bước dịch. |
| Linh Hồ P2T1 08:17 | Hình ghi 神识, mảnh ASR ghi 身世. | Nguồn sau ghép chọn 神识. Hai chế độ dịch đều ra “thần thức”. |
| Cóc Vàng 05:09 | Hình ghi 小满你怎么了, mảnh ASR thiếu 你. Mẹ gọi con, con đáp bằng 娘 sau khoảng tám giây. | Câu nguồn sau ghép đủ chữ. “Cậu” và “nàng” sai quan hệ. Phải chấm riêng đại từ và việc giữ tên Tiểu Mãn. |
| Linh Hồ P2T1 01:16 | Cả chữ và mảnh ASR có 力量却不如我. Cảnh đang đối đầu. | 我 là đối tượng so sánh. Thêm “tôi” làm chủ thể khiến nhân vật tự so với mình. |
| Linh Hồ P1T2 08:32 | Hình và mảnh ASR đều có 五行. | Bản dịch thiếu “ngũ hành” là lỗi dịch. Khi có đủ từ, vẫn cần xét “ngũ hành” bổ nghĩa cho nhóm dược liệu hay cho đan. |

Các mảnh subtitle_asr có thể thiếu đầu/cuối câu hoặc gồm nhiều lượt. Chưa có bản chép âm thanh bởi người nghe độc lập, vì thế chưa có số CER đủ căn cứ cho ASR. Worker ASR mới lưu asr.raw.json ngay sau bước căn thời gian để tách lỗi nhận dạng khỏi lỗi ghép. Báo cáo HTML phát video gốc từ ba giây trước từng câu, đối chiếu văn bản OCR, ASR, nguồn sau ghép, nguồn dịch và bản Việt. Có thể phát liên tục để tìm cả những lượt bị bỏ qua.

## Chạy lại

Dùng qa/genre_audit.py OUTPUT.json JOB... để so sánh cặp bằng GPU trên các thư mục job có đủ stage. Dùng qa/scene_review.py VIDEO.mp4 JOB OUTPUT.html để tạo bản đọc/nghe tại máy. Cả hai đọc dữ liệu tại chỗ. Giữ thứ tự chạy GPU tuần tự. Trong work/qa-genre-first10 có năm MP4, ảnh, âm thanh và các JSON kết quả thí nghiệm.

## Tên riêng, địa danh và cấp bậc

Trong lần chạy mới, hồ sơ đã tách đúng họ kép trong 司马义 → Tư Mã Nghĩa. Tuy nhiên bộ chuẩn hóa tên ghi 齐王殿下 thành “Đích Vương Điện Hạ”, rồi bộ dịch dùng lại trong bốn câu ở Linh Hồ P1T2. Cách gọi thích hợp là “Tề vương điện hạ”. Đây là lỗi tại bước đặt tên Việt trong hồ sơ, sau đó lan sang dịch dù tên được dùng nhất quán. Vì vậy, kiểm đếm số cách viết khác nhau của một tên sẽ bỏ sót lỗi này.

Bước cải tiến có thể kiểm chứng riêng là tách tước và hậu tố kính xưng khỏi phần tên trước khi tra âm. Với địa danh, lưu riêng phần tên và loại địa điểm như thôn, thành, quận để phân biệt tên người với nơi chốn. Mỗi mục cần có chữ Hán, loại thực thể, cách đọc đã chấp nhận, biến thể và mốc xuất hiện làm bằng chứng. Có thể dùng dữ liệu đọc chữ của Unihan làm nguồn gợi ý, kết hợp từ điển Hán–Việt và ngữ cảnh cho chữ đa âm, tên quy ước hay chữ giản thể. Cần thẩm định trên tên và địa danh chưa dùng khi xây profile. [Unicode UAX #38](https://www.unicode.org/reports/tr38/#kVietnamese)

Khi thử profile tiếp theo, giữ một tập phim khác thể loại và một bộ cảnh xuyên không đổi bối cảnh ngay trong phim. Một nhân vật hiện đại nói chuyện với người cổ đại có thể đổi cách xưng giữa hai lượt. Đánh giá tên nhân vật, địa danh, tước hiệu, thuật ngữ tu luyện và quan hệ giao tiếp riêng. Dùng cùng glossary theo phim cho hai phía khi thử riêng tác động của profile.

## Kết quả chạy lại và giới hạn

Chạy lại OCR CPU ở độ phân giải gốc của 25 ảnh bằng nhánh nhận dạng nhanh và xác minh. 22 khung có chữ khớp nội dung đã đọc sau khi chuẩn hóa dấu câu, ba khung trống được trả về chuỗi rỗng. Sai khác ở đúng 07:33,000 thuộc mốc cue đã lưu. Số mẫu này chưa đo được tỷ lệ bỏ sót phụ đề trên trọn phim.

Ở bản dịch Cóc Vàng từ worker, “Tiểu Mãn, con bị sao vậy?” giữ cả tên và vai mẹ–con. Tuy nhiên nhãn quan hệ trung gian lại là child_to_mother; bản Việt đúng ở câu này chưa chứng minh bộ nhận vai đúng. Ở Linh Hồ P2T1, thêm gợi ý so sánh giúp câu thử riêng thành “Cảnh giới Trúc Cơ hậu kỳ mà sức mạnh lại không bằng tôi”. Khi dịch cả cảnh, lỗi “Tôi … không bằng tôi” quay lại. Bản QA đánh dấu cấu trúc so sánh này để rà. Chưa thể xem lỗi chủ thể đã được khắc phục trong luồng ứng dụng.

Ở Linh Hồ P1T2, “ngũ hành” xuất hiện trở lại trong bản dịch đầy đủ, nhưng vị trí từ còn cho phép hiểu sai thành thuốc Trúc Cơ thuộc ngũ hành. Cách diễn đạt sát hơn là “Hỏa Linh Thảo là một trong các vị chủ dược ngũ hành dùng để luyện Trúc Cơ Đan”. Ở 01:06 của cùng tập, bản đầy đủ giữ số người và cảnh giới nhưng đánh mất hành động giết trong câu 9个人追着20多个筑基杀. Đây là các lỗi nghĩa có thể lọt qua cả kiểm tra thuật ngữ lẫn kiểm tra đại từ.

Bộ luật từ những phiên bản trước còn có ví dụ và cách sửa riêng theo phim trong normalize_dialogue, GLOSSARY và DIRECT_TRANSLATIONS. Cả hai nhánh thí nghiệm đều đi qua các luật cũ. Vì vậy kết quả trên phim đã dùng để phát triển có thể tốt hơn phim mới. Các thay đổi profile đợt này dùng đặc điểm ngôn ngữ và thể loại, không đưa tên nhân vật hay câu thoại từ năm tệp vào bộ luật mới.

| Phim | Lượt đã dịch | Lượt có phụ đề làm nguồn chính |
|---|---:|---:|
| Cóc Vàng | 192 | 186 |
| Linh Hồ P1T1 | 235 | 227 |
| Linh Hồ P1T2 | 282 | 274 |
| Linh Hồ P2T1 | 233 | 231 |
| Lưu Dân | 256 | 250 |
| Tổng | 1.198 | 1.168 |

Tất cả 1.198 lượt khớp mốc đầu vào. Không thấy chồng mốc hay cảnh báo Pinyin, tiếng Anh và phủ định của các bộ dò hiện có. Câu so sánh bị đảo chủ thể và bốn câu chứa tên sai vẫn lọt. Chưa có chấm độc lập toàn bộ 1.198 lượt. Bản TTS và bản trộn không nằm trong thí nghiệm.

Chạy lại riêng chín ca hồi quy với hồ sơ cũ và tối đa bốn câu Việt đi trước. Tám bản trả đúng từng chữ như đầu ra lưu trước đó, gồm thán từ, phủ định, xưng hô nương nương, biệt danh, quan huyện, quân Trấn Quốc, làng Liễu Khê/vị đắng chát và cóc vàng ba chân. Một câu giữ “Kim Đan” nhưng thêm đuôi hỏi “thì sao?”; cần xem cả mệnh đề liền sau để chấm giọng điệu. Bằng chứng cặp lưu tại work/qa-genre-first10/regression.json.
