# Feature Specification — Thuyết minh thông minh phim Trung Quốc

**Feature Branch**: `001-dubbing-preview`  
**Created**: 2026-12-02  
**Updated**: 2026-12-04
**Status**: Active (Chinese-only, Single narrator voice, Male/Female detection for translation, 3-Stem Vocal-Only Ducking)

## Phạm vi ngôn ngữ

Ứng dụng **chỉ hỗ trợ phim tiếng Trung Quốc** (ASR tiếng Trung `zh`, dịch Trung → Việt). Không hỗ trợ phim tiếng Nhật hoặc tiếng Hàn; mọi cấu hình và tài liệu liên quan đến Nhật/Hàn đều nằm ngoài phạm vi sản phẩm.

## Triết lý sản phẩm — Thuyết minh thông minh (Voice-over Narration)

Đây là ứng dụng **thuyết minh phim** (không phải lồng tiếng thay thế hoàn toàn). Pipeline âm thanh luôn tuân theo **Kiến trúc 3-Stem không phá hủy (Non-destructive 3-Stem Architecture)** và **Vocal-Only Ducking**:

1. **Stem 1 — M&E (Nhạc nền + Hiệu ứng âm thanh)**: Tách riêng từ âm thanh gốc và giữ nguyên ở **0 dB** xuyên suốt phim. Không duck track này theo thoại; chỉ áp dụng nén bảo vệ nhẹ **2–3 dB** khi mức M&E vượt ngưỡng che lấp giọng nói (ví dụ > -10 dBFS).
2. **Stem 2 — Original Vocals (Giọng gốc đã tách)**: Nơi kiểm soát hành vi thuyết minh. Giữ nguyên **0 dB** khi không có lời thuyết minh và hạ mượt riêng stem này xuống khoảng **-15 dB đến -18 dB** (mục tiêu -16,5 dB) khi TTS tiếng Việt đang đọc, giúp khán giả nghe rõ tiếng Việt nhưng vẫn cảm nhận được sắc thái, cảm xúc gốc của diễn viên.
3. **Stem 3 — VN TTS Vocals (Giọng Việt mới sinh)**: Cân loudness (RMS theo thoại gốc đang nói) ngang mức Stem 2 để giọng thuyết minh hòa quyện tự nhiên, không quá to hay quá nhỏ.

## User Scenarios & Testing

### US1 — Tạo và mở video thuyết minh Nam/Nữ 3-Stem (P1)

Người dùng chọn MP4 tiếng Trung, ứng dụng tự động tách 3 stem, nhận dạng thoại tiếng Trung, phân biệt giới tính người nói (Nam/Nữ) cho từng câu thoại, dịch sang tiếng Việt, tổng hợp giọng nam cho nhân vật nam và giọng nữ cho nhân vật nữ xuyên suốt phim, trộn theo cơ chế Vocal-Only Ducking và xuất MP4 cạnh tệp nguồn. Tệp thử 180 giây (`samples/TaoHoaLinhHo-3min-1080p.mp4`) được dùng để kiểm thử thực tế.

### US2 — Chọn một giọng đọc, đổi giọng sau khi xuất (P1)

Người dùng mở `Cài đặt nâng cao`, chọn **một giọng đọc** (mặc định giọng nam trầm ấm Hải Đăng), nghe thử từng mẫu, lưu vào SQLite và giữ ổn định qua các lần khởi động lại. Sau khi xuất xong, trang kết quả và lịch sử có nút **Đổi giọng đọc**: chọn giọng khác thì chỉ chạy lại từ bước giọng đọc (giọng, trộn, xuất), dùng lại bản dịch và mọi bước trước, ra thêm một MP4 mới cạnh bản cũ (`<tên>_thuyetminh_<giọng>.mp4`); bản cũ không bị ghi đè.

### US3 — Điều khiển và phục hồi (P1)

Người dùng nhìn thấy bước hiện hành, tiến độ và thông tin sức khỏe, có thể tạm dừng, tiếp tục hoặc mở lại ứng dụng để tiếp tục mà không chạy lại các stage đã hoàn tất.

### US4 — Kiểm tra độc lập từng module và qua GUI (P2)

Kiểm tra độ chính xác phân biệt Nam/Nữ trên đoạn mẫu 180 giây, kiểm tra 3-Stem mix (M&E 0 dB, Original Vocals duck -15 đến -18 dB khi có TTS, TTS cân loudness với thoại gốc), kiểm tra GUI chọn giọng Nam/Nữ và kiểm tra đầu, giữa, cuối video thành phẩm.

### Edge Cases

