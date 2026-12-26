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

## Dịch bằng cloud

Mở **Cài đặt nâng cao → Dịch bằng cloud**, nhập Base URL, API key, model (mặc định `deepseek-v4.1-flash`) và số request đồng thời (mặc định 8, tối đa 500 mỗi khóa), rồi bấm **Kiểm tra kết nối** hoặc lưu. App tự thử định dạng OpenAI Chat Completions, rồi Anthropic Messages, và chỉ lưu vào `work/pha-ngu.sqlite3` (bảng `settings`, dòng `cloud_api`) khi API trả lời được. Lần sau không cần nhập lại. Trước mỗi job, app kiểm tra lại API và dừng với thông báo rõ ràng nếu API không dùng được. Worker đọc key từ SQLite (`DUB_SETTINGS_DB` để đổi đường dẫn), không truyền key qua dòng lệnh. Giới hạn request đồng thời áp dụng cho mọi tiến trình trên máy.

Mỗi lô sau lần dịch đầu được gửi thêm một lượt soát (biên tập viên đọc cả tiếng Trung lẫn bản dịch, chỉ trả các dòng cần sửa); bản sửa chỉ được nhận khi không thêm lỗi kiểm tra được và không làm mất tên hay thuật ngữ. Đặt `DUB_CLOUD_REVIEW=0` để tắt lượt soát (nhanh hơn, ít request hơn). Mỗi lô khoảng 80 dòng (`DUB_CLOUD_BATCH_LINES` để đổi). Khi một request dùng hết ngân sách token cho suy nghĩ mà không trả dòng nào, lô được tách đôi và hai nửa được dịch riêng (nửa sau đọc nửa trước) thay vì hỏi lại y hệt; đặt `DUB_CLOUD_SPLIT_CUT=0` để tắt. Mọi request cloud được ghi vào `work/cloud-requests.jsonl` (loại request, khối, token vào/ra/suy nghĩ, thời gian, header, lỗi; không có prompt hay key); `python qa/cloud_400_report.py` tóm tắt và đánh dấu request chậm bất thường. Model suy nghĩ trước khi dịch và soát (mặc định `low`): trong thử nghiệm, lỗi còn dưới một nửa so với khi tắt, chậm hơn vài lần. Đặt `DUB_CLOUD_REASONING=none` để dịch nhanh, hoặc `medium`/`high` để suy nghĩ lâu hơn. Khi kiểm thử, `DUB_CLOUD_TRACE=<tệp.jsonl>` ghi mọi prompt và câu trả lời để truy nguồn gốc một câu dịch sai (`qa/cloud_review.py prompt <thư mục> <số dòng>`); tệp này chứa lời thoại, không chứa key.

**Phim dưới 60 phút.** Phim từ khoảng 4 khối trở lên được chia thành nhóm khối chạy song song (số nhóm = số khối / 3, từ 2 đến 6, không vượt số request cùng lúc; mỗi nhóm có lịch sử riêng); đặt `DUB_CLOUD_PART_GROUPS=0` để dịch một luồng, hoặc một số để ép số nhóm.

**Phim dài.** Phim dài hơn 60 phút được dịch theo các phần 30 đến 60 phút chạy song song (số request cùng lúc theo cài đặt app, mặc định 8, tối đa 500 mỗi khóa), dùng chung một Film Bible dựng trên cả phim; mỗi phần chỉ mang lịch sử của chính nó nên chi phí và độ dài prompt không phình theo độ dài phim (`DUB_CLOUD_SEGMENT_SECONDS=0` để dịch cả phim một luồng, `DUB_CLOUD_HISTORY_STEP` đổi khối lịch sử của đường một luồng). Khi chạy nhiều video liên tiếp bằng `qa run`, đặt `DUB_GPU_PIPELINE=1` để một video dịch trên cloud trong lúc GPU làm việc cho video khác; mặc định tắt (mỗi job giữ GPU từ đầu đến cuối).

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

Cổng chạy build GUI và CLI, test Rust, backend và QA, sau đó tạo Project riêng cho Helium Medium mặc định và model thử. CLI giả kiểm tên model truyền qua các lớp, không kiểm quyền truy cập model thật. MP4 màu đen, câu thoại, ảnh giữ chỗ và ngữ cảnh đều được tạo cục bộ. Job dừng sau Translate. Sau build có thể kiểm riêng một model bằng `.\.venv\Scripts\python.exe -B qa\locked_smoke.py --model gemini-4-neon-low`.

