# Lịch sử phát hành Phá Ngữ

Mỗi phiên bản mới cần có mục `## [<version>] - YYYY-MM-DD` tương ứng; workflow `.github/workflows/release.yml` tự động trích đúng mục này làm ghi chú phát hành trên GitHub Release.

## [0.5.0] - 2026-12-28

- **Dịch và tự biên tập trong một phiên.** Mặc định Gemini Helium (High) đọc trọn ý trước khi chia dòng, tự kiểm tra những ý thêm vào và thử cách hiểu khác theo mạch cảnh. Khi bật Vision, AGY tự chọn bảng ảnh 4×4 cần xem.
- **Chọn trực tiếp từng MP4.** Bỏ giao diện Project và Film Bible. Giữ dữ liệu cũ và lịch sử trên máy. Mỗi video được dịch độc lập nên tên riêng và xưng hô có thể khác giữa các tập.
- **Cài đặt ngay trên màn hình chọn phim.** Nút bánh răng hiện cách dịch đã lưu. Chỉ Chat nhiều lượt có lựa chọn thể loại và 1–4 luồng song song.
- **Phụ đề Việt luôn được gắn trên hình.** Tùy chọn ưu tiên phụ đề chỉ áp dụng cho việc đọc phụ đề nguồn để dịch.
- **Khi nâng cấp**, chạy bộ cài đè lên bản cũ rồi kiểm tra model đã lưu trong **Tệp → Cấu hình Antigravity (agy)…**. Bước dịch còn dở có thể phải chạy lại. Nên thử một đoạn ngắn và kiểm tra lời dịch trước khi dùng bản xuất.
- **Quyền và yêu cầu hệ thống.** Chế độ Dịch và tự biên tập cho AGY toàn quyền tài khoản Windows hiện tại, kể cả chạy lệnh và truy cập tệp ngoài thư mục video. Cần Windows x64, GPU NVIDIA hỗ trợ CUDA 12.8, Internet, tài khoản Antigravity và khoảng 25 GB trống. Bộ cài chưa ký mã.

## [0.4.0] - 2026-12-24

- **Chuyển sang Antigravity CLI (AGY).** Film Bible, Vision, dịch và soát lỗi dùng CLI chính thức của Google. Bản này thay cấu hình API key và Base URL ở v0.3.1 bằng đăng nhập Google. Mặc định dùng `gemini-helium-medium` và 2 lượt xử lý song song.
- **Cài đặt và đăng nhập.** Chạy bộ cài, mở Phá Ngữ và đợi tải runtime cùng model. Vào **Tệp → Cấu hình Antigravity (agy)…**, cài CLI nếu thiếu, đăng nhập trong trình duyệt, bấm **Kiểm tra lại** rồi **Lưu cài đặt** khi sẵn sàng. Hộp khôi phục hướng dẫn xử lý phiên hết hạn, model và hạn mức. Sau khi kết nối lại, dùng **Lưu & tiếp tục** để chạy từ điểm lưu.
- **Runtime và xử lý.** Bộ cài kèm DLL Visual C++ x64 để sửa lỗi thiếu `VCRUNTIME140.dll`. ASR gom các đoạn dài tương đương thành lô. Một số worker ưu tiên lõi hiệu năng trên CPU lai có hỗ trợ. Phá Ngữ chuẩn bị ảnh Vision trong lúc chờ Film Bible và thêm kiểm tra nghĩa, người nói và xưng hô.
- **Yêu cầu và giới hạn.** Windows x64, GPU NVIDIA với driver hỗ trợ CUDA 12.8, Internet và khoảng 25 GB trống để cài. Lần mở đầu tải thêm khoảng 11 GB. Bộ cài chưa ký mã. Hạn mức và model tùy tài khoản Google. Câu dịch, vai và xưng hô vẫn có thể sai. Hãy thử với một đoạn ngắn trước khi xử lý phim dài.