Đường dẫn Unicode và khoảng trắng, video thiếu audio, đuôi sai, tệp biến mất, GPU thiếu hoặc hết bộ nhớ, model chưa được cài, đóng app đang chạy, đoạn thoại rất ngắn (< 0,5 giây) hoặc ồn khi phân biệt Nam/Nữ, khoảng lặng, phiên checkpoint cũ chỉ có 1 giọng (`voice`).

## Requirements

- **FR-001** — Chỉ nhận MP4 tiếng Trung Quốc (loại bỏ hỗ trợ Nhật/Hàn), giữ nguyên nguồn và xử lý toàn bộ tệp người dùng chọn khi bấm bắt đầu. Chế độ cắt 180 giây chỉ dùng trong CLI QA hoặc checkpoint preview cũ.
- **FR-002** — Stage chuẩn bị, tách 3-stem (M&E + Original Vocals), ASR + phân biệt giới tính Nam/Nữ, dịch Trung–Việt, tổng hợp giọng Nam/Nữ, trộn 3-stem & xuất có biên kiểm thử riêng. GPU dùng cho video và các stage suy luận âm thanh (BS-RoFormer, Qwen3-ASR và Qwen3-ForcedAligner, phân loại giới tính Wav2Vec2, VieNeu). Vision, dịch và soát lỗi chạy qua Antigravity CLI. OCR chạy trên CPU.
- **FR-003** — Tự động phân biệt giọng Nam/Nữ cho từng câu thoại trên Stem 2 (`vocals.wav`). Vẫn ghi `gender` và `gender_confidence` cho từng câu, vì bản dịch dùng chúng để chọn cách xưng hô; nhưng giọng đọc là **một giọng duy nhất** cho mọi câu (`voice_id` trong manifest).
- **FR-004** — Trộn âm theo **Non-destructive 3-Stem Architecture**: giọng Việt (Stem 3) cân về khoảng -18 LUFS từng câu; giọng gốc (Stem 2) và M&E (Stem 1, ba dải) hạ theo đường bao tất định để giọng Việt trội hơn nền tối thiểu khoảng 12 LU trong phần lớn đoạn thuyết minh; master khoảng -16 LUFS, true peak ≤ -1 dBTP sau AAC (chi tiết trong [mix.md](mix.md)). Giữ nguyên stream hình (`-c:v copy`), thời lượng và tốc độ khung hình.
- **FR-005** — GUI Windows tiếng Việt với `Cài đặt nâng cao` cho phép chọn và nghe thử **một giọng đọc** (lưu SQLite), và nút **Đổi giọng đọc** để đọc lại một video đã xuất từ bước giọng đọc. (Tùy chọn `Dùng tên tệp video làm ngữ cảnh dịch` đã bỏ từ T094, 2026-12-14.)
- **FR-006** — Điều phối nền có pause/resume, trạng thái bền vững theo stage và checkpoint tối đa 120 giây. Ghi bằng chứng xác nhận trước khi đánh dấu hoàn tất.

### Key Entities

Job (lưu `voice`, `voice_folder`, `earlier_outputs`; job cũ có `male_voice`/`female_voice` vẫn đọc được, `voice` là giọng nam cũ), checkpoint, stage, phát ngôn nguồn (`start_ms`, `end_ms`, `zh`, `gender`, `gender_confidence`), bản dịch (`vi`, `zh_corrected`), manifest giọng (`audio`, `voice_id`, `speech`, `gender` nếu có), 3 stem âm thanh (`backing.wav`, `vocals.wav`, `narration.pcm`), MP4 thành phẩm.

## Success Criteria

- **SC-001** — Xuất MP4 phát và giải mã CUDA 0 lỗi, giữ chiều dài, kích thước và tốc độ khung hình của tệp đã chọn.
- **SC-002** — Phân biệt Nam/Nữ trên 58 câu thoại của mẫu phim Trung Quốc 180 giây đạt độ chính xác cao (≥ 95%), gán đúng giọng nam cho nhân vật nam và giọng nữ cho nhân vật nữ.
- **SC-003** — Kiểm tra 3-Stem mix xác nhận: Stem 1 (M&E) giữ 0 dB không bị duck theo thoại, Stem 2 (Original Vocals) hạ -15 đến -18 dB khi TTS đang đọc, Stem 3 (VN TTS) cân loudness ngang thoại gốc.
- **SC-004** — GUI `Cài đặt nâng cao` chọn một giọng đọc, nghe thử được cả giọng nam và nữ, lưu SQLite bền vững qua khởi động lại; `Đổi giọng đọc` chỉ chạy lại giọng, trộn và xuất, không chạm bản dịch, không ghi đè MP4 cũ.
- **SC-005** — Không còn tài liệu hay mã nguồn mở rộng sang phim Nhật/Hàn; ứng dụng chỉ xử lý phim Trung Quốc.

