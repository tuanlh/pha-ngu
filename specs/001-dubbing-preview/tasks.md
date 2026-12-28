# Tasks

- [x] T001 [US3] Initialize Git and Spec Kit, ratify constitution, complete research and contracts. FR-001 FR-002 FR-006.
- [x] T002 [P] [US3] Configure Codex implementation and independent verification roles. FR-006.
- [x] T003 [P] [US1] Implement capped CUDA preview, module validation, mixing and safe export. FR-001 FR-002 FR-003 / SC-001.
- [x] T004 [P] [US1] Implement CUDA ASR, translation and single-voice TTS, setup and stage smoke. FR-002 FR-003 / SC-002.
- [x] T005 [P] [US2] Implement Rust durable job orchestration, CLI, pause, recovery and health checks. FR-005 / SC-004.
- [x] T006 [P] [US2] Implement staged Vietnamese native UI and icons. FR-004 FR-005 / SC-005.
- [x] T007 [US2] Independently exercise native UI states, checkpoint, pause/resume and restarts. FR-004 FR-005 / SC-004 SC-005.
- [x] T008 [US1] Run only the three-minute sample and independently review timing, voices, meaning and mix. FR-001 FR-003 FR-006 / SC-001 SC-002 SC-003.

T001 precedes T002–T006. T007 exercises integrated T003–T006. T008 requires working stages and independent evidence. GPU-heavy tasks are serialized on the physical device.

## Phạm vi GUI hiện tại

Các task T012–T015 và kết quả QA cho luồng toàn bộ tệp được theo dõi trong [full-input.md](full-input.md).

Các task T016–T020 cho nhận diện Phá Ngữ, cấu hình giọng, đường dẫn MP4 và SQLite được theo dõi trong [pha-ngu.md](pha-ngu.md).

Các task T021–T024 và kết quả nghiên cứu mô hình được theo dõi trong [lifecycle.md](lifecycle.md).

Các task T025–T030 cho kiến trúc thuyết minh 3-Stem (Vocal-Only Ducking), phân biệt giọng Nam/Nữ, chọn riêng giọng Nam/Nữ và bỏ hỗ trợ Nhật/Hàn được theo dõi trong [thuyet-minh-v3.md](thuyet-minh-v3.md).

## Hồi quy chất lượng nhận dạng và xưng hô

- [x] T031 Chặn ASR lặp gợi ý, giới hạn timestamp theo VAD, khôi phục phạm vi VAD và giữ ranh giới lượt thoại.
- [x] T032 Ràng buộc sửa đồng âm, sửa xưng hô theo bằng chứng từng câu và đồng bộ checkpoint dịch.
- [x] T033 Chạy lại hai đoạn 10 phút bằng pipeline CUDA, đối chiếu OCR và lưu bằng chứng.

## Hỗ trợ dịch bằng phụ đề

- [x] T034 Thêm lựa chọn theo job và lấy track chữ/OCR CPU đồng thời với tách thoại.
- [x] T035 Ghép theo thời gian, bảo vệ nội dung nhạy với sai nghĩa và ghi bằng chứng sửa.
- [x] T036 Kiểm tra hợp đồng và hai mẫu A/B, ghi chi phí và hạn chế.

## Ưu tiên phụ đề

- [x] T037 Ưu tiên phụ đề đã đối chiếu và phân loại theo mốc mới.
- [x] T038 So sánh hai mẫu, xác nhận câu gọi và ghi bằng chứng.

## Hồi quy Liễu Khê

- [x] T039 Sửa tên Liễu Khê và vị đắng chát, kiểm tra lại bước dịch và bản xuất Linh Hồ.

## Hồi quy đoạn thím mắng Nhị Cẩu Tử

- [x] T040 Sửa cue xưng hô và mảnh trùng, tạo lại giọng và MP4 trên mẫu Linh Hồ.

## Rà nội dung Linh Hồ

- [x] T041 Rà toàn bộ Linh Hồ và sửa quy tắc cho các lỗi đã tái hiện.
- [x] T042 Kiểm tra TXT, manifest và tái xuất mẫu đã hiệu đính.

## Rà Cóc Vàng

- [x] T043 Chạy và rà trọn mẫu Cóc Vàng, ghi rõ sửa chung và sửa riêng.
- [x] T044 Tạo lại giọng và video, kiểm tra TXT khớp manifest và nghĩa các cảnh trọng điểm.

## Mô tả video và rà hai mẫu tiếp theo

- [x] T045 Thêm stage mô tả toàn transcript, kiểm tra giới hạn và phục hồi.
- [x] T046 Trình bày mô tả ở kết quả và popup lịch sử, kiểm tra lưu trên SQLite.
- [x] T047 Rà hai mẫu 10–20 phút, ghi đối chiếu, kiểm tra bản lời và video.

## Đánh giá OCR tiếng Trung và FireRed

- [x] T048 So sánh các trọng số OCR trên khung ảnh đã đọc trực tiếp và trích lại hai mẫu.
- [x] T049 Tách nguyên nhân lọt lời hát, đối chiếu VAD và ASR trên cùng stem, ghi quyết định.

## Nâng cấp OCR 5 bước, lọc nhạc hát ASR và dịch ghép mệnh đề

- [x] T050 Triển khai OCR full-frame 5 bước (OpenCC t2s, lọc vùng ngang/dọc, v6-small + v5-server xác minh) và đối chiếu trực tiếp 45 khung gốc + hai đoạn 10 phút.
- [x] T051 Triển khai lọc tiếng hát theo tỷ lệ stem, chuyển dấu câu ASR→OCR, rà lỗi đồng âm `refine-v6` và dịch ghép mệnh đề `dialogue-v20`, hậu kiểm toàn bộ transcript tiếng Việt của hai đoạn mẫu.
- [x] T052 Sửa các giới hạn sau hậu kiểm: ghép âm tiết số `numbers_to_cn`, khử trùng lặp/gợi ý biến thể đồng âm gần trong Film Bible (`refine-v8`), dịch tuần tự trong từng cảnh song song giữa các cảnh (`dialogue-v21`), hậu kiểm lại cả hai đoạn mẫu.
- [x] T053 Lưu quy trình hậu kiểm 4 bước vào `spec.md`, cắt và chạy kiểm chứng 30 phút đầu của cả hai video trong `samples/`, trực tiếp xem 12 khung hình + soát transcript 20:00–30:00, sửa 5 lỗi tổng quát (`subtitle_timeline.py`, `refine-v9`, `dialogue-v22`) và chạy xác nhận lại.
- [x] T054 Cắt 10 phút đầu phim thứ 3 (`Xuyên Không Thành Lưu Dân`) vào `samples/`, chạy tới bước Translate (chưa TTS), trực tiếp xem 12 khung hình + soát toàn bộ transcript, sửa 4 lỗi tổng quát (`subtitle_timeline.py`, `asr.py`, `dialogue-v23`) và chạy xác nhận lại.
- [x] T055 Cắt tiếp 30 phút (`10:00–40:00`) phim thứ 3 (`Xuyên Không Thành Lưu Dân`), chạy tới bước Translate (chưa TTS), đối chiếu khung hình + toàn bộ 940–955 dòng transcript, sửa lỗi căn chỉnh thẻ đơn khung / khử chồng mốc (`subtitle_timeline.py`) và lỗi hồi quy ASR đè OCR (`refine-v10`), chạy xác nhận lại đạt `overlaps=0` và 0 hồi quy Pass 2.
- [x] T056 Xử lý tổng quát 5 biên giới cuối (`subtitle_timeline.py`, `translate.py` `dialogue-v25`: gộp thẻ chung hơi ASR, phát hiện/dịch lại rò Pinyin bằng `pypinyin`, ngữ cảnh thương cổ đại, hồi đáp ngắn sau câu hỏi, mảnh cầu nối lệch biên & cổ văn `夫`) và chạy hồi quy đầy đủ trên cả 4 clip thực tế (100 phút phim, đạt `overlaps=0` và `0` rò Pinyin trên 4/4 clip).
- [x] T057 Chạy và hậu kiểm trọn bộ phim gốc `Cóc Vàng` (1 giờ 49 phút, 2.143 dòng, dừng ở Translate — chưa TTS), trực tiếp xem 8+3 khung hình 1080p, sửa 5 lỗi tổng quát (`subtitles.py` lọc cụm ngang trung tâm & khử phụ đề đốt đúp, `refine-v11` hậu tố 2 chữ & ưu thế tần suất, `dialogue-v26` bỏ ví dụ chéo phim / bắt Pinyin 1 âm tiết / phục hồi EOS rỗng), chạy xác nhận lại toàn phim + rà hồi quy phim cũ.
- [x] T058 Hoàn tất TTS + trộn 3-stem + xuất MP4 trọn bộ `Cóc Vàng` (1h49m, xác nhận giải mã CUDA 0 lỗi), và dò lỗi trên 2 phim mới chưa từng kiểm thử (`Tạo Hóa Linh Hồ` P2T1 & P1T2, mỗi mẫu 20 phút), bổ sung lọc Pinyin glossary (`refine-v12`), họ kép & thuật ngữ tiên hiệp phổ quát (`dialogue-v27`), chặn phẩy 1 chữ cuối (`subtitle_timeline.py`) và chạy xác nhận lại đạt `0` chồng mốc & `0` rò Pinyin.
- [x] T059 Sửa tổng quát lỗi dịch nghĩa đen biệt danh/tên nhân vật (`蛛儿 → Chu Nhi` không còn `"Con nhện"`): bổ sung nâng cấp mục người trong glossary và phát hiện tất định biệt danh hô gọi `X儿` (`refine-v14`), chuẩn hóa tên nhân vật Hán-Việt 1-đối-1 trực tiếp bằng Hy-MT2-7B có cache và chốt lọc danh từ đồ vật sau lượng từ (`dialogue-v29`), cùng mở rộng khử tiền tố sát biên (`subtitle_timeline.py`); xác nhận bằng 56/56 test Python, 7/7 test Rust và chạy lại GPU trên 3 clip (`p2t1`, `p1t2`, `luu-dan-10min`).
- [x] T060 Giải quyết sạch các biên giới nhỏ còn lại (`refine-v15/v16`, `dialogue-v30/v31`: lọc động vật/chức quan chung khỏi `characters`, thuật ngữ chức quan cổ trang, tự phát hiện rớt phủ định `不是`, tỷ lệ tần suất gợi ý đồng âm, chặn Pass 2 đổi Giản→Phồn thể, chặn rò từ tiếng Anh/chat `realm/hehe` và chuẩn hóa thán từ `唉/嘿嘿`) đồng thời dò thêm 2 đoạn 20 phút hoàn toàn mới (`Lưu Dân 60:00–80:00` & `Tạo Hóa Linh Hồ P2T1 80:00–100:00`, đối chiếu 6/6 khung 1080p); xác nhận bằng 58/58 test Python, 7/7 test Rust và chạy lại GPU đạt `0` chồng mốc, `0` Pinyin, `0` tiếng Anh, `0` rớt phủ định.
- [x] T061 Bật và nâng cấp Pass 3 phân tích quan hệ giao tiếp theo cảnh + ánh xạ tất định đại từ tiếng Việt (`refine-v18`: `annotate_scene_turns`, `map_relation_to_pronouns`, truyền `prev_relation` xuyên khối, nhận diện lời đe dọa/giao chiến) và hậu kiểm tuân thủ xưng hô cổ trang/tiên hiệp (`dialogue-v33`: `detect_pronoun_violation`, tách số nhiều `我们/咱们/你们`, cấm trộn `tôi + ngươi`); xác nhận bằng 59/59 test Python, 7/7 test Rust và đọc soát trực tiếp 3 clip GPU (`L0039 → Nương nương đã hứa sẽ ra tay một lần.`, `0` từ `"cậu"` trên cả 1.586 dòng).

