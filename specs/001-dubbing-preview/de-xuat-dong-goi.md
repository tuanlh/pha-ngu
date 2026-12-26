# Đề xuất đóng gói và phát hành Phá Ngữ (2026-12-09)

Trạng thái: **đã chốt 2026-12-09 và đã làm** (T071). Tuan chọn: bộ cài mỏng như đề xuất; ký mã để sau; cập nhật thủ công trước; chuyển dữ liệu sang `%LOCALAPPDATA%\PhaNgu`; bật lại dọn file tạm. Khác với bản đề xuất: Python lấy bằng `uv venv --managed-python` (không đóng gói Python embeddable); `work` nằm ở `%LOCALAPPDATA%\PhaNgu\work` (SQLite ở trong đó); màn hình chuẩn bị lần đầu là `pha-ngu-setup.exe` chạy trong cửa sổ dòng lệnh. Cách dựng và phát hành: `release/README.md`.

## 1. Hiện nay app cài và tìm phụ thuộc thế nào

App là một exe Rust (`target/release/pha-ngu.exe`, 7,9 MB) gọi một Python worker (`backend/worker.py`) cho mọi bước nặng. Mọi thứ đang giả định "thư mục repo của người phát triển":

| Thứ | Cài bằng | Tìm ở đâu trong code | Dung lượng |
|---|---|---|---|
| Thư mục gốc `<root>` | không cài | `DUB_ROOT`, hoặc thư mục tổ tiên của cwd/exe có `backend/worker.py` (`src/lib.rs:274-284`) | exe 7,9 MB, `backend/` 6 MB |
| Python 3.12 + gói | `backend/bootstrap.ps1` (cần `uv` trong PATH) tạo `.venv`, cài `requirements-cuda.txt` từ `download.pytorch.org/whl/cu128` rồi `requirements.txt` | `DUB_PYTHON`, hoặc `local-runtime.json` (`python`), hoặc `<root>/.venv/Scripts/python.exe` (`lib.rs:470, 553, 1001`) | `.venv` 5,2 GB (riêng torch 4,4 GB) |
| CUDA | **không cài riêng**: torch `2.11.0+cu128` mang sẵn runtime CUDA. Chỉ cần driver NVIDIA | `bootstrap.ps1` kiểm tra `torch.cuda.is_available()` | trong torch |
| Model (ASR, aligner, giới tính, TTS, OCR, codec) | `backend/prepare_models.py`: `snapshot_download` đúng revision đã ghim trong `backend/common.py` | cache Hugging Face mặc định `%USERPROFILE%\.cache\huggingface`; runtime chạy `HF_HUB_OFFLINE=1` (`lib.rs:565, 1013`) | 7,0 GB (ASR 4,38; aligner 1,71; giới tính 0,35; TTS 0,30; OCR 0,18; codec 0,08) |
| Model tách thoại BS-Roformer | `prepare_models.py` (audio-separator), kiểm SHA-256 | `DUB_SEPARATOR_MODELS`, hoặc `local-runtime.json`, hoặc `<root>/.runtime/separator` | 0,64 GB |
| FFmpeg / FFprobe | người dùng tự cài (hiện là gyan.dev full build 9.0.2 qua winget) | `ffmpeg`/`ffprobe` trong PATH, hoặc `local-runtime.json` (`ffmpeg`, `ffprobe`) (`lib.rs:973-996`). Cần `h264_nvenc` và `-hwaccel cuda` (`src/media.rs`) | khoảng 100-200 MB |
| Dữ liệu người dùng (SQLite có API key, checkpoint, log) | tự tạo | `DUB_WORK_DIR`, hoặc `<root>/work` (`lib.rs:293`; `store.rs:14`; `backend/cloud.py:51-57`) | tăng theo số job |
| Dịch | API cloud, key trong SQLite | không cần cài | 0 |

Tổng cần trên đĩa người dùng: khoảng **12,9 GB** (5,2 venv + 7,0 model + 0,64 tách thoại) cộng khoảng 0,2 GB của app và FFmpeg. Cache HF trên máy phát triển là 37 GB nhưng phần lớn là model thử nghiệm đã bỏ (Qwen2.5-14B GGUF, faster-whisper, LaBSE); bản phát hành không cần chúng.

Ghi nhận thêm:
- `.venv` do `uv venv` tạo **không di chuyển được** (`pyvenv.cfg` trỏ về Python gốc), nên không thể chép nguyên `.venv` sang máy khác.
- Máy phát triển: RTX 5060 Ti 16 GB (Blackwell), driver 621.47. VRAM tối thiểu và dòng card cũ nhất chạy được **chưa đo**.
- Repo dùng GPLv3, nên gói kèm FFmpeg bản GPL không vướng giấy phép.