## Assumptions

Cài một lần qua mạng nếu cache thiếu (`backend/prepare_models.py`). Tách stem, ASR, phân biệt giới tính và TTS chạy offline trên GPU NVIDIA CUDA. Dịch và mô tả video cần mạng tới API cloud người dùng cấu hình. Tệp mẫu và dữ liệu xử lý nằm ngoài Git.

## Hỗ trợ dịch bằng phụ đề

- **FR-015 — Phụ đề Việt trên hình khi xuất MP4 (T120).** Mọi lần xuất phim đầy đủ từ GUI và CLI đều ghi phụ đề Việt khi có lời dịch. Dùng tọa độ và thời gian từ OCR để làm mờ vùng chữ Trung dính hình, đặt lời Việt đã dịch lên cùng vị trí bằng chữ trắng trên nền đen 60% độ đục. Xuất NVENC với bitrate gần luồng video nguồn. Giữ âm thanh đã trộn và video nguồn. Không có công tắc xuất phụ đề. Tùy chọn đọc phụ đề Trung chỉ quyết định nguồn nhận dạng.

- **FR-007** — Người dùng có thể bật phụ đề hỗ trợ dịch theo từng video. Ưu tiên track văn bản tiếng Trung, sau đó đọc chữ trên hình bằng OCR cục bộ. Phụ đề hỗ trợ chọn cách viết khi câu có mốc thời gian và nội dung trùng khớp với ASR. Khi phần lớn thẻ phụ đề rõ của video khớp lời nghe được (ít nhất 20 thẻ, 75 %), phụ đề được coi là kịch bản thoại: thẻ rõ được giữ cả khi ASR nghe sai, hoặc không nhận ra gì nhưng giải mã riêng đoạn âm thanh đó có tiếng nói. Thẻ không thay lời thoại khác đang nói cùng lúc, trừ trường hợp chỉ có một câu ngắn, dài tương đương, nằm trọn trong thời gian thẻ (coi là ASR nghe sai); thẻ im lặng (tiêu đề, bảng hệ thống), biển hiệu đứng lâu, thẻ chủ yếu là chữ số và tiếng ho/cười vẫn không được thêm. Giữ nguyên thoại gốc, người nói, số lượng, phủ định và đại từ. Job tiếp tục khi phụ đề thiếu hoặc không đọc được.
- **SC-006** — So sánh hai đoạn 10 phút với cấu hình cũ và mới, ghi số chỗ hiệu chỉnh, ví dụ có lợi hoặc gây lỗi và chi phí OCR thực tế. Kiểm tra cả đường lui khi không có dữ liệu phụ đề.

## Ưu tiên phụ đề

Job mới mặc định ưu tiên câu phụ đề đã đối chiếu. ASR bổ sung phần không có phụ đề, kiểm tra chữ nghi vấn và phân loại giọng bằng mốc của lượt thoại đã ghép.

## Hồi quy Liễu Khê

Tên địa danh đã xác minh ưu tiên âm Hán Việt. Cụm vị giác đã đối chiếu giữ đúng nghĩa.

## Hồi quy đoạn thím mắng Nhị Cẩu Tử

Ưu tiên cue ổn định theo nhiều khung và ngữ cảnh. Chữ xưng hô đã được đối chiếu có thể khôi phục từ phụ đề khi ASR tách mảnh.

## Rà nội dung Linh Hồ

Mẫu Linh Hồ cần rà từng dòng Việt trước khi giao bản thử.

## Rà Cóc Vàng

Rà trọn mẫu Cóc Vàng 10 phút, đối chiếu lời dịch, chữ trên hình, âm thanh nhận dạng và vai giao tiếp.

## Mô tả video và mẫu phút 10–20

- Video mới có bước tạo mô tả tiếng Việt từ toàn bộ lời thoại đã xử lý, tối đa 500 từ. Xem ngay ở kết quả và mở riêng từ lịch sử. Lịch sử cũ vẫn đọc được.
- Rà lời Việt của hai mẫu từ phút 10 đến 20 theo phụ đề trên ảnh, ASR, người nói và diễn biến. Lưu bảng đối chiếu, TXT dùng tạo giọng và bản MP4 đã kiểm tra.

## Phương pháp hậu kiểm bắt buộc cho OCR + ASR + Translate

Mọi đợt kiểm tra chất lượng hoặc nâng cấp chuỗi **OCR + ASR + Translate** bắt buộc phải thực hiện hậu kiểm trực tiếp theo quy trình 4 bước, không chỉ dựa vào điểm tự động hay log chạy:

