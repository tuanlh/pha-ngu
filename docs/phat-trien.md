# Phá Ngữ cho người phát triển

Tài liệu cho người dựng, kiểm thử và phát hành Phá Ngữ từ mã nguồn. Người dùng cuối xem [README](../README.md).

## Chạy từ mã nguồn trên Windows

Cần NVIDIA driver, FFmpeg và FFprobe trong PATH (FFmpeg hỗ trợ CUDA và `h264_nvenc`), Rust stable MSVC và Visual Studio C++ Build Tools, cùng uv. Chạy một lần từ thư mục dự án:

```powershell
.\backend\bootstrap.ps1
cargo build --release --bins
.\target\release\pha-ngu.exe
```

Bootstrap tạo `.venv` và tải checkpoint mô hình công khai (tách stem, ASR, giới tính, OCR, TTS). Sau khi cài, các công việc dùng mô hình đã có trên máy. Có thể đặt `DUB_PYTHON` và `DUB_SEPARATOR_MODELS` để dùng runtime tương thích đã có, và `DUB_WORK_DIR` để chọn nơi lưu công việc.

Bản chạy từ mã nguồn lưu checkpoint ở `work/<job-id>`; bản đã cài lưu ở `%LOCALAPPDATA%\PhaNgu\work`. Cơ sở dữ liệu `work/pha-ngu.sqlite3` lưu giọng đã chọn, cấu hình dịch cloud và lịch sử công việc, bao gồm những checkpoint có từ bản cũ. Lịch sử hiển thị tổng thời gian xử lý thực tế qua các lượt chạy, bỏ thời gian tạm dừng. Các phiên cũ có đủ log hiện dấu ≈. App dọn tệp trung gian chỉ khi toàn bộ các bước đã chạy xong và MP4 đã ghi cạnh nguồn; phiên tạm dừng, phiên lỗi và chế độ QA preview giữ tệp trung gian. Âm thanh nghe thử có sẵn trong `assets/voices`.

MP4 kết quả nằm cạnh nguồn, ví dụ `Phim.mp4` thành `Phim_thuyetminh.mp4`. Đổi tên hoặc di chuyển kết quả đã có nếu muốn chạy lại cùng nguồn. **Tạm dừng** dừng tiến trình đang chạy; **Tiếp tục** dùng lại các bước đã xác nhận, phần đang chạy được làm lại từ checkpoint gần nhất của bước đó.

## Bộ cài và phát hành

