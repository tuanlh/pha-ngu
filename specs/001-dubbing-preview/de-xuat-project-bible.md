# Đề xuất kiến trúc: Hệ thống Project Film Bible, Hồ sơ Nhân vật & Sơ đồ Quan hệ

**Ngày đề xuất**: 2026-12-18

**Trạng thái**: Đề xuất (kèm bản GUI mẫu tương tác `project_preview` dùng dữ liệu giả để duyệt giao diện và luồng thao tác)

---

## 1. Vấn đề gốc cần giải quyết

Hiện tại, Phá Ngữ vận hành theo mô hình **đơn lẻ từng file video (`1 Job = 1 Video`)**:
- Mỗi lần người dùng thuyết minh một tập ngắn hoặc một trích đoạn 2–5 phút của cùng một bộ phim, hệ thống xây lại `Film Bible` từ đầu từ chính đoạn transcript ngắn đó.
- `series_glossary.py` mới chỉ chia sẻ rời rạc một danh sách tên riêng `{zh -> vi}` dựa trên tên tệp (`series_key`), **không lưu**:
  - Hồ sơ đầy đủ của nhân vật (giới tính, phe phái, cấp bậc/tu vi, biệt danh, vai trò, ghi chú).
  - Đặc điểm nhận diện thị giác (`visual_description`) và ảnh chân dung tham chiếu (`portraits`) cho `vision_speakers.py`.
  - Mạng lưới quan hệ và **xưng hô hai chiều** (`a_to_b`, `b_to_a`, cấp bậc `hierarchy`).
  - Trí nhớ cốt truyện tích lũy qua các tập (`story_memory`).
- **Hệ quả trên tập/đoạn ngắn**:
  - Thiếu định nghĩa nhân vật → `vision_speakers.py` không biết mặt nhân vật nào với nhân vật nào nếu đoạn ngắn không gọi tên rõ ràng.
  - Thiếu quan hệ xưng hô đã chốt ở các tập trước → dễ xảy ra lỗi nặng như đảo vai vế (`ta`/`ngươi` vs `đệ tử`/`sư phụ`), gán nhầm người nói cùng giới tính, hoặc dịch lệch thuật ngữ đặc thù của bộ phim.

---

## 2. Kiến trúc Project (1 Project = 1 Bộ phim, 1 Job = 1 Tập/Đoạn)

### 2.1. Khái niệm cốt lõi
- **Project**: Đại diện cho **một bộ phim hoặc một series** duy nhất. Người dùng tạo Project mới hoặc mở Project có sẵn ngay khi vào app.
- **Episode / Job**: Mỗi video được thêm vào Project là **một tập hoặc một phần** của bộ phim đó.
- **Giao diện giải thích rõ ràng**: Ngay tại màn hình Hub (tạo/mở Project) và hộp thoại Tạo Project mới, app hiển thị thông báo rõ ràng rằng **các video trong cùng một Project phải thuộc cùng một bộ phim** để hệ thống tích lũy đúng hồ sơ nhân vật, ảnh nhận diện và quy tắc xưng hô.

### 2.2. Lưu trữ dữ liệu & Tương thích ngược
- **SQLite (`pha-ngu.sqlite3`, nâng `user_version` từ `3` lên `4`)**:
  - Thêm bảng `projects(id TEXT PRIMARY KEY, name TEXT NOT NULL, genre TEXT NOT NULL, default_voice TEXT NOT NULL, update_policy TEXT NOT NULL, use_subtitles INTEGER NOT NULL, use_vision_refs INTEGER NOT NULL, notes TEXT, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL)`.
  - Thêm cột `project_id TEXT` và `episode_order INTEGER` vào bảng `jobs`.
  - **Migration an toàn 100%**: Tự động tạo Project mặc định `"Phim lẻ (Lịch sử cũ)"` cho các `Job` cũ chưa có `project_id`, **tuyệt đối không xóa hay di chuyển dữ liệu `work/` hiện có** (tuân thủ T075 và `cleanup::LOCKED`).
- **Thư mục trí nhớ Project (`work/projects/<project_id>/`)**:
  - `bible.json`: Project Film Bible v2 (nguồn sự thật chung cho mọi tập).
  - `portraits/<char_id>_<slot>.jpg`: Ảnh chân dung nhân vật trích từ khung hình cận cảnh (`768px` hoặc crop `256x256`).
  - `snapshots/<episode_id>.json`: Bản chụp `bible.json` trước/sau mỗi tập để có thể hoàn tác nếu một tập làm nhiễm sai trí nhớ.

---

## 3. Cấu trúc Project Film Bible v2