1. **Tự xem khung hình video gốc**: Trích xuất khung hình nguyên độ phân giải tại các mốc đại diện và các mốc nghi vấn (chữ khó, tên riêng, số liệu, lời hát nền, cảnh không có phụ đề, cảnh chuyển lượt nói), trực tiếp mở và đọc chữ phụ đề đóng sẵn trên ảnh để nắm chính xác chữ gốc và hiểu diễn biến, nhân vật, bối cảnh phim.
2. **Đối chiếu đầu ra OCR & ASR với khung hình**: So sánh chữ trên ảnh gốc với `subtitles.json` và `asr.json` để xác nhận OCR đọc đúng ký tự (không mất chữ, không nhầm nét, không lọt watermark/lời hát, không lệch vùng ngang/dọc) và ASR ghép đúng mốc, dấu câu, giới tính.
3. **Trích xuất và đọc toàn bộ transcript tiếng Việt dùng cho TTS**: Xuất toàn bộ `translation.json` thành tệp văn bản theo thứ tự thời gian (`[mốc] [Nam/Nữ] ZH / VI`) — đúng nội dung sẽ đưa vào bước tạo giọng TTS.
4. **Đọc hiểu đối chiếu phụ đề gốc và đánh giá độ chuẩn bản dịch**: Đọc xuyên suốt bản transcript tiếng Việt theo mạch phim, đối chiếu từng điểm tranh chấp với phụ đề gốc trên khung hình để kiểm tra nghĩa, thuật ngữ, tên riêng, xưng hô theo vai và mạch câu; ghi trung thực cả các lỗi đã sửa lẫn giới hạn còn lại vào `specs/001-dubbing-preview/qa.md`.

## Nguyên tắc sửa lỗi OCR, ASR, Translate và chống hồi quy

Mọi bản sửa lỗi cho chuỗi **OCR, ASR và Translate** bắt buộc tuân thủ hai nguyên tắc cố định sau (tự động áp dụng cho mọi phiên làm việc mà không cần người dùng nhắc lại):

1. **Giải pháp tổng quát dùng chung cho mọi video (không hardcode theo phim)**: Mọi chỉnh sửa phải dựa trên quy luật ngôn ngữ, tín hiệu âm thanh/thời gian, ngữ cảnh hội thoại hoặc cấu trúc phụ đề áp dụng được cho nhiều bộ phim khác nhau về sau. Tuyệt đối không hardcode tên nhân vật, địa danh, câu thoại riêng lẻ hay bản vá ăn khớp riêng cho một bộ phim cụ thể.
2. **Rà soát chống hồi quy cho toàn bộ lỗi cũ đã sửa**: Sau mỗi lần sửa lỗi mới, bắt buộc bổ sung unit test tương ứng và rà lại các mốc/trường hợp lỗi cũ đã sửa trên các video đã kiểm thử trước đó (như `coc-vang`, `linh-ho`, `luu-dan`) để bảo đảm bản sửa mới không làm phát sinh lại lỗi cũ hay phá hỏng các ca đã chuẩn.

Sau khi chọn tệp, người dùng có thể giữ chế độ dịch tự động hoặc chọn Tiên hiệp / Tu tiên / Cổ trang. Lưu lựa chọn theo job. Thuật ngữ thể loại chỉ gợi ý khi có bằng chứng trong câu và cảnh. QA phân biệt chữ trên hình, lời nói, nguồn sau căn chỉnh và nghĩa tiếng Việt.

## Dịch bằng LLM cloud (2026-12-08)

- **FR-012** — **Tệp → Cấu hình Antigravity (agy)…** dùng Antigravity CLI đã đăng nhập Google. Người dùng chọn từ danh sách `agy models` (mặc định `gemini-helium-high`). Chỉ Chat cho đặt từ 1 đến 4 luồng (mặc định 2). Trước khi lưu hoặc bắt đầu tác vụ cần dịch, ứng dụng kiểm tra CLI, phiên đăng nhập và model. Hộp khôi phục phân biệt lỗi CLI, phiên, hạn mức và model, rồi cho tiếp tục từ điểm lưu sau khi kiểm tra thành công.
- **FR-013** — App chỉ lưu cấu hình vào SQLite (`settings.cloud_api`) sau khi API trả lời thử thành công, nạp lại ở lần mở sau, và kiểm tra lại API trước khi chạy stage dịch/mô tả; khi API không dùng được, job dừng trước stage đó với thông báo rõ ràng. Key không xuất hiện trong log, dòng lệnh hay Git.
- **FR-014** — Dịch dùng ngữ cảnh dài: một request Hồ sơ phim cho cả transcript (tóm tắt, nhân vật, thuật ngữ, xưng hô, thể loại, sửa đồng âm), sau đó các lô khoảng 80 dòng cắt theo khoảng lặng cảnh (không cắt giữa một câu bị tách qua hai dòng phụ đề), mặc định bật suy luận mức low khi dịch và soát (`DUB_CLOUD_REASONING=none` để tắt; Hồ sơ phim, mô tả video và lệnh kiểm tra API không suy luận). Sau lần dịch đầu, mỗi lô có một lượt soát lại; bản sửa chỉ được nhận khi không thêm lỗi kiểm tra được và không mất tên, thuật ngữ. App tự ghép tên Hán-Việt và thuật ngữ profile; prompt mỗi lô chỉ chứa tên và thuật ngữ được nhắc tới trong lô. Kiểm tra tất định từng dòng (rỗng, chữ Hán, Pinyin, từ ngoại, rớt phủ định, số lượng, quá dài, lặp ý giữa hai dòng) và gửi lại các dòng lỗi. Checkpoint theo lô để tiếp tục khi lỗi mạng.