## 2. Các hướng

| | A. Một file exe | B. Bộ cài mỏng + chuẩn bị lần đầu | C. Bộ cài đầy đủ offline | D. Zip portable mỏng |
|---|---|---|---|---|
| Kích thước tải về lúc cài | không khả thi: 13 GB không thể nhúng vào exe; safetensors gần như không nén | khoảng 150 MB (exe, backend, FFmpeg, Python embeddable, uv); lần chạy đầu tải thêm khoảng 11 GB | khoảng 10-13 GB | khoảng 150 MB + tải thêm như B |
| GitHub Releases | không | được (dưới 2 GB mỗi file) | **không** (giới hạn 2 GB mỗi file); phải tự host (Drive, R2, HF) | được |
| Người dùng cuối cần | không | chỉ driver NVIDIA và mạng | chỉ driver NVIDIA | chỉ driver NVIDIA và mạng |
| Cập nhật | tải lại tất cả | chỉ app (khoảng 150 MB); runtime/model chỉ đổi khi cần | tải lại 10+ GB mỗi bản | như B |
| Công sức | n/a | trung bình | cao (chia khối, kiểm tra toàn vẹn, host) | thấp nhất |
| Rủi ro | n/a | lần đầu phụ thuộc mạng, HF và PyTorch CDN | máy chủ tải lớn, tốn tiền băng thông | như B, không có gỡ cài, không có shortcut |

**Khuyến nghị: B** (Inno Setup, cài theo người dùng, không cần quyền admin), làm **D** trước như bước thử nếu muốn có bản chia sẻ sớm. Lý do: model và torch không đổi giữa các bản, nên tách chúng khỏi app giúp mỗi lần cập nhật chỉ tải khoảng 150 MB; model tải thẳng từ Hugging Face đúng revision đã ghim, project không phải phân phối lại model (tránh vấn đề giấy phép từng model). Hướng C chỉ nên làm sau nếu người dùng thật sự cần cài khi không có mạng.

## 3. Thiết kế đề xuất (hướng B)

Cấu trúc sau khi cài:

```
%LOCALAPPDATA%\Programs\PhaNgu\        (mã, thay mỗi bản cập nhật)
  pha-ngu.exe
  backend\  assets\  requirements*.txt  manifest.json
  bin\ffmpeg.exe  ffprobe.exe
  python\   (Python 3.12 embeddable)   uv.exe
%LOCALAPPDATA%\PhaNgu\                 (dữ liệu, giữ nguyên khi cập nhật/gỡ cài mặc định)
  pha-ngu.sqlite3  work\  logs\
  runtime\   (venv: torch cu128 + gói)      <- tạo lần chạy đầu
  models\hf\ (HF_HOME)   models\separator\  <- tải lần chạy đầu
```

Thay đổi mã cần làm (nhỏ, không đổi pipeline):
1. `Runtime::discover` (`lib.rs:274`): `root` mặc định là thư mục chứa exe nếu có `backend/worker.py`; thêm `data_dir` = `%LOCALAPPDATA%\PhaNgu` (`DUB_WORK_DIR` vẫn ưu tiên). Đổi mặc định ở `lib.rs:293`; `cloud.py:51-57` đã theo `DUB_WORK_DIR` nên Rust cần truyền biến này cho worker. Đồng thời **chuyển file `work\pha-ngu.sqlite3` cũ** sang chỗ mới ở lần chạy đầu nếu tìm thấy (giữ API key và lịch sử).
2. Python mặc định: `<data>/runtime/Scripts/python.exe` nếu có, rồi mới tới `.venv` (cho máy phát triển).
3. Truyền `HF_HOME=<data>/models/hf` và `DUB_SEPARATOR_MODELS=<data>/models/separator` vào mọi worker (cùng chỗ đặt `HF_HUB_OFFLINE`), và dùng cùng giá trị khi tải.
4. FFmpeg: mặc định `<root>/bin/ffmpeg.exe` nếu có, rồi PATH.
5. Màn hình **Chuẩn bị lần đầu** (thay `bootstrap.ps1` cho người dùng cuối): kiểm driver NVIDIA (`nvidia-smi`) và trống đĩa (≥ 20 GB); tạo venv bằng `uv` + Python nhúng; cài torch cu128 và `requirements.txt`; chạy `prepare_models.py`; kiểm SHA; ghi `runtime/.ready` chứa hash của `requirements*.txt` và revision model. Có thanh tiến trình, tiếp tục được khi đứt mạng (uv và HF đều resume), và nút "Thử lại". Khi hash trong `manifest.json` khác `.ready` (sau cập nhật đổi phụ thuộc), chạy lại bước cần thiết.
6. Tắt tính năng cần `cargo`/`uv` trên máy người dùng: chỉ `uv` đi kèm trong gói.

