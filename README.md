# Phá Ngữ

Phá rào ngôn ngữ, trọn vẹn thước phim

Ứng dụng Windows x64 viết bằng Rust để tạo bản thuyết minh tiếng Việt từ MP4 tiếng Trung. GUI xử lý toàn bộ tệp được chọn và giữ luồng hình của video nguồn. Thoại nguồn được tách khỏi nhạc và hiệu ứng, rồi ghép giọng tiếng Việt bạn chọn vào khung thời gian thoại. Phim, âm thanh và khung hình nằm trên máy. Phần dịch, mô tả video và đánh giá tên tệp gửi lời thoại dạng văn bản và tên tệp tới API LLM cloud bạn cấu hình.

## Mở trên máy đã cài runtime

```powershell
cargo build --release --bins
.\target\release\pha-ngu.exe
```

Chọn tệp MP4, nghe và chọn giọng trong **Cài đặt nâng cao**, bấm **Thuyết minh video**, rồi dùng **Phát video** ở màn hình kết quả. MP4 kết quả nằm cạnh nguồn, ví dụ `Phim.mp4` thành `Phim_thuyetminh.mp4`. Đổi tên hoặc di chuyển kết quả đã có nếu muốn chạy lại cùng nguồn. **Tạm dừng** dừng tiến trình đang chạy. **Tiếp tục** dùng lại các bước đã xác nhận. Phần đang chạy được thực hiện lại từ checkpoint gần nhất của bước đó. Có thể đóng ứng dụng và mở lại để tiếp tục cùng công việc.

## Cài bằng bộ cài (người dùng cuối)

Tải `PhaNgu-Setup-<version>.exe` từ trang Releases và chạy. Bộ cài nhỏ (khoảng 150 MB), không cần quyền admin. Lần mở đầu tiên Phá Ngữ tải Python 3.12, PyTorch CUDA 12.8 và các model đã ghim phiên bản (khoảng 11 GB, cần trình điều khiển NVIDIA và 25 GB trống) vào `%LOCALAPPDATA%\PhaNgu`; cửa sổ dòng lệnh hiện tiến trình, đứt mạng thì mở lại để tải tiếp. Công việc, lịch sử và API key nằm ở `%LOCALAPPDATA%\PhaNgu\work`. Cập nhật: tải bộ cài mới và chạy đè, dữ liệu được giữ. Cách dựng bộ cài và phát hành: [release/README.md](release/README.md). Thành phần của bên thứ ba: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Cài trên Windows (phát triển từ mã nguồn)

Cần NVIDIA driver, FFmpeg và FFprobe trong PATH, FFmpeg hỗ trợ CUDA và h264_nvenc, Rust stable MSVC và Visual Studio C++ Build Tools, cùng uv. Chạy một lần từ thư mục dự án:

```powershell
.\backend\bootstrap.ps1
cargo build --release --bins
.\target\release\pha-ngu.exe
```

Bootstrap tạo .venv và tải checkpoint mô hình công khai (tách stem, ASR, giới tính, OCR, TTS). Sau khi cài, jobs sử dụng các mô hình đã có trên máy. Có thể đặt `DUB_PYTHON` và `DUB_SEPARATOR_MODELS` để dùng runtime tương thích đã có. Có thể đặt `DUB_WORK_DIR` để chọn nơi lưu công việc. Bản chạy từ mã nguồn lưu checkpoint ở `work/<job-id>`; bản đã cài lưu ở `%LOCALAPPDATA%\PhaNgu\work`. Cơ sở dữ liệu `work/pha-ngu.sqlite3` lưu giọng đã chọn và lịch sử công việc, bao gồm những checkpoint có từ bản cũ. Lịch sử hiển thị tổng thời gian xử lý thực tế qua các lượt chạy, bỏ thời gian tạm dừng. Các phiên cũ có đủ log hiện dấu ≈. App dọn tệp trung gian sau khi đã lưu trạng thái hoàn tất và ghi MP4 cạnh nguồn. Các phiên tạm dừng, phiên lỗi và chế độ QA preview giữ tệp trung gian. Âm thanh nghe thử có sẵn trong `assets/voices`.

## Dịch bằng cloud

