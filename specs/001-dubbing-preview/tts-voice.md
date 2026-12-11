# Giọng đọc đơn, đổi giọng sau khi xuất, và đường cải thiện độ tự nhiên (T076, T077)

## 1. Một giọng duy nhất

Giọng đọc là một preset VieNeu cho mọi câu. Nhận diện nam/nữ vẫn chạy ở bước ASR và vẫn nằm trong `translation.json` (`gender`, `gender_confidence`), vì bản dịch dùng nó để chọn cách xưng hô. Chỉ việc chọn giọng đọc bỏ qua `gender`.

**Chọn giọng mặc định.** Không nghe được âm thanh nên đo 14 mẫu nam trong `assets/voices` (CPU, `librosa.pyin` cho cao độ, phổ cho độ ấm). Trầm ấm nghĩa là cao độ thấp, nhiều năng lượng dưới 500 Hz so với 500 đến 4000 Hz, ít năng lượng trên 4 kHz (ít xì).

| Giọng | Cao độ trung vị | Thấp/giữa (dB) | Cao/giữa (dB) |
|---|---|---|---|
| Adam | 85 Hz | 8,7 | −18,2 |
| Phạm Tuyên | 96 Hz | 7,2 | −16,0 |
| Thiền Tâm Đức | 98 Hz | 10,6 | −21,4 |
| Xuân Vĩnh | 103 Hz | 6,8 | −9,9 |
| Đức Trí | 109 Hz | 11,2 | −8,8 |
| **Hải Đăng (mặc định)** | **159 Hz** | **2,5** | **−20,3** |

Ba ứng viên đưa cho chủ dự án nghe là Thiền Tâm Đức (trầm nhất và ít xì nhất), Đức Trí và Adam; Đức Trí được chọn trước nhưng đọc chậm (47% câu phải tăng tốc trên 1,25 lần ở một tập thật, so với 3% của giọng cũ). Chủ dự án nghe lại mẫu dài của cả 25 giọng rồi **chọn Hải Đăng** (giọng nam mặc định cũ). Hải Đăng không trầm theo số đo (159 Hz); lựa chọn theo tai và theo tốc độ đọc, không theo số đo. Đổi mặc định ở `backend/voices.py` (`DEFAULT_VOICE_ID`) và `src/lib.rs` (`default_voice`).

Lưu giọng đã chọn ở khóa SQLite mới `narrator_voice`. Khóa cũ `voice`, `voice_male`, `voice_female` bị bỏ qua có chủ ý: giá trị `hai-dang` ở đó là mặc định cũ chứ không phải lựa chọn của người dùng.

## 2. Đổi giọng sau khi xuất, chạy lại từ bước giọng đọc

`Runtime::restart_with_voice(id, voice)` chỉ nhận job `Complete` và giọng khác giọng hiện tại. Nó đặt `stage = Voice`, `status = Ready`, trỏ `output` sang `<tên>_thuyetminh_<giọng>.mp4` (thêm `_2`, `_3` nếu đã có), ghi video cũ vào `earlier_outputs`, rồi `start` chạy giọng, mô tả, xuất. Bước mô tả được bỏ qua khi `description.json` đã có, nên lượt này không gọi cloud.

- Video cũ và `voice/` cũ không bị ghi đè hay xóa: mỗi giọng có thư mục riêng `voice-<id>` (`Job::voice_folder`; job cũ giữ `voice`).
- Bản dịch, stem, ASR giữ nguyên; `translation.json` không đổi nên checkpoint giọng cùng giọng cũ vẫn dùng lại được.
- GUI: nút **Đổi giọng đọc** ở trang kết quả và trang lịch sử mở hộp thoại chọn giọng (có nghe thử); **Tạo lại với giọng này** gửi `Request::Revoice`. Trang kết quả liệt kê các bản trước.
- `Runtime::start_with_voice` (dùng bởi GUI) trả job về trạng thái đã xuất nếu lượt chạy không bắt đầu được (GPU bận, video nguồn đổi, thiếu cấu hình cloud).
- **Cần file trung gian.** Đổi giọng đọc `translation.json`, `original.wav`, `backing.wav`, `vocals.wav` của job; thiếu file nào thì báo lỗi rõ và job giữ nguyên. Trên `main` lúc viết, dọn file trung gian vẫn bật mặc định (commit cc539d1) và sẽ xóa chúng sau khi xuất, nên đổi giọng chỉ chạy được khi dọn bị tắt (`DUB_CLEANUP_COMPLETED=0`) hoặc khi bản khóa cứng `cleanup::LOCKED` (T075, chưa commit ở nhánh của luồng khác) được gộp vào. Dọn dẹp cũng chưa biết thư mục `voice-<id>`; chỉ quan trọng nếu chủ dự án bật lại dọn.
- CLI QA: `qa revoice <id> <voice_id>`, `qa voice [voice_id]`.

## 3. Tiền xử lý văn bản trước TTS (`backend/tts_text.py`)