Xem `work/checkout/*/summary.json` cùng log từng pha và `work/offline-*` cho Project, manifest và checkpoint. Dùng `--baseline <summary.json>` khi có mốc cùng tải và cache. Lượt đầu chưa có mốc so tốc độ. Khi lỗi hãy giữ bằng chứng, kiểm SHA Git, cài đủ thư viện và dùng thư mục mới. Không sao chép SQLite thật hoặc sửa job cũ.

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
.\qa\screenshots.ps1 -LibraryDemo -LibrarySample "<mẫu MP4 tiếng Trung đã cắt>"
.\qa\screenshots.ps1 -SyncDemo
```

Chế độ thư viện chụp Project, ảnh bìa, tiến độ giả lập và các hộp thoại từ bản Windows. Script kiểm tra mở thẻ, lưu ảnh, đổi tên và xóa Project trong cơ sở dữ liệu riêng. Chế độ đồng bộ dùng dữ liệu giả lập riêng. Cả hai chế độ giữ dữ liệu QA và không gọi dịch hay chạy GPU.

Để chạy thử thật trên một đoạn mẫu, dùng `.\qa\screenshots.ps1 -Source "<mẫu MP4 đã cắt>" -Start 0 -PauseResume`. Chế độ này dùng API đã lưu và GPU. Mỗi lượt có thư mục dữ liệu riêng. Dùng `-Out` để lưu ảnh ngoài `docs/images/`. Cấu hình API sao chép tạm được xóa khi kết thúc. Script dùng chuột và bàn phím để thao tác, nên dành riêng cửa sổ trong lúc chụp.

Kiểm hồi quy nhanh không cần bấm tay. Lệnh Rust chạy cả kiểm nhãn AccessKit và cảnh báo xóa mà không mở cửa sổ. Lệnh PowerShell khởi động app với dữ liệu riêng và tự thao tác qua Windows UI Automation. Cần một desktop Windows đang mở để nhập bản nháp cài đặt. Bỏ `-VerifyOnly` để chụp ảnh cài đặt, lỗi phát video và xác nhận xóa Project còn tập dở.

```powershell
cargo test --locked --bin pha-ngu
.\qa\screenshots.ps1 -ProjectRegression -VerifyOnly
```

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

## Đồng bộ hồ sơ phim và kiểm tra nhiều tập

Khi một tập đã xuất nhưng hồ sơ chưa cập nhật, vào **Tập phim → Đồng bộ lại**. App giữ bản dịch và ảnh cần dùng, thử lại sau xuất và trước khi thêm tập mới. Lệnh dưới đây thực hiện cùng thao tác cho một job đã xuất. Thay mã ví dụ bằng tên thư mục job.

~~~powershell
.\target\release\qa.exe sync-project 115-1
.\qa\screenshots.ps1 -SyncDemo
~~~

Thêm -VerifyOnly để kiểm tra thao tác qua Windows UI Automation khi cửa sổ khác đang che ứng dụng. Chế độ chụp này cần hai tệp thực thi pha-ngu và qa trong cùng thư mục. Nó dùng dự án giả lập riêng, không cần API hoặc GPU. Xem [trạng thái chờ](images/08-cho-dong-bo.png) và [kết quả](images/09-da-dong-bo.png).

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

Chỉ chạy mẫu cắt riêng trong đúng Project đã xác nhận. Đối chiếu ID ở SQLite, Bible và job. Không tự chọn Project theo tên. Dùng một lượt GPU tại một thời điểm, kể cả khi dùng workspace khác.

```powershell
cargo build --locked --release --bin qa
.venv\Scripts\python.exe qa\hardware_profile.py --project <ID> --video <MP4-mẫu>
target\release\qa.exe stage <job_id> 2
target\release\qa.exe resume <job_id>
```

Cài psutil theo backend/requirements.txt và bảo đảm nvidia-smi đọc được GPU 0. Các lệnh CLI xử lý media tự chạy qa/telemetry.py. Mỗi lần gọi, kể cả resume và stage, ghi thư mục riêng trong `DUB_WORK_DIR/profiles` (mặc định `work/profiles`). Xem `samples.jsonl` và `summary.json` tại đường dẫn in ra stderr. Trình bao hardware_profile.py lưu thêm log AGY ở profiles/agy-*. Benchmark Voice nhiều tiến trình, asr_bench run và run_helium_low ghi profiles riêng cho thí nghiệm một bước. Khi viết thí nghiệm độc lập, bao mỗi lượt trong `with telemetry.measured(root, stage, label)` và kiểm kết quả trước khi chạy bước khác.

CPU và RAM tính toàn máy. I/O là chênh lệch byte đọc và ghi trên các đĩa vật lý, có thể thấp khi Windows giữ dữ liệu trong RAM. GPU, VRAM, bộ mã hóa và giải mã tính toàn card. Không cộng phần trăm CPU và GPU. Đo ở hai biên và xấp xỉ mỗi giây. Bước ngắn có ít mẫu. `seconds` đo bên Rust qua xử lý và xác thực, `total_s` đo từ khởi tạo bộ đo đến kết thúc lệnh, gồm probe AGY, chờ GPU và chi phí đo. Không cộng thời gian job cũ vào lượt resume.

Mốc mặc định trong qa/t129-baseline.json áp dụng theo SHA-256 của mẫu, chế độ và cache từng bước. Đổi Project hoặc số luồng khiến T129 chỉ còn là mốc cảnh báo cho dịch. Để dùng mốc khác, đặt `DUB_QA_BASELINE` trỏ tới `summary.json` của một lượt thành công đã kiểm chất lượng. So khớp `mode, source_sha256, full, subs, burn, profile, project, voice, cloud, settings` cùng cache và số giây của từng bước, kể cả Preview. Mẫu T129 nội bộ dùng cấu hình rút gọn riêng. Kiểm thủ công cùng máy và cùng phiên bản Bible. SHA-256 của OCR tính từ JSON sắp khóa, bỏ duy nhất trường elapsed_ms. Đổi model, giọng, độ dài, số dòng, cache checkpoint, stem hay bộ nhớ đệm AGY cần so lại điều kiện. Khi không có mốc tương đương, báo rõ và lập mốc bằng lượt đo cùng điều kiện. Không kết luận nhanh hơn theo thời gian cache nóng.

Chốt đồng bộ từ chối chuyển bước khi thời gian vượt cả 125% mốc lẫn mốc cộng 5 giây, sai hash kiểm chất lượng hoặc lỗi đo. Giữ nguyên job, logs và hồ sơ đo. Điều tra nguyên nhân, sửa ứng dụng, đo lại đúng bước trong điều kiện tương đương, kiểm nội dung rồi mới tiếp tục. Khi chạy lại Translate hay Voice, tách biệt checkpoint nếu cần so lượt lạnh. Không dùng resume có cache để chứng minh đã sửa chậm ở lượt lạnh.

### Đo chi tiết AGY

Khi đo QA, chọn thư mục riêng cho từng lượt. Đặt `DUB_AGY_TIMING` tới tệp JSONL mới để ghi mốc đơn điệu, `DUB_CLOUD_LOG` tới tệp khác để đối chiếu model, mã cuộc hội thoại và token. Giữ đo phần cứng tự động và mốc so sánh theo T131. Với một thư mục chứa `timing.jsonl`, `agy.jsonl` và một hồ sơ `work/profiles/*/summary.json`, chạy `python qa/agy_timing_report.py THU_MUC` để tạo `report.json`. Đối chiếu trên đúng Project đã xác nhận, cùng đầu vào, cache, giới hạn và review. Mặc định cắt khung hình trong lúc chờ Bible nếu dùng Vision. Đặt `DUB_AGY_PREFETCH=0` cho đối chứng. Không cộng thời gian các yêu cầu chạy song song thành tổng lượt.

### Kiểm tích lũy Film Bible
Cổng checkout chạy thêm qa/bible_smoke.py với hai job Project tổng hợp qua lệnh resume, CLI giả và giới hạn đến Translate. Xem work/offline-bible-*/profiles và project-sync.json. QA khóa giữ hợp đồng cũ.