- [x] T062 Profile dịch theo job, thử nghiệm cặp trên năm đoạn 10 phút và ghi bằng chứng hậu kiểm riêng từng stage.
- [x] T063 Sáu đoạn 30 phút (gồm phim mới Vạn Yêu Đồ Lục): sửa các ca hiếm (số xấp xỉ, đổi tên/địa danh, đảo vai cha mẹ–con, câu cãi/chửi quan), thêm VietPhrase, tăng tốc refine/dịch song song (−24%), bổ sung hậu kiểm và tự sửa OCR; vòng cuối 0 lỗi mức error trên cả 6 đoạn.
- [x] T064 Prompt dịch chỉ đưa thuật ngữ và nhân vật được nhắc tới (`dialogue-v55`); sửa OCR: chữ trang trí lọt vào, rơi `一`, sót phụ đề rất ngắn, phụ đề bị tách. Sáu đoạn 30 phút: hậu kiểm 0 lỗi mức error, CER OCR 0,43 % → 0,28 %.

## Dịch bằng LLM cloud

- [x] T065 Chuyển dịch, mô tả video và đánh giá tên tệp sang LLM cloud (`backend/cloud.py`, `backend/cloud_translate.py`, `src/cloud.rs`): Film Bible một request, lô ~40 câu tắt suy luận, app ghép tên Hán-Việt, prompt chỉ có tên/thuật ngữ được nhắc, kiểm tra từng dòng và dịch lại, tối đa 3 request đồng thời toàn máy; GUI tab `Dịch bằng cloud`, tự nhận diện OpenAI/Anthropic, chỉ lưu SQLite sau khi API trả lời, kiểm tra lại trước job. Bằng chứng trong `qa.md` (T065). Cỡ lô và mức suy nghĩ đã đổi ở T066.
- [x] T066 Xóa đường dịch local; truy và sửa nguyên nhân lỗi dịch cloud (nhãn người nói, xưng hô, câu tách dòng, thiếu mục trong Film Bible, bộ đọc câu trả lời); thêm lượt soát, lô ~80 dòng, suy nghĩ mặc định `low`. Bằng chứng trong `qa.md` (T066).
- [x] T067 Transcript tiếng Trung chuẩn cho sáu đoạn 30 phút (`qa/gold`): sửa ghép OCR + ASR (câu lặp bị rơi, phụ đề là kịch bản thoại, số nói gọn, thẻ chỉ có số), công cụ và hướng dẫn cho vòng dịch trên cloud (`translate-loop.md`). Bằng chứng trong `qa.md` (T067).
- [x] T069 Đối chiếu tài liệu nghiên cứu "Hệ Thống Dịch Phim Blackwell" với project, thử trên một đoạn 10 phút: bật mặc định ngân sách âm tiết theo khe đọc (`PROMPT_VERSION` v15), giữ tên Tây La-tinh chỉ trong profile phim hiện đại (`BIBLE_VERSION` v7), chấm thử MetricX-24 làm bước tự hậu kiểm (không dùng). Đề xuất ở `de-xuat-cai-tien.md`; bằng chứng trong `qa.md` (T069).
- [x] T070 Thống nhất cách viết OCR theo cả phim: chữ OCR lệch ASR không đồng âm (玄珠 so với 全珠) đổi sang cách viết khác của cùng cụm nếu phim hiện nó ít nhất 3 lần và ASR từng nghe nó thành chữ đó (`ocr_repair.reconcile_variants`, `qa/replay_ocr_variants.py`). Bằng chứng trong `qa.md` (T070).
- [x] T071 Bộ cài mỏng cho người dùng cuối: dữ liệu ở `%LOCALAPPDATA%\PhaNgu` (`src/layout.rs`), chuẩn bị lần đầu (`pha-ngu-setup.exe`), `release/` (build.ps1, setup.iss), CI và release theo tag (`.github/workflows`), bật lại dọn file tạm khi hoàn tất. Bằng chứng trong `qa.md` (T071). Chưa làm: ký mã, tự cập nhật.
- [x] Hậu kiểm T071 trên VMware sạch qua VNC. Xác minh snapshot `clean` do Tuan tạo trước khi chuyển bộ cài. Tái hiện lỗi MSVC, sửa đóng gói và kiểm lại cài, shortcut, chạy lần đầu, báo thiếu GPU, mở lại, gỡ giữ dữ liệu và cài lại. Đã ghi thời gian, CPU, RAM và I/O trong giới hạn guest và rà độc lập. GPU NVIDIA, VRAM, PyTorch/model, GUI toàn trình, AGY và CI cần lượt riêng. Xem `qa.md`, mục “Hậu kiểm T071 trên VMware”.
- [x] Tích hợp đóng gói MSVC vào main cục bộ. Dựng đúng nguồn commit, kiểm x64, chữ ký, checksum, hồi quy setup/layout và đo tài nguyên host. Xem mục tích hợp T071 trong `qa.md`.
- [x] T072 README cho người dùng cuối (lợi ích, 6 ảnh chụp GUI thật, cài đặt, FAQ), nội dung phát triển chuyển sang `docs/phat-trien.md`, script chụp lại ảnh `qa/screenshots.ps1` (+ `screenshots-lib.ps1`, `screenshots_seed.py`) và quy tắc "đổi UI thì chụp lại ảnh" trong `AGENTS.md`. Bằng chứng trong `qa.md` (T072).
- [ ] T073 Phim dài (trên 1 giờ): dựng Film Bible nhiều phần chỉ trả phần mới (`BIBLE_PRIOR`, `BIBLE_VERSION` v8, sửa lỗi hết token ở phần 5/6 của tập 391 phút), giới hạn lịch sử dịch (`history_from`, `DUB_CLOUD_HISTORY_STEP`), dịch song song các phần 30 đến 60 phút với một Film Bible chung (`plan_segments`, `DUB_CLOUD_SEGMENT_SECONDS`), chạy song song job khi GPU rảnh (`DUB_GPU_PIPELINE=1`, khóa GPU theo từng bước). Bằng chứng trong `qa.md` (T073). Còn thiếu: chạy trọn một phim dài bằng đường dịch theo phần (hai tập Tạo Hóa Linh Hồ Phần 1 đang chạy theo đường cũ).
- [x] T074 Trộn âm bước xuất: giọng Việt cân K-weighted từng câu, hạ giọng gốc và M&E 3 dải theo đường bao tất định thích ứng, master -16 LUFS với limiter 192 kHz và QC sau AAC, báo cáo `mix-report.json` (`src/mix.rs`, `qa/mix_*.py`). DBR giọng Việt trên nền trung vị 5 đến 11 LU lên 12 đến 15 LU trên 4 clip. Bằng chứng trong `qa.md` (T074).
- [x] T075 Khóa cứng việc dọn file trung gian của job đã xong (`cleanup::LOCKED`, bỏ quét lúc khởi động) sau sự cố 22 job bị dọn ngoài ý muốn; tạo lại file trung gian là việc riêng. Bằng chứng trong `qa.md` (T075).
- [x] T076 Một giọng đọc duy nhất (mặc định Hải Đăng, do chủ dự án chọn sau khi nghe mẫu dài của cả 25 giọng (Đức Trí được chọn trước nhưng đọc chậm, 47% câu phải tăng tốc trên 1,25 lần)), nhận diện nam/nữ chỉ còn dùng cho dịch; đổi giọng sau khi xuất và chạy lại từ bước giọng đọc (`Runtime::restart_with_voice`, `Request::Revoice`, nút **Đổi giọng đọc**, `qa revoice`); tiền xử lý văn bản TTS (`backend/tts_text.py`). Chi tiết trong `tts-voice.md`, bằng chứng trong `qa.md` (T076). Còn thiếu: chụp lại `docs/images/` (02, 05, 06 đã cũ, thêm 07) và thử chạy thật một job qua `qa revoice`, cả hai chờ GPU rảnh.
- [ ] T077 Đánh giá engine TTS có điều khiển sắc thái (Chatterbox, CosyVoice 3, Qwen3-TTS, Fish Speech, F5-TTS, Vbee) cho tiếng Việt: đã đọc tài liệu công khai và đề xuất trong `tts-voice.md`; chưa đo thật trên GPU, chưa làm bước gắn nhãn sắc thái theo cảnh.
- [x] T078 Tự chạy tiếp job báo lỗi trong GUI (`src/auto_resume.rs`): tối đa 3 lần mỗi bước, chờ 30 giây, 2 phút, 5 phút; không bao giờ chạy tiếp job người dùng đã tạm dừng, đóng cửa sổ hay rời khỏi trang, không chạy lỗi vô ích (khóa bị từ chối, file đã bị dọn). Bằng chứng trong `qa.md` (T078).
- [x] T079 Nhật ký từng request cloud (`work/cloud-requests.jsonl`: giờ UTC+7, 4 ký tự cuối của key, slot, số request đang chạy, độ trễ, header, nội dung lỗi; không có prompt hay key đầy đủ), công cụ `qa/cloud_400_probe.py` và `qa/cloud_400_report.py` để đo lỗi HTTP 400 ngẫu nhiên theo key, số luồng và kích thước; dòng dịch chứa ký tự hỏng U+FFFD bị coi là lỗi và dịch lại. Bằng chứng trong `qa.md` (T079).
- [x] T080 Ghi các quyết định và thử nghiệm 2026-12-08..11 vào Spec Kit thay vì file riêng: bảng "Sổ quyết định" và các mục suy nghĩ, tuần tự có lịch sử, cỡ lô, request bị cắt, phần song song 10 phút ở `research.md`; "Quyết định thiết kế" ở `plan.md`; quy tắc "đọc `specs/` trước, ghi quyết định, hỏi Tuan trước khi lệch quy tắc" ở `AGENTS.md`. Bằng chứng và những số chưa kiểm lại trong `qa.md` (T080).
- [x] T081 Chia song song theo khối cân bằng cho dịch cloud: **Tuan duyệt bật mặc định 2026-12-12** cho phim dưới 60 phút, số nhóm = làm tròn(số khối / 3) kẹp 2 đến 6 (`DUB_CLOUD_PART_GROUPS=N` ép N nhóm, `=0` tắt; phim trên 60 phút vẫn dùng phần 30 phút). Đo trên hai phim mẫu: 2 nhóm nhanh hơn tuần tự 1,1–1,8 lần, 3 nhóm thêm 4–40 %, 4 nhóm không thêm; chất lượng đọc mù ngang trong phạm vi nhiễu. Xem `research.md`.
- [x] T082 Chốt mỗi tên riêng (địa danh, đan dược, tông môn) một cách viết trong cả phim: `backend/name_variants.py` tìm nhóm tên khác nhau một chữ, `cloud_translate.review_names` hỏi `deepseek-v4.1-flash` suy nghĩ `low` với số dòng OCR/ASR, câu ngữ cảnh, Film Bible và tên series (chỉ gợi ý; tên Tuan sửa luôn thắng), quy tắc đếm là phương án dự phòng. Test `test_name_variants.py`, ghi trong `research.md` và `qa.md`.
- [x] T083 Xưng hô theo bậc: prompt v16, cặp xưng hô Bible tối đa 60 và tự xưng khiêm khi gọi người nghe là huynh/tỷ/tướng quân, lượt soát hỏi đảo vai, hậu kiểm `self_register_inverted` và các mã cặp xưng hô. Test trong `test_cloud.py` và `test_postcheck.py`.
- [x] T084 Trần số request đồng thời 8 → 500 mỗi key ở backend và giao diện (`u16`), mặc định giao diện 3 → 8. Test `many_concurrent_requests_are_allowed_up_to_the_limit`.
- [x] T085a (T085 nhánh Linh Hồ) Hậu kiểm `self_humble_unmarked` (dòng dịch có "thuộc hạ/tại hạ" mà chữ Hán không có từ cấp bậc) và đọc lại 65 dòng nghi vấn trên 9 phim; sửa 5 dòng nhãn người nói sai ở 22496. Test trong `test_postcheck.py`. Quy tắc prompt chọn người nói theo nội dung đã thử và bỏ, xem `research.md`.
- [x] T085b (T085 / E6 nhánh thí nghiệm dịch) Nhóm khối cho phim trên 60 phút thay cho phần 30 phút (`plan_segments`), có trần ngữ cảnh mỗi nhóm (`DUB_CLOUD_GROUP_MAX_LINES`, mặc định 800 dòng): Tuan đồng ý hướng 2026-12-12. **Đã đo E6 (2026-12-12)**: phim 146 phút, 6 nhóm nhanh gấp 2 lần phần 30 phút, token vào tối đa 41k so với 70k, đọc mù quanh ranh giới không kém; xem `research.md` §8. Còn lại: (1) sửa trần bị bỏ qua khi `max_concurrent` nhỏ (nhóm dư phải xếp hàng), kèm test; (2) Tuan quyết có đổi mặc định không. **Đã làm (2026-12-13, Tuan duyệt sau E6)**: nhóm khối mặc định cho mọi độ dài, trần 800 dòng thắng giới hạn request, `DUB_CLOUD_LONG_SEGMENTS=1` bật lại phần 30 phút; bằng chứng `qa.md` T085 (E6).
- [ ] T086 Bộ chấm Film Bible (đáp án do Claude đọc transcript chuẩn trước khi mở Bible, ba lần dựng mỗi đoạn) và biến môi trường model riêng cho Bible (`DUB_CLOUD_BIBLE_MODEL`); giữ Flash nếu đạt: **đã đo E1 (18 Bible trên 6 đoạn)**, không đảo cấp bậc nhân vật chính, khuyến nghị giữ Flash và chỉnh tiêu chí `term_wrong` / nhân vật danh xưng; chờ Tuan chốt tiêu chí hoặc hướng giảm nhiễu. Xem `research.md` §5 và `qa.md` T086.
- [x] T087 Ghi diff của lượt soát và đọc mù xem soát giúp hay hại. **E2 (2026-12-12)**: 361 thay đổi, 60 % tốt hơn, 18 % tệ hơn (chủ yếu bỏ chữ để vừa `[≤N]`). **E2b đã đo** (cờ `DUB_CLOUD_REVIEW_RULES`): cùng điều kiện, tệ hơn 17,2 % so với 26,9 % khi không có luật, tốt hơn 75 % so với 63 % (phần lớn mức giảm đến từ đoạn `luu`); xem `research.md` §7 và `qa.md`. Còn lại: Tuan quyết bật mặc định; vì vẫn >10 % tệ hơn nên bước sau là E3 (critic nhẹ) hoặc thêm luật cho xưng hô và biệt danh. **Đã làm (2026-12-13, Tuan duyệt sau E2b)**: luật soát mặc định bật (PROMPT v17); E3 (critic nhẹ) chưa làm, chỉ mở lại nếu đo thấy lỗi nặng lọt qua lượt soát.
- [x] T088 Khả thi nhãn cụm giọng [S1]/[S2] (CAM++ hoặc pyannote trên `vocals.wav`) làm tín hiệu người nói cho dịch: đã đo qua E5, T091, T092 (`qa/e5_voice/`); **Tuan quyết 2026-12-13 dừng hướng nhận giọng**, xem `research.md` và `qa.md`.
- [ ] T089 Khe đọc dài hơn khi có khoảng lặng sau thẻ (`SLOT_TAIL_MS` cố định 650 ms, đồng bộ `backend/cloud_translate.py` và `src/media.rs`): **đề xuất, chưa đo**. Xem `research.md`.
- [ ] T090 Cách chấm thí nghiệm dịch so sánh được (cả sáu đoạn mỗi nhánh, chỉ đọc dòng khác nhau, code cộng điểm phạt): **đề xuất**. Xem `research.md`.
- [x] T091 Gợi ý "đổi giọng" trong lượt soát cloud sau cờ `DUB_CLOUD_VOICE_HINTS` (tắt mặc định); đo trên 22496, lợi ích nhỏ, giữ tắt. Xem `research.md` T091.
- [x] T092 Tìm nguyên nhân ca Hồ đường chủ (22496 dòng 34–38) và mã giọng từng dòng sau cờ `DUB_CLOUD_VOICE_IDS` (tắt mặc định), giữ thẻ ở dòng ngữ cảnh cùng khối khi khối bị cắt đôi. Test `VoiceIdTests`. Tuan nghe phim thứ hai (17992, 37 cặp): chưa thấy lợi ích rõ (cặp hai kiểu trái nhau 14 so với 11, p = 0,69) nên cờ vẫn tắt; đề xuất chưa đóng gói, chờ Tuan. Chấm bằng `qa/e5_voice/score_compare.py`. Đã thử thêm wespeaker (có sẵn trên máy): bản dịch không đúng hơn rõ, xem `research.md`. Tuan quyết 2026-12-13: dừng hướng nhận giọng.
- [x] T093 Nhận vai người nói bằng khung hình video trước khi dịch (`backend/vision_speakers.py`, `src/media.rs` truyền `DUB_SUBTITLE_FFMPEG` + `DUB_CLOUD_VISION_VIDEO`): **Tuan duyệt bật mặc định 2026-12-14** khi có video nguồn (`DUB_CLOUD_VISION=0` để tắt) với `DUB_CLOUD_VISION_REASONING="none"` mặc định. Với `none`: `vision_cut = 0` trên cả 8 lượt (hết lỗi cắt `21052`), chạy ngang/nhanh hơn `base` và chỉ nhỉnh hơn `base` ~`0,02–0,08 USD`/đoạn; cặp nghe `22496` `34/6/0` (`p = 0,0078`), `17992` `33/3/1` và `30/4/3` (`p = 0,0156`, `X(25)` `23/1/1` và `20/3/2`); đọc mù 44 câu `xưng hô` `v2 (low)` vs `none`: ngang nhau (`67` vs `68` điểm phạt, `5` vs `3` lỗi nặng). Đã gộp `claude/vision-frames` vào `main` cục bộ (`research.md` §10, `qa.md` T093).
- [x] T094 Bỏ chức năng dùng tên tệp video làm ngữ cảnh dịch theo yêu cầu Tuan (2026-12-14): gỡ hộp tích và phân tích tên tệp nền ở GUI (`src/ui/mod.rs`, `src/ui/worker.rs`, `src/ui/voices.rs`), bỏ `Job.use_filename_context`, `classify_filename_context`, `source_title_hint` và `DUB_SOURCE_TITLE` (`src/lib.rs`, `src/media.rs`, `backend/worker.py`, `backend/refine.py`, `backend/cloud_translate.py`); giữ tương thích đọc `job.json` cũ và giữ `DUB_SERIES_TITLE` cho kho tên riêng theo bộ phim; chụp lại `docs/images/03-san-sang.png`, cập nhật `README.md`, `constitution.md` (4.2.0) và `qa.md`.
- [x] T095 Cải thiện UX màn hình tiến trình và kết quả GUI theo yêu cầu Tuan (2026-12-14): kẹp tiến độ đang chạy tối đa `99%` ở `stage_progress` (`src/lib.rs`) và `process_progress` (`src/ui/mod.rs`), bổ sung `draw_loading_spinner` (quay hổ phách 60 fps, căn giữa theo chiều dọc cạnh tiêu đề khi `self.working`) và `draw_success_check` (biểu tượng tích xanh lớn `64px` cạnh `"Video đã sẵn sàng"`) trong `src/ui/theme.rs`; bổ sung unit test, chụp lại và kiểm tra bằng mắt `docs/images/{04-dang-xu-ly,05-ket-qua}.png`, cập nhật `research.md` và `qa.md`.
- [x] T096 Xử lý toàn diện các lỗi dịch thuật phát hiện trên job `00000000000001797244088334504600-23792` theo yêu cầu Tuan (2026-12-15): lọc thẻ OCR chuyển cảnh 1 khung (`_drop_transition_overlaps` trong `backend/subtitle_timeline.py`), giữ biệt danh suồng sã cho nhân vật có chức danh (`unify_nicknames`), sửa lỗi chính tả `ất→ắt` & từ gượng cổ trang (`_fix_common_typos` trong `finish_line`), bắt gộp số nhiều (`_plural_collapsed`) và tự xưng chức danh trong độc thoại (`address_notes`), siết prompt `BIBLE_INSTRUCTION`/`DIALOGUE_SYSTEM`/`REVIEW_REQUEST`/`REVIEW_RULES`/`vision_speakers.RULE`, bổ sung thuật ngữ & cặp đồng âm vào `co-trang.json` và `tien-hiep.json`, thêm unit test hồi quy trong `test_ocr.py`, `test_cloud.py`, `test_profiles.py`, cập nhật `research.md` và `qa.md`.
- [x] T097 Sửa lỗi nặng đảo vai vế ở câu đáp vâng lệnh (`是`/`遵命`) và ràng buộc cứng không bỏ qua lỗi nặng trong `AGENTS.md` theo yêu cầu Tuan (2026-12-15): thêm `is_superior_over`, `sanitize_seen`, `compliance_inversion_notes` (`backend/cloud_translate.py`, `cloud-dialogue-v19`) và `compliance_role_reversed` (`backend/postcheck_rules.py`), thêm unit test trong `test_cloud.py` và `test_postcheck.py`, dịch + xuất lại `Tập 498-546` (`_thuyetminh_v2.mp4`), chạy + soát toàn bộ `Tập 547-576` (`_thuyetminh.mp4`), cập nhật `research.md` và `qa.md`.
- [x] T098 Bổ sung lưu thời gian từng stage (`stage_elapsed_ms`) vào `Job` (`src/lib.rs`) và SQLite `user_version = 3` (`src/store.rs`), thêm unit test migration và backfill `health.log`, và đo thử nghiệm cỡ lô `DUB_CLOUD_BATCH_LINES=25` so với `80` dòng trên `Tập 547-576` (2026-12-15); cập nhật `research.md` và `qa.md`.
- [x] T099 Hỗ trợ đọc tệp WAVE chuẩn `RF64` (>4 GB, chunk `ds64`, `WAVE_FORMAT_EXTENSIBLE`, seek 64-bit) trong `open_wave` (`src/mix.rs`) cho `kweighted_energy`, thêm unit test `kweighted_energy_reads_rf64_and_matches_riff` và xác minh trên phim 7h28m có stem 4,74 GB.
- [x] T100 Tối ưu stage `Export` bằng trộn trước `stems_graph` song song đa nhân (`plan_chunks`, `chunk_premix_graph`, `chunks_measure_graph`, `chunks_master_graph` trong `src/mix.rs`; `Reporter::run_parallel` trong `src/process.rs`; nối vào `Runtime::export` ở `src/media.rs`) và cập nhật `%` liên tục theo `out_time_us` (`Reporter::run_ranged`), kiểm tra `independent-verifier` (PASS) và đo thực tế trên `YuanGuQiuShengLu_P1-3_Original_ZH_1080p.mp4`.
- [x] T101 Tối ưu nốt 4 nút thắt `Export` (`kweighted_energy` song song trong `src/mix.rs`, đọc thẳng WAV 48 kHz mono `read_wav_f32_direct` trong `render_narration`, xuất kép `[vo_out]` + `4× alimiter` song song `chunk_limit_graph` + vòng `.m4a` & 1 lần remux trong `mix_and_encode`, và kiểm tra gói toàn phim + 3 cửa sổ CUDA `decode_check_windows` trong `src/media.rs`), `independent-verifier` PASS, benchmark trên phim 7h28m giảm `Export` từ `61m38s` xuống `34m16s`.
- [x] T102 Nén AAC 224k song song 8 nhân và ghép khung ADTS (`CHUNK_ALIGN_SECONDS = 16`, `chunk_limit_aac_graph`, `stitch_adts_chunks` trong `src/mix.rs`; nối vào `mix_and_encode` qua `-c:a copy -bsf:a aac_adtstoasc` trong `src/media.rs`), `independent-verifier` PASS, đo thực tế trên phim 7h28m giảm riêng phần `alimiter + aac` 2 lượt từ `22m51s` xuống `8m31s` (`-15,7 LUFS`, `-1,7 dBTP`).
- [x] T103 Sửa ngắt oan OCR ở phim dài + chạy OCR CPU đa luồng (`DUB_OCR_WORKERS`, `DUB_OCR_STALL_SECONDS` trong `backend/subtitles.py`, `backend/worker.py`) và tách 2 lớp thuật ngữ `Vu sư / Vu y / Đại Vu` + chặn `'thầy mo'` + bảo vệ đồng âm danh xưng đơn âm tiết ASR (`backend/profiles/co-trang.json`, `backend/cloud_translate.py` v10/v20, `backend/postcheck_rules.py`); `308/308` test Python OK, `independent-verifier` PASS, đối chứng OCR 3 phút khớp 100% `67/67` cue.
- [x] T104 Chống phập phồng nhạc nền M&E (`src/mix.rs`, `src/media.rs`: `ME_GAP_MERGE_FRAMES=144_000`, `ME_ATTACK_FRAMES=9_600`, `ME_RELEASE_FRAMES=57_600`, `ME_TARGET_DBR=8,0`, dải giữa `0..7,5 dB`, dải trầm/cao `0..1,875 dB`), đối chứng trên `Linh Hồ Tập 577-606` (`music_spans` `101→53`, trung vị hạ dải giữa `18,38→7,36 dB`, `-14,3 LUFS / -1,5 dBTP`).
- [x] T105 Tối ưu tốc độ GPU VieNeu TTS (`backend/tts.py`: `DEFAULT_BATCH_SIZE=16`, `SUPER_BATCH_FACTOR=4`, `journal.save()` mỗi super-batch + ghi WAV chồng lấp I/O 1 luồng; thêm `backend/test_tts.py`), benchmark end-to-end 128 câu nhanh hơn **2,45×** (`18,11 s → 7,39 s`).
- [x] T106 Bỏ bước `Describe` (`src/lib.rs` giữ `#[serde(alias = "Describe")]` & `Job.description`, `src/media.rs`, `src/bin/qa.rs`, `src/ui/mod.rs`, `backend/worker.py`).
- [x] T107 Cải thiện UX GUI: tự mở hộp thoại Cloud API (kèm ghi chú bắt buộc + lý do không dùng model nhỏ local) khi chưa cấu hình hoặc gặp lỗi/hết quota và tự chạy tiếp sau khi lưu; bấm trực tiếp tên giọng ở màn hình đầu; dời Cài đặt lên Menu Bar (`File`, `Help`) (`src/ui/{mod,voices,worker,theme}.rs`, `src/auto_resume.rs`, `src/lib.rs`, `backend/cloud.py`, `qa/screenshots.ps1`).
- [x] T108 Sửa 4 nguyên nhân gốc rễ lỗi đảo vai/xưng hô phát hiện trên job `00000000000001797594950981872000-23996` (`backend/vision_speakers.py`, `backend/refine.py`, `backend/cloud_translate.py` v11/v21, `backend/test_cloud.py`): bổ sung nhân vật chỉ có ở `relationships` vào `cast(bible)` & ẩn tên bị `homophone_fixes` thay thế; gộp nhân vật trùng theo `homophone_fixes`; sửa cặp bất đối xứng `hiền đệ` ngược `vãn bối`/`tiền bối`; mở rộng `sanitize_seen()` và `address_notes()` cho `多谢/感谢…`, `朕/寡人`, `臣/微臣/老臣`, `老前辈/前辈` và sót `ta` ở vai `vãn bối`. Đã chạy lại dịch cloud trên tập `667-696` (`work/qa-t108-retest/`, `qa.md` T108); chưa xuất lại MP4.
- [x] T109 Soát job tập 697–746. Sửa đường dẫn OCR và âm nền sau khi dời stem, lọc cụm tiếng hát, kiểm tra phủ định và nhãn người nói có căn cứ, bổ sung hồi quy và kiểm chứng bằng mẫu cắt (FR-007, FR-014). Bằng chứng và các điểm chưa duyệt trên toàn tập ở `qa.md` T109.
- [x] T110 Đối chiếu toàn bộ transcript tập 697–746 với OCR đã lưu, bảo vệ cách viết từ phụ đề, sửa nghe lại thẻ ngắn cạnh lời hát và lọc cụm hát được ASR gộp thành ba dòng dài. Đã kiểm chứng trên mẫu cắt và chạy hồi quy. Bằng chứng và các điểm chưa xác nhận ở `qa.md` T110.
- [x] T111 Ghi nhận người cầm rìu là Hạ Minh Viễn, ưu tiên ảnh đã xác nhận trong danh sách Vision và kiểm chứng lại nhãn người nói cùng xưng hô trên mẫu cắt. Bằng chứng ở `qa.md` T111.
- [x] T112 Chạy lại toàn tập 697–746 từ stem và OCR đã lưu, truyền lời thoại đã xác nhận qua worker, hậu kiểm và xuất MP4 riêng. Bằng chứng ở `qa.md` T112.
- [x] T113 Dựng Film Bible và cốt truyện ngoài GUI từ OCR/ASR đã lưu, quét các khoảng thiếu được duyệt, kiểm kê phần còn cần đối chiếu và đo thời gian dựng. Bằng chứng ở `qa.md` T113.

