<div align="center">

# Phá Ngữ

**Phá rào ngôn ngữ, trọn vẹn thước phim.**

Ứng dụng Windows mã nguồn mở tự động dịch và thuyết minh phim Trung Quốc sang tiếng Việt — tối ưu cho **tiên hiệp, tu tiên, cổ trang** — giữ trọn tiếng cười, tiếng khóc và nhạc nền gốc.

[Tải về](https://github.com/tuanlh/pha-ngu/releases/latest) · [Vấn đề giải quyết](#vì-sao-thuyết-minh-ai-hay-làm-tuột-cảm-xúc) · [Giải pháp](#cách-phá-ngữ-giải-quyết) · [Thực nghiệm](#đã-đo-thật--và-đã-bỏ-gì) · [Âm thanh 3 lớp](#âm-thanh-3-lớp-bs-roformer) · [Cài đặt & Cách dùng](#yêu-cầu--cài-đặt-nhanh) · [FAQ](#câu-hỏi-thường-gặp)

<img src="docs/images/01-chon-phim.png" alt="Màn hình chính của Phá Ngữ với thư viện Project và ảnh bìa từng bộ phim" width="760">

</div>

- **100% cục bộ phần âm thanh, OCR & giọng đọc:** Tách 3 stem, OCR 1080p đa luồng, ASR, tạo giọng VieNeu GPU và ghép MP4 chạy ngay trên máy bạn; chỉ lời thoại & ảnh tĩnh 768px đi qua API bạn tự cấu hình.
- **Giữ trọn nhạc nền & cảm xúc gốc:** Trộn 3 lớp `BS-RoFormer` chống phập phồng (*pumping*), giữ nguyên tiếng cười, khóc, thở dài của diễn viên.
- **Kiểm chứng thực chiến trên phim dài:** Đã chạy hoàn chỉnh trên **29 video đầy đủ (~43,5 giờ phim thực tế)** thuộc **7 bộ phim** (gồm cả tập dài tới **7 giờ 28 phút**, hỗ trợ RF64 >4 GB) qua **85 lượt xuất hoàn chỉnh**.

## Vì sao thuyết minh AI hay làm "tuột cảm xúc"?

Ghép vài API để dịch một video rất dễ, nhưng thiếu kiểm chứng kỹ thuật sẽ khiến bản phim mắc những lỗi làm người xem mất hứng ngay lập tức:

- **Loạn xưng hô, đảo vai vế:** Đệ tử gọi sư phụ là *"ngươi"*, bề dưới xưng *"ta"* với thượng cấp, đang *"huynh – đệ"* nhảy sang *"anh – em"*, chuyển góc máy là nhận nhầm người nói.
- **Tên riêng, tông môn, đan dược nhảy lung tung:** Phụ đề gốc nhiều phim vốn tạo từ ASR nên sai đồng âm (*An Xương Huyện* thành *An Thành/An Bình*; *Đạo Huyền Tông* thành *Đạo Nguyên Tông*); dịch rời rạc sẽ nhảy tên liên tục.
- **Âm thanh thô:** Hoặc *ducking* chậm tạo tiếng *"thụp xuống, phồng lên"* (*pumping*), hoặc xóa sạch thoại gốc làm mất tiếng cười, khóc, thở dài của diễn viên.
- **Đọc đuổi nhịp:** Câu dịch dài hơn thời lượng cảnh khiến giọng đọc phải tua nhanh hoặc chồng câu.

## Cách Phá Ngữ giải quyết

Tách âm, OCR, ASR, tạo giọng và ghép MP4 chạy ngay trên GPU của bạn; riêng bước dịch dùng LLM cloud (mặc định **DeepSeek V4.1 Flash**) qua 4 lớp bảo vệ:

- **OCR 1080p đa luồng + ASR đối chiếu:** Đọc phụ đề cứng nguyên độ phân giải (`PP-OCRv6` + tự xác minh `PP-OCRv5 server`) chạy song song nhiều luồng CPU (`DUB_OCR_WORKERS`), lọc nhạc hát bằng so mức nền/giọng. Lệch chữ chỉ **0,28%** trên 6 đoạn 30 phút ([QA T067](specs/001-dubbing-preview/qa.md)); **0/322 lỗi** trên 45 khung chuẩn; đọc trọn phim **7 giờ 28 phút** (**9.173** câu phụ đề) không bị ngắt.
- **Film Bible + Hán Việt + 4 thể loại:** Đọc cả phim trước để lập hồ sơ nhân vật, bảng xếp bậc vai vế hai chiều và thuật ngữ (gồm cả phân tách 2 lớp chức danh như `Vu sư / Vu y / Đại Vu`, tránh từ thuần Việt lạc bối cảnh); tự dựng tên Hán Việt và gộp biến thể sai đồng âm về **một tên duy nhất** (kế thừa theo bộ phim). Hỗ trợ *Tiên hiệp / Tu tiên*, *Cổ trang*, *Xuyên không*, *Hiện đại* (hoặc *Tự động*).
- **Vision đọc khung hình (`[seen NgườiNói>NgườiNghe]`):** Gửi kèm ảnh tĩnh 768px của câu thoại để biết đúng ai đang nói với ai khi chuyển cảnh. Trên 24 lượt chạy 4 phim thật, tỷ lệ đúng cặp chuyển người nói tăng **20–24/40 → 34/40** (`22496`, `p = 0,0078`) và **24/37 → 30–33/37** (`17992`, `p = 0,0156`), chỉ thêm **~0,02–0,08 USD**/đoạn 20–30 phút.
- **Dịch 3 tầng (`Dịch chính` → `Review` → `Fix`):** Mọi LLM đều khó hoàn hảo trong 1 lượt sinh trái→phải khi phải gánh cùng lúc nghĩa, xưng hô, tên riêng và ngân sách âm tiết `[≤N]`. Phá Ngữ chia khối ~80 dòng có lịch sử (nhóm song song tăng tốc 1,5–2,3×) → `review` biên tập lại cả cảnh với `REVIEW_RULES` và cổng chặn bằng code (**75,3%** tốt hơn ở `E2b`; riêng 80 dòng xưng hô đã bật Vision vẫn đạt **63,8%** tốt hơn) → `fix` bằng Python bắt 100% lỗi cứng (sót chữ Hán/Pinyin, mất phủ định, gọi bề trên *"ngươi"*, vượt `[≤N]`).

### Trước / Sau trên câu thoại thật

| Câu gốc / Ngữ cảnh | Dịch rời rạc / ASR thuần | Sau OCR + Film Bible + Vision + Review |
|---|---|---|
| `你是大部落巫的弟子` *(thẩm vấn người lạ)* | *"Ngài là đệ tử thầy mo bộ lạc lớn."* (ASR nghe `巫→屋`, đảo vai) | **Ngươi là đệ tử của Vu sư đại bộ lạc.** |
| `巫走了7个月了` *(nói về Vu sư bộ lạc)* | *"Thầy mo / Ô / Năm đi đã bảy tháng."* (lệch đồng âm `巫/乌/五`) | **Vu sư đi bảy tháng rồi.** |
| `你以为我看不出来那是抢的吗` *(thủ lĩnh mắng thuộc hạ)* | *"Thủ lĩnh nghĩ thuộc hạ không nhìn ra là cướp sao?"* (đảo người nói) | **Ngươi tưởng ta không thấy đó là đồ cướp à?** |
| `是。` *(thuộc hạ đáp lệnh gia chủ)* | *"Được."* (nhầm người nói là gia chủ) | **Vâng.** *(đúng vai thuộc hạ → gia chủ)* |

### Vì sao dùng Cloud API (DeepSeek V4.1 Flash) thay vì model chuyên dịch nhẹ?

Các model chuyên dịch nhẹ thường **"gãy"** khi bước vào bài toán thuyết minh phim Trung–Việt vì ba lý do:

- **Giới hạn ngữ cảnh (*Context Window*):** Thuyết minh phim cần toàn bộ kịch bản (hoặc *Film Bible* + lịch sử thoại) để giữ nhất quán đại từ xưng hô (*ta/ngươi*, *huynh/đệ*, *anh/em*, *tôi/cậu*) và tên riêng xuyên suốt. Với mức trần 8K token như các model chuyên dịch nhẹ (ví dụ *Hy-MT3*), không thể đưa kịch bản dài kèm *prompt caching* để đối chiếu xuyên suốt cả tập phim.
- **Bài toán không chỉ là dịch, mà là suy luận ngôn ngữ:** Phụ đề OCR/ASR thực tế thường dính lỗi đồng âm, thiếu chủ ngữ, câu cụt hoặc từ lóng/tu tiên. Model chuyên MT (7B–14B) được tối ưu để bám sát câu nguồn theo từng đoạn ngắn, nên rất yếu ở khâu tự suy luận sửa lỗi nguồn, gán nhãn người nói và viết lại câu cho vừa thời lượng đọc (*lip-sync / pacing*) mà không làm mất sắc thái.
- **Hiệu quả kinh tế thực tế:** Nhờ cơ chế *prompt caching* cực rẻ (**\$0,003–\$0,006 / 1M token**) và giá giờ thấp điểm (*off-peak*) giảm 50% của **DeepSeek V4.1 Flash**, chi phí API cho mỗi tập phim thực tế rất thấp — khi kiểm soát chặt chế độ *thinking* (tắt ở *Film Bible* & *Vision*, giữ mức `low` vừa đủ ở dịch/soát thoại để không bị đội tiền `reasoning_tokens`).

## Đã đo thật — và đã bỏ gì?

Mọi hướng đều được thử nghiệm đối chứng trên **29 video đầy đủ (~43,5 giờ phim thực tế)** thuộc **7 bộ phim** khác nhau (gồm cả các tập siêu dài tới **7 giờ 28 phút** với stem RF64 >4 GB), qua **85 lượt xuất hoàn chỉnh** ([Sổ quyết định](specs/001-dubbing-preview/research.md) · [Bằng chứng QA](specs/001-dubbing-preview/qa.md)):

| Hướng đã thử | Kết quả đo được | Quyết định |
|---|---|---|
| **Dịch cục bộ** (`Hy-MT2 7B` + `Qwen2.5`) | Chấm mù 156 câu: cục bộ lỗi vừa/nặng **21,2%** vs cloud **1,3%** | **Bỏ**, dùng cloud (~vài nghìn đồng/tập) |
| **Nhận diện giọng nói** (`CAM++` / `WeSpeaker`) | Hay gộp nhầm nhân vật; phim thứ hai `p = 0,69` không thấy lợi ích | **Dừng**, chuyển sang **Vision** |
| **Vision `reasoning="low"`** | Gây **128** lần cắt request trên 8 lượt chạy, tốn gần gấp đôi tiền | Đổi mặc định **`none`**: **0** cắt, phạt xưng hô ngang nhau (**67** vs **68**) |
| **Đoán ngữ cảnh từ tên tệp video** | Tên file mạng nhiều rác, dễ làm nhiễu Film Bible | **Bỏ** (`T094`), chỉ giữ nhập tên series |
| **Lô 50 dòng / tắt suy luận dịch chính / bỏ `[≤N]`** | Lô 50 chậm hơn 15–35%; tắt suy luận lỗi **4,5% → 11,4%**; bỏ `[≤N]` câu dài gần gấp đôi | **Loại cả ba**, giữ lô 80 + `low` + `[≤N]` |

## Âm thanh 3 lớp (`BS-RoFormer`)

Tách âm gốc thành nhạc nền và giọng gốc trên GPU, rồi trộn với giọng Việt theo đường hạ âm tính trước:

| Lớp | Xử lý |
|---|---|
| 1. Nhạc nền & hiệu ứng | Tách 3 dải tần: dải giữa `300–4500 Hz` chỉ khoét nhẹ **0–7,5 dB** tạo chỗ cho giọng đọc; dải trầm/cao gần như giữ nguyên (**0–1,875 dB**); nối khoảng ngắt tới **3 s**, vào **200 ms** / nhả **1,2 s** để nhạc nền không bị phập phồng (*pumping*) |
| 2. Giọng người gốc | Hạ sâu (**12–34 dB**, vào 80 ms / nhả 450 ms) lúc giọng Việt đọc, trả về nguyên mức để giữ tiếng cười, khóc |
| 3. Giọng Việt (mặc định Hải Đăng) | Cân từng câu −18 LUFS; xuất master −16 LUFS, đỉnh ≤ −1 dBTP |

Kết quả: giọng Việt rõ ràng trên nền mà nhạc nền vẫn liền mạch không phập phồng. **Ghi phụ đề Việt lên MP4** bật sẵn (làm mờ chữ Trung theo từng khung và ghi chữ Việt trắng trên nền đen 60%), mã hóa NVDEC/NVENC **song song** với bước trộn âm (giảm ~25% thời gian Export trên mẫu 180 giây). Bỏ chọn nếu muốn giữ nguyên luồng hình (`-c:v copy`). Chi tiết: [mix.md](specs/001-dubbing-preview/mix.md).

## Giao diện & Luồng xử lý

<table>
<tr>
<td width="50%"><img src="docs/images/01-chon-phim.png" alt="Thư viện Project với lưới ảnh bìa"><br><sub><b>Thư viện Project.</b> Nhấp đúp vào thẻ để vào Project.</sub></td>
<td width="50%"><img src="docs/images/02-giong-doc.png" alt="Hộp thoại chọn giọng đọc"><br><sub><b>Chọn giọng đọc.</b> Nghe thử 25 giọng Việt (14 nam, 11 nữ).</sub></td>
</tr>
<tr>
<td><img src="docs/images/04-dang-xu-ly.png" alt="Trang xử lý với 6 bước và thanh tiến độ"><br><sub><b>Đang thuyết minh.</b> Theo dõi sáu bước ngay trong Project, có thể tạm dừng và tiếp tục.</sub></td>
<td><img src="docs/images/05-ket-qua.png" alt="Trang kết quả với nút Phát video và Đổi giọng đọc"><br><sub><b>Kết quả trong Project.</b> Phát video, mở thư mục hoặc đổi giọng đọc.</sub></td>
</tr>
<tr>
<td><img src="docs/images/07-doi-giong.png" alt="Hộp thoại Đổi giọng đọc của video đã xuất"><br><sub><b>Đổi giọng đọc.</b> Đọc lại video đã xuất mà không cần dịch lại.</sub></td>
<td><img src="docs/images/06-lich-su.png" alt="Trang lịch sử thuyết minh"><br><sub><b>Lịch sử.</b> Mở lại video đã xuất và xem thời gian xử lý.</sub></td>
</tr>
</table>

**6 bước tự động:** `1. Chuẩn bị âm thanh` → `2. Tách 3-stem (BS-RoFormer)` → `3. OCR + ASR + Nam/Nữ` → `4. Dịch 3 tầng + Vision` → `5. Tạo giọng (25 giọng Việt)` → `6. Trộn 3-stem & xuất MP4`. Có thể **Tạm dừng** và **Tiếp tục** kể cả sau khi tắt máy.

### Quản lý phim nhiều tập

Tạo một **Project** cho mỗi bộ phim rồi thêm MP4 ở trang **Tập phim**. Từ menu **⋯** trên thẻ, bạn có thể đổi tên, đổi ảnh bìa hoặc xóa Project khỏi thư viện. Ảnh bìa có thể lấy từ các khung hình gợi ý của một tập hoặc từ tệp JPG/PNG. Khi xóa Project có tập chưa hoàn tất, hộp thoại sẽ cảnh báo rõ trước khi xác nhận; video đã xuất vẫn truy cập được qua Lịch sử, còn tệp nguồn, hồ sơ và checkpoint đều được giữ lại.

| [Chuẩn bị tập phim](docs/images/03-san-sang.png) | [Chọn ảnh bìa](docs/images/11-chon-anh-bia.png) |
| --- | --- |
| ![Chọn MP4 và tùy chọn ghi phụ đề trong Project](docs/images/03-san-sang.png) | ![Bốn khung hình gợi ý làm ảnh bìa](docs/images/11-chon-anh-bia.png) |

Các tập dùng chung hồ sơ nhân vật, quan hệ xưng hô và thuật ngữ xuyên suốt bộ phim:

- **Nhân vật:** Chỉnh tên Việt/Hán, phe phái, cấp bậc, biệt danh, mô tả ngoại hình và khóa mục đã duyệt để bảo vệ khi đồng bộ tập mới.
- **Sơ đồ quan hệ:** Kéo thả nhân vật, lọc theo phe phái, bấm nhãn trên đường nối để rà và sửa cặp xưng hô hai chiều.
- **Film Bible:** Quản lý tóm tắt tích lũy toàn phim, dòng thời gian từng tập, thuật ngữ, quy tắc sửa OCR và các xung đột cần duyệt.

| [Nhân vật](docs/images/16-nhan-vat.png) | [Sơ đồ quan hệ](docs/images/17-so-do-quan-he.png) |
| --- | --- |
| ![Danh sách nhân vật và bảng chi tiết bên phải](docs/images/16-nhan-vat.png) | ![Sơ đồ quan hệ nhân vật hai chiều](docs/images/17-so-do-quan-he.png) |

| [Film Bible](docs/images/18-film-bible.png) | [Cài đặt Project](docs/images/14-cai-dat-project.png) |
| --- | --- |
| ![Tóm tắt tích lũy và dòng thời gian từng tập trong Film Bible](docs/images/18-film-bible.png) | ![Cài đặt Project với bản nháp riêng, chặn tên trống và nút Bỏ thay đổi](docs/images/14-cai-dat-project.png) |

- **Bản nháp an toàn cho Cài đặt & Film Bible:** Thay đổi ở **Cài đặt** giữ riêng tới khi bấm **Lưu cài đặt Project** (có nút **Bỏ thay đổi**, chặn lưu tên trống). Bản nháp **Film Bible** được tự lưu trước khi rời về Thư viện hoặc tạo Project mới; nếu ghi thất bại, ứng dụng giữ nguyên bản nháp kèm lựa chọn **Thử lưu lại** hoặc **Hủy chuyển**.
- **Phục hồi tập lẻ cũ & lỗi rõ ràng tại chỗ:** Các tập lẻ chưa hoàn tất từ phiên bản cũ được tự gom vào Project **Phim lẻ (Lịch sử cũ)** mà không tạo bản ghi trùng để tiếp tục ngay trong giao diện. Khi thiếu tệp kết quả hoặc lỗi thao tác, thông báo hiện ngay tại trang bạn đang đứng.
- **Kiểm tra API một lượt, tạm dừng tức thì & tự chạy tiếp:** Bấm **Bắt đầu thuyết minh** kiểm tra kết nối API đúng một lần (hủy được ngay nếu bấm **Tạm dừng**). Khi thiếu cấu hình hoặc hết hạn mức, ứng dụng tự mở hộp thoại API rồi tự chạy tiếp sau khi lưu khóa hợp lệ; các lỗi tạm thời được tự thử lại có giới hạn.
- **Hiệu ứng nền theo hệ thống & dọn tệp tạm thông minh:** Hiệu ứng kính/sóng trên màn tiến độ tự theo thiết lập giảm chuyển động của Windows theo thời gian thực (bạn có thể bật/tắt riêng trong phiên). Tệp trung gian nặng tự được dọn sau khi xuất xong trong khi giữ tệp debug/checkpoint; nếu cần đổi giọng sau khi thư mục tạm đã dọn, app tự tái tạo stem từ video nguồn.

| [Cảnh báo xóa Project](docs/images/13-xoa-project.png) | [Thông báo thiếu tệp tại Tập phim](docs/images/15-tep-ket-qua-bi-thieu.png) |
| --- | --- |
| ![Hộp xác nhận xóa Project cảnh báo số tập chưa hoàn tất](docs/images/13-xoa-project.png) | ![Thông báo lỗi ngay trong danh sách tập khi MP4 bị di chuyển](docs/images/15-tep-ket-qua-bi-thieu.png) |

Khi thấy **Chờ đồng bộ**, bạn vẫn có thể phát video đã xuất. Bấm **Đồng bộ lại** để cập nhật hồ sơ từ dữ liệu đã lưu. Bước này không gọi API dịch.

| [Chờ đồng bộ](docs/images/08-cho-dong-bo.png) | [Đã cập nhật hồ sơ](docs/images/09-da-dong-bo.png) |
| --- | --- |
| ![Nút Đồng bộ lại bên cạnh tập phim](docs/images/08-cho-dong-bo.png) | ![Tập phim đã đồng bộ thành công](docs/images/09-da-dong-bo.png) |

## Yêu cầu & Cài đặt nhanh

- **Yêu cầu:** Windows 64-bit, GPU NVIDIA hỗ trợ CUDA 12.8, ~25 GB trống (lần đầu tải ~11 GB runtime/model về `%LOCALAPPDATA%\PhaNgu`), Antigravity CLI (`agy`).
- **Cài đặt:** Tải `PhaNgu-Setup-<phiên bản>.exe` (~150 MB) tại [Releases](https://github.com/tuanlh/pha-ngu/releases/latest) rồi chạy cài đặt. Mở **Tệp → Cấu hình Antigravity (agy)…** để cài CLI, đăng nhập Google và kiểm tra model.
- **Khôi phục kết nối:** Nếu AGY yêu cầu đăng nhập lại hoặc đổi model, làm theo hướng dẫn trong hộp khôi phục rồi bấm **Lưu & tiếp tục**. Công việc đã lưu tiếp tục từ checkpoint.

| [Cài đặt Antigravity](docs/images/19-antigravity-agy.png) | [Khôi phục kết nối](docs/images/20-antigravity-khoi-phuc.png) |
|---|---|
| ![Trạng thái sẵn sàng và hạn mức Antigravity](docs/images/19-antigravity-agy.png) | ![Phiên hết hạn với nút Đăng nhập lại](docs/images/20-antigravity-khoi-phuc.png) |
- **Cách dùng:** Tạo hoặc mở **Project** → chọn MP4 ở **Tập phim** → bấm **Bắt đầu thuyết minh** → bấm **Phát video** khi hoàn tất. Tệp `Phim_thuyetminh.mp4` nằm cạnh phim gốc.
- **Ghi phụ đề Việt lên MP4** bật sẵn khi chọn video trong Project. App làm mờ chữ Trung mà OCR nhận ra và ghi chữ Việt trắng trên nền đen 60% ngay trên hình. Có thể bỏ chọn trước khi bắt đầu.

## Câu hỏi thường gặp

- **Chi phí:** Phá Ngữ miễn phí; API `deepseek-v4.1-flash` cho đoạn 30 phút (602 câu) tốn khoảng **0,20 USD** phần chữ + **0,02–0,08 USD** phần Vision (tổng ~0,22–0,28 USD giờ cao điểm, giảm nửa vào giờ thấp điểm theo [bảng giá DeepSeek](https://api-docs.deepseek.com/quick_start/pricing)).
- **Quyền riêng tư:** Video và âm thanh không rời khỏi máy; chỉ lời thoại và khung hình tĩnh 768px (khi bật Vision) gửi tới API bạn cấu hình.
- **Thời gian:** Đo thực tế trên RTX 5060 Ti 16 GB: mẫu 60–75 giây mất ~2 phút; tập 30 phút mất ~10–15 phút cho bước dịch; phim dài **7 giờ 28 phút** (`9.060` câu) có bước tạo giọng VieNeu tối ưu batch (nhanh hơn **2,45×**) chỉ mất **~25 phút** và bước Export song song 8 nhân (gồm nén AAC + ghép ADTS) mất **~19 phút**.
- **Dữ liệu & gỡ cài:** Mọi dữ liệu nằm ở `%LOCALAPPDATA%\PhaNgu`. Gỡ qua Settings của Windows (mặc định giữ lại thư mục dữ liệu).

## Giấy phép & Người phát triển

Mã nguồn mở theo [GNU GPL v3](LICENSE) · Thành phần bên thứ ba: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) · Thay đổi qua các phiên bản: [CHANGELOG.md](CHANGELOG.md).  
Phát triển & build từ nguồn: [docs/phat-trien.md](docs/phat-trien.md) · [Constitution](.specify/memory/constitution.md) · [Đặc tả](specs/001-dubbing-preview/spec.md) · [Sổ quyết định](specs/001-dubbing-preview/research.md) · [QA](specs/001-dubbing-preview/qa.md).