## Antigravity CLI (T129)

### Khôi phục kết nối AGY (T133)

- Cài đặt và hộp khôi phục phân biệt thiếu CLI, chưa đăng nhập, hết phiên, hết hạn mức, lỗi model, đang kiểm tra và sẵn sàng. Người dùng có thể cài hoặc đăng nhập bằng quy trình chính thức của Google ngay từ ứng dụng.
- Chỉ chặn các bước cần AGY. Lỗi xác thực dừng thử lại tự động và cho tiếp tục từ điểm lưu sau khi kiểm tra lại thành công.

- Constitution 5.0.0 thay cấu hình nhà cung cấp HTTP ở FR-002 và FR-012–FR-014 bằng Antigravity CLI chính chủ. Mặc định Helium Medium, hai lượt song song, cho chọn model từ `agy models` và từ một đến bốn lượt song song. App kiểm model và khả năng trả lời trước khi lưu hoặc bắt đầu job. Dịch và soát dùng phiên `stream-json`, tái tạo phiên khi chạm 200.000 token ngữ cảnh.
- Với câu khẳng định không thể làm được hoặc không có cơ hội thành công, lượt dịch giữ độ chắc chắn. Ca khớp bộ kiểm mà còn bị làm nhẹ sau vòng sửa sẽ dừng lô để tránh xuất nội dung sai.

## Hồ sơ phim dùng chung giữa các tập

- **FR-015** — Các tập trong cùng một Project dùng chung nhân vật, thuật ngữ, quan hệ, quy tắc sửa và ảnh tham chiếu. Chỉnh sửa đã khóa được bảo vệ khi hợp nhất. Một quy tắc đồng âm chỉ nhận một xác nhận cho mỗi phương án theo mã tập đã lưu.
- **FR-016** — Khi không ghi được hồ sơ sau dịch, lưu yêu cầu cập nhật để thử lại. Video đã xuất vẫn mở được. Trang Tập phim hiển thị trạng thái chờ và cho phép thử lại riêng phần đồng bộ từ kết quả đã lưu.
- **SC-007** — Kiểm tra việc ghi đồng thời, đọc hồ sơ cũ và thử lại sau khi mất xác nhận. Mỗi yêu cầu đồng bộ chỉ được áp dụng một lần. Bộ hồi quy xuyên tập phát hiện thay đổi tên, người nói, phủ định, số lượng hoặc xưng hô trên các câu có đáp án.

## Thư viện Project và luồng thuyết minh trong Project (T127)

- **FR-017** — Thư viện hiển thị 2–3 cột thẻ có ảnh bìa, tên, thể loại và số tập. Mở bằng nhấp đúp hoặc Enter khi thẻ có tiêu điểm. Menu thẻ cho phép đổi tên, đổi ảnh bìa và xóa có xác nhận.
- **FR-018** — Ảnh bìa dùng khung gợi ý từ MP4 của tập trong Project, MP4 đang chọn hoặc ảnh PNG/JPEG người dùng chọn. Giữ ảnh đã lưu qua lần mở sau. Khi chưa chọn ảnh, dùng hình thay thế.
- **FR-019** — GUI chỉ tạo job mới từ Project. Tiến độ, tạm dừng, tiếp tục và kết quả giữ điều hướng Project. Lịch sử giữ khả năng truy cập các đầu ra cũ. Xóa Project khỏi thư viện giữ các video, hồ sơ và checkpoint.

## Hồi quy thao tác Project (T128)

- **FR-020** — Cài đặt Project dùng bản nháp riêng. Tên trắng không lưu được. Tập mới dùng cấu hình đã lưu và lỗi lưu giữ bản nháp để sửa.
- **FR-021** — Mở lại Lịch sử giữ trang quay về. Lỗi phát hoặc mở thư mục phải hiện ở trang khởi tạo thao tác. Nút Phát dạng biểu tượng có tên đọc được qua Windows UI Automation.
- **FR-022** — Hộp xác nhận xóa nêu rõ các tập dở sẽ không thể tiếp tục trong ứng dụng, đồng thời giữ dữ liệu đã lưu.