[Bộ cài Windows](https://github.com/tuanlh/pha-ngu/releases/download/v0.4.0/PhaNgu-Setup-0.4.0.exe) · [SHA-256](https://github.com/tuanlh/pha-ngu/releases/download/v0.4.0/PhaNgu-Setup-0.4.0.exe.sha256) · [Hướng dẫn cài đặt](https://github.com/tuanlh/pha-ngu#cài-đặt) · [Thay đổi từ v0.3.1](https://github.com/tuanlh/pha-ngu/compare/v0.3.1...v0.4.0)

## [0.3.1] - 2026-12-23

Bản vá cải thiện kiểm tra dịch thuật cloud (`cloud-bible-v14`, `cloud-dialogue-v41`) và hậu kiểm sau đợt rà soát tập 797–826:

- **Giữ đúng câu hỏi khi nguồn bị ASR đặt sai dấu câu:** bổ sung kiểm tra ngữ cảnh lượt hỏi – đáp giả thiết (`contextual_question_missing`) và tín hiệu ngữ pháp (`question_rendered_as_statement`) để không dịch câu hỏi tính khả thi thành câu khẳng định.
- **Chuẩn hóa xưng hô & bảo toàn biệt danh:** chuẩn hóa cách tự xưng của nhân vật nam khi đối thoại với anh/chị trong cả Film Bible lẫn lời nhắc dịch trên Bible đã lưu, đồng thời tránh tự ý đổi biệt danh nhân vật vừa nói rõ sang tên chính.
- **Mở rộng hậu kiểm phủ định:** nhận diện thêm mẫu phủ định tiếng Việt "làm gì có" trong `postcheck_rules.py` và bổ sung bộ kiểm thử hồi quy (`414/414` unit test Python đạt).

**Full Changelog**: https://github.com/tuanlh/pha-ngu/compare/v0.3.0...v0.3.1

## [0.3.0] - 2026-12-21

Bản phát hành lớn với kiến trúc **Thư viện Project**, **Film Bible v2 (Nhân vật / Sơ đồ quan hệ)**, **xuất phụ đề Việt song song bật sẵn** và đợt củng cố độ tin cậy giao diện & dịch thuật sau T128:

- **Thư viện Project & quản lý phim nhiều tập (`T114`–`T118`, `T127`):**
  - Giao diện lưới 2–3 cột với ảnh bìa JPEG 640×360 (gợi ý 4 khung hình từ MP4 hoặc nhập JPG/PNG), tìm kiếm/lọc theo thể loại, đổi tên, xóa logic có cảnh báo tập chưa hoàn tất (giữ nguyên video đã xuất, hồ sơ và checkpoint).
  - Các tập trong cùng Project dùng chung **Hồ sơ nhân vật** (khóa mục đã duyệt, ảnh chân dung Vision), **Sơ đồ quan hệ hai chiều** (kéo thả, lọc phe phái, sửa xưng hô trực tiếp; khung nhãn tự giãn theo bề rộng chữ) và **Film Bible** (tóm tắt tích lũy, thuật ngữ, sửa OCR, xung đột).
  - Chặn bắt đầu job mới ngoài Project; đồng bộ Project Bible an toàn bằng khóa tệp `bible.lock` và cho phép bấm **Đồng bộ lại** khi chờ đồng bộ mà không gọi lại API dịch.
- **Xuất phụ đề Việt lên MP4 song song mặc định (`T120`–`T126`):**
  - Bật sẵn **Ghi phụ đề Việt lên MP4** khi chọn video: làm mờ chữ Trung theo biên khung nguồn và ghi chữ Việt trắng trên nền đen 60%, mã hóa NVDEC/NVENC **song song** với bước trộn âm 3-stem (giảm ~25% thời gian Export trên mẫu 180 giây). Bỏ chọn nếu muốn giữ `-c:v copy`.
  - Sửa kiểm tra FPS sau remux (chấp nhận sai số tích lũy nửa khung theo giá trị phân số) và hỗ trợ phục hồi MP4 trộn âm sẵn khi ghi phụ đề.
- **Củng cố độ tin cậy GUI sau `T128`:**
  - Giữ bản nháp riêng cho **Cài đặt Project** (chặn tên trống, có **Bỏ thay đổi**) và tự lưu an toàn bản nháp **Film Bible** trước khi rời hoặc tạo Project mới (lỗi ghi giữ bản nháp kèm **Thử lưu lại** / **Hủy chuyển**).
  - Tự động ghép các job lẻ cũ (`project_id IS NULL` từ DB v4 hoặc thư mục chỉ có checkpoint) vào **Phim lẻ (Lịch sử cũ)** không trùng lặp; chặn mở/tiếp tục Project đã xóa trong khi Lịch sử vẫn phát/mở thư mục được.
  - Gắn lỗi đổi giọng với đúng job, đặt lại mặc định bật phụ đề cho từng video mới, kiểm tra Cloud API **một lượt** có thể hủy ngay khi bấm **Tạm dừng**, gắn ngữ cảnh trang cho lỗi mở tệp bất đồng bộ và theo dõi thiết lập giảm chuyển động của Windows theo thời gian thực.
- **Cải tiến dịch thuật, nhận diện người nói Vision & dọn tệp tạm:**
  - Tự động dọn tệp tạm trung gian nặng sau khi xuất xong trong khi giữ tệp debug/checkpoint; stem tách nhạc tự tái tạo từ video nguồn khi đổi giọng nếu thư mục tạm đã bị dọn.
  - Bổ sung kiểm tra người nói bằng ảnh tham chiếu ở lượt tự giới thiệu / báo đến, siết kiểm tra tình thái, cảnh giới, phủ định hàm ý và hậu kiểm xuyên tập.
- **Cập nhật `README.md` & ảnh chụp giao diện mới:** Bổ sung bộ ảnh chụp **Nhân vật**, **Sơ đồ quan hệ**, **Film Bible**, **Cài đặt Project**, **Cảnh báo xóa Project** và **Thông báo thiếu tệp**, cùng bộ kiểm thử hồi quy Windows UI Automation (`-ProjectRegression -VerifyOnly` và `-WorkspaceDemo`).

**Full Changelog**: https://github.com/tuanlh/pha-ngu/compare/v0.2.4...v0.3.0

## [0.2.4] - 2026-12-16

Bản nâng cấp trải nghiệm giao diện, tối ưu tốc độ OCR/TTS và chất lượng trộn nhạc nền M&E:

- **Cải thiện UX giao diện & cấu hình Cloud API (`T107`):**
  - Tự động mở hộp thoại **Cấu hình API dịch cloud** kèm ghi chú bắt buộc và giải thích lý do không dùng model nhỏ chạy local khi bắt đầu thuyết minh mà chưa có API key, hoặc bất cứ khi nào API báo hết quota / lỗi xác thực (`HTTP 401/402/403/429`, `TOKEN_PACKAGE_EXHAUSTED`), và tự chạy tiếp ngay sau khi lưu key hợp lệ.
  - Bấm trực tiếp vào tên **Giọng đọc** ngay trên màn hình chọn video để mở hộp thoại chọn giọng.
  - Dời phần cài đặt lên thanh **Menu Bar** (`File`: *Mở video…*, *Cài đặt…*, *Cấu hình API dịch cloud…*, *Lịch sử*, *Thoát*; `Help`: liên kết GitHub, Releases và trang giới thiệu).
- **Chống phập phồng nhạc nền M&E (`T104`):** Giảm độ hạ dải giữa tối đa xuống `7,5 dB` (giữ gần như nguyên vẹn dải trầm/cao `<= 1,875 dB`), nối khoảng ngắt thoại tới `3,0 s` với thời gian vào `200 ms` và nhả mượt `1,2 s` để nhạc nền ổn định giữa các câu thoại.
- **Tăng tốc GPU VieNeu TTS `2,45×` (`T105`):** Nâng batch mặc định lên `16` (`SUPER_BATCH_FACTOR = 4`), ghi WAV và lưu checkpoint chồng lấp I/O song song với lượt GPU tiếp theo.
- **Bỏ bước `Describe` (`T106`):** Rút gọn quy trình xuống 6 bước (vẫn giữ tương thích ngược khi mở checkpoint cũ).
- **OCR CPU đa luồng & thuật ngữ cổ trang (`T103`):** Chạy OCR song song nhiều luồng CPU (`DUB_OCR_WORKERS`), sửa lỗi ngắt oan stall 120s bằng heartbeat theo từng khung và ngưỡng `300 s`, bổ sung quy tắc 2 lớp `Vu sư / Vu y / Đại Vu` (cấm `thầy mo`) và bảo vệ đồng âm ASR đơn âm tiết (`巫` vs `乌`/`屋`/`五`).

**Full Changelog**: https://github.com/tuanlh/pha-ngu/compare/v0.2.3...v0.2.4

## [0.2.3] - 2026-12-15

Bản tối ưu hiệu năng toàn diện cho bước **Xuất video (`Export`)**, hỗ trợ phim dài nhiều giờ (>4 GB) và ghi nhận thời gian xử lý từng bước:

- **Trộn âm thanh 3-stem & nén AAC 224k song song đa nhân (`T100`–`T102`):** Chia các phim dài ($\ge 120$ s) thành tối đa 8 đoạn theo bội 16 giây (`CHUNK_ALIGN_SECONDS = 16`, vừa tròn khung AAC 1024 mẫu), chạy `stems_graph` 1 lần duy nhất (`chunk_premix_graph` xuất kép `[out]` và `[vo_out]`), đo `kweighted_energy` song song, đọc thẳng WAV 48 kHz mono khi `tempo = 1` (`read_wav_f32_direct`), chạy `4× alimiter` + nén `aac 224k` song song 8 nhân rồi ghép khung ADTS liền mạch (`stitch_adts_chunks`, `-bsf:a aac_adtstoasc`), chỉ remux video đúng 1 lần duy nhất.
- **Kiểm tra giải mã nhanh & thanh tiến độ mượt (`T100`, `T101`):** Với video dài $> 300$ s (`-c:v copy`), kiểm tra toàn vẹn gói `-c copy -f null` toàn phim kèm 3 cửa sổ giải mã CUDA 15 s song song (`decode_check_windows`; đặt `DUB_FULL_DECODE_CHECK=1` nếu cần giải mã toàn bộ); ánh xạ `out_time_us` vào từng bước (`Reporter::run_ranged`, `Reporter::run_parallel`) để thanh `%` cập nhật liên tục, không báo giả đứng tiến độ.
- **Hỗ trợ tệp WAVE `RF64` (> 4 GB) (`T099`):** Thay thế trình đọc RIFF giới hạn 4 GB bằng `open_wave` hỗ trợ cả `RF64` (`ds64` 64-bit `data_size`, `WAVE_FORMAT_EXTENSIBLE`, seek 64-bit) cho phim dài nhiều giờ.
- **Ghi thời gian từng stage vào SQLite (`T098`):** Lưu `stage_elapsed_ms` vào `Job` và bảng `jobs` (`user_version = 3`), tự động backfill từ `health.log` cho job cũ.
- **Cập nhật `README.md`:** Bổ sung giải thích lý do dùng Cloud API (`DeepSeek V4.1 Flash`) thay vì model chuyên dịch nhẹ.

**Full Changelog**: https://github.com/tuanlh/pha-ngu/compare/v0.2.2...v0.2.3

## [0.2.2] - 2026-12-15

Bản vá nâng cao độ chính xác dịch thuật, xử lý lỗi xưng hô đảo vai vế và lọc thẻ OCR chuyển cảnh:

- **Sửa lỗi đảo vai vế ở câu đáp vâng lệnh (`是`/`遵命`):** Tự động lật lại nhãn `[seen]` bị ngược khi cấp trên bị gán nói câu đáp vâng lệnh với cấp dưới (`sanitize_seen`), gỡ nhãn phản ứng gây nhiễu ngay trước đó và ép vòng sửa xử lý lại cả cụm thoại (`compliance_inversion_notes`); bổ sung lỗi hậu kiểm `compliance_role_reversed` (`T097`).
- **Lọc thẻ OCR chuyển cảnh 1 khung (`_drop_transition_overlaps`):** Loại bỏ các thẻ phụ đề OCR ngắn (`<= 500 ms`) bị dính chữ của cả câu trước lẫn câu sau trong khoảnh khắc chuyển cảnh để tránh làm cụt hoặc cắt đôi câu thoại kế tiếp (`T096`).
- **Bảo toàn số nhiều, độc thoại & biệt danh:** Ngăn việc gộp đại từ số nhiều (`我们`/`咱们`/`我等`) thành số ít (`_plural_collapsed`), ngăn tự xưng chức danh (`bổn tướng`/`bản quan`) trong độc thoại nội tâm khi nguyên văn không có `本将`/`本官`, và giữ nguyên biệt danh suồng sã cho nhân vật có chức danh trong `unify_nicknames` (`T096`).
- **Sửa chính tả, siết prompt & bổ sung từ vựng cổ trang/tiên hiệp:** Tự động sửa lỗi chính tả `ất→ắt` trước vị từ và các cụm Hán-Việt gượng (`mỏ mạch` → `mạch khoáng`, `cao danh đại tính` → `cao tính đại danh`) trong `finish_line`; siết prompt `cloud-bible-v9`, `cloud-dialogue-v19` và `vision_speakers.RULE`; bổ sung thuật ngữ (`育婴馆`, `摊派`, `矿脉`, `作坊`, `高姓大名`) cùng cặp đồng âm (`界石/届时`, `逐张/逐章`, `炼气/炼天`) vào profile `co-trang` và `tien-hiep` (`T096`).

**Full Changelog**: https://github.com/tuanlh/pha-ngu/compare/v0.2.1...v0.2.2

## [0.2.1] - 2026-12-14

Bản vá cải thiện trải nghiệm giao diện tiến trình và kết quả:

- **Giới hạn tiến độ đang chạy tối đa 99%:** Khi bước cuối vẫn đang xử lý, thanh tiến độ và nhãn hiển thị dừng ở mức `99% hoàn thành` (`stage_progress` & `process_progress`) thay vì nhảy lên `100%` trước khi chuyển sang màn hình Kết quả (`T095`).
- **Biểu tượng loading quay mượt (60 fps):** Thêm vòng quay hổ phách cạnh tiêu đề `"Đang thuyết minh"` trong suốt quá trình xử lý (tự dừng khi tạm dừng hoặc gặp lỗi) (`T095`).
- **Biểu tượng tích xanh lớn khi hoàn thành:** Thay dấu tích nhỏ ở màn hình Kết quả bằng biểu tượng tròn xanh lớn, rõ nét cạnh `"Video đã sẵn sàng"` (`T095`).
- **Cập nhật ảnh chụp giao diện** cho `README.md` và trang giới thiệu GitHub Pages.

**Full Changelog**: https://github.com/tuanlh/pha-ngu/compare/v0.2.0...v0.2.1

## [0.2.0] - 2026-12-14

Bản nâng cấp lớn, tập trung giải quyết lỗi **xưng hô sai vai vế**, **tên riêng/thuật ngữ nhảy loạn**, **tốc độ dịch phim dài** và **chất lượng âm thanh 3 lớp**.

### Dịch thuật & Xưng hô (Cloud + Vision)
- **Nhận diện người nói bằng khung hình (Vision — bật mặc định khi có video nguồn):** Trích khung hình tĩnh 768px cho từng câu thoại để xác định đúng ai đang nói với ai (`[seen A>B]`), dùng `reasoning="none"` giúp không bị cắt request, tốc độ ngang bản không Vision và chi phí chỉ nhỉnh thêm ~0,02–0,08 USD/tập 20–30 phút (`T093`).
- **Xưng hô theo bậc vai vế:** Film Bible xếp bậc ai trên ai dưới và sinh bảng xưng hô hai chiều, bổ sung luật hậu kiểm bắt lỗi đảo vai vế (`T083`).
- **Chốt tên riêng một cách viết duy nhất:** Tự phát hiện và gộp các biến thể tên địa danh, tông môn, đan dược bị sai đồng âm 1 chữ từ phụ đề gốc để đồng bộ xuyên suốt tập phim và series (`T082`).
- **Lượt `review` có luật chống sửa lố (`REVIEW_RULES`, PROMPT v17):** Ngăn việc cắt mất phủ định, điều kiện, con số hoặc tự thêm họ tên khi rút gọn câu, kèm cổng kiểm duyệt tự động bằng code (`T087`).
- **Dịch song song theo nhóm khối cân bằng cho mọi độ dài phim:** Chia nhóm khối (trần 800 dòng/nhóm, gối 40 dòng có bản nháp ở ranh giới) giúp tăng tốc 1,5–2,3 lần mà không đứt mạch ngữ cảnh (`T081`, `T085b`), tự tách đôi khối nếu request bị cắt giữa chừng, nâng giới hạn request đồng thời lên tối đa 500 mỗi key (mặc định 8, `T084`).
- **Bỏ lấy tên tệp video làm ngữ cảnh dịch:** Tránh tên file chứa rác làm nhiễu Film Bible; giữ tên bộ phim (series) khi người dùng chủ động nhập (`T094`).

### Âm thanh & Giọng đọc
- **Trộn âm thanh 3 lớp thích ứng (`BS-RoFormer`):** Tách riêng nhạc nền/hiệu ứng và giọng gốc, hạ nền theo 3 dải tần với look-ahead trước 80 ms, cân từng câu thuyết minh về −18 LUFS và xuất master −16 LUFS (đỉnh −1 dBTP), giữ trọn tiếng cười/khóc của diễn viên mà giọng Việt vẫn rõ ràng (`T074`).
- **Một giọng đọc thống nhất (25 giọng Việt, mặc định Hải Đăng) & Đổi giọng sau khi xuất:** Nghe thử và chọn giọng ngay trong ứng dụng; có thể đọc lại video đã xuất bằng giọng khác mà không cần dịch lại (`T076`).

### Độ ổn định & Trải nghiệm
- **Tự động chạy tiếp khi gặp lỗi tạm thời (`Auto-resume`):** Chỉ chạy tiếp job bị lỗi mạng/API, không bao giờ tự chạy lại job người dùng đã bấm Tạm dừng (`T078`).
- **Sửa lỗi xuất phim ghép nhiều đoạn (`decode check`):** Chạy kiểm tra giải mã ngoài GPU để không lỗi trên các clip đổi tham số giữa luồng.
- **Nhật ký chi tiết mọi request cloud** (`work/cloud-requests.jsonl`) phục vụ chẩn đoán tốc độ, token và lỗi API (`T079`), tự sửa dòng bị vỡ ký tự `U+FFFD`.
- **Viết lại toàn bộ `README.md`** cùng ảnh chụp giao diện cập nhật mới nhất.

**Full Changelog**: https://github.com/tuanlh/pha-ngu/compare/v0.1.0...v0.2.0

## [0.1.0]

Phiên bản phát hành đầu tiên của Phá Ngữ (bộ cài mỏng Windows CUDA 12.8, OCR + ASR đối chiếu, dịch cloud DeepSeek, trộn âm thanh, xuất MP4).