```json
{
  "schema_version": 2,
  "project_id": "proj-linh-ho",
  "characters": [
    {
      "id": "char-lam-uyen",
      "zh": "林婉",
      "vi": "Lâm Uyển",
      "aliases": ["Uyển Nhi", "Tiểu sư muội"],
      "gender": "female",
      "faction": "Thanh Vân Tông",
      "tier": "Nội môn đệ tử",
      "role": "Nữ chính, sư muội của Diệp Phàm",
      "visual_description": "Nữ, áo lam nhạt thêu mây trắng, trâm ngọc bích, tóc búi nửa đầu.",
      "portraits": [
        {
          "path": "portraits/char-lam-uyen_1.jpg",
          "episode_id": "ep-01",
          "timestamp_ms": 142000,
          "source": "vision-auto"
        }
      ],
      "first_episode": "Tập 1",
      "last_episode": "Tập 4",
      "locked": true,
      "notes": "Luôn gọi Diệp Phàm là sư huynh, xưng muội."
    }
  ],
  "relationships": [
    {
      "id": "rel-diep-pham-lam-uyen",
      "char_a_id": "char-diep-pham",
      "char_b_id": "char-lam-uyen",
      "relation_type": "Đồng môn (Sư huynh - Sư muội)",
      "hierarchy": "a_above_b",
      "a_to_b": { "self_vi": "sư huynh / ta", "other_vi": "sư muội / muội" },
      "b_to_a": { "self_vi": "muội / đệ tử muội", "other_vi": "sư huynh" },
      "locked": true,
      "evidence_episodes": ["ep-01", "ep-02", "ep-04"]
    }
  ],
  "glossary": [
    { "zh": "青云宗", "vi": "Thanh Vân Tông", "proper": true, "meaning": "Tông môn chính đạo", "locked": true }
  ],
  "homophone_fixes": [
    { "wrong": "清云宗", "right": "青云宗", "count": 14, "locked": true }
  ],
  "story_memory": {
    "rolling_summary": "...",
    "episode_summaries": [
      { "episode_id": "ep-01", "title": "Tập 1", "summary": "..." }
    ]
  },
  "pending_conflicts": [
    {
      "id": "conf-1",
      "kind": "xung_ho",
      "target_label": "Diệp Phàm ↔ Lão Quỷ",
      "old_value": "bề trên → tiểu bối",
      "new_value": "tập 4 gợi ý ngang hàng",
      "episode_id": "ep-04"
    }
  ]
}
```

---

## 4. Cơ chế Cập nhật Tăng tiến & Chống Hỏng Trí nhớ

1. **Thứ tự ưu tiên bất biến**:
   `user_locked > project_settled > episode_bible > genre_profile`.
2. **Tiêm ngữ cảnh trước khi dịch tập mới (đặc biệt hiệu quả cho tập/đoạn ngắn)**:
   - Dù video mới chỉ dài 2–5 phút, bước dịch và bước `vision_speakers` nhận được:
     - Toàn bộ `characters` có `locked = true` hoặc xuất hiện trong transcript mới (cộng thêm các nhân vật chủ chốt có nhiều lời thoại nhất của Project).
     - Toàn bộ `relationships` nối giữa các nhân vật đó, đảm bảo khóa chặt xưng hô hai chiều.
     - Toàn bộ `glossary` và `homophone_fixes` của Project.
     - `rolling_summary` rút gọn của các tập trước.
3. **Cập nhật sau khi dịch xong một tập**:
   - `build_bible` chạy ở chế độ **delta** (chỉ xuất nhân vật mới, biệt danh mới, quan hệ mới, thuật ngữ mới, hoặc điểm khác biệt).
   - Bộ hợp nhất kiểm tra **ràng buộc bậc (`detect_hierarchy_inversion`)** tương tự T083/T097: nếu bên cấp dưới bị gợi ý dùng `"ta"` hoặc gọi bề trên bằng `"ngươi"`, tự động chặn và đẩy vào `pending_conflicts`.
   - Mục có `locked = true` **không bao giờ bị ghi đè tự động**; nếu tập mới đề xuất giá trị khác, đẩy vào `pending_conflicts` để người dùng quyết định ("Giữ bản cũ & Khóa" hoặc "Chấp nhận bản mới").
   - **Không sửa lại video đã xuất của các tập cũ** (giữ nguyên quyết định ngày 2026-12-11 trong `research.md`).

---

## 5. Tích hợp Vision & Ảnh chân dung nhân vật