## T131 — Hiệu năng QA

Mỗi lần chạy QA media qua CLI kể cả kiểm một bước, chạy lại và tiếp tục phải đo CPU, RAM, GPU, VRAM, I/O, thời gian tường mỗi bước và toàn lượt từ đầu. Lưu riêng cả lượt lỗi hay dừng. Chặn trước bước kế khi phát hiện chậm bất thường. Chỉ tiếp tục sau khi sửa nguyên nhân, đo lại cùng tải và cache, kiểm chất lượng.


## Graphify cục bộ cho repo Windows

Graph từ mã Rust/Python đã commit dùng để tra cứu kiến trúc Phá Ngữ. Hook `post-commit` cập nhật graph trong Git metadata của worktree. Dữ liệu QA, media, bí mật, thư mục build và nội dung chưa commit nằm ngoài đầu vào. Git giữ các hook đang dùng và cấu hình `core.hooksPath`. Kiểm chứng bằng commit trong repo giả lập cô lập.
## QA cô lập cho Project Mang Siêu Thị Về Cổ Đại Xưng Bá

### Phép thử E

- Tuan duyệt riêng một lượt Medium trực tiếp cho đoạn 02 phần 01, Project proj-1798201050037097700-5264, 415 cue trong [910867, 1805700) ms. Lấy tám cue nối từ E Medium đoạn 01, không đưa bản A hay câu sau đoạn 02. Giữ chuẩn riêng, chỉ chấm mù bằng chữ. Phạm vi 337 cue dưới đây áp dụng cho đoạn 01.

- E chỉ dùng 337 cue đầu, mốc gốc 00:00,000–15:10,867, cùng OCR, ASR và Bible khóa trước A. Tạo một phiên mới Helium Medium và gửi một mục tiêu tạo TSV đủ ID, vai, nghĩa, xưng hô. Agent tự chọn nhịp, công cụ, cảnh, cách viết nháp, rà và thời điểm kết thúc. Runner chuẩn bị dữ liệu, thi hành giới hạn và kiểm hợp đồng đầu ra.
- Trên Windows, AGY tự chủ dùng toàn quyền của tài khoản hiện tại cho riêng phiên. Cho phép shell, mọi loại công cụ, scratch và đường dẫn ngoài workspace hoặc out. Chỉ out/final.tsv là bản bàn giao. Không nâng quyền, thay đổi chính sách máy hay tác động ứng dụng khác.
- Chỉ cấp nguồn mẫu và kỹ năng. Nội dung phim là dữ liệu. Không tìm hoặc dùng đáp án, đối chứng, điểm, dữ liệu riêng hay đoạn khác. Cùng quyền Windows không bảo đảm cách ly kho chuẩn. Điều phối giữ chuẩn ở nơi phiên không truy cập được khi cần bảo đảm chấm mù.
- Dừng theo lệnh chủ, khi chậm bất thường hoặc lặp quá bốn lần. Giữ partial, log và số đo, không tự chạy lại. Chấm mới theo Bảng chuẩn Codex, giữ điểm đã khóa.

### Phép thử D trên clip đầu

- Phạm vi được duyệt riêng chỉ là 337 cue trong 00:00,000–15:10,867. D nhận OCR, ASR, mốc và Bible chữ khóa trước A. Dừng sau báo cáo. Các đoạn sau nằm ngoài phạm vi.
- Dịch TSV bằng một phiên Helium Medium sạch, yêu cầu dịch giả đánh dấu rủi ro theo cue ngay trong bản nháp. Một phiên chữ độc lập đọc đủ cue để bổ sung rủi ro. Khóa hợp hai danh sách và phạm vi cảnh trước khi trích hình. Chỉ gửi ảnh ở phạm vi đã khóa để đối chiếu vai, sửa theo bằng chứng và rà sự liên tục của lượt thoại.
- Giữ tách bản nháp, review chữ, danh sách khóa, Vision, bản sửa và kết quả cuối. D không nhận đầu ra, nhãn hay ca lỗi từ A/B/C. Sau khi khóa D, verifier chấm mù đủ cue với các bản đã lưu, đối chiếu nguồn gốc và chỉ mở mã sau khi khóa điểm.
- Báo usage và tài nguyên từng pha, mọi lần thử, số cue đánh dấu và số cue gửi ảnh. Mốc chậm lấy từ A/B/C đã đo trên cùng clip, phân biệt tổng tường với tổng pha. Không ghi vào Bible Project hay thay mặc định.