- [x] T114 Bảo vệ Project Bible khi ghi từ GUI và worker, chống đếm trùng và xử lý xung đột đồng âm. Kiểm thử hồi quy trên bản sao.

- [x] T115 Lưu yêu cầu đồng bộ Project Bible, thử lại riêng, bảo toàn video và ảnh khi chưa đồng bộ.
- [x] T116 Đánh giá xuyên tập bằng đáp án độc lập, hồi quy giới tính người được gọi và lỗi nghiêm trọng.
- [x] T117 Đo thời gian, lượt gọi, retry, token và chi phí cloud theo job và công đoạn.

- [x] T118 Tách module theo trách nhiệm, giữ hợp đồng checkpoint và GUI, chuẩn hóa kiểm thử Windows và hồi quy dữ liệu lưu.

- [x] T119 Dựng release và chạy mẫu cắt T103 xuyên suốt Project, rà toàn bộ lời thoại, nghe bản trộn và kiểm tra MP4.

- [x] T120 Che chữ Trung dính hình và ghi chữ Việt từ bản dịch cuối lên MP4 theo phương án T120. Đo trên mẫu cắt, kiểm tra vùng che, dấu Việt, thời gian và luồng xuất. Bằng chứng xuất bật/tắt, hồi quy OCR và ảnh GUI ở `qa.md` T120.

