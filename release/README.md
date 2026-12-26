# Phát hành Phá Ngữ

Bộ cài mỏng (khoảng 150 MB) gồm ứng dụng, runtime Visual C++ x64, `backend/`, FFmpeg và `uv`. Lần chạy đầu `pha-ngu-setup.exe` tải Python 3.12, PyTorch CUDA 12.8 và các model đã ghim phiên bản (khoảng 11 GB) vào `%LOCALAPPDATA%\PhaNgu`. Quyết định thiết kế ở `specs/001-dubbing-preview/de-xuat-dong-goi.md`. Bộ cài chưa ký mã.

## Nơi lưu dữ liệu

| Bản cài | Mã | Dữ liệu | Runtime | Model |
|---|---|---|---|---|
| Đã cài | `%LOCALAPPDATA%\Programs\PhaNgu` | `%LOCALAPPDATA%\PhaNgu\work` (có `pha-ngu.sqlite3`) | `%LOCALAPPDATA%\PhaNgu\runtime` | `%LOCALAPPDATA%\PhaNgu\models` |
| Checkout mã nguồn (có `Cargo.toml`) | thư mục repo | `work\` | `.venv` | cache Hugging Face mặc định |

`DUB_WORK_DIR` đổi nơi lưu công việc ở cả hai bản. Mã quyết định đường dẫn: `src/layout.rs`.

## Dựng bộ cài (một lần chuẩn bị)

```powershell
winget install JRSoftware.InnoSetup
```

Cần FFmpeg bản GPL có `h264_nvenc` (gyan.dev full) và `uv` trong PATH, hoặc truyền `-FfmpegDir`, `-Uv`.

Máy dựng cần Visual Studio hoặc Build Tools có thành phần tái phân phối Visual C++ x64. `build.ps1` tìm `vcruntime140.dll` trong thư mục x64 `Microsoft.VC*.CRT` của Visual Studio và đặt DLL cạnh hai tệp thực thi Phá Ngữ. Có thể truyền thư mục đó qua `-VcRuntimeDir`. Người dùng vẫn cài theo tài khoản Windows hiện tại. [Cách triển khai runtime cạnh ứng dụng của Microsoft](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files)

## Mỗi bản phát hành

1. Sửa `version` trong `Cargo.toml`, thêm mục `## [<version>] - YYYY-MM-DD` trong `CHANGELOG.md` và cập nhật `specs/001-dubbing-preview/qa.md`.
2. Kiểm thử:
   ```powershell
   cargo fmt --check
   cargo clippy --all-targets -- -D warnings
   cargo test --all-targets
   $env:PYTHONUTF8='1'; .\.venv\Scripts\python.exe -m unittest discover -s backend
   ```
3. Dựng bộ cài:
   ```powershell
   .\release\build.ps1
   ```
   Kết quả: `target\installer\PhaNgu-Setup-<version>.exe` và `.sha256`. `-StageOnly` chỉ dựng thư mục `target\stage` để kiểm.
4. **Kiểm cài sạch** trên máy (hoặc tài khoản Windows) chưa có `uv`, `ffmpeg`, `cargo` trong PATH và chưa có `%LOCALAPPDATA%\PhaNgu`:
   - chạy bộ cài, mở Phá Ngữ, bấm OK ở hộp thoại; cửa sổ dòng lệnh tải xong 5 bước và app mở;
   - chạy một clip 3 phút trong `samples/` đến khi có MP4; xác nhận file trung gian trong `%LOCALAPPDATA%\PhaNgu\work\<job>` được dọn sau khi xong, và còn nguyên khi bấm Tạm dừng giữa chừng;
   - mở **Tệp → Cấu hình Antigravity (agy)…**, cài CLI chính thức, đăng nhập Google và kiểm tra model. Lưu, khởi động lại app và kiểm tra model cùng số luồng đã lưu.
5. Có thể đẩy nhánh `release/v<version>` trước để Windows runner dựng và thử bộ cài, mở lời nhắc chuẩn bị, kiểm DLL app-local, gỡ và chụp hộp thoại Antigravity bằng CLI giả. Đẩy tag khi ứng viên đạt nghiệm thu. Workflow `.github/workflows/release.yml` xác minh tag khớp phiên bản trong `Cargo.toml`, dựng và kiểm bộ cài trên `windows-latest`, lấy ghi chú từ `CHANGELOG.md` rồi đăng GitHub Release kèm EXE và SHA-256:
   ```powershell
   git tag v<version>; git push origin v<version>
   ```
   Bản công khai được dựng trên runner. Mỗi file đính kèm phải dưới 2 GB (bộ cài mỏng khoảng 150 MB). CI (`.github/workflows/ci.yml`) chạy fmt, Clippy, test Rust và test Python không cần GPU khi đẩy lên `main` hoặc mở PR.

## Cập nhật (thủ công)

Người dùng tải bộ cài mới từ trang Releases và chạy đè lên. Bộ cài chỉ thay mã; dữ liệu trong `%LOCALAPPDATA%\PhaNgu` giữ nguyên. Nếu bản mới đổi `backend/requirements*.txt`, `backend/common.py` (revision model) hoặc `backend/prepare_models.py`, lần mở đầu tiên app tự chạy lại bước chuẩn bị (`pha-ngu-setup.exe`), chỉ tải phần thay đổi. Ứng dụng không tự kiểm tra bản mới.

## Gỡ cài

Gỡ qua Settings. Bộ gỡ hỏi có xóa `%LOCALAPPDATA%\PhaNgu` (lịch sử, cấu hình app, model đã tải) không. Mặc định giữ dữ liệu.

## Việc chưa làm

Ký mã (nếu không ký, Windows SmartScreen cảnh báo ở lần chạy đầu), tự kiểm tra bản mới, VRAM và driver tối thiểu chưa đo.