Mở **Cài đặt nâng cao → Dịch bằng cloud**, nhập Base URL, API key, model (mặc định `deepseek-v4.1-flash`) và số request đồng thời (mặc định 3), rồi bấm **Kiểm tra kết nối** hoặc lưu. App tự thử định dạng OpenAI Chat Completions, rồi Anthropic Messages, và chỉ lưu vào `work/pha-ngu.sqlite3` (bảng `settings`, dòng `cloud_api`) khi API trả lời được. Lần sau không cần nhập lại. Trước mỗi job, app kiểm tra lại API và dừng với thông báo rõ ràng nếu API không dùng được. Worker đọc key từ SQLite (`DUB_SETTINGS_DB` để đổi đường dẫn), không truyền key qua dòng lệnh. Giới hạn request đồng thời áp dụng cho mọi tiến trình trên máy.

Mỗi lô sau lần dịch đầu được gửi thêm một lượt soát (biên tập viên đọc cả tiếng Trung lẫn bản dịch, chỉ trả các dòng cần sửa); bản sửa chỉ được nhận khi không thêm lỗi kiểm tra được và không làm mất tên hay thuật ngữ. Đặt `DUB_CLOUD_REVIEW=0` để tắt lượt soát (nhanh hơn, ít request hơn). Mỗi lô khoảng 80 dòng (`DUB_CLOUD_BATCH_LINES` để đổi). Model suy nghĩ trước khi dịch và soát (mặc định `low`): trong thử nghiệm, lỗi còn dưới một nửa so với khi tắt, chậm hơn vài lần. Đặt `DUB_CLOUD_REASONING=none` để dịch nhanh, hoặc `medium`/`high` để suy nghĩ lâu hơn. Khi kiểm thử, `DUB_CLOUD_TRACE=<tệp.jsonl>` ghi mọi prompt và câu trả lời để truy nguồn gốc một câu dịch sai (`qa/cloud_review.py prompt <thư mục> <số dòng>`); tệp này chứa lời thoại, không chứa key.

## Kiểm thử và chẩn đoán

```powershell
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo test --all-targets
.\.venv\Scripts\python.exe -m unittest discover -s backend
cargo run --release --bin qa -- help
.\qa\watchdog.ps1 -Build release
```

QA CLI có chế độ `run` cho toàn bộ tệp đã chọn và `preview` để cắt 180 giây riêng cho kiểm thử. Có thể xem trạng thái, chạy lại một bước vào thư mục tách riêng hoặc tiếp tục công việc cũ. Các chế độ backend có trợ giúp qua `python backend/worker.py --help`. Mỗi công việc lưu `job.json`, `health.log`, log từng bước, tệp trung gian, và MP4 khi đã xác nhận. UI và pipeline ghi checkpoint sức khỏe mỗi hai phút khi hoạt động.

[Constitution](.specify/memory/constitution.md) · [Đặc tả](specs/001-dubbing-preview/spec.md) · [Nghiên cứu](specs/001-dubbing-preview/research.md) · [Kế hoạch](specs/001-dubbing-preview/plan.md) · [Bằng chứng QA](specs/001-dubbing-preview/qa.md) · [Luồng toàn bộ tệp](specs/001-dubbing-preview/full-input.md)

## Đo hiệu năng trên mẫu 3 phút

Tệp cắt sẵn ở `samples/TaoHoaLinhHo-3min-1080p.mp4` trên máy phát triển. Lưu dữ liệu đo vào một thư mục mới trong `work`. Mỗi lượt GPU chạy riêng, ngoại trừ trường hợp `voice-workers` chủ động chia câu giữa các tiến trình của cùng lượt thử.

```powershell
.\.venv\Scripts\python.exe qa/benchmark.py preview samples/TaoHoaLinhHo-3min-1080p.mp4 work/perf-local
$job = (Get-Content work/perf-local/summary.json -Raw | ConvertFrom-Json).job
$env:DUB_TTS_BATCH = '16'
.\.venv\Scripts\python.exe qa/benchmark.py stage $job work/perf-local-batch16 --stage Voice
Remove-Item Env:DUB_TTS_BATCH
.\.venv\Scripts\python.exe qa/benchmark.py voice-workers $job work/perf-local-two-processes --workers 2
```

[Phương pháp và kết quả đo](specs/001-dubbing-preview/performance.md)

### Phụ đề hỗ trợ dịch

**Ưu tiên phụ đề khi dịch** mặc định bật cho job mới. Có thể bỏ chọn sau khi chọn video. App ưu tiên track chữ tiếng Trung, sau đó dùng OCR CPU trên vùng phụ đề. App ưu tiên câu phụ đề khớp âm thanh và dùng lời nhận dạng cho các khoảng thiếu phụ đề. Nếu thiếu phụ đề, luồng dịch tiếp tục từ lời nhận dạng.