- [x] T121 Thử export phụ đề song song với trộn âm trên mẫu 180 giây. So với bản có phụ đề chạy tuần tự, kiểm tra frame, âm AAC và timeline.

- [x] T122 Tích hợp dò biên mask theo khung, kiểm tra chuyển câu, xuất và đo lại cùng mẫu T119 ở chế độ song song.

- [x] T123 Dò biên và mã hóa hình cùng nhánh song song với trộn âm. Đo ba lượt trên mẫu T119, rà biên chữ Trung và so luồng hình/tiếng với T122.

- [x] T124 Bật lịch T123 mặc định cho job phụ đề đủ dữ liệu, build release, thử cấu hình không đặt cờ trên mẫu T119 và commit.

- [x] T125 Sửa kiểm FPS sau mux, thêm test hồi quy, phục hồi job MP4 đã trộn với phụ đề Việt và build release.

- [x] T126 Bật sẵn phụ đề Việt ở GUI, cập nhật ảnh và hậu kiểm bản dịch của job T125.

- [x] Điều tra định dạng đầu ra và cơ cấu token API dịch DeepSeek qua mã, trace QA và log request. Ghi số đo và các hướng thử A/B trong `qa.md` và `research.md` mục Kiểm tra token API dịch DeepSeek.

- [x] Thử lượt soát DeepSeek chỉ trả `OK` hoặc dòng sửa, phục hồi phản hồi hỏng và chạy A/B trên mẫu cắt T119 với `low`, lô mục tiêu 80. Ghi thời gian, token và hậu kiểm lỗi nặng trong `qa.md`.
- [ ] Đạt cổng chất lượng trước khi xét đổi mặc định lượt soát DeepSeek. Thử T119 chưa thấy lợi về chi phí và còn nhãn đảo ở lượt đội săn bàn đưa người lạ về.

