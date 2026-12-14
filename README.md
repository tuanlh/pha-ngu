<div align="center">

# Phá Ngữ

**Phá rào ngôn ngữ, trọn vẹn thước phim.**

Xem phim Trung Quốc bằng tiếng Việt mà vẫn nghe trọn tiếng cười, tiếng khóc, nhạc nền và tiếng động của phim.
Phá Ngữ tự dịch và thuyết minh bằng một giọng đọc bạn chọn, ngay trên máy của bạn.

[Tải về](https://github.com/tuanlh/pha-ngu/releases/latest) · [Âm thanh khác biệt ở đâu](#vì-sao-nghe-phá-ngữ-không-giống-những-bản-thuyết-minh-khác) · [Cách dùng](#cách-dùng-trong-4-bước) · [Câu hỏi thường gặp](#câu-hỏi-thường-gặp)

<img src="docs/images/03-san-sang.png" alt="Màn hình chính của Phá Ngữ: chọn phim, chọn thể loại dịch và bấm Thuyết minh video" width="760">

</div>

## Một cú bấm, ra trọn bộ phim

Bạn chọn tệp MP4. Phá Ngữ nghe thoại, đọc cả chữ Hán trên màn hình, dịch, đọc lại bằng tiếng Việt rồi ghép vào phim. Bạn nhận lại một tệp MP4 có hình ảnh gốc, nhạc gốc và tiếng Việt. Không cần biết tiếng Trung, không cần biết dựng phim.

Phá Ngữ sinh ra để làm thật tốt hai việc mà phần lớn công cụ thuyết minh làm dở: **giữ nguyên không khí của phim** và **dịch cho đúng**.

## Vì sao nghe Phá Ngữ không giống những bản thuyết minh khác

Phần lớn ứng dụng thuyết minh sơ khai mắc một trong hai lỗi.

**Lỗi 1: đè giọng đọc lên âm thanh gốc rồi hạ cả tệp gốc xuống** (người ta gọi là *ducking* thô). Bộ hạ âm chỉ phản ứng sau khi giọng đọc đã cất lên, nên nhạc nền và tiếng động bị nhấn xuống chậm một nhịp, rồi phồng lên ngay khi câu thoại kết thúc. Hiện tượng này gọi là *pumping*: âm thanh cứ "thụp xuống, phồng lên" liên tục. Tai người nghe là thấy nghiệp dư ngay. Ngược lại, nếu hạ quá ít thì nhạc chiến đấu lấn giọng đọc và nghe lâu rất mệt.

**Lỗi 2: xóa hẳn lời thoại gốc và thay bằng giọng đọc.** Phim sạch tiếng, nhưng tiếng cười, tiếng khóc, tiếng thở dài, tiếng hét của diễn viên mất theo. Đó không còn là thuyết minh, mà cũng chẳng thành lồng tiếng. Cảm xúc của cảnh phim đã bị cắt ra khỏi phim.

**Phá Ngữ làm khác.** Âm thanh gốc được tách thành hai lớp độc lập bằng mô hình tách âm BS-RoFormer chạy trên card đồ họa của bạn, sau đó trộn lại cùng giọng Việt thành ba lớp:

| Lớp | Là gì | Phá Ngữ xử lý thế nào |
|---|---|---|
| 1. Nhạc nền và hiệu ứng | Nhạc, tiếng động, tiếng gió, tiếng nổ | **Hạ vừa đủ, theo từng đoạn:** chỉ vài dB ở cảnh yên, tới khoảng 26 dB khi nhạc to. Việc hạ chia theo ba dải tần, nên giọng người nổi lên mà tiếng trầm và tiếng không khí không bị nuốt hết |
| 2. Giọng người gốc | Lời thoại, tiếng cười, khóc, thở dài của diễn viên | **Hạ sâu khi giọng Việt đang đọc** (khoảng 12 đến 34 dB, tùy giọng gốc to hay nhỏ ở đoạn đó) để không tranh với lời thuyết minh, rồi trả về nguyên mức khi giọng Việt dừng |
| 3. Giọng thuyết minh tiếng Việt | Một giọng cho cả phim, mặc định là Hải Đăng | Từng câu được cân về cùng một mức nghe (khoảng −18 LUFS), nên không câu nào to đột ngột hay lí nhí. Cả phim được đưa về khoảng −16 LUFS, đỉnh âm không vượt −1 dBTP sau khi nén AAC |

Vì Phá Ngữ đã biết trước từng câu thuyết minh bắt đầu và kết thúc lúc nào, đường hạ âm được tính sẵn thay vì phản ứng theo: nền hạ xong khoảng 80 ms **trước** âm tiết đầu tiên, giữ thêm một chút sau câu, rồi nhả từ từ (khoảng nửa giây). Các câu sát nhau được nối thành một đoạn hạ liên tục để không giật lên giật xuống. Nhờ vậy:

- **Nhạc nền và tiếng nổ không còn thụp xuống phồng lên**: chuyển động hạ và nâng luôn mượt và đến trước giọng đọc.
- **Nghe rõ giọng Việt, xem lâu không mệt.** Đo trên bốn đoạn mẫu, giọng Việt trội hơn nền (trung vị) 12 đến 15 LU, bản trộn cũ chỉ 5 đến 11,5 LU và có đoạn nhạc chiến đấu chìm giọng.
- **Tiếng cười, tiếng khóc giữa các câu thoại được trả về nguyên vẹn**, vì cả nhạc nền lẫn giọng gốc quay về mức ban đầu lúc giọng Việt im lặng.
- **Vẫn nghe được diễn xuất gốc** thấp thoáng bên dưới lời đọc, nên phim còn hồn, không chỉ còn chữ.
- **Hình ảnh không bị mã hóa lại**: luồng hình được sao chép nguyên si (`-c:v copy`), chất lượng hình không đổi.

Tách âm bằng mô hình AI không hoàn hảo trên mọi cảnh. Cảnh có bài hát hoặc nhiều lớp tiếng chồng lên nhau có thể còn lẫn chút tiếng, nhưng cách trộn ba lớp này giữ cho lỗi nếu có chỉ nằm trong lớp tương ứng, không kéo cả bản nhạc nền chao đảo. Chi tiết kỹ thuật ở [specs/001-dubbing-preview/mix.md](specs/001-dubbing-preview/mix.md).

## Vì sao dịch bằng cloud (DeepSeek) chứ không chạy mô hình dịch trên máy

Phá Ngữ làm hầu hết mọi thứ ngay trên máy bạn: tách âm, nhận dạng tiếng nói, đọc chữ trên hình, phân biệt nam nữ để chọn cách xưng hô, tạo giọng, xuất video. Riêng **bước dịch** thì được giao cho mô hình ngôn ngữ trên cloud, mặc định là **DeepSeek V4.1 Flash**. Đây là lựa chọn có chủ đích: Phá Ngữ từng dịch bằng mô hình chạy cục bộ (Hy-MT2 7B) và đã bỏ hẳn đường đó để chuyển sang cloud.

- **Dịch chính xác hơn hẳn.** Dịch phim cần hiểu cả bộ phim: ai gọi ai là gì, tên nhân vật, địa danh, tước hiệu, thuật ngữ tu luyện, câu nào là đùa, câu nào là thành ngữ. Theo đánh giá của tác giả, DeepSeek V4.1 Flash làm việc này tốt hơn hẳn các mô hình dịch chạy cục bộ mà Phá Ngữ từng dùng.
- **Máy phổ thông không đủ sức.** Mô hình đủ lớn để dịch tốt, và giữ được ngữ cảnh dài của cả bộ phim, đòi hỏi phần cứng lớn. Với card đồ họa phổ biến hiện nay (khoảng 16 GB VRAM) thì chưa có mô hình chạy cục bộ nào đạt chất lượng của DeepSeek. Mà card đó còn phải gánh tách âm, nhận dạng và tạo giọng.
- **Rất rẻ.** Giá niêm yết của DeepSeek cho V4.1 Flash là 0,30 USD cho một triệu token đầu vào, 1,20 USD cho một triệu token đầu ra và 0,006 USD cho phần đầu vào trúng bộ nhớ đệm, giảm một nửa vào giờ thấp điểm ([bảng giá chính thức](https://api-docs.deepseek.com/quick_start/pricing)). Chúng tôi đã dịch thử một đoạn phim 30 phút (602 câu thoại) với đúng cấu hình của ứng dụng: hết **khoảng 0,20 USD ở giá cao điểm**, tức cỡ 5 nghìn đồng, và một nửa số đó ở giờ thấp điểm. Một bát phở đủ để dịch nhiều tập phim như thế; xem chi tiết ở [câu hỏi về chi phí](#dịch-một-bộ-phim-tốn-bao-nhiêu-tiền).
- **Phim vẫn ở trên máy bạn.** Tệp video gốc và âm thanh không bao giờ rời khỏi máy. Chỉ phần chữ lời thoại (cùng khung hình tĩnh 768px của từng câu thoại khi bật nhận người nói bằng hình) được gửi đi dịch.
- **Không bị khóa vào một nhà cung cấp.** Bạn tự nhập địa chỉ API, API key và tên model. Phá Ngữ tự nhận ra kiểu OpenAI hay Anthropic, thử kết nối rồi mới lưu. Muốn đổi sang model khác chỉ cần đổi một dòng cấu hình.

### Dịch có ngữ cảnh, không dịch từng câu rời rạc

Chất lượng bản dịch đến từ việc model được **đọc cả phim**, không phải từ việc dịch câu nào hay câu nấy:

- **Hồ sơ phim (Film Bible).** Trước khi dịch, model đọc toàn bộ lời thoại để lập tóm tắt, danh sách nhân vật, thuật ngữ, các cặp xưng hô (ai gọi ai là gì) và những chỗ chữ hay bị đọc nhầm. Mọi khối dịch sau đó đều bám theo hồ sơ này.
- **Dịch song song mà vẫn nhớ ngữ cảnh.** Phim được chia thành vài phần liền nhau dịch cùng lúc. Trong mỗi phần, mỗi khối thoại được dịch khi model đã thấy nguyên văn và bản dịch của các khối trước; phần sau được xem đoạn cuối của phần trước, và mọi phần dùng chung một hồ sơ phim để giữ tên nhân vật và cách xưng hô nhất quán.
- **Tên người, địa danh ghép theo Hán Việt.** Ứng dụng tự dựng tên theo âm Hán Việt (ví dụ 陈将军 thành Trần tướng quân) rồi đưa vào bản dịch, thay vì để model tự bịa mỗi lần một kiểu. Tên đã chốt ở tập trước được dùng lại ở tập sau của cùng một bộ phim.
- **Hồ sơ theo thể loại.** *Tiên hiệp / Tu tiên*, *Cổ trang*, *Xuyên không* và *Hiện đại* mỗi loại có quy ước xưng hô, tước hiệu, loại địa danh và thuật ngữ riêng. Chọn đúng thể loại hoặc để *Tự động*.
- **Kiểm tra từng câu, tự soát lại.** Sau khi dịch, ứng dụng kiểm tra từng dòng (còn sót chữ Hán hoặc pinyin, từ ngoại lai, bỏ sót phủ định, lẫn xưng hô), cho model đọc lại cả cảnh bằng tiếng Việt rồi dịch lại những câu còn lỗi.

## Nghe đúng, dịch đúng nhờ "bản chép lời chuẩn"

Dịch hay đến mấy mà chép sai lời gốc thì cũng vô ích. Vì vậy Phá Ngữ không dựa vào một nguồn duy nhất:

- **Đọc chữ trên hình (OCR) kết hợp nhận dạng tiếng nói (ASR).** Phụ đề cứng trên màn hình được đọc và đối chiếu với giọng nói. Chữ nào hai nguồn cùng khớp thì tin; chỗ lệch được xử lý theo quy tắc chung, chứ không vá riêng cho từng phim.
- **Sửa nhầm đồng âm.** Tên người, địa danh và từ khó đồng âm được soát lại theo ngữ cảnh của cả phim.
- **Đã đo thật.** Trên sáu đoạn phim thử có phụ đề cứng, mỗi đoạn 30 phút, bản chép lời của ứng dụng lệch khoảng 0,28% số ký tự so với chữ đọc từ khung hình ([QA T067](specs/001-dubbing-preview/qa.md)). Chữ nằm trên hình được kiểm tra, không phải đoán.

## Những điều bạn sẽ thích

- **Xưng hô đúng theo người nói.** Phá Ngữ nhận ra ai đang nói (nam hay nữ) để dịch đúng cách xưng hô: anh, chị, huynh, muội. Cả phim được đọc bằng một giọng thuyết minh duy nhất, mặc định là Hải Đăng, nên nghe liền mạch.
- **25 giọng đọc tiếng Việt (14 nam, 11 nữ).** Nghe thử từng giọng ngay trong ứng dụng rồi chọn một giọng yêu thích. Đọc xong vẫn đổi giọng được mà không phải dịch lại.
- **Phim nằm lại trên máy.** Tách tiếng, nhận dạng, tạo giọng và xuất video đều chạy trên card đồ họa của bạn.
- **Tự tạo mô tả nội dung** cho từng video, để bạn dùng khi lưu trữ hoặc đăng tải.
- **Dừng lúc nào cũng được.** Bấm **Tạm dừng**, tắt máy đi ngủ, hôm sau mở lại và **Tiếp tục** từ chỗ đã lưu. Tệp tạm chỉ được dọn khi mọi bước đã xong.
- **Mã nguồn mở**, theo giấy phép GNU GPL v3. Mọi thứ bạn chạy đều xem và kiểm tra được.

## Xem Phá Ngữ làm việc

<table>
<tr>
<td width="50%"><img src="docs/images/01-chon-phim.png" alt="Trang chọn phim"><br><sub><b>1. Chọn phim.</b> Thả hoặc chọn tệp MP4 tiếng Trung.</sub></td>
<td width="50%"><img src="docs/images/02-giong-doc.png" alt="Hộp thoại chọn giọng đọc"><br><sub><b>Chọn giọng đọc.</b> Nghe thử rồi chọn một giọng đọc.</sub></td>
</tr>
<tr>
<td><img src="docs/images/04-dang-xu-ly.png" alt="Trang xử lý với 7 bước và thanh tiến độ"><br><sub><b>2. Xử lý.</b> Bảy bước hiện rõ, có thanh tiến độ và nút Tạm dừng.</sub></td>
<td><img src="docs/images/05-ket-qua.png" alt="Trang kết quả với nút Phát video và mô tả video"><br><sub><b>3. Kết quả.</b> Phát video, mở thư mục chứa video và đọc mô tả nội dung.</sub></td>
</tr>
<tr>
<td><img src="docs/images/07-doi-giong.png" alt="Hộp thoại Đổi giọng đọc của video đã xuất"><br><sub><b>Đổi giọng đọc.</b> Đọc lại video đã xuất bằng giọng khác; bản dịch được giữ nguyên, video cũ vẫn còn.</sub></td>
<td><img src="docs/images/06-lich-su.png" alt="Trang lịch sử thuyết minh"><br><sub><b>Lịch sử.</b> Mở lại video đã xuất, đọc mô tả, xem thời gian xử lý của từng phim.</sub></td>
</tr>
</table>

## Phá Ngữ làm gì với phim của bạn

| Bước | Việc được làm |
|---|---|
| 1. Chuẩn bị âm thanh | Đọc tệp MP4 và lấy âm thanh ra |
| 2. Tách 3-stem âm thanh | Tách giọng người khỏi nhạc nền và hiệu ứng |
| 3. Nhận dạng tiếng Trung & Nam/Nữ | Chép lại lời thoại tiếng Trung, đọc chữ Hán trên hình, nhận ra giọng nam hay nữ |
| 4. Dịch sang tiếng Việt | Dịch theo ngữ cảnh cả phim và thể loại, soát lại tên riêng và thuật ngữ |
| 5. Tạo giọng thuyết minh | Đọc lời dịch bằng giọng bạn chọn, vừa khung thời gian của câu thoại |
| 6. Tạo mô tả video | Viết đoạn mô tả nội dung để bạn dùng khi đăng hoặc lưu trữ |
| 7. Trộn 3-stem và xuất MP4 | Trộn ba lớp âm thanh như mô tả ở trên, giữ nguyên hình, xuất MP4 |

## Cần gì để chạy

- Windows 64-bit (đã chạy thử trên Windows 11).
- Card đồ họa NVIDIA có trình điều khiển hỗ trợ CUDA 12.8 (dòng RTX là phù hợp nhất; mức VRAM tối thiểu chưa được đo).
- Khoảng 25 GB trống và kết nối mạng cho lần mở đầu tiên (tải khoảng 11 GB thành phần chạy và mô hình).
- Một dịch vụ dịch kiểu OpenAI hoặc Anthropic: địa chỉ API, API key và tên model. Phá Ngữ gợi ý sẵn `deepseek-v4.1-flash`.

## Cài đặt

1. Vào trang [Releases](https://github.com/tuanlh/pha-ngu/releases/latest) và tải `PhaNgu-Setup-<phiên bản>.exe`. Bộ cài chỉ khoảng 150 MB và không cần quyền quản trị.
2. Chạy bộ cài rồi mở **Phá Ngữ**. Windows SmartScreen có thể cảnh báo vì ứng dụng chưa được ký mã; chọn **Thông tin thêm → Vẫn chạy**.
3. Ở lần mở đầu tiên, một cửa sổ dòng lệnh tải Python, PyTorch và các mô hình về `%LOCALAPPDATA%\PhaNgu` (khoảng 11 GB). Nếu mạng đứt, mở lại ứng dụng để tải tiếp phần còn thiếu.
4. Mở **Cài đặt nâng cao → Dịch bằng cloud**, nhập địa chỉ API, API key và model, bấm **Kiểm tra kết nối**. Chỉ cần làm một lần.

Muốn cập nhật, tải bộ cài mới và chạy đè lên; lịch sử và cài đặt được giữ nguyên.

## Cách dùng trong 4 bước

1. Bấm **Chọn video** (hoặc thả tệp MP4 vào cửa sổ).
2. Chọn **Thể loại dịch** nếu biết phim thuộc loại nào, và giữ **Ưu tiên phụ đề khi dịch** để dùng cả chữ trên hình.
3. Bấm **Thuyết minh video** và theo dõi bảy bước. Có thể **Tạm dừng** bất cứ lúc nào.
4. Khi xong, bấm **Phát video**. Tệp kết quả nằm cạnh phim gốc, ví dụ `Phim.mp4` thành `Phim_thuyetminh.mp4`.

Muốn đổi giọng, mở **Cài đặt nâng cao → Giọng đọc**, bấm **Nghe thử** rồi chọn một giọng. Với video đã xuất, bấm **Đổi giọng đọc** ở trang kết quả để đọc lại bằng giọng khác (chỉ bước đọc, trộn và xuất chạy lại).

## Câu hỏi thường gặp

### Dịch một bộ phim tốn bao nhiêu tiền?

Phá Ngữ miễn phí, chỉ có bước dịch dùng API của bạn và tính tiền theo lượng chữ. Số đo thật: dịch một đoạn phim 30 phút gồm 602 câu thoại (cấu hình mặc định của ứng dụng: DeepSeek V4.1 Flash, mức suy nghĩ thấp, dịch tuần tự có toàn bộ lịch sử) dùng 405.715 token đầu vào (trong đó 157.440 token trúng bộ nhớ đệm) và 101.073 token đầu ra. Theo [bảng giá chính thức của DeepSeek](https://api-docs.deepseek.com/quick_start/pricing) (đo ngày 9/12/2026), đoạn đó tốn **khoảng 0,20 USD ở giờ cao điểm và khoảng 0,10 USD ở giờ thấp điểm**, tức vài nghìn đồng.

Vì mỗi khối dịch được xem lại phần đã dịch trước đó, chi phí tăng nhanh hơn một chút so với độ dài phim, nên phim dài vài giờ sẽ tốn nhiều hơn nhân tuyến tính. Dù vậy, nếu một bát phở khoảng 50 nghìn đồng thì vẫn dịch được cỡ chục tập phim 30 phút. Với mức giá này, chọn bản dịch tốt đáng hơn việc tiết kiệm thêm. Nếu bạn dùng nhà cung cấp trung gian, giá có thể khác bảng giá gốc.

### Phim của tôi có bị gửi lên mạng không?

Không. Tệp video gốc và âm thanh luôn nằm trên máy. Chỉ phần văn bản lời thoại (cùng khung hình tĩnh 768px của từng câu thoại khi bật nhận người nói bằng hình) và mô tả được gửi tới dịch vụ dịch mà bạn cấu hình. Key của bạn lưu cục bộ, không đi cùng dòng lệnh.

### Tôi có cần biết tiếng Trung không?

Không. Phá Ngữ nhận dạng và dịch lời thoại cho bạn.

### Tiếng cười, tiếng khóc của diễn viên có còn không?

Còn. Giọng gốc của diễn viên và nhạc nền được giữ ở mức nguyên bản mỗi khi giọng Việt không đọc. Khi giọng Việt đang đọc, giọng gốc chỉ được hạ chứ không tắt, và nhạc nền hạ vừa đủ để giọng Việt rõ. Chi tiết ở phần [âm thanh](#vì-sao-nghe-phá-ngữ-không-giống-những-bản-thuyết-minh-khác).

### Một phim dài mất bao lâu?

Thời gian tăng theo độ dài phim và phụ thuộc card đồ họa lẫn tốc độ dịch vụ dịch. Trên máy phát triển, đoạn mẫu 75 giây xử lý xong trong khoảng 2 phút (như ảnh ở trên). Riêng bước dịch một đoạn 30 phút (602 câu) mất khoảng 15 phút trên dịch vụ thử của chúng tôi. Bạn có thể **Tạm dừng** và tiếp tục sau, kể cả sau khi tắt máy.

### Vì sao ứng dụng cần tải 11 GB ở lần đầu?

Các mô hình nhận dạng tiếng nói, nhận dạng chữ, tách âm thanh và tạo giọng chạy trên máy bạn nên cần được tải về một lần. Từ lần sau không cần tải nữa.

### Dữ liệu của tôi nằm ở đâu? Gỡ cài thế nào?

Mọi thứ nằm trong `%LOCALAPPDATA%\PhaNgu` (công việc, lịch sử, cài đặt, mô hình). Gỡ Phá Ngữ trong Cài đặt của Windows; bộ gỡ hỏi bạn có xóa thư mục dữ liệu này không (mặc định là giữ).

### Có dịch được video không phải MP4 không?

Hiện ứng dụng nhận tệp MP4. Nếu phim ở định dạng khác, hãy đổi sang MP4 trước.

### Bản dịch có đúng tuyệt đối không?

Không có bản dịch tự động nào hoàn hảo. Phá Ngữ đối chiếu lời thoại với chữ trên hình, soát lại tên riêng và kiểm tra từng câu để giảm lỗi, nhưng bạn nên nghe thử trước khi đăng phim đi nơi khác.

## Giấy phép và thành phần bên thứ ba

Phá Ngữ là phần mềm tự do theo [GNU GPL v3](LICENSE). Danh sách thành phần và mô hình đi kèm hoặc được tải về, cùng giấy phép của từng thứ, nằm ở [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Dành cho người phát triển

Chạy từ mã nguồn, kiểm thử, dựng bộ cài, phát hành và cách chụp lại ảnh giao diện: [docs/phat-trien.md](docs/phat-trien.md). Tài liệu thiết kế: [Constitution](.specify/memory/constitution.md) · [Đặc tả](specs/001-dubbing-preview/spec.md) · [Bằng chứng QA](specs/001-dubbing-preview/qa.md).