- Chỉ xử lý Mùa 1-2 Phần 01. Chia theo mốc chuyển cảnh gần 15 phút ở khoảng trống thoại. Giữ mốc gốc và dùng chung trạng thái Project. Đuôi đã duyệt của đoạn trước chỉ làm ngữ cảnh đọc cho đoạn sau. Mỗi cue thuộc một đoạn duy nhất.
- Mỗi đoạn sở hữu khoảng nửa mở từ khung đầu đến trước khung kết thúc. Nếu nguồn có lời vắt qua mốc dự kiến, dịch chuyển mốc cắt ra ngoài cả cue và xác minh lại hai phía trước khi xuất. Ngữ cảnh đuôi có mốc gốc cùng vai và thoại đã duyệt, nằm ngoài tập ID phải xuất ở đoạn kế.
- Trên đoạn đầu, khóa OCR, ASR, Bible chữ trước A, mốc và ngữ cảnh. A dùng Full Vision. B dùng cảnh, khuôn mặt và giọng cục bộ để chọn ca cần AGY, cho phép xin thêm ảnh trong clip. C chỉ đưa bằng chứng chữ, mốc và Bible khóa. Mỗi bản dùng một phiên dịch Helium Medium mới, TSV và cùng quy trình rà.
- Đo tài nguyên, thời gian, request, input mới, cache, output gồm thinking, quota và mọi lần thử. Dừng trước bước kế khi phát hiện chậm bất thường hoặc lỗi nặng. Điều tra rồi đo lại trước khi chạy tiếp.
- Lấy delta theo phiên từ bộ đếm AGY. Input mới lấy `input_tokens`, cache đọc lấy `cache_read_tokens` và output đã gồm thinking, nên không cộng thinking lần hai. Tách lượt Vision, dịch TSV, rà sửa, Bible và dò model. Báo số request thử, thành công, thất bại và request thiếu usage. Ghi delta gộp hoặc trường thiếu rõ ràng nếu không quy được về một stage. Đọc phần trăm hạn mức Gemini 5 giờ và tuần trước/sau mỗi nhánh, giữ ảnh chụp JSON, không quy đổi hạn mức thành token.
- Chấm mù đủ cue A/B/C theo nguồn, báo số lượng và tỷ lệ theo mức độ và loại lỗi. Chỉ sang đoạn hai sau báo cáo, rà độc lập và sửa lỗi chặn. Giữ Full Vision cho các đoạn sản xuất.
- Chấm theo ID, mốc video và chữ hoặc tiếng gốc. Mỗi cue được đánh dấu lỗi vai, xưng hô, nghĩa, phủ định, số, sót hoặc lặp nếu gặp. Mức nặng gồm đảo quan hệ người nói/nghe, đảo ngôi vế, mất phủ định hoặc đổi nghĩa quan trọng. Mức vừa làm sai một chi tiết có ý nghĩa nhưng không đảo mạch truyện. Mức nhẹ chỉ ảnh hưởng tự nhiên hoặc sắc thái. Ghi cue nguồn mơ hồ riêng và nêu mẫu số câu đủ căn cứ khi báo tỷ lệ vai.

## Bảng chuẩn Codex

Áp dụng cho lượt chấm mới, thay hướng dẫn mở ảnh và so lại nhiều đối chứng trước đây. Tách người lập chuẩn trước khi xem ứng viên, bên dịch không có quyền đọc kho, điều phối giữ khóa và verifier chỉ nhận chữ một ứng viên mới cùng chuẩn. Mỗi cue có nghĩa, vai nói/nghe, xưng hô, tên, số, phủ định, biến thể, bằng chứng, độ chắc và điểm chưa xác định. So tương đương theo ngữ cảnh. Thiếu chứng cứ không kết luận đúng hay sai. Khóa Project, nguồn chữ SHA-256, đoạn, phiên bản, ID và mốc tuyệt đối. Từ chối sai khóa, thiếu dòng, lệch mốc, phạm vi chồng hoặc ứng viên đã phát. Giữ điểm cũ, không chấm lại để chuyển quy trình. Phân biệt rõ bảng hồi cứu với bảng độc lập lập trước.

## Rà lượt thoại ngày 26/12

Chủ duyệt sửa ngôi theo người nghe và lượt đáp trong app. Thử chữ riêng từ nháp E gốc đoạn 02, giữ mẫu đúng và bất định. Không mặc định gọi agent con.

### AGY tự chủ một nhiệm vụ