Dựng bộ cài, kiểm cài sạch và đẩy tag phát hành: [release/README.md](../release/README.md). Quyết định đóng gói: [de-xuat-dong-goi.md](../specs/001-dubbing-preview/de-xuat-dong-goi.md). Thành phần của bên thứ ba: [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## Dịch bằng Antigravity CLI

Mở **Tệp → Cấu hình Antigravity (agy)…** để đăng nhập, kiểm tra model và lưu. Antigravity CLI quản lý phiên đăng nhập. Bảng settings trong pha-ngu.sqlite3 lưu lựa chọn dịch ở dòng cloud_api. Mỗi video mới giữ cấu hình lúc bắt đầu.

- **Dịch và tự biên tập** dùng một phiên AGY tự chủ (E), mặc định Helium High. AGY tự chọn bảng 4×4 khi bật Vision, dịch và tự biên tập theo A + B + C. Chỉ yêu cầu out/final.tsv. Thư mục lượt dịch lưu usage.json của phiên đó. AGY có toàn quyền tài khoản Windows hiện tại, kể cả chạy lệnh và truy cập tệp ngoài thư mục video.
- **Chat nhiều lượt** có thể chia video thành các phần để dịch song song. Chọn 1–4 luồng, mặc định 2. Chọn thể loại khi mở MP4.

### Phụ đề hỗ trợ dịch

**Ưu tiên phụ đề khi dịch** mặc định bật cho job mới. Có thể bỏ chọn sau khi chọn video. App ưu tiên track chữ tiếng Trung, sau đó dùng OCR CPU trên vùng phụ đề. App ưu tiên câu phụ đề khớp âm thanh và dùng lời nhận dạng cho các khoảng thiếu phụ đề. Nếu thiếu phụ đề, luồng dịch tiếp tục từ lời nhận dạng.

## Cổng QA E từ Git trên Windows

Chạy trong PowerShell từ repo, dùng thư mục đích mới trên ổ đĩa cục bộ và không đặt biến `DUB_*`. Cần Rust MSVC, uv, FFmpeg, FFprobe và nvidia-smi. Tùy chọn `--release` cần thêm [Inno Setup và bộ runtime C++](../release/README.md). Các lệnh dưới đây chỉ dựng và kiểm gói, không cài hay phát hành.

```powershell
git worktree add --detach ..\phangu-check HEAD
Set-Location ..\phangu-check
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r backend\requirements-ci.txt
.\.venv\Scripts\python.exe -B qa\verify_checkout.py --release --model gemini-4-neon-medium
```

Cổng chạy build GUI và CLI, test Rust, backend và QA, sau đó tạo job riêng cho Helium High mặc định và model thử. CLI giả kiểm tên model truyền qua các lớp, không kiểm quyền truy cập model thật. MP4 màu đen, câu thoại, ảnh giữ chỗ và ngữ cảnh đều được tạo cục bộ. Job dừng sau Translate. Sau build có thể kiểm riêng một model bằng `.\.venv\Scripts\python.exe -B qa\locked_smoke.py --model gemini-4-neon-low`.

Xem `work/checkout/*/summary.json` cùng log từng pha và `work/offline-*` cho job, manifest và checkpoint. Dùng `--baseline <summary.json>` khi có mốc cùng tải và cache. Lượt đầu chưa có mốc so tốc độ. Khi lỗi hãy giữ bằng chứng, kiểm SHA Git, cài đủ thư viện và dùng thư mục mới. Không sao chép SQLite thật hoặc sửa job cũ.

## Kiểm thử và chẩn đoán

```powershell
cargo fmt --check
cargo clippy --all-targets -- -D warnings
.\qa\test.ps1
cargo run --release --bin qa -- help
.\qa\watchdog.ps1 -Build release
```

QA CLI có chế độ `run` cho toàn bộ tệp đã chọn và `preview` để cắt 180 giây riêng cho kiểm thử. Có thể xem trạng thái, chạy lại một bước vào thư mục tách riêng hoặc tiếp tục công việc cũ. Các chế độ backend có trợ giúp qua `python backend/worker.py --help`. Mỗi công việc lưu `job.json`, `health.log`, log từng bước, tệp trung gian, và MP4 khi đã xác nhận. UI và pipeline ghi checkpoint sức khỏe mỗi hai phút khi hoạt động.

Kiểm tra trộn âm của bước xuất trên một job đã có checkpoint (không chạy lại các bước khác): chạy `python qa/mix_verify.py <job-id>`. Script xuất lại vào `work/<job>/verify-export-*`, dựng lại đồ thị trộn cũ để so và in DBR giọng Việt trên nền, loudness và true peak. Chi tiết trong [mix.md](../specs/001-dubbing-preview/mix.md).

[Constitution](../.specify/memory/constitution.md) · [Đặc tả](../specs/001-dubbing-preview/spec.md) · [Nghiên cứu](../specs/001-dubbing-preview/research.md) · [Kế hoạch](../specs/001-dubbing-preview/plan.md) · [Bằng chứng QA](../specs/001-dubbing-preview/qa.md) · [Luồng toàn bộ tệp](../specs/001-dubbing-preview/full-input.md)

## Ảnh chụp giao diện trong README

Ảnh ở `docs/images/` là ảnh thật của bản release, dùng trong README. **Mỗi khi đổi giao diện (màu, chữ, bố cục, trang hoặc hộp thoại mới) phải chụp lại và commit ảnh mới cùng thay đổi đó**, nếu không README sẽ cho người dùng thấy một giao diện không còn đúng.

```powershell
cargo build --release --locked --bin pha-ngu --bin qa
.\qa\screenshots.ps1 -Demo
```

Chế độ Demo tạo job mẫu riêng và chụp năm màn hình chọn video, sẵn sàng, xử lý, kết quả và lịch sử. Không gọi dịch vụ dịch hay chạy GPU.

Để chạy thử thật trên một đoạn mẫu, dùng `.\qa\screenshots.ps1 -Source "<mẫu MP4 đã cắt>" -Start 0 -PauseResume`. Chế độ này dùng API đã lưu và GPU. Mỗi lượt có thư mục dữ liệu riêng. Dùng `-Out` để lưu ảnh ngoài `docs/images/`. Cấu hình API sao chép tạm được xóa khi kết thúc. Script dùng chuột và bàn phím để thao tác, nên dành riêng cửa sổ trong lúc chụp.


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

[Phương pháp và kết quả đo](../specs/001-dubbing-preview/performance.md)

## Kiểm tra nhiều video
Chạy bộ kiểm tra nội dung từ thư mục gốc. Mỗi thư mục tập trong bộ dữ liệu phải có translation.json tương ứng với mã trong qa/gold/series.json. Dùng --gold để chọn bộ đáp án khác, --baseline để so với thư mục chạy trước có cùng mã tập. Khi câu nguồn hoặc mốc bị thay đổi, công cụ báo lỗi để người rà đối chiếu. Mã thoát khác 0 nếu còn lỗi.

~~~powershell
.\.venv\Scripts\python.exe -X utf8 qa/series_quality.py work
$jobs = Get-ChildItem work -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'job.json') } | Select-Object -ExpandProperty FullName
.\.venv\Scripts\python.exe -X utf8 qa/job_metrics.py --rates qa/rates-historical.json @jobs
~~~

