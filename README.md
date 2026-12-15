<div align="center">

# Phá Ngữ

**Phá rào ngôn ngữ, trọn vẹn thước phim.**

Ứng dụng Windows mã nguồn mở tự động dịch và thuyết minh phim Trung Quốc sang tiếng Việt — tối ưu cho **tiên hiệp, tu tiên, cổ trang** — giữ trọn tiếng cười, tiếng khóc và nhạc nền gốc.

[Tải về](https://github.com/tuanlh/pha-ngu/releases/latest) · [Vấn đề giải quyết](#vì-sao-thuyết-minh-ai-hay-làm-tuột-cảm-xúc) · [Giải pháp](#cách-phá-ngữ-giải-quyết) · [Thực nghiệm](#đã-đo-thật--và-đã-bỏ-gì) · [Âm thanh 3 lớp](#âm-thanh-3-lớp-bs-roformer) · [Cài đặt & Cách dùng](#yêu-cầu--cài-đặt-nhanh) · [FAQ](#câu-hỏi-thường-gặp)

<img src="docs/images/03-san-sang.png" alt="Màn hình chính của Phá Ngữ: chọn phim, chọn thể loại dịch và bấm Thuyết minh video" width="760">

</div>

## Vì sao thuyết minh AI hay làm "tuột cảm xúc"?

Ghép vài API để dịch một video rất dễ, nhưng thiếu kiểm chứng kỹ thuật sẽ khiến bản phim mắc những lỗi làm người xem mất hứng ngay lập tức:

- **Loạn xưng hô, đảo vai vế:** Đệ tử gọi sư phụ là *"ngươi"*, bề dưới xưng *"ta"* với thượng cấp, đang *"huynh – đệ"* nhảy sang *"anh – em"*, chuyển góc máy là nhận nhầm người nói.
- **Tên riêng, tông môn, đan dược nhảy lung tung:** Phụ đề gốc nhiều phim vốn tạo từ ASR nên sai đồng âm (*An Xương Huyện* thành *An Thành/An Bình*; *Đạo Huyền Tông* thành *Đạo Nguyên Tông*); dịch rời rạc sẽ nhảy tên liên tục.
- **Âm thanh thô:** Hoặc *ducking* chậm tạo tiếng *"thụp xuống, phồng lên"* (*pumping*), hoặc xóa sạch thoại gốc làm mất tiếng cười, khóc, thở dài của diễn viên.
- **Đọc đuổi nhịp:** Câu dịch dài hơn thời lượng cảnh khiến giọng đọc phải tua nhanh hoặc chồng câu.

## Cách Phá Ngữ giải quyết

Tách âm, OCR, ASR, tạo giọng và ghép MP4 chạy ngay trên GPU của bạn; riêng bước dịch dùng LLM cloud (mặc định **DeepSeek V4.1 Flash**) qua 4 lớp bảo vệ:

- **OCR 1080p + ASR đối chiếu:** Đọc phụ đề cứng nguyên độ phân giải (`PP-OCRv6` + tự xác minh `PP-OCRv5 server`), lọc nhạc hát bằng so mức nền/giọng. Lệch chữ chỉ **0,28%** trên 6 đoạn 30 phút ([QA T067](specs/001-dubbing-preview/qa.md)); **0/322 lỗi** trên 45 khung chuẩn.
- **Film Bible + Hán Việt + 4 thể loại:** Đọc cả phim trước để lập hồ sơ nhân vật, bảng xếp bậc vai vế hai chiều và thuật ngữ; tự dựng tên Hán Việt và gộp biến thể sai đồng âm về **một tên duy nhất** (kế thừa theo bộ phim). Hỗ trợ *Tiên hiệp / Tu tiên*, *Cổ trang*, *Xuyên không*, *Hiện đại* (hoặc *Tự động*).
- **Vision đọc khung hình (`[seen NgườiNói>NgườiNghe]`):** Gửi kèm ảnh tĩnh 768px của câu thoại để biết đúng ai đang nói với ai khi chuyển cảnh. Trên 24 lượt chạy 4 phim thật, tỷ lệ đúng cặp chuyển người nói tăng **20–24/40 → 34/40** (`22496`, `p = 0,0078`) và **24/37 → 30–33/37** (`17992`, `p = 0,0156`), chỉ thêm **~0,02–0,08 USD**/đoạn 20–30 phút.
- **Dịch 3 tầng (`Dịch chính` → `Review` → `Fix`):** Mọi LLM đều khó hoàn hảo trong 1 lượt sinh trái→phải khi phải gánh cùng lúc nghĩa, xưng hô, tên riêng và ngân sách âm tiết `[≤N]`. Phá Ngữ chia khối ~80 dòng có lịch sử (nhóm song song tăng tốc 1,5–2,3×) → `review` biên tập lại cả cảnh với `REVIEW_RULES` và cổng chặn bằng code (**75,3%** tốt hơn ở `E2b`; riêng 80 dòng xưng hô đã bật Vision vẫn đạt **63,8%** tốt hơn) → `fix` bằng Python bắt 100% lỗi cứng (sót chữ Hán/Pinyin, mất phủ định, gọi bề trên *"ngươi"*, vượt `[≤N]`).

### Vì sao dùng Cloud API (DeepSeek V4.1 Flash) thay vì model chuyên dịch nhẹ?

Các model chuyên dịch nhẹ thường **"gãy"** khi bước vào bài toán thuyết minh phim Trung–Việt vì ba lý do:

- **Giới hạn ngữ cảnh (*Context Window*):** Thuyết minh phim cần toàn bộ kịch bản (hoặc *Film Bible* + lịch sử thoại) để giữ nhất quán đại từ xưng hô (*ta/ngươi*, *huynh/đệ*, *anh/em*, *tôi/cậu*) và tên riêng xuyên suốt. Với mức trần 8K token như các model chuyên dịch nhẹ (ví dụ *Hy-MT3*), không thể đưa kịch bản dài kèm *prompt caching* để đối chiếu xuyên suốt cả tập phim.
- **Bài toán không chỉ là dịch, mà là suy luận ngôn ngữ:** Phụ đề OCR/ASR thực tế thường dính lỗi đồng âm, thiếu chủ ngữ, câu cụt hoặc từ lóng/tu tiên. Model chuyên MT (7B–14B) được tối ưu để bám sát câu nguồn theo từng đoạn ngắn, nên rất yếu ở khâu tự suy luận sửa lỗi nguồn, gán nhãn người nói và viết lại câu cho vừa thời lượng đọc (*lip-sync / pacing*) mà không làm mất sắc thái.
- **Hiệu quả kinh tế thực tế:** Nhờ cơ chế *prompt caching* cực rẻ (**\$0,003–\$0,006 / 1M token**) và giá giờ thấp điểm (*off-peak*) giảm 50% của **DeepSeek V4.1 Flash**, chi phí API cho mỗi tập phim thực tế rất thấp — khi kiểm soát chặt chế độ *thinking* (tắt ở *Film Bible* & *Vision*, giữ mức `low` vừa đủ ở dịch/soát thoại để không bị đội tiền `reasoning_tokens`).

## Đã đo thật — và đã bỏ gì?

Mọi hướng đều được thử nghiệm đối chứng trên phim thật ([Sổ quyết định](specs/001-dubbing-preview/research.md) · [Bằng chứng QA](specs/001-dubbing-preview/qa.md)):

| Hướng đã thử | Kết quả đo được | Quyết định |
|---|---|---|
| **Dịch cục bộ** (`Hy-MT2 7B` + `Qwen2.5`) | Chấm mù 156 câu: cục bộ lỗi vừa/nặng **21,2%** vs cloud **1,3%** | **Bỏ**, dùng cloud (~vài nghìn đồng/tập) |
| **Nhận diện giọng nói** (`CAM++` / `WeSpeaker`) | Hay gộp nhầm nhân vật; phim thứ hai `p = 0,69` không thấy lợi ích | **Dừng**, chuyển sang **Vision** |
| **Vision `reasoning="low"`** | Gây **128** lần cắt request trên 8 lượt chạy, tốn gần gấp đôi tiền | Đổi mặc định **`none`**: **0** cắt, phạt xưng hô ngang nhau (**67** vs **68**) |
| **Đoán ngữ cảnh từ tên tệp video** | Tên file mạng nhiều rác, dễ làm nhiễu Film Bible | **Bỏ** (`T094`), chỉ giữ nhập tên series |
| **Lô 50 dòng / tắt suy luận dịch chính / bỏ `[≤N]`** | Lô 50 chậm hơn 15–35%; tắt suy luận lỗi **4,5% → 11,4%**; bỏ `[≤N]` câu dài gần gấp đôi | **Loại cả ba**, giữ lô 80 + `low` + `[≤N]` |

## Âm thanh 3 lớp (`BS-RoFormer`)

Tách âm gốc thành nhạc nền và giọng gốc trên GPU, rồi trộn với giọng Việt theo đường hạ âm tính trước **80 ms** trước âm tiết đầu tiên:

| Lớp | Xử lý |
|---|---|
| 1. Nhạc nền & hiệu ứng | Hạ vừa đủ theo đoạn (vài dB → ~26 dB) chia 3 dải tần để không bị *pumping* |
| 2. Giọng người gốc | Hạ sâu (12–34 dB) lúc giọng Việt đọc, trả về nguyên mức để giữ tiếng cười, khóc |
| 3. Giọng Việt (mặc định Hải Đăng) | Cân từng câu −18 LUFS; xuất master −16 LUFS, đỉnh −1 dBTP |

Kết quả: giọng Việt trội hơn nền **12–15 LU** (bản cũ 5–11,5 LU); giữ nguyên luồng hình (`-c:v copy`). Chi tiết: [mix.md](specs/001-dubbing-preview/mix.md).

## Giao diện & Luồng xử lý

<table>
<tr>
<td width="50%"><img src="docs/images/01-chon-phim.png" alt="Trang chọn phim"><br><sub><b>1. Chọn phim.</b> Thả hoặc chọn tệp MP4 tiếng Trung.</sub></td>
<td width="50%"><img src="docs/images/02-giong-doc.png" alt="Hộp thoại chọn giọng đọc"><br><sub><b>Chọn giọng đọc.</b> Nghe thử 25 giọng Việt (14 nam, 11 nữ).</sub></td>
</tr>
<tr>
<td><img src="docs/images/04-dang-xu-ly.png" alt="Trang xử lý với 7 bước và thanh tiến độ"><br><sub><b>2. Xử lý.</b> 7 bước tự động, có nút Tạm dừng / Tiếp tục.</sub></td>
<td><img src="docs/images/05-ket-qua.png" alt="Trang kết quả với nút Phát video và mô tả video"><br><sub><b>3. Kết quả.</b> Phát video, mở thư mục, xem mô tả nội dung.</sub></td>
</tr>
<tr>
<td><img src="docs/images/07-doi-giong.png" alt="Hộp thoại Đổi giọng đọc của video đã xuất"><br><sub><b>Đổi giọng đọc.</b> Đọc lại video đã xuất mà không cần dịch lại.</sub></td>
<td><img src="docs/images/06-lich-su.png" alt="Trang lịch sử thuyết minh"><br><sub><b>Lịch sử.</b> Mở lại video đã xuất và xem thời gian xử lý.</sub></td>
</tr>
</table>

**7 bước tự động:** `1. Chuẩn bị âm thanh` → `2. Tách 3-stem (BS-RoFormer)` → `3. OCR + ASR + Nam/Nữ` → `4. Dịch 3 tầng + Vision` → `5. Tạo giọng (25 giọng Việt)` → `6. Tạo mô tả` → `7. Trộn 3-stem & xuất MP4`. Có thể **Tạm dừng** và **Tiếp tục** kể cả sau khi tắt máy.

## Yêu cầu & Cài đặt nhanh

- **Yêu cầu:** Windows 64-bit, GPU NVIDIA hỗ trợ CUDA 12.8, ~25 GB trống (lần đầu tải ~11 GB runtime/model về `%LOCALAPPDATA%\PhaNgu`), API key chuẩn OpenAI hoặc Anthropic (gợi ý `deepseek-v4.1-flash`).
- **Cài đặt:** Tải `PhaNgu-Setup-<phiên bản>.exe` (~150 MB) tại [Releases](https://github.com/tuanlh/pha-ngu/releases/latest) → chạy cài đặt (SmartScreen: *Thông tin thêm → Vẫn chạy*) → mở app để tải thành phần lần đầu → vào **Cài đặt nâng cao → Dịch bằng cloud** nhập API và bấm **Kiểm tra kết nối**.
- **Cách dùng (4 bước):** **Chọn video** (MP4) → chọn **Thể loại dịch** (giữ *Ưu tiên phụ đề khi dịch*) → bấm **Thuyết minh video** → bấm **Phát video** (`Phim_thuyetminh.mp4` nằm cạnh phim gốc).

## Câu hỏi thường gặp

- **Chi phí:** Phá Ngữ miễn phí; API `deepseek-v4.1-flash` cho đoạn 30 phút (602 câu) tốn khoảng **0,20 USD** phần chữ + **0,02–0,08 USD** phần Vision (tổng ~0,22–0,28 USD giờ cao điểm, giảm nửa vào giờ thấp điểm theo [bảng giá DeepSeek](https://api-docs.deepseek.com/quick_start/pricing)).
- **Quyền riêng tư:** Video và âm thanh không rời khỏi máy; chỉ lời thoại và khung hình tĩnh 768px (khi bật Vision) gửi tới API bạn cấu hình.
- **Thời gian:** Mẫu 75 giây mất ~2 phút; đoạn 30 phút mất ~10–15 phút cho bước dịch.
- **Dữ liệu & gỡ cài:** Mọi dữ liệu nằm ở `%LOCALAPPDATA%\PhaNgu`. Gỡ qua Settings của Windows (mặc định giữ lại thư mục dữ liệu).

## Giấy phép & Người phát triển

Mã nguồn mở theo [GNU GPL v3](LICENSE) · Thành phần bên thứ ba: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) · Thay đổi qua các phiên bản: [CHANGELOG.md](CHANGELOG.md).  
Phát triển & build từ nguồn: [docs/phat-trien.md](docs/phat-trien.md) · [Constitution](.specify/memory/constitution.md) · [Đặc tả](specs/001-dubbing-preview/spec.md) · [Sổ quyết định](specs/001-dubbing-preview/research.md) · [QA](specs/001-dubbing-preview/qa.md).