- [x] Sửa việc gán người được hỏi thành người hỏi bằng khung tham chiếu từ lượt đáp, vai ngoại hình và câu nguồn. Chạy lại mẫu cắt T119 với `low`, lô mục tiêu 80, chế độ soát mặc định. Ghi kết quả rà lỗi nặng và hồi quy trong `qa.md`.

- [x] Soát bản dịch lưu tập 747–796, đối chiếu khung nguồn, thêm kiểm tra tình thái/cảnh giới và thử lại danh tính người báo cáo trên đoạn cắt. Lưu bằng chứng trong `qa.md`.
- [x] Hậu kiểm và xuất MP4 v2 tập 747–796 bằng đầu vào thoại đã xác nhận, giữ nhãn mở ở các khung phản ứng chưa đủ bằng chứng. Kiểm giải mã, câu đọc, thông số video và bản cũ. Bằng chứng trong `qa.md`.

- [x] Thử cho nhóm dịch bắt đầu khi đủ khối Vision trong phạm vi ngữ cảnh. Kiểm hồi quy, chạy A/B trên cùng mẫu cắt với DeepSeek `low`, lô mục tiêu 80 và rà lỗi nặng trước khi xét đổi mặc định. Hai cặp đo chưa cho thấy lợi ích và lịch thử tiếp tục tắt mặc định. Bằng chứng trong `qa.md`.

- [x] T127 Đại tu thư viện Project, đổi tên/xóa logic/đổi ảnh bìa, gắn tiến độ và kết quả vào Project, chặn job mới ngoài Project và nghiệm thu bằng ảnh Windows trong `qa.md`.

- [x] T128 Xử lý các phát hiện khi rà lại T127 về bản nháp Cài đặt Project, quay lại từ Lịch sử, phản hồi khi mở tệp, tên nút có icon và bảo vệ thao tác xóa Project còn tập dở. Xác nhận lại trên GUI Windows và ghi bằng chứng trong QA.