Tệp rates-historical.json chứa đơn giá tham chiếu cũ của dự án theo USD trên một triệu token. Có thể thay bằng bảng giá của nhà cung cấp, gồm input, cached, output và write nếu có phí ghi cache. Bỏ --rates để xem riêng số đo. elapsed_ms là thời gian thực của bước, request_ms là tổng thời gian các cuộc gọi có thể chạy song song. Chỉ tính phí ước lượng cho phản hồi thành công có thống kê. Trường thiếu hoặc null biểu thị thiếu số liệu. Các job cũ dùng thống kê dịch tổng hợp nếu có. Tệp cloud-usage.jsonl mới tách lần thử, model và loại yêu cầu, không chứa lời thoại hoặc khóa API.

Khi đang làm việc với một tính năng Spec Kit khác, có thể kiểm tra riêng đặc tả Phá Ngữ trong một phiên PowerShell mới bằng cấu hình chỉ áp dụng cho phiên đó.

~~~powershell
$env:SPECIFY_FEATURE_DIRECTORY = 'specs/001-dubbing-preview'
$env:SPECIFY_FEATURE_NO_PERSIST = '1'
.\.specify\scripts\powershell\check-prerequisites.ps1 -Json -RequireTasks -IncludeTasks
~~~

## Đo hiệu năng khi QA video

Chỉ chạy mẫu đã cắt trong vùng QA riêng. Đối chiếu ID job, SQLite, nguồn và mốc gốc. Dùng một lượt GPU trên toàn máy.

```powershell
cargo build --locked --release --bin qa
.venv\Scripts\python.exe qa\hardware_profile.py --video <MP4-mẫu>
target\release\qa.exe stage <job_id> 2
target\release\qa.exe resume <job_id>
```

Cài psutil theo backend/requirements.txt và bảo đảm nvidia-smi đọc được GPU 0. Các lệnh CLI xử lý media tự chạy qa/telemetry.py. Mỗi lần gọi, kể cả resume và stage, ghi thư mục riêng trong `DUB_WORK_DIR/profiles` (mặc định `work/profiles`). Xem `samples.jsonl` và `summary.json` tại đường dẫn in ra stderr. Trình bao hardware_profile.py lưu thêm log AGY ở profiles/agy-*. Benchmark Voice nhiều tiến trình, asr_bench run và run_helium_low ghi profiles riêng cho thí nghiệm một bước. Khi viết thí nghiệm độc lập, bao mỗi lượt trong `with telemetry.measured(root, stage, label)` và kiểm kết quả trước khi chạy bước khác.

CPU và RAM tính toàn máy. I/O là chênh lệch byte đọc và ghi trên các đĩa vật lý, có thể thấp khi Windows giữ dữ liệu trong RAM. GPU, VRAM, bộ mã hóa và giải mã tính toàn card. Không cộng phần trăm CPU và GPU. Đo ở hai biên và xấp xỉ mỗi giây. Bước ngắn có ít mẫu. `seconds` đo bên Rust qua xử lý và xác thực, `total_s` đo từ khởi tạo bộ đo đến kết thúc lệnh, gồm probe AGY, chờ GPU và chi phí đo. Không cộng thời gian job cũ vào lượt resume.

Mốc mặc định trong qa/t129-baseline.json áp dụng theo SHA-256 của mẫu, chế độ và cache từng bước. Đổi số luồng khiến T129 chỉ còn là mốc cảnh báo cho dịch. Để dùng mốc khác, đặt `DUB_QA_BASELINE` trỏ tới `summary.json` của một lượt thành công đã kiểm chất lượng. So khớp `mode, source_sha256, full, subs, burn, profile, project, voice, cloud, settings` cùng cache và số giây của từng bước, kể cả Preview. Mẫu T129 nội bộ dùng cấu hình rút gọn riêng. Kiểm thủ công cùng máy và cùng phiên bản Bible. SHA-256 của OCR tính từ JSON sắp khóa, bỏ duy nhất trường elapsed_ms. Đổi model, giọng, độ dài, số dòng, cache checkpoint, stem hay bộ nhớ đệm AGY cần so lại điều kiện. Khi không có mốc tương đương, báo rõ và lập mốc bằng lượt đo cùng điều kiện. Không kết luận nhanh hơn theo thời gian cache nóng.

Chốt đồng bộ từ chối chuyển bước khi thời gian vượt cả 125% mốc lẫn mốc cộng 5 giây, sai hash kiểm chất lượng hoặc lỗi đo. Giữ nguyên job, logs và hồ sơ đo. Điều tra nguyên nhân, sửa ứng dụng, đo lại đúng bước trong điều kiện tương đương, kiểm nội dung rồi mới tiếp tục. Khi chạy lại Translate hay Voice, tách biệt checkpoint nếu cần so lượt lạnh. Không dùng resume có cache để chứng minh đã sửa chậm ở lượt lạnh.

### Đo chi tiết AGY

Đặt biến DUB_AGY_TIMING tới tệp JSONL riêng cho từng lượt. Không cộng thời gian các yêu cầu chạy song song thành tổng lượt.