Job mới mặc định dùng E tự kiểm Helium Medium, tôn trọng model và chế độ đã lưu. Job cũ thiếu trường chế độ tiếp tục chat. Mỗi phiên E nhận mục tiêu thật trong TASK.md UTF-8 riêng và hướng dẫn trong AGENTS.md. Gửi lời nhắc ngắn bằng -p, nhận stream-json. Giữ phiên chat đa lượt hiện có. Không tự bật reviewer, không kèm đáp án hay gợi ý lỗi. Mã định danh nguồn cần thiết cho hợp đồng đầu ra vẫn nằm trong dữ liệu nhiệm vụ.

## Audit 29

QA E phải chạy được từ checkout sạch trên Windows với Project tổng hợp riêng, CLI giả và model do người kiểm chọn. Dừng trước suy luận khi sai mã, schema, nguồn, mốc, Project, Bible, ngữ cảnh nối hoặc model. Không cần dữ liệu phim hay tài khoản dịch thật.

### Film Bible trong E
Job E thường lập hoặc bổ sung hồ sơ ngay cả với Project rỗng. AGY tự chọn thứ tự dịch, xem ảnh, sửa hồ sơ và soát trong một phiên. Giữ hướng xưng hô, mốc chuyển biến và căn cứ. Tách điều chưa chắc, giữ khóa, sửa tay và ranh giới Project. Không thay đầu vào hoặc kết quả QA khóa.

## AGY tự quyết quy trình dịch

Theo yêu cầu Tuan ngày 26/12, E thường giao một mục tiêu cho toàn job. AGY tự chọn công cụ, cách chia việc, ủy quyền, thời điểm và số lần sửa Bible, xem ảnh, dịch và kiểm. Chỉ nghiệm thu sản phẩm cuối. Quy định này thay yêu cầu lập Bible trước nháp và biên nhận thao tác của E thường. Giữ nguồn, xác nhận tay, Project, STOP, phát hiện lặp, mất tiến triển và đo đạc.

## Vai trò biên dịch phim trong E

Tuan duyệt định vai chuyên gia biên dịch và biên tập lời thoại phim Trung Quốc sang tiếng Việt trong E thường. Giữ toàn quyền lựa chọn phương pháp và công cụ.

Khi kiểm quan hệ E, tách dẫn chứng xác định danh tính khỏi dẫn chứng cho lượt đối đáp. Giữ kiểm chữ nguồn cho từng tên, thuật ngữ và bí danh.

Với Vision, giữ riêng đề xuất chỉ có trên hình và thiếu bằng chứng chữ. Cho phép thiếu chiều xưng hô chưa có chứng cứ.

Giữ nguyên mô tả dài. Khi chỉ có xưng hô một chiều, kiểm đúng chiều tại lời dẫn dùng vai thay tên. Tách tóm tắt dựa vào mục chưa xác minh khỏi lịch sử chính.

## QA Helium High 4×4

Bản thử độc lập cho từng đoạn đã khóa dùng gemini-helium-high, chỉ dịch và biên tập. Cấp thoại và bảng ảnh 4×4 theo ID. Giữ tên theo phim. Không giao Bible, nhãn vai, lịch sử đoạn trước hay đáp án. Không đổi mặc định ứng dụng.

## Mặc định E 4×4 cho job mới

Ngày 26/12 Tuan chuyển phương án QA thành mặc định. Job E mới dùng Helium High nếu chưa chọn model riêng. Chỉ dịch và biên tập, giữ tên theo nguồn phim, không yêu cầu vai, không đọc hay cập nhật Bible. Giữ lựa chọn Chat, tắt Vision và job cũ. Quyết định này thay yêu cầu tích lũy Bible trong E mới.

## Video độc lập từ 27/12/2026

Tuan yêu cầu mở thẳng trang chọn MP4. Bỏ giao diện Project, hồ sơ phim, nhân vật, đồng bộ và mọi xử lý Bible. Mọi job cũ vẫn có trong lịch sử. Không xóa kho dữ liệu hoặc tạo nhóm cho video mới.

## E tự biên tập A + B + C từ 28/12/2026

Tuan chọn một phiên AGY dịch rồi tự biên tập, thay phương án hai agent ngày 27/12. Mặc định gemini-helium-high, tự chọn bảng ảnh 4×4 khi bật Vision. Kiểm ý thêm, phản biện cách hiểu và đọc trọn ý trước khi chia dòng. Giữ model đã chọn và chế độ Chat.

## Giao diện dịch và phát hành 0.5.0 · 28/12/2026

Màn hình chọn video cho biết cách dịch đã lưu và mở được cài đặt dịch. Hiển thị mô tả một phiên, Vision 4×4 và quyền AGY ngay trong cài đặt. Chỉ hiện số luồng và thể loại khi dùng Chat. Cập nhật README, ảnh và phát hành Windows.