- **Character Reference Sheet cho `vision_speakers.py`**:
  - Trước khi gửi các khung hình tĩnh của tập mới lên LLM Vision, hệ thống đính kèm bảng tham chiếu nhân vật của Project gồm: tên `zh`, `vi`, `gender`, `visual_description`, và **lưới ảnh chân dung chuẩn đã nén** (chỉ các nhân vật chính hoặc có `portrait`).
  - Nhờ đó, ngay cả khi một trích đoạn ngắn mở đầu bằng cảnh đối thoại không gọi tên, mô hình Vision vẫn nhận diện chính xác người nói dựa vào khuôn mặt/trang phục đã học từ các tập trước.
- **Trích xuất ảnh chân dung tự động**:
  - Sau mỗi tập hoàn thành, với các nhân vật chưa có ảnh (hoặc có ít hơn 2 ảnh), hệ thống đề xuất khung hình có `confidence = h` từ `vision_speakers` để lưu vào `portraits/` (người dùng có thể đổi hoặc ghim ảnh trong tab Nhân vật).

---

## 6. Thiết kế Giao diện UI/UX (theo UI/UX Pro Max)

- **Bố cục App Shell** (giữ bảng màu điện ảnh tối của Phá Ngữ: nền `#121B23`, thẻ `#1B2934`, viền `#334652`, chữ `#FFF2D5`, điểm nhấn hổ phách `#F6BC77`, thành công `#28C76F`, cảnh báo `#FB9792`, dùng vector icon tự vẽ — không dùng emoji làm icon):
  1. **Màn hình Project Hub**: Tạo Project mới (kèm banner giải thích quy tắc cùng bộ phim), tìm kiếm/lọc theo thể loại, thẻ Project hiển thị số tập, số nhân vật, số quan hệ, cảnh báo xung đột.
  2. **Workspace Project (Sidebar trái + Nội dung chính + Inspector phải)**:
     - **Tập phim**: KPI strip, vùng thêm tập mới (hiển thị số nhân vật/quan hệ sẽ được tiêm vào), danh sách tập + mô phỏng chạy tập ngắn để kiểm chứng cơ chế cập nhật trí nhớ.
     - **Nhân vật & Ảnh**: Lưới thẻ có ảnh chân dung, lọc theo phe phái / trạng thái khóa, Inspector chỉnh sửa trực tiếp tên, biệt danh, cấp bậc, mô tả Vision, đổi ảnh chân dung, xem danh sách quan hệ của nhân vật đó.
     - **Sơ đồ quan hệ**: Canvas tương tác hỗ trợ kéo thả node, phóng to/thu nhỏ/căn giữa, tìm kiếm & lọc phe phái (làm nổi bật nhân vật + láng giềng 1 bước), bấm vào đường nối để sửa **xưng hô 2 chiều** và xem cảnh báo đảo vai vế trực tiếp.
     - **Film Bible**: Tóm tắt cốt truyện theo dòng thời gian các tập, bảng Thuật ngữ & Địa danh, bảng Sửa lỗi OCR/ASR, và hàng đợi **Cần duyệt xung đột**.
     - **Cài đặt Project**: Chính sách cập nhật Bible, bật/tắt Vision Reference Portraits, xuất/nhập Bible JSON.

---

## 7. Lộ trình triển khai đề xuất (sau khi Tuan duyệt bản mẫu GUI)

1. **Giai đoạn 1 (Schema & Store)**: Nâng SQLite `user_version = 4`, thêm struct `Project` và `ProjectBible` ở Rust, migration an toàn cho `Job` cũ.
2. **Giai đoạn 2 (Backend Bible & Merge)**: Cập nhật `cloud_translate.py` + `refine.py` hỗ trợ tiêm Project Bible v2, sinh delta an toàn, khóa mục người dùng sửa, phát hiện xung đột.
3. **Giai đoạn 3 (Vision Reference Portraits)**: Mở rộng `vision_speakers.py` gửi Character Reference Sheet và trích ảnh chân dung đề xuất.
4. **Giai đoạn 4 (GUI chính thức)**: Tích hợp giao diện Project Hub + Workspace vào `pha-ngu` và cập nhật ảnh chụp `docs/images/` theo `AGENTS.md`.

### Triển khai E
Dữ liệu tự động chưa được duyệt. Chỉ ghép bí danh và danh xưng mới vào mục không khóa ở auto_merge_safe. Cả ba policy đều giữ giá trị cũ khi mâu thuẫn. Lịch sử tách theo job, đoạn và ID, kể cả chuyển biến quan hệ chờ duyệt.

## Video độc lập từ 27/12/2026

Đề xuất này chỉ còn giá trị lịch sử. Không dùng để triển khai hoặc khôi phục hồ sơ.