## 4. Các bước release cụ thể

Một lần:
1. Chọn tên và mã định danh app, tạo icon (đã có `build.rs` ra `.ico`), thêm `version` vào `Cargo.toml` và hiển thị trong app.
2. Mua chứng chỉ ký mã (hoặc Azure Trusted Signing). Không ký thì Windows SmartScreen cảnh báo "ứng dụng không xác định" ở mọi bản tải về.
3. Viết `release/build.ps1`: `cargo build --release --bin pha-ngu`; dựng thư mục `stage/` theo cấu trúc trên (copy `backend/` trừ `__pycache__` và test, `assets/`, bản FFmpeg có NVENC + CUDA cố định phiên bản, Python embeddable, `uv.exe`); sinh `manifest.json` (phiên bản, SHA-256 của `requirements*.txt`, các revision model); gọi `iscc setup.iss`; ký `pha-ngu.exe` và bộ cài; in SHA-256.
4. Viết `setup.iss` (Inno Setup): cài theo người dùng, shortcut Start Menu, mục gỡ cài (hỏi có xóa `%LOCALAPPDATA%\PhaNgu` không, mặc định giữ).

Mỗi bản phát hành:
1. Sửa phiên bản, cập nhật `qa.md`, chạy `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test --all-targets`, `python -m unittest discover -s backend`.
2. Chạy `release/build.ps1`, ra `PhaNgu-Setup-x.y.z.exe` (dự kiến khoảng 150 MB).
3. **Kiểm cài sạch** trên một tài khoản Windows mới (hoặc máy chưa có dev tool), PATH không có `uv`, `ffmpeg`, `cargo`: cài → chuẩn bị lần đầu → chạy mẫu cắt sẵn trong `samples/` (một clip) → kiểm MP4 ra. GPU chỉ có trên máy thật, nên không dùng VM thường.
4. Tạo tag `vX.Y.Z`, đăng GitHub Release kèm bộ cài, SHA-256 và ghi chú thay đổi.
5. Cập nhật: app (tùy chọn, mặc định hỏi) gọi GitHub Releases API khi mở, thấy bản mới thì hiện thông báo và mở bộ cài mới (`/SILENT`); dữ liệu trong `%LOCALAPPDATA%\PhaNgu` được giữ. Runtime và model chỉ tải lại khi `manifest.json` báo hash khác.

## 5. Cần Tuan quyết

1. Hướng B (khuyến nghị) hay C (offline đầy đủ, cần chỗ host 10+ GB)? Có làm D (zip portable) trước không?
2. Phát hành cho ai: chỉ bạn bè (có thể bỏ ký mã và chấp nhận cảnh báo SmartScreen) hay công khai (nên có chứng chỉ ký mã)?
3. Cập nhật: tự kiểm tra khi mở app, hay người dùng tự tải bản mới?
4. Đồng ý chuyển dữ liệu mặc định sang `%LOCALAPPDATA%\PhaNgu` và tự chuyển `work\pha-ngu.sqlite3` cũ không?

Việc cần kiểm trước khi công khai (chưa kiểm, không có trong số liệu trên): VRAM tối thiểu và card NVIDIA cũ nhất chạy được; phiên bản driver tối thiểu cho torch cu128; giấy phép từng model (mô hình tải từ HF nên không phân phối lại, nhưng nên ghi rõ trong bản phát hành); bản FFmpeg gói kèm có đủ `h264_nvenc` và `-hwaccel cuda` trên card khác ngoài card hiện dùng.

## Audit 29

Bộ cài chỉ lấy backend và assets do Git quản lý. Cổng [QA E](../../docs/phat-trien.md#cổng-qa-e-từ-git-trên-windows) đối chiếu SHA-256 thư mục stage với nguồn, kiểm danh mục và tệp giọng, nạp backend từ stage bằng Python -I. Công cụ ngoài repo vẫn cần Visual C++ x64, FFmpeg, FFprobe, uv và Inno Setup. Không suy ra việc cài hay tải model đã thành công từ kiểm tra thư mục stage.
