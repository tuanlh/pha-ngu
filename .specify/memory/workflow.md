# Hướng dẫn theo việc

## Graphify

Mỗi agent, kể cả agent con và `independent_verifier`, phải thử tra Graphify theo phạm vi nhiệm vụ ngay khi bắt đầu, trước khi lập kế hoạch, sửa hoặc kết luận. Dùng `query` để tìm tệp và quan hệ liên quan, rồi dùng `affected` với ký hiệu có khả năng bị tác động để tìm nơi gọi và phụ thuộc nếu có. Quan hệ đồ thị là đầu mối để kiểm tra.

Chạy PowerShell từ thư mục gốc của worktree. Ví dụ đã kiểm trên Windows, hãy đổi từ khóa và ký hiệu theo nhiệm vụ.

```powershell
$env:GRAPHIFY_NO_AUTO_REFRESH = '1'
$env:GRAPHIFY_NO_TIPS = '1'
$gitDir = (git rev-parse --absolute-git-dir).Trim()
$gitCommonDir = (git rev-parse --path-format=absolute --git-common-dir).Trim()
$graphDir = Join-Path $gitDir 'graphify/graphify-out'
$graph = Join-Path $graphDir 'graph.json'
$snapshot = Join-Path $graphDir 'snapshot.json'
$graphCli = Join-Path $gitCommonDir 'graphify/venv/Scripts/graphify.exe'
$head = (git rev-parse --verify HEAD).Trim()
$snapshotHead = (Get-Content -LiteralPath $snapshot -Raw | ConvertFrom-Json).commit
$head -eq $snapshotHead
```

Nếu graph hoặc manifest thiếu, lỗi đọc, hoặc dòng cuối trả về `False`, làm mới bằng trình chạy cục bộ rồi kiểm lại cả hai tệp và SHA. Cách này lấy mã đã commit từ `HEAD` của worktree và giữ bộ lọc đầu vào hiện có.

```powershell
& (Join-Path $gitCommonDir 'graphify/venv/Scripts/python.exe') -I (Join-Path $gitCommonDir 'graphify/refresh.py')
```

Khi `graph.json` tồn tại và manifest khớp `HEAD`, chạy truy vấn theo nhiệm vụ.

```powershell
& $graphCli query 'runtime_jobs' --graph $graph --budget 200
& $graphCli affected '.create_job()' --graph $graph
```

Nếu CLI báo graph lỗi, thử làm mới cục bộ một lần. Nếu thiếu bộ cài, làm mới thất bại, SHA vẫn lệch hoặc truy vấn không có kết quả phù hợp, tiếp tục bằng `rg`, `rg --files`, Git và đọc tệp trực tiếp. Ghi lý do dùng cách tra cứu này. Dùng Graphify cài trong repo, giữ chế độ AST cục bộ và các loại trừ bí mật, media, dữ liệu QA, thư mục build. Không gửi mã, graph hay dữ liệu repo ra ngoài hoặc gọi dịch vụ phân tích ngữ nghĩa.

Luôn đối chiếu với worktree đang dùng, kể cả khi manifest khớp `HEAD`. Chạy `git status --short --untracked-files=all`, xem `git diff HEAD -- <đường-dẫn>` để thấy thay đổi staged và unstaged của tệp liên quan, rồi tìm và đọc mã hiện tại, gồm cả tệp mới chưa được Git theo dõi. Dùng mã hiện tại để xác nhận quan hệ, bên gọi và phạm vi ảnh hưởng trước khi sửa hoặc chốt kết luận.

Khi giao việc, chép yêu cầu tra Graphify cục bộ và đối chiếu worktree vào đề bài cho agent con và verifier. Mỗi agent tự tra theo phạm vi của mình, rồi ghi ngắn trong báo cáo từ khóa hoặc ký hiệu đã tra, tệp hay quan hệ đã xác nhận trong mã hiện tại và ảnh hưởng đến kết luận. Nếu phải tra trực tiếp, ghi trở ngại và bằng chứng đã dùng.

## Sửa và nghiệm thu

Dùng Spec Kit Codex trong `.agents/skills/`. Theo thứ tự của constitution. Tìm theo ID, chủ đề, tên cũ và phụ thuộc trong cả lịch sử. Đọc đủ yêu cầu, quyết định và phương án bị loại liên quan, kể cả cập nhật sau bảng. Không đề xuất hay thử lại hướng đã loại nếu chưa nêu vì sao kết quả cũ hết hiệu lực. Nếu chưa rõ phạm vi, mở rộng tới toàn mục hoặc tệp.

Cùng thay đổi, ghi mọi quyết định và thử nghiệm vào `research.md` (lý do, số đo, phần chưa đo lại, phương án loại), cập nhật `spec.md` khi đổi yêu cầu, `plan.md` khi đổi thiết kế và `tasks.md` cho công việc. Không tạo sổ quyết định khác. Ghi chứng cứ vào `qa.md` trước khi đánh dấu xong. Với thay đổi hành vi, dữ liệu hoặc đầu ra người dùng, giao `independent_verifier` khi có để rà cuối độc lập theo tiêu chí, phạm vi và đường dẫn chứng cứ. Sửa phát hiện quan trọng và kiểm lại phần ảnh hưởng trước khi báo xong.

## GUI

Nút bắt đầu chạy trọn tệp đã chọn. Mọi thay đổi hiển thị ở app và prototype, kể cả chữ, màu, bố cục, trang, hộp thoại hay nút, phải tự chụp và soát bằng mắt trước khi giao. Kiểm font Việt và Hán không tofu, lề, tràn/cắt, chồng lớp, tương phản, icon và tương tác. Sửa rồi chụp lại đến khi sạch. Dùng `qa/screenshots.ps1` theo [hướng dẫn](../../docs/phat-trien.md#ảnh-chụp-giao-diện-trong-readme), cập nhật `docs/images/`, sửa README khi thêm hoặc đổi tên trang và khi commit đưa ảnh cùng thay đổi.

## Dữ liệu

Never delete `work/` folders, user outputs, or Group 1 debug JSON/logs (`asr.json`, `subtitles.json`, `translation.json`, `*-probe.json`, `mix-report.json`, `*.log`). Automatic cleanup (`cleanup::LOCKED = false` in `src/cleanup.rs`, re-enabled by Tuan on 2026-12-18) removes only Group 2A temporary intermediates (`original.wav`, `asr-input.wav`, `narration.pcm`, `env-*.pcm`, `mix-chunk-*`, `vo-chunk-*`, `mix-aac-*`, `mix-master-*`, `voice-*`, `vision-frames`, `*.tmp`) after a full-source job finishes, while Group 2B stems (`backing.wav`, `vocals.wav`) live in `%TEMP%\pha-ngu\stems\<job_id>\` and auto-regenerate from `job.source` if missing.