Kiểm trực tiếp bộ chuẩn hóa của VieNeu: `…` và `...` thành dấu chấm (chỗ ngập ngừng giữa câu thành ngắt câu cứng), dấu phẩy cuối dòng thành dấu chấm, ngoặc kép và gạch ngang thành dấu phẩy (tên phim trong ngoặc bị ngắt hai chỗ), dòng không có dấu cuối luôn rơi giọng dù là câu hỏi. `prepare_text` sửa đúng các điểm đó và thêm tối đa một dấu phẩy trước từ mở mệnh đề (nhưng, bởi vì, cho nên, nếu, tuy, dù, song…) ở dòng từ 9 âm tiết không có dấu câu nào, chỉ khi khe thời gian còn đủ (đọc ước tính cộng 0,15 s không vượt 1,25 lần khe). Không đổi chữ nào của lời thoại: chỉ bỏ dấu câu thừa, ký tự vô hình và thẻ `[...]` không thuộc ba dấu hiệu VieNeu đọc được. Văn bản đã chuẩn bị ghi ở `speech` trong manifest; `DUB_TTS_PREPARE=0` tắt.

**Mức tác động đo được: nhỏ.** Trên 7.312 dòng dịch thật của 40 job gần nhất chỉ 17 dòng (0,2%) bị đổi, vì bản dịch đã có dấu câu tốt. Đây là bước rẻ và an toàn, không phải thứ làm hết cảm giác "máy đọc". Phần còn lại nằm ở bản thân giọng.

Giới hạn của engine hiện tại (đọc từ mã VieNeu 3.8.5): quãng nghỉ chỉ có giữa các chunk (nghỉ đoạn 0,70 s, hết câu 0,50 s, giữa câu 0,30 s); một dòng phụ đề thường là một chunk nên không có nghỉ nào để chỉnh; chunk dưới 20 ký tự bị gộp vào chunk kề. Tham số `style` đã bị bỏ trên v3 Turbo (luôn "tự nhiên"). Chỉ có ba dấu hiệu phi lời `[cười]`, `[thở dài]`, `[hắng giọng]`, mà thẻ model gọi là thử nghiệm.

## 4. Sắc thái theo cảnh và chọn engine (T077, chỉ đề xuất, chưa đổi engine)

Nhãn sắc thái theo cảnh (trầm lắng, khẩn trương, trang nghiêm, ấm áp; một nhãn cho cả cảnh, không đổi từng câu) cần một TTS nhận chỉ dẫn phong cách. **VieNeu v3 Turbo không nhận**, nên chưa làm bước gắn nhãn: làm nhãn mà không có engine dùng thì chỉ thêm một lượt gọi cloud vô ích.

| Engine | Tiếng Việt | Điều khiển sắc thái | Ghi chú |
|---|---|---|---|
| VieNeu v3 Turbo (đang dùng) | Bản ngữ, 25 giọng | Không (ba dấu hiệu phi lời thử nghiệm) | 0,1B tham số, Apache-2.0, nhanh, chạy được trên CPU |
| Chatterbox Multilingual (Resemble AI) | Có trong danh sách 23 ngôn ngữ | Một núm `exaggeration` 0 đến 1 (khuyến nghị 0,4 đến 0,7) và `cfg_weight`; hợp đúng yêu cầu "cường độ nhẹ đến vừa" | Nhân bản giọng từ clip tham chiếu; chất lượng tiếng Việt chưa kiểm |
| Vbee (cloud) | Bản ngữ | API có tốc độ, cảm xúc | Gửi lời thoại ra ngoài, tính phí, không xác minh được bảng giá và giọng nam trầm |
| CosyVoice 3 | **Không** (9 ngôn ngữ: Trung, Anh, Nhật, Hàn, Đức, Tây Ban Nha, Pháp, Ý, Nga) | Chỉ dẫn cảm xúc, tốc độ, âm lượng | Loại, trừ khi tinh chỉnh tiếng Việt |
| Qwen3-TTS | **Không** (10 ngôn ngữ, không có tiếng Việt) | Chỉ dẫn bằng lời (bản 1.7B) | Loại. Qwen-Audio-3.0-TTS là dịch vụ cloud khác, có tiếng Việt và thẻ cảm xúc |
| Fish Speech (OpenAudio S1) | **Không** trong danh sách ngôn ngữ | Thẻ cảm xúc | Trọng số CC-BY-NC-SA, S1 sắp ngừng. Loại |
| F5-TTS | Chỉ qua bản tinh chỉnh cộng đồng | Không có điều khiển phong cách, chỉ theo clip tham chiếu | Các bản tiếng Việt đều phi thương mại. Loại |

**Đề xuất.** Giữ VieNeu cho sản phẩm. Thử một ứng viên duy nhất, Chatterbox Multilingual, khi GPU rảnh: sinh cùng 10 đến 15 câu thật bằng VieNeu (Thiền Tâm Đức) và Chatterbox (clip tham chiếu giọng nam trầm, `exaggeration` 0,3 và 0,5), đo thời gian thật và VRAM, rồi nghe thử mù. Chỉ khi Chatterbox đọc tiếng Việt đúng dấu, ổn định và đủ nhanh mới làm hai việc: (1) bước cloud gắn nhãn sắc thái theo cảnh, lưu `tones.json` (một nhãn một cảnh, cảnh lấy theo khoảng lặng dài và đổi chủ đề), (2) ánh xạ nhãn sang `exaggeration` nhẹ đến vừa. Chưa chạy thử vì GPU đang bận với lượt chạy hàng loạt (không có số đo tốc độ, VRAM hay nghe thử trong báo cáo này; các ô trong bảng đến từ tài liệu công khai, không phải từ máy này).