- [x] Soát 334 câu tập 797–826, sửa kiểm tra câu hỏi và xưng hô trong bộ dịch, áp dụng lời thoại xác nhận qua T112, kiểm hồi quy và xuất MP4 hoàn chỉnh. Bằng chứng trong `qa.md`.

## Bàn giao — Sửa lỗi GUI sau T128

Mốc triển khai là `723c4c3`. Worktree còn thay đổi ngoài phạm vi GUI, nên kiểm tra `git status` và giữ các thay đổi có sẵn. Đọc [kết quả rà độc lập và bằng chứng](qa.md#rà-độc-lập-toàn-bộ-gui-sau-t128) trước khi sửa. [Nhật ký của verifier toàn cục](../../work/qa-gui-independent-20261221-114914/events.jsonl) và các ảnh/log tái hiện nằm trong cùng thư mục QA. Dưới đây là các mục còn mở, theo thứ tự ưu tiên.

### Ưu tiên cao

- [x] **Giữ bản nháp Film Bible khi tạo hoặc chuyển Project.** Tái hiện bằng cách sửa Tóm tắt ở A, thấy **Lưu Bible**, rồi dùng **Tệp → Project mới → Tạo & Mở**. Khi quay lại A, bản nháp đã mất. Nối thao tác rời A với luồng lưu hiện có và chờ phản hồi ghi thành công trước khi thay Project. Khi lưu lỗi, giữ bản nháp của đúng Project và làm rõ lựa chọn thử lại hoặc hủy chuyển. Kiểm cả thoát về Thư viện, phản hồi lưu đến chậm và ghi thất bại. Nghiệm thu khi mở lại A thấy nội dung đã lưu hoặc vẫn còn bản nháp nếu thao tác chuyển bị hủy. [Luồng ProjectOpened](../../src/ui/mod.rs#L472) · [Luồng tạo Project](../../src/ui/project_views.rs#L707) · [Bằng chứng](../../work/qa-gui-independent-20261221-114914/bible-confirmed.log).
- [x] **Phục hồi đường tiếp tục cho job lẻ cũ.** Job tạm dừng xuất hiện trong Lịch sử nhưng không có đường tiếp tục khi nâng DB v4 hoặc khôi phục chỉ từ checkpoint. Rà thứ tự migration và nhập checkpoint. Hướng ưu tiên là ghép job cũ chưa có Project vào Project legacy theo thao tác lặp lại an toàn, hoặc cung cấp một bước gắn vào Project trước khi tiếp tục. Giữ ID, checkpoint, đường dẫn nguồn/đầu ra, lịch sử và nguyên tắc job mới phải thuộc Project. Nghiệm thu với hai fixture v4 và chỉ có checkpoint, mở app hai lần để kiểm không tạo bản ghi trùng, rồi kiểm yêu cầu Tiếp tục trỏ vào đúng ID. [Schema và truy vấn](../../src/store.rs#L50) · [Nhập checkpoint](../../src/lib.rs#L356) · [Bằng chứng](../../work/qa-gui-independent-20261221-114914/legacy.log).

### Luồng chạy và cấu hình

- [x] **Gắn lỗi đổi giọng với đúng job.** Từ Lịch sử, đổi giọng cho tập A thiếu `translation.json` khi app đang giữ snapshot của B. Lỗi xảy ra trước snapshot mới nhưng màn tiến độ vẫn hiện B và nút **Tiếp tục**. Gắn trạng thái chờ và kết quả lỗi với ID của thao tác đổi giọng, vô hiệu hóa Tiếp tục khi chưa có snapshot hợp lệ, và trả người dùng về đúng ngữ cảnh khi khởi động thất bại. Kiểm riêng khi B là job đang tạm dừng. Nghiệm thu khi lỗi của A không thể gửi Resume cho B. [Worker đổi giọng](../../src/ui/worker.rs#L410) · [Nút Tiếp tục](../../src/ui/mod.rs#L880) · [Bằng chứng](../../work/qa-gui-independent-20261221-114914/revoice-wrong-job.png).
- [x] **Đặt lại mặc định ghi phụ đề cho job mới.** Tắt phụ đề ở A rồi chọn MP4 trong B, ô vẫn tắt. Đưa mặc định bật vào lúc chuẩn bị một lựa chọn video mới. Giữ giá trị đã lưu khi Resume hoặc đổi giọng trên job hiện có. Kiểm hai tệp liên tiếp cùng Project, chuyển sang Project khác, và Resume job đã lưu lựa chọn tắt. [Điểm chọn nguồn](../../src/ui/mod.rs#L594) · [Bằng chứng](../../work/qa-gui-independent-20261221-114914/caption.log).
- [x] **Củng cố đường kiểm cloud trước khi bắt đầu.** Worker và Runtime hiện kiểm liên tiếp. Theo mã, nếu lần hai thất bại thì job Ready đã được ghi, nhưng danh sách Tập phim có thể chưa thấy khi quay về. Trước hết dùng worker/API giả để tái hiện thứ tự. Xác định một điểm kiểm cho thao tác bắt đầu mới, vẫn giữ xác thực cần thiết khi Resume và các đường gọi Runtime khác. Nếu đã tạo bản ghi trước khi lỗi, đưa trạng thái và ID đúng về danh sách và dùng lại khi thử lại để tránh sinh job trùng. Thêm ca hủy/tạm dừng khi đang kiểm cloud, sửa cấu hình rồi chạy tiếp, và kiểm số lượt gọi. Chưa có số đo chi phí hoặc thời gian từ lượt rà. [Điểm kiểm trong worker](../../src/ui/worker.rs#L429) · [Điểm kiểm trong Runtime](../../src/runtime_jobs.rs#L237).

### Ổn định kiểm thử và rà các mép còn lại

- [x] **Ổn định UI Automation rồi tăng phạm vi.** `-ProjectRegression -VerifyOnly` từng đạt sau T128 nhưng timeout hai lượt rà lại tại bước nhập bản nháp. Làm hiện rõ phần tử đích, tiêu điểm và giá trị nhận được khi timeout. Ưu tiên định danh chính xác và đợi trạng thái quan sát được thay cho khớp chuỗi con hoặc thời gian chờ cố định. Xác nhận ID Project/job thực sự được mở. Dùng kiểm nhanh không cửa sổ hoặc worker giả cho chuyển trạng thái, lỗi/lưu chậm; dùng Windows UI Automation cho điều hướng bàn phím, tạo Project, tìm/lọc, ảnh PNG/JPG, bỏ ảnh và ảnh hỏng. Kiểm nội dung ảnh lưu và số khung gợi ý trong fixture phù hợp. Giữ lệnh `-VerifyOnly` riêng với chụp ảnh. [Harness](../../qa/screenshots-project-regression.ps1) · [Log timeout](../../work/qa-gui-independent-20261221-114914/project-regression.log).
- [x] **Rà các rủi ro còn lại theo mã.** Ràng buộc lỗi phát bất đồng bộ với trang và job đã gọi khi người dùng đổi trang. Kiểm hành vi mở Project đã xóa qua `--open-project` và Resume, giữ khả năng phát bản đã xuất qua Lịch sử. Kiểm phát MP4/mở thư mục thành công bằng đối tượng Windows có kiểm soát, thứ tự tiêu điểm, hiệu ứng chạy và chế độ giảm chuyển động của Windows. Xác định hành vi mong muốn nếu người dùng đổi thiết lập hiệu ứng trong khi app đang mở. Các mục này cần tái hiện trước khi kết luận là lỗi.

### Cổng nghiệm thu cho agent tiếp theo

- Chạy `cargo test --locked --all-targets`, Clippy, `qa/screenshots.ps1 -ProjectRegression -VerifyOnly` và `-SyncDemo -VerifyOnly`. Chạy `-LibraryDemo` với mẫu cắt sẵn nếu đổi thư viện/ảnh bìa. Dùng fixture hoặc API giả cho luồng lỗi; chỉ chạy GPU trên mẫu cắt khi cần xác nhận luồng thật, tuần tự trên GPU.
- Nếu thay đổi phần nhìn của GUI, dùng `qa/screenshots.ps1` chụp lại các màn hình bị ảnh hưởng, soát trực tiếp ảnh và commit ảnh cùng thay đổi. Bảo toàn nguồn, MP4, checkpoint và log theo AGENTS.md.
- Ghi bằng chứng đã chạy vào `qa.md` trước khi tick. Nhờ đúng `independent_verifier` toàn cục rà diff và log; xử lý phát hiện có ảnh hưởng trước khi báo hoàn tất.

## Tài nguyên cho video kỹ thuật

- [x] Tạo PNG RGBA bàn tay phải cầm bút hướng lên trái, lưu kích thước và tọa độ ngòi bút vào JSON. Lượt rà độc lập xác nhận hai tệp theo bằng chứng trong `qa.md`.

## T129 — Rà lại tích hợp Antigravity

- [x] Rà bản dịch mẫu 12 phút độc lập, đối chiếu chữ trên hình, sửa ghép OCR ở cụm số và việc làm nhẹ ý không thể, xác nhận lại các đoạn có lỗi và kiểm dữ liệu nhiều phim. Kiểm thời hạn I/O và số đo hàng đợi của CLI. [Bằng chứng](qa.md#rà-độc-lập-t129-2026-12-24).
- [x] Đo lại Vision, thời gian, quota và kiểm chất lượng bản xuất trên mẫu sau các thay đổi của T129. [Bằng chứng và giới hạn](qa.md#t129--chấm-mù-ba-phim-và-đo-lại-trên-i5-14600kf--rtx-5060-ti).
- [x] Lập bộ cảnh đối chứng có đáp án từ nguồn, chấm bản dịch ẩn tên model trên nhiều phim và mở khóa để tổng hợp kết quả.
- [x] Đối chiếu phiên bản hiện tại với số liệu phần cứng trước đó và đo riêng các cấu hình worker OCR trên cùng mẫu cắt.
- [x] Khôi phục lời đọc câu cuối bị cắt trên mẫu T129 bằng cách chia lại thời gian hai lời cuối trong trần tốc độ khi đủ chỗ. Kiểm thử và xuất riêng để xác nhận.

## T130 — Đo và tối ưu ASR trên CUDA

- [x] Đo thời gian VAD, nạp mô hình, nhận dạng, căn mốc, ghép OCR và nghe lại, lọc âm và phân loại giọng trên mẫu cắt đã dùng cho T129. [Bằng chứng](qa.md#t130--cô-lập-và-tối-ưu-thời-gian-asr).
- [x] Thử tối ưu khâu chiếm nhiều thời gian nhất với cùng đầu vào và trọng số. Đo lặp, đối chiếu chất lượng trên bốn mẫu, kiểm qua Runtime và rà độc lập.

## T131 — Đo mặc định khi QA

- [x] Ghi từng lượt, kể cả lỗi và dừng, đo phần cứng và kiểm thời gian đồng bộ trước bước kế.
- [x] Chạy mẫu T129 với ASR T130, đối chiếu tải, cache, chất lượng và rà độc lập.
- [x] Kiểm chặn đảo chiều khi câu nói về khả năng chịu kiểm tra, phát lại tập dữ liệu cũ và chạy lại trên Project đã chọn.
- [x] Kiểm vai người tự nhận giả mạo khi soát câu ngắn, đo toàn lượt v44 cùng tải và kiểm độc lập.

## T132 — Đo sâu AGY và rút ngắn bước dịch

- [x] Tách hàng đợi, tạo phiên, phản hồi, chờ thử lại và khoảng xử lý cục bộ theo yêu cầu, pha và đường thời gian.
- [x] Đo A/B lặp trên cùng Project, giữ review và hạn mức, kiểm 296 lời và chạy toàn pipeline, rà độc lập.


## Graphify cục bộ cho repo Windows

- [x] Cài Graphify, tạo graph cục bộ và đăng ký post-commit riêng cho Phá Ngữ. Kiểm commit cô lập, hook cũ, dữ liệu loại trừ, gỡ hook và rà độc lập. [Bằng chứng](qa.md#graphify-cục-bộ-cho-repo-windows).

## T133 — Cài đặt và khôi phục AGY

- [x] Phân loại trạng thái, thực hiện cài đặt/đăng nhập theo quy trình Google, kiểm tra lại và hủy.
- [x] Chặn tác vụ cần AGY, dừng thử lại lỗi xác thực, tiếp tục từ điểm lưu và kiểm tra Voice/Export.
- [x] Kiểm thử cô lập, chụp và soát GUI, lưu số đo, rà độc lập. [Bằng chứng và giới hạn kiểm thử](qa.md#t133--cài-đặt-và-khôi-phục-agy).

## Đo lại hiệu năng sau T133

- [x] Đo lại baseline trên host GPU thật, lưu tải nền, từng luồng CPU, RAM, GPU compute/NVENC/NVDEC, VRAM, I/O và mọi lượt lỗi. [Bằng chứng](qa.md#đo-lại-hiệu-năng-sau-t133)
- [x] Cô lập Voice quá ngưỡng, xác nhận biện pháp khôi phục qua worker và kiểm đầu ra từng WAV. [Bằng chứng](qa.md#cô-lập-voice-trước-khi-tiếp-tục)
- [ ] Đo A/B lặp theo cache và tải tương đương, với thời gian Vision, review, truyền cho CLI, chờ AGY và xử lý cục bộ. Cặp hoàn tất có tải khác, lượt lặp B4 hết quota. Đã loại phương án Vision thử nghiệm. [Bằng chứng](qa.md#ab-cô-lập-lịch-vision-trên-cùng-296-ảnh)
- [x] Đối chiếu 296 lời, vai, đồng bộ và bản xuất. Chốt kết quả sau khi rà độc lập, với phạm vi đồng bộ theo hồ sơ và giải mã, chưa nghe trực tiếp. [Bằng chứng](qa.md#v47-hoàn-chỉnh-trên-host)

## T135 — Đo và tối ưu token AGY trên Phần 01

- [x] T135a Ghi bằng chứng nguồn, quota, token từng loại request và thời gian tường các lượt Phần 01. Kiểm đếm delta phiên thường, thiếu trường, số giảm và khởi tạo lại phiên.
- [x] T135b Phát lại prompt trên một clip khoảng năm phút Phần 01, giữ cùng đầu vào, Film Bible và nhãn Vision. Thử bỏ ngữ cảnh lặp ở review/fix, giữ đầy đủ cơ chế hậu kiểm và phạm vi dịch.
- [ ] T135c Đo A/B AGY Medium có quota thực và telemetry, chấm mù theo nghĩa, thiếu lời, vai, xưng hô và tên. Kiểm độc lập mã và clip trước khi áp dụng. Giữ cổng Phần 02 cho đến khi QA Phần 01 và cặp thử đạt.

## T136 — Khôi phục Phần 01 từ checkpoint

- [x] T136a Xác minh chữ và nguồn ở mốc có vấn đề, chặn câu đếm huyệt sai và câu hỏi hai thẻ bị khẳng định, bỏ chuỗi OCR chớp khi lượt ASR chỉ thấy âm đệm. Thêm test hồi quy và phát lại dữ liệu cũ.
- [x] T136b Giữ chính xác giới hạn mẫu PCM, ghi các mốc vượt tốc độ cứng và thử lề peak đầu bằng mức hiệu chỉnh đã có với mix nóng. Đo lại Export cùng các ngưỡng chất lượng, giữ bản ứng viên cũ.
- [ ] T136c Tái tạo giọng những dòng đã sửa, kiểm nội dung, xuất, giải mã toàn phần và kiểm độc lập. Chỉ tiếp tục Phần 02 khi T135 và T136 đạt.

- [x] Item 15 Rà theo nhóm 3.814 cue bản cũ, xác minh hai lỗi nặng từ nguồn, kiểm thử và phát lại quy tắc OCR và cha–con.
- [ ] Item 15 Xác nhận bản xuất mới, đối chứng Hybrid live, chấm mù 155 cue và kiểm cổng trước Phần 02.

- [x] Thử Full Vision và Hybrid Vision thật trên đúng clip khóa 155 câu, ghi telemetry và chấm mù. Ứng viên bác vì tăng token và có đảo vai mới. Giữ mặc định, Phần 02 vẫn chặn.

- [x] Thử AV clip khóa 155 cue, đo CPU/GPU và AGY hai bố trí ảnh, chấm mù và đo lại. Giữ mặc định và Phần 02 chặn.

- [x] Thử bổ sung ảnh riêng có giới hạn trên checkpoint bảng ảnh, kiểm live và chấm mù. Phục hồi hai người nói, trượt cổng thời gian cộng dồn.

- [x] Thử cô lập AGY Goal, Skills và Swarm trên clip Shipper 155 cue, ghi cặp A/B, D nháp, đối chứng TSV, số đo và chấm mù độc lập. Ứng viên native trượt cổng, chưa có usage toàn cây. Giữ cổng triển khai và tiếp tục chặn Phần 02. [QA](qa.md#agy-goal-định-dạng-gọn-và-swarm-trên-shipper)

## QA riêng Project Mang Siêu Thị Về Cổ Đại Xưng Bá

- [ ] Tạo Project, chia Mùa 1-2 Phần 01 theo chuyển cảnh, xác minh mốc gốc và khóa OCR/ASR/Bible đoạn đầu.
- [x] Chạy A Full Vision, B Vision chọn lọc và C chỉ chữ trên cùng đoạn đầu. Đo từng bước kể cả thử lại. [Hồ sơ](qa.md#qa-phần-01-mang-siêu-thị-về-cổ-đại-xưng-bá)
- [x] Chấm mù độc lập đủ cue ba bản và báo kết quả trước đoạn hai. [Bảng chấm](qa.md#kết-quả-chấm-mù-đủ-đoạn-đầu)
- [x] Kiểm lại các lỗi nặng chấm mù qua quy tắc tổng quát trong lượt QA cô lập. Giữ bản gốc và xác nhận vai theo bằng chứng nguồn. [Hậu kiểm độc lập](qa.md#kiểm-lại-sau-khi-điều-chỉnh-hậu-kiểm-tsv)
- [ ] Sau khi đạt cổng, chạy Full Vision + TSV tuần tự tới hết Phần 01, rà độc lập mỗi đoạn và mối nối trước đoạn sau.

### D chỉ trên đoạn đầu được duyệt riêng

- [x] Khóa đầu vào và chạy D theo thứ tự dịch chữ, review chữ độc lập, khóa rủi ro, Vision chọn lọc, sửa và rà liên tục thoại. Đo đủ tải, thời gian, token và quota. [Hồ sơ](qa.md#phép-thử-d-chỉ-trên-337-cue-đầu-phần-01)
- [ ] Chấm mù đủ 337 cue theo nguồn, dùng lại A/B/C đã khóa. Mở mã sau khi có điểm và báo có chọn đúng lượt 209–210 từ đầu không. Dừng chờ duyệt.

### E chỉ trên đoạn đầu được duyệt riêng

- [x] Chuẩn bị nguồn cô lập, giao một mục tiêu E và đo phiên tự chủ có cổng dừng. Phiên kết thúc partial, không có TSV. [QA](qa.md#phép-thử-e-một-mục-tiêu-trên-clip-đầu)
- [x] Thẩm định hành động và kết quả thực tế, chấm mù chỉ E nếu đủ đầu ra, đối chiếu điểm A đã khóa và dừng chờ duyệt. [QA](qa.md#e-windows-tự-duyệt-theo-phiên)
- [x] Chạy đúng một lượt E trên Windows với quyền riêng theo phiên, giữ log cũ, kiểm 337 ID và mốc, ghi số liệu. [QA](qa.md#e-windows-tự-duyệt-theo-phiên)

- [x] Khóa bảng chữ hồi cứu đoạn đầu, kiểm công cụ Codex trên fixture và kiểm cấu trúc độc lập, giữ điểm A–E.
- [x] Chấm chữ một lần E Low, khóa điểm và so cùng ID với Medium cũ. [QA](qa.md#e-low-chấm-chữ-hồi-cứu-ngày-2512)
- [ ] Khắc phục gán vai ở lượt đối đáp và độc thoại trước khi xuất, giữ nguyên điểm khóa.
- [x] Chấm chữ lại Medium theo ngoại lệ một lần, dùng nguyên chuẩn và điểm Low, so từng ID sau khóa. [QA](qa.md#e-medium-và-low-cùng-chuẩn-chữ-hồi-cứu)

## Đọc hướng dẫn theo việc

- [x] Gộp quy tắc, đo cả liên kết và rà độc lập phạm vi, đường dẫn, ràng buộc. [QA](qa.md#đọc-hướng-dẫn-theo-việc)

## E Low bổ sung rà vai

- [x] Thử một lượt và phục hồi tĩnh nháp sau khi watcher dừng. [QA](qa.md#e-low-bổ-sung-rà-vai-ngày-2612)
- [ ] Xác minh hiệu quả rà vai khi có bản bàn giao được duyệt. Chưa chấm nháp.

## Quyền phiên E Windows

- [X] Sửa launcher, watcher và hướng dẫn. Kiểm sự kiện giả và rà độc lập, giữ nguyên điểm và nháp. [QA](qa.md#kiểm-quyền-phiên-e-ngoại-tuyến-2612)
- [x] Đo lượt Low sạch sau sửa quyền, khóa chấm chữ và ghép ID với điểm đã có. [QA](qa.md#e-low-rà-vai-với-runner-windows-đã-sửa-2612)
- [ ] Chặn xuất đến khi sửa gốc đảo vai vợ chồng và đổi chủ thể độc thoại.

## Medium biên tập Low gốc
- [x] Đo một phiên, chấm chữ bản biên tập, khóa rồi ghép điểm và so chi phí. [QA](qa.md#medium-biên-tập-nháp-low-gốc-ngày-2612)
- [ ] Chặn giao bản biên tập đến khi sửa gốc hai cụm đảo vai.

## E Medium đoạn 02

- [x] Chạy một phiên trực tiếp, kiểm mối nối, lập và khóa chuẩn chữ nguồn độc lập, chấm mù một lần. [QA](qa.md#e-medium-trực-tiếp-đoạn-02-ngày-2612)
- [ ] Chặn giao cho tới khi sửa gốc lỗi xưng hô và chủ thể lượt đáp trên 342, 349–351.

- [x] Tạo autonomous-e-medium-02-fix4 riêng, kiểm diff và chấm mù bốn câu theo [QA](qa.md#bản-sửa-riêng-bốn-câu-đoạn-02-ngày-2612). Giữ chặn giao và điểm gốc.

## Rà lượt thoại ngày 26/12

- [X] Kiểm ngôi và lượt lời trong app, đo thử tự rà và rà độc lập trên nháp gốc, nghiệm thu phần đổi theo [chuẩn chữ](qa.md#rà-lượt-thoại-trên-nháp-gốc-đoạn-02-ngày-2612). Giữ chặn giao vì chưa đủ chứng cứ người nghe và chưa chạy app thật với thay đổi cuối.

- [x] Một lượt E Medium tự kiểm đoạn 02, giữ điểm trùng và chấm mù 311 dòng mới, [số đo và giới hạn](qa.md#e-medium-trực-tiếp-tự-kiểm-đoạn-02-ngày-2612). Còn chặn giao 349–351.

## AGY một nhiệm vụ ngày 26/12

- [x] Kiểm đường -p của backend và E bằng CLI giả, giữ chat đa lượt, ghi nghiên cứu năm hướng và rà độc lập.
- [x] Tích hợp mặc định E cho job mới, cấu hình GUI, resume và kiểm backend đóng gói bằng [dữ liệu giả](qa.md#agy-một-nhiệm-vụ-và-mặc-định-e-ngày-2612).
- [ ] Chưa xác minh AGY thật, GUI tương tác, installer và chất lượng trên phim sau thay đổi. Không tự chạy ngoài phạm vi.

- [ ] Kiểm QA riêng FULL đoạn 02 bằng job E mặc định, dừng sau Translate, khóa và đối chiếu phần thay đổi theo bảng chuẩn chữ.

## Phát hành v0.4.0

- [x] Tích hợp MSVC và T129–T134 từ cây sạch, kiểm Rust, Python, đóng gói, phạm vi và nội dung công khai. [Bằng chứng](qa.md#phát-hành-v040)
- [x] Xác minh độc lập, kiểm bộ cài và ảnh giao diện trên Windows runner, lưu kết quả trong QA. [Bằng chứng](qa.md#phát-hành-v040)
- [x] Công khai bản ổn định từ tag đúng commit, kiểm CI và tải lại bộ cài để đối chiếu SHA-256. [Bằng chứng](qa.md#phát-hành-v040)

## Audit 29

- [x] Kiểm build từ Git, model E trong Project giả, ca sai manifest và nội dung gói. [Bằng chứng và giới hạn](qa.md#audit-29).

- [x] Kiểm tích lũy Film Bible trong E thường qua hai job tổng hợp, khóa và tranh chấp, kiểm gói và rà độc lập. [QA](qa.md#cổng-windows-sau-sửa).

## AGY tự quyết quy trình dịch

- [x] Kiểm đường E toàn job, tự chọn công cụ và trình tự, sửa Bible muộn, ghi nhớ, dừng và tương thích QA khóa. Đã rà độc lập và lưu [bằng chứng offline](qa.md#agy-tự-quyết-quy-trình-dịch).

## Vai trò biên dịch phim trong E

- [x] Kiểm prompt vai trò và chạy E thường trên hai đoạn mẫu với hai model, lưu kết quả và giới hạn.

- [x] Kiểm quan hệ khi dùng cách xưng hô thay tên, bao gồm đồng bộ và từ chối dẫn chứng không hợp lệ.

[Bằng chứng và giới hạn](qa.md#thử-nghiệm-vai-trò-chuyên-gia-ngày-2612).

## QA Helium High 4×4

- [x] Lưu cấu hình Helium High và xác minh offline trên dữ liệu giả, không chạy lại phim hoặc chấm lại.

## Mặc định E 4×4 cho job mới

- [x] Kiểm job E mới qua CLI giả, ảnh ghép, biên tập, đầu ra, resume và tương thích đường cũ. [Bằng chứng](qa.md#mặc-định-e-44-cho-job-mới)

## Cố định phụ đề Việt khi xuất phim

- [x] Bỏ công tắc ghi phụ đề Việt, thống nhất GUI và CLI, kiểm thử xuất lại và chụp giao diện.

## Video độc lập từ 27/12/2026

- [x] Gỡ giao diện Project, xử lý Bible và lệnh liên quan. Kiểm tra chọn MP4, lịch sử, tiếp tục job, giữ dữ liệu cũ, ảnh GUI và rà độc lập.

## Biên tập độc lập bằng chữ trong E

- [x] Đổi mặc định E, kiểm phiên con, resume, giao diện, đo dịch lại Phần 01 và rà độc lập.

## E tự biên tập A + B + C từ 28/12/2026

- [x] Chuyển E sang một phiên A + B + C, bỏ biên tập viên riêng, kiểm prompt, resume, GUI và xác minh độc lập.

## Giao diện dịch và phát hành 0.5.0 · 28/12/2026

- [ ] Đồng bộ màn hình chọn phim, cài đặt dịch, ảnh README và ghi chú 0.5.0. Kiểm build, gói cài đặt và rà độc lập.
