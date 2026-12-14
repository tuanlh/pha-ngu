<div align="center">

# Phá Ngữ

**Phá rào ngôn ngữ, trọn vẹn thước phim.**

Ứng dụng Windows mã nguồn mở tự động dịch và thuyết minh phim Trung Quốc sang tiếng Việt — đặc biệt tối ưu cho dòng phim **tiên hiệp, tu tiên, cổ trang** — giữ trọn tiếng cười, tiếng khóc, nhạc nền và tiếng động của phim gốc.

[Tải về](https://github.com/tuanlh/pha-ngu/releases/latest) · [Bài toán dịch phim tu tiên](#vì-sao-nhiều-bản-thuyết-minh-ai-dễ-làm-người-xem-tuột-cảm-xúc) · [Cách Phá Ngữ giải quyết](#phá-ngữ-giải-quyết-tận-gốc-bằng-cách-nào) · [Bài học thực nghiệm](#những-bài-học-đắt-giá-từ-thực-nghiệm) · [Âm thanh 3 lớp](#âm-thanh-3-lớp--giữ-trọn-không-khí-và-cảm-xúc-gốc) · [Cách dùng](#cách-dùng-trong-4-bước) · [Câu hỏi thường gặp](#câu-hỏi-thường-gặp)

<img src="docs/images/03-san-sang.png" alt="Màn hình chính của Phá Ngữ: chọn phim, chọn thể loại dịch và bấm Thuyết minh video" width="760">

</div>

## Vì sao nhiều bản thuyết minh AI dễ làm người xem "tuột cảm xúc"?

AI phát triển rất nhanh, chỉ cần vài đoạn mã nối API nhận dạng giọng nói, dịch máy và đọc văn bản (TTS) là có thể ghép ra một video thuyết minh. Nhưng **làm ra một công cụ chạy được** và **làm ra một bộ phim xem không bị tụt cảm xúc** là hai chuyện hoàn toàn khác nhau — nhất là với phim Trung Quốc thể loại **tiên hiệp, tu tiên, cổ trang**:

- **Loạn xưng hô và đảo vai vế:** Đệ tử vừa gọi sư phụ là *"ngươi"*, câu sau bề dưới lại tự xưng *"ta"* với thượng cấp; hai nhân vật đang *"huynh – đệ"* bỗng nhảy sang *"anh – em"* hoặc *"bạn"*; hễ cảnh chuyển góc máy nhanh là mô hình nhận nhầm ai đang nói với ai.
- **Tên riêng, tông môn, đan dược mỗi lúc một kiểu:** Nhiều phim Trung có phụ đề cứng được tạo bằng nhận dạng giọng nói tự động, nên ngay chữ Hán trên màn hình cũng bị sai đồng âm (cùng một nơi lúc viết *An Xương Huyện*, lúc thành *An Thành / An Bình / An Dương*; cùng một viên đan lúc thành *Bồi Nguyên Cố Bản Hoàn*, lúc thành *Cố Bảo / Cố Bổ*; *Đạo Huyền Tông* thành *Đạo Nguyên Tông*). Nếu dịch từng câu rời rạc, bản tiếng Việt sẽ nhảy tên liên tục.
- **Âm thanh thô, mất hồn phim:** Phần lớn công cụ sơ khai hoặc chỉ nén cả tệp âm thanh gốc xuống (*ducking* thô) khiến nhạc nền bị "thụp xuống, phồng lên" (*pumping*) rất mệt tai, hoặc xóa sạch lời thoại gốc làm mất luôn tiếng cười, tiếng khóc, tiếng thở dài của diễn viên.
- **Đọc đuổi nhịp:** Mô hình ngôn ngữ không tự đếm chính xác độ dài âm tiết tiếng Việt; câu dịch dài hơn thời lượng cảnh buộc giọng đọc phải tua nhanh hoặc đọc chồng lên câu sau.

**Phá Ngữ** được xây dựng theo hướng kỹ thuật phần mềm bài bản: mọi quyết định thiết kế đều được đo đạc trên phim thật, chấm mù nhiều lượt và loại bỏ thẳng tay những hướng làm hỏng chất lượng — dù trên lý thuyết nghe rất hợp lý.

---

## Phá Ngữ giải quyết tận gốc bằng cách nào?

Phá Ngữ xử lý hầu hết công đoạn ngay trên máy bạn (tách âm, đọc chữ trên hình, nhận dạng tiếng nói, tạo giọng đọc, xuất MP4) và giao bước dịch cho mô hình ngôn ngữ lớn trên cloud (mặc định **DeepSeek V4.1 Flash**) qua 4 trụ cột kỹ thuật:

### 1. Chép đúng lời gốc bằng OCR + ASR đối chiếu

Dịch hay đến mấy mà chép sai chữ gốc thì cũng vô ích. Phá Ngữ không tin vào một nguồn duy nhất:

- **Đọc chữ trên hình (OCR) nguyên độ phân giải 1080p:** Lấy mẫu khung hình, chỉ chạy nhận dạng khi vùng chữ thay đổi, tự tìm vùng phụ đề theo khung ngang hoặc khung dọc (phim ngắn dọc đặt phụ đề ở khoảng giữa-dưới chứ không sát đáy). Dùng `PP-OCRv6` kết hợp tự xác minh lại bằng `PP-OCRv5 server` khi độ tin cậy thấp (`< 0,96`), chuẩn hóa Phồn thể sang Giản thể và sửa các lỗi ký tự sát chữ số.
- **Đối chiếu giọng nói (ASR) và lọc nhạc hát:** Khớp chữ trên màn hình với lời nói nghe được để bổ sung dấu câu chuẩn xác, đồng thời so mức âm lượng nhạc nền so với giọng hát để lọc sạch các đoạn ca khúc bị nhận nhầm thành thoại mà vẫn giữ nguyên các câu độc thoại thật.
- **Số đo thật:** Trên 6 đoạn phim thử 30 phút có phụ đề cứng, bản chép lời của ứng dụng chỉ lệch khoảng **0,28%** số ký tự so với chữ trên hình ([QA T067](specs/001-dubbing-preview/qa.md)); trên 45 khung kiểm chuẩn (322 ký tự), bộ OCR đạt **0/322 lỗi**.

### 2. Dịch có trí nhớ cả phim (Film Bible + Hán Việt + hồ sơ thể loại)

Chất lượng bản dịch đến từ việc mô hình **hiểu cả bộ phim**, không phải từ việc dịch từng câu rời rạc:

- **Hồ sơ phim (Film Bible):** Trước khi dịch câu nào, mô hình đọc toàn bộ lời thoại để lập tóm tắt nội dung, danh sách nhân vật, thuật ngữ tu luyện, bảng xếp bậc vai vế (ai trên ai dưới) kèm cặp xưng hô hai chiều, và các từ dễ nghe nhầm đồng âm.
- **Tự dựng tên Hán Việt và gộp biến thể sai đồng âm:** Ứng dụng tự dựng tên người, địa danh theo âm Hán Việt thay vì để mô hình tự bịa mỗi lúc một kiểu. Với các tên địa danh, tông môn, đan dược dài 3–5 chữ bị lệch đúng một chữ do lỗi đồng âm trong phụ đề gốc, Phá Ngữ chạy một lượt soát ngữ cảnh để gom về **một tên chuẩn duy nhất** xuyên suốt bộ phim (và dùng lại cho các tập sau nếu bạn điền tên bộ phim).
- **Hồ sơ theo thể loại:** *Tiên hiệp / Tu tiên*, *Cổ trang*, *Xuyên không*, *Hiện đại* (hoặc *Tự động*) — mỗi thể loại có bộ quy ước xưng hô, tước hiệu, địa danh và thuật ngữ riêng.

### 3. Đọc khung hình bằng Vision để biết đúng "ai đang nói với ai"

Chỉ đọc chữ thoại thường không đủ để biết ai là người nói ở những câu ngắn hoặc cảnh chuyển góc máy nhanh (ví dụ hai nhân vật nam nói chuyện, hoặc nhân vật vừa quay đi vừa đáp). Khi có video nguồn, Phá Ngữ trích khung hình tĩnh 768px tại thời điểm câu thoại và dùng Vision gắn nhãn `[seen NgườiNói>NgườiNghe]` trước khi đưa vào dịch.

- **Số đo thật (24 lượt chạy trên 4 phim thật):** Trên các cặp thoại chuyển người nói khó phân biệt, tỷ lệ đúng tăng từ **20–24/40 lên 34/40** ở phim `22496` (`p = 0,0078`) và từ **24/37 lên 30–33/37** ở phim `17992` (`p = 0,0156`), chỉ tốn thêm khoảng **0,02–0,08 USD** cho một đoạn phim 20–30 phút.

### 4. Vòng dịch 3 tầng: `Dịch chính` → `Review` có luật → `Fix` bằng code

Đây là giới hạn bản chất của **mọi mô hình ngôn ngữ lớn (LLM)** hiện nay (không riêng DeepSeek): khi sinh từng từ từ trái sang phải trong một lượt, mô hình phải gánh cùng lúc quá nhiều ràng buộc xung đột nhau (đúng nghĩa, đúng người nói, đúng xưng hô, giữ tên riêng Film Bible và khớp ngân sách âm tiết `[≤N]`). Vì vậy Phá Ngữ tách làm 3 tầng bổ trợ nhau:

1. **Tầng 1 — Dịch chính theo khối có lịch sử:** Phim được chia thành các khối khoảng 80 dòng; các nhóm khối chạy song song cân bằng (có đoạn gối 40 dòng ở ranh giới để giữ mạch xưng hô, nhanh hơn 1,5–2,3 lần mà không đứt ngữ cảnh), bật suy luận mức `low`, kèm cơ chế tự tách đôi khối nếu một request suy nghĩ quá dài bị cắt giữa chừng.
2. **Tầng 2 — Lượt `review` (biên tập lại cả cảnh):** Sau khi cả khối đã thành tiếng Việt, mô hình đọc lại toàn cảnh dưới góc độ biên tập viên với bộ luật `REVIEW_RULES` (cấm cắt mất phủ định, điều kiện, con số chỉ để ép ngắn; cấm tự thêm họ tên không có trong câu gốc) và đi qua **cổng kiểm tra bằng code**: mọi bản sửa làm phát sinh lỗi mới hoặc làm mất thuật ngữ Film Bible đều bị từ chối tự động.
   - *Vì sao vẫn cần `review` sau khi đã có Vision?* Số liệu trên **3.878 dòng × 3 phương án** cho thấy `review` vẫn sửa **~9–10% số dòng**, trong đó **79–85%** là lỗi nghĩa, nuốt từ, thành ngữ và câu cú tiếng Việt mà ảnh khung hình không giải quyết thay được. Ở thử nghiệm chấm mù `E2b`, `review` đạt **75,3% tốt hơn** so với 17,2% kém hơn; ngay cả khi soi kỹ toàn bộ 80 dòng đổi xưng hô ở chế độ đã bật Vision, `review` đạt **63,8% tốt hơn rõ rệt** so với 15,0% kém hơn và gần như không phá nhãn đúng của Vision (chỉ 2/80 dòng).
3. **Tầng 3 — Lượt `fix` (tự sửa tất định, tối đa 2 vòng):** Code Python kiểm tra từng dòng những lỗi mà máy bắt chính xác 100% — dòng rỗng, sót chữ Hán/Pinyin/từ ngoại lai, nuốt phủ định (`不是`), sai số lượng, dùng *"ngươi"* với bề trên đang được gọi kính trọng, hoặc vượt ngân sách âm tiết `[≤N]` — rồi chỉ đích danh từng lỗi để mô hình sửa dứt điểm.

---

## Những bài học đắt giá từ thực nghiệm

Mọi thay đổi lớn trong Phá Ngữ đều được thử nghiệm đối chứng và ghi lại trong [Sổ quyết định](specs/001-dubbing-preview/research.md) cùng [Bằng chứng QA](specs/001-dubbing-preview/qa.md). Dưới đây là những hướng **đã thử, đo thật và quyết định bỏ**:

| Hướng đã thử | Kết quả đo được | Quyết định |
|---|---|---|
| **Dịch cục bộ trên GPU 16 GB** (`Hy-MT2 7B` + `Qwen2.5`) | Chấm mù 156 câu cùng nguồn: bản dịch cục bộ dính **21,2%** câu lỗi vừa/nặng, trong khi `DeepSeek V4.1 Flash` trên cloud chỉ **1,3%** | **Bỏ dịch cục bộ**, giữ GPU cho tách âm/OCR/ASR/TTS và dùng cloud cho bước dịch (~vài nghìn đồng/tập) |
| **Nhận diện giọng nói (`CAM++` / `WeSpeaker`) để sửa xưng hô** | Cụm giọng hay gộp nhầm nhiều nhân vật, chỉ tách được 1–3/17 cặp sai ở phim đầu và không chứng minh được lợi ích trên phim thứ hai (`14` vs `11`, `p = 0,69`) | **Dừng hướng nhận giọng**, chuyển sang **Vision đọc khung hình** (cải thiện rõ rệt có ý nghĩa thống kê) |
| **Bật suy luận `low` cho Vision** | Tạo ra **128** request bị cắt cụt trên 8 lượt chạy và tốn chi phí gần gấp đôi | **Đổi mặc định sang `reasoning="none"` cho Vision**: **0** request bị cắt, chi phí giảm ~40–65%, điểm chấm mù xưng hô ngang nhau (**67** vs **68** điểm phạt) |
| **Lấy tên tệp video làm ngữ cảnh cho Film Bible** | Tên tệp tải từ mạng thường chứa rác, số tập hoặc ký tự gây nhiễu hồ sơ phim | **Bỏ hẳn**, chỉ giữ tùy chọn nhập tên bộ phim (series) khi người dùng chủ động muốn đồng bộ tên riêng giữa các tập |
| **Giảm cỡ lô xuống 50 dòng / tắt suy luận lượt dịch chính / bỏ `[≤N]` ở lượt dịch chính** | Lô 50 dòng chậm hơn 15–35% và nhiều lỗi xưng hô hơn lô 80 dòng; tắt suy luận làm tỷ lệ lỗi tăng từ **4,5% lên 11,4%**; bỏ `[≤N]` không tiết kiệm tổng thời gian mà làm số câu quá dài tăng gần gấp đôi | **Loại cả ba**, giữ khối ~80 dòng, suy luận `low` và kiểm soát âm tiết `[≤N]` ngay từ lượt dịch chính |

---

## Âm thanh 3 lớp — giữ trọn không khí và cảm xúc gốc

Phần lớn ứng dụng thuyết minh sơ khai mắc một trong hai lỗi:
- **Lỗi 1 — Đè giọng đọc lên nền rồi hạ cả tệp gốc (*ducking* thô):** Bộ hạ âm phản ứng chậm sau khi giọng đọc đã cất lên, tạo hiệu ứng *"thụp xuống, phồng lên"* (*pumping*) rất khó chịu; nếu hạ ít thì nhạc chiến đấu lấn át giọng đọc.
- **Lỗi 2 — Xóa hẳn lời thoại gốc:** Phim sạch tiếng, nhưng tiếng cười, tiếng khóc, tiếng thở dài, tiếng hét của diễn viên mất sạch theo.

**Phá Ngữ làm khác:** Âm thanh gốc được tách thành hai lớp độc lập bằng mô hình **BS-RoFormer** chạy trên card đồ họa của bạn, rồi trộn lại cùng giọng Việt thành ba lớp:

| Lớp | Là gì | Phá Ngữ xử lý thế nào |
|---|---|---|
| 1. Nhạc nền và hiệu ứng | Nhạc, tiếng động, tiếng gió, tiếng nổ | **Hạ vừa đủ, theo từng đoạn:** chỉ vài dB ở cảnh yên, tới khoảng 26 dB khi nhạc to. Chia theo ba dải tần nên giọng đọc nổi rõ mà tiếng trầm và không khí không bị nuốt hết |
| 2. Giọng người gốc | Lời thoại, tiếng cười, khóc, thở dài của diễn viên | **Hạ sâu khi giọng Việt đang đọc** (khoảng 12 đến 34 dB tùy mức to nhỏ lúc đó) để không tranh lời, rồi trả về nguyên mức ngay khi giọng Việt dừng |
| 3. Giọng thuyết minh tiếng Việt | Một giọng thống nhất cả phim (mặc định Hải Đăng) | Từng câu được cân về cùng mức nghe (khoảng −18 LUFS); cả phim xuất về khoảng −16 LUFS, đỉnh âm không vượt −1 dBTP sau nén AAC |

Vì Phá Ngữ biết trước từng câu thuyết minh bắt đầu và kết thúc lúc nào, đường hạ âm được tính trước thay vì phản ứng đuổi theo: nền hạ xong khoảng **80 ms trước âm tiết đầu tiên**, giữ nhẹ sau câu rồi nhả từ từ (~0,5 giây), và nối liền các câu sát nhau để không giật lên giật xuống.

- **Nghe rõ, xem lâu không mệt:** Đo trên bốn đoạn mẫu, giọng Việt trội hơn nền (trung vị) **12 đến 15 LU**, trong khi bản trộn cũ chỉ đạt 5 đến 11,5 LU và có đoạn nhạc chiến đấu chìm giọng.
- **Hình ảnh giữ nguyên bản:** Luồng hình được sao chép nguyên si (`-c:v copy`), không mã hóa lại nên chất lượng hình không đổi. Chi tiết kỹ thuật xem tại [specs/001-dubbing-preview/mix.md](specs/001-dubbing-preview/mix.md).

---

## Xem Phá Ngữ làm việc

<table>
<tr>
<td width="50%"><img src="docs/images/01-chon-phim.png" alt="Trang chọn phim"><br><sub><b>1. Chọn phim.</b> Thả hoặc chọn tệp MP4 tiếng Trung.</sub></td>
<td width="50%"><img src="docs/images/02-giong-doc.png" alt="Hộp thoại chọn giọng đọc"><br><sub><b>Chọn giọng đọc.</b> Nghe thử 25 giọng Việt rồi chọn một giọng ưng ý.</sub></td>
</tr>
<tr>
<td><img src="docs/images/04-dang-xu-ly.png" alt="Trang xử lý với 7 bước và thanh tiến độ"><br><sub><b>2. Xử lý.</b> Bảy bước hiện rõ, có thanh tiến độ và nút Tạm dừng.</sub></td>
<td><img src="docs/images/05-ket-qua.png" alt="Trang kết quả với nút Phát video và mô tả video"><br><sub><b>3. Kết quả.</b> Phát video, mở thư mục chứa video và đọc mô tả nội dung.</sub></td>
</tr>
<tr>
<td><img src="docs/images/07-doi-giong.png" alt="Hộp thoại Đổi giọng đọc của video đã xuất"><br><sub><b>Đổi giọng đọc.</b> Đọc lại video đã xuất bằng giọng khác; bản dịch giữ nguyên, video cũ vẫn còn.</sub></td>
<td><img src="docs/images/06-lich-su.png" alt="Trang lịch sử thuyết minh"><br><sub><b>Lịch sử.</b> Mở lại video đã xuất, đọc mô tả, xem thời gian xử lý từng phim.</sub></td>
</tr>
</table>

### 7 bước xử lý tự động

| Bước | Việc được làm |
|---|---|
| 1. Chuẩn bị âm thanh | Đọc tệp MP4 và tách luồng âm thanh |
| 2. Tách 3-stem âm thanh | Tách giọng người gốc khỏi nhạc nền và hiệu ứng bằng BS-RoFormer |
| 3. Nhận dạng tiếng Trung & Nam/Nữ | Chép lời thoại, đọc chữ Hán trên khung hình (OCR), nhận diện giọng nam/nữ |
| 4. Dịch sang tiếng Việt | Dựng Film Bible, gắn nhãn người nói bằng Vision, dịch 3 tầng (`main` → `review` → `fix`) và soát tên riêng |
| 5. Tạo giọng thuyết minh | Đọc lời dịch bằng một trong 25 giọng tiếng Việt (14 nam, 11 nữ), vừa khung thời gian câu thoại |
| 6. Tạo mô tả video | Viết đoạn mô tả tóm tắt nội dung để bạn dùng khi lưu trữ hoặc đăng tải |
| 7. Trộn 3-stem và xuất MP4 | Trộn ba lớp âm thanh thích ứng, giữ nguyên luồng hình (`-c:v copy`), xuất tệp MP4 |

Ngoài ra, bạn có thể **Tạm dừng** bất cứ lúc nào (kể cả tắt máy đi ngủ hôm sau mở lại để **Tiếp tục**), không bị khóa vào một nhà cung cấp API duy nhất (tự nhận diện định dạng OpenAI hoặc Anthropic), và xem/kiểm tra toàn bộ mã nguồn theo giấy phép **GNU GPL v3**.

---

## Cần gì để chạy

- **Hệ điều hành:** Windows 64-bit (đã chạy thử trên Windows 11).
- **Card đồ họa:** NVIDIA có trình điều khiển hỗ trợ CUDA 12.8 (dòng RTX phù hợp nhất; mức VRAM tối thiểu chưa được đo).
- **Ổ cứng & mạng:** Khoảng 25 GB trống và kết nối mạng cho lần mở đầu tiên (tải ~11 GB thành phần chạy và mô hình về `%LOCALAPPDATA%\PhaNgu`).
- **API dịch cloud:** Địa chỉ API, API key và tên model theo chuẩn OpenAI hoặc Anthropic. Phá Ngữ gợi ý sẵn `deepseek-v4.1-flash`.

---

## Cài đặt

1. Vào trang [Releases](https://github.com/tuanlh/pha-ngu/releases/latest) và tải `PhaNgu-Setup-<phiên bản>.exe` (bộ cài gọn ~150 MB, không cần quyền quản trị).
2. Chạy bộ cài rồi mở **Phá Ngữ**. Nếu Windows SmartScreen cảnh báo do ứng dụng chưa ký mã, chọn **Thông tin thêm → Vẫn chạy**.
3. Ở lần mở đầu tiên, cửa sổ dòng lệnh sẽ tự tải Python, PyTorch và các mô hình cục bộ về `%LOCALAPPDATA%\PhaNgu` (khoảng 11 GB). Nếu rớt mạng, mở lại ứng dụng để tải tiếp.
4. Mở **Cài đặt nâng cao → Dịch bằng cloud**, nhập địa chỉ API, API key và tên model, bấm **Kiểm tra kết nối**. Chỉ cần làm một lần.

Muốn cập nhật, chỉ cần tải bộ cài mới và chạy đè lên; lịch sử và cài đặt được giữ nguyên.

---

## Cách dùng trong 4 bước

1. Bấm **Chọn video** (hoặc kéo thả tệp MP4 vào cửa sổ).
2. Chọn **Thể loại dịch** phù hợp (*Tiên hiệp / Tu tiên*, *Cổ trang*, *Xuyên không*, *Hiện đại* hoặc *Tự động*) và giữ **Ưu tiên phụ đề khi dịch** để dùng cả chữ Hán trên màn hình.
3. Bấm **Thuyết minh video** và theo dõi 7 bước. Có thể bấm **Tạm dừng** bất cứ lúc nào.
4. Khi xong, bấm **Phát video**. Tệp kết quả nằm ngay cạnh phim gốc (ví dụ `Phim.mp4` → `Phim_thuyetminh.mp4`).

Muốn đổi giọng cho phim sắp làm, vào **Cài đặt nâng cao → Giọng đọc**, bấm **Nghe thử** rồi chọn giọng. Với video đã xuất xong, bấm **Đổi giọng đọc** ở trang kết quả để đọc và trộn lại mà không tốn tiền dịch lại.

---

## Câu hỏi thường gặp

### Dịch một bộ phim tốn bao nhiêu tiền?

Phá Ngữ hoàn toàn miễn phí; bạn chỉ trả phí API dịch theo lượng token dùng thực tế. Số đo thật cho một đoạn phim **30 phút (602 câu thoại)** theo [bảng giá chính thức của DeepSeek](https://api-docs.deepseek.com/quick_start/pricing) (`deepseek-v4.1-flash`, suy luận `low`):
- Phần dịch chữ thuần túy dùng 405.715 token đầu vào (157.440 token trúng cache) và 101.073 token đầu ra: hết **khoảng 0,20 USD ở giờ cao điểm** (~5 nghìn đồng).
- Khi bật thêm **Vision mặc định (`none`)** để đọc khung hình, chi phí tăng thêm khoảng **0,02–0,08 USD** mỗi đoạn 20–30 phút (tổng cỡ **0,22–0,28 USD** giờ cao điểm, và giảm một nửa vào giờ thấp điểm). Nếu bạn dùng nhà cung cấp trung gian, giá có thể khác bảng giá gốc.

### Phim của tôi có bị gửi lên mạng không?

**Không.** Tệp video gốc và âm thanh luôn nằm trên máy bạn. Chỉ phần chữ lời thoại (cùng khung hình tĩnh 768px tại câu thoại khi bật nhận người nói bằng Vision) và phần tạo mô tả được gửi tới dịch vụ API do bạn tự cấu hình. API key lưu cục bộ, không truyền qua tham số dòng lệnh.

### Tiếng cười, tiếng khóc của diễn viên có còn không?

**Còn.** Giọng gốc và nhạc nền trở về nguyên mức mỗi khi giọng Việt dừng. Khi giọng Việt đang đọc, giọng gốc chỉ được hạ sâu chứ không tắt hẳn, giúp phim giữ nguyên cảm xúc diễn xuất.

### Một phim dài mất bao lâu?

Phụ thuộc tốc độ card đồ họa và tốc độ phản hồi của API dịch. Trên máy phát triển, đoạn mẫu 75 giây xử lý trọn 7 bước trong khoảng 2 phút; bước dịch một đoạn 30 phút (602 câu) mất khoảng 10–15 phút. Bạn luôn có thể **Tạm dừng** và **Tiếp tục** sau.

### Dữ liệu nằm ở đâu? Gỡ cài thế nào?

Toàn bộ dữ liệu (lịch sử, cài đặt, mô hình cục bộ) nằm trong `%LOCALAPPDATA%\PhaNgu`. Bạn gỡ ứng dụng trong Cài đặt của Windows; bộ gỡ sẽ hỏi có giữ lại thư mục dữ liệu này hay không (mặc định là giữ).

---

## Giấy phép và thành phần bên thứ ba

Phá Ngữ là phần mềm tự do theo giấy phép [GNU GPL v3](LICENSE). Danh sách đầy đủ các thành phần và mô hình đi kèm cùng giấy phép tương ứng nằm ở [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Dành cho người phát triển

Hướng dẫn chạy từ mã nguồn, kiểm thử, dựng bộ cài, phát hành và chụp lại ảnh giao diện: [docs/phat-trien.md](docs/phat-trien.md).  
Tài liệu thiết kế & kiểm chứng: [Constitution](.specify/memory/constitution.md) · [Đặc tả](specs/001-dubbing-preview/spec.md) · [Sổ quyết định & thực nghiệm](specs/001-dubbing-preview/research.md) · [Bằng chứng QA](specs/001-dubbing-preview/qa.md).
