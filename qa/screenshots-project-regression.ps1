param([string]$Exe, [string]$Out, [switch]$VerifyOnly)

function Invoke-ProjectControl($Process, [string]$Name, [switch]$Exact) {
    $control = Wait-Element $Process $Name 'Button' 12 -Exact:$Exact
    $control.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
}

function Set-ProjectTestName($Process, [string]$Name) {
    $inputField = Wait-Element $Process 'Tên Project' 'Edit' 12 -Exact
    Set-EditText $Process $inputField $Name
}

$oldWork = $env:DUB_WORK_DIR
$process = $null
$clipboard = [System.Windows.Forms.Clipboard]::GetDataObject()
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('pha-ngu-project-regression-' + [guid]::NewGuid())
$env:DUB_WORK_DIR = $fixture
$python = Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'
if (!(Test-Path $python)) { $python = 'python' }
$seed = Join-Path $PSScriptRoot 'screenshots_seed.py'
$originalName = 'Chuyện xưa bên sông · 灯影'
$savedName = 'Chuyện xưa bên sông'
try {
    $created = & (Join-Path (Split-Path $Exe) 'qa.exe') project-create $originalName
    if ($LASTEXITCODE -ne 0 -or $created -notmatch '^project_id=(proj-[0-9-]+)$') { throw 'Không tạo được Project mẫu' }
    $id = $Matches[1]
    & $python -I $seed project-regression $fixture $id
    if ($LASTEXITCODE -ne 0) { throw 'Không tạo được tập mẫu' }

    $process = Start-Process $Exe -ArgumentList '--open-project',$id,'--tab','episodes' -PassThru
    $null = Wait-Element $process 'Các tập trong Project' 'Text'
    Invoke-ProjectControl $process 'Cài đặt' -Exact
    $null = Wait-Element $process 'Thiết lập Project' 'Text'
    Set-ProjectTestName $process 'Tên chỉ có trong bản nháp'
    $null = Wait-Element $process 'Thay đổi chưa lưu' 'Text'
    if (!$VerifyOnly) { Save-Window $process (Join-Path $Out '14-cai-dat-project.png') }
    Invoke-ProjectControl $process 'Tập phim' -Exact
    $null = Wait-Element $process 'Các tập trong Project' 'Text'
    $null = Wait-Element $process $originalName 'Text'
    if (Find-Element (Get-Root $process) 'Tên chỉ có trong bản nháp' 'Text') { throw 'Tên nháp đã thay tên đang dùng' }

    Invoke-ProjectControl $process 'Cài đặt' -Exact
    $null = Wait-Element $process 'Thiết lập Project' 'Text'
    Set-ProjectTestName $process ' '
    $null = Wait-Element $process 'Tên Project không được để trống.' 'Text'
    $save = Wait-Element $process 'Lưu cài đặt Project' 'Button' -Exact
    if ($save.Current.IsEnabled) { throw 'Có thể lưu tên trống' }
    Invoke-ProjectControl $process 'Bỏ thay đổi' -Exact
    Set-ProjectTestName $process $savedName
    $null = Wait-Element $process 'Thay đổi chưa lưu' 'Text'
    Invoke-ProjectControl $process 'Lưu cài đặt Project' -Exact
    $null = Wait-Element $process 'Đã lưu cài đặt Project.' 'Text'
    Write-Output 'Bản nháp giữ riêng, chặn tên trống, bỏ thay đổi và lưu hợp lệ.'

    # Verify Film Bible dirty draft is saved before creating a new Project via Tệp menu.
    Invoke-ProjectControl $process 'Bible' -Exact
    $null = Wait-Element $process 'Tóm tắt tích lũy toàn phim' 'Text'
    $bibleEdit = Wait-Element $process 'Tóm tắt tích lũy toàn phim' 'Edit' 12
    Set-EditText $process $bibleEdit 'Bản nháp Bible regression'
    $null = Wait-Element $process 'Lưu Bible' 'Button' 10 -Exact
    Invoke-ProjectControl $process 'Tệp' -Exact
    Invoke-ProjectControl $process 'Project mới…' -Exact
    $null = Wait-Element $process 'Tạo Project mới' $null 10
    $newNameEdit = Wait-Element $process 'Tên Project' 'Edit' 10 -Exact
    Set-EditText $process $newNameEdit 'Project tạo qua GUI'
    Invoke-ProjectControl $process 'Tạo & Mở' -Exact
    $null = Wait-Element $process 'Các tập trong Project' 'Text' 12
    $null = Wait-Element $process 'Project tạo qua GUI' 'Text' 12
    & $python -I -c "import json, sqlite3, sys; d=json.load(open(sys.argv[1]+'/projects/'+sys.argv[2]+'/bible.json', encoding='utf-8')); assert d['story_memory']['rolling_summary']=='Bản nháp Bible regression', d['story_memory']; c=sqlite3.connect(sys.argv[1]+'/pha-ngu.sqlite3'); names=[r[0] for r in c.execute('SELECT name FROM projects WHERE archived=0')]; assert 'Project tạo qua GUI' in names, names" $fixture $id
    if ($LASTEXITCODE -ne 0) { throw 'Bản nháp Film Bible bị mất hoặc không tạo được Project mới' }
    Write-Output 'Bản nháp Film Bible được lưu trước khi tạo Project mới.'

    # Search/filter in Hub and reopen original Project A by exact ID/name.
    Invoke-ProjectControl $process 'Thư viện' -Exact
    $null = Wait-Element $process 'Thư viện Project' 'Text'
    $searchEdit = Wait-Element $process '' 'Edit' 10
    Set-EditText $process $searchEdit 'Project tạo qua GUI'
    $null = Wait-Element $process 'Project tạo qua GUI' 'Button' 10 -Exact
    if (Find-Element (Get-Root $process) $savedName 'Button' -Exact) { throw 'Tìm kiếm chưa lọc Project' }
    Set-EditText $process $searchEdit ''
    $cardA = Wait-Element $process $savedName 'Button' 10 -Exact
    $cardA.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
    $null = Wait-Element $process 'Các tập trong Project' 'Text'
    $null = Wait-Element $process $savedName 'Text'
    Write-Output 'Tìm kiếm thư viện và mở lại đúng Project thành công.'

    Invoke-ProjectControl $process 'Tập phim' -Exact
    $null = Wait-Element $process 'Các tập trong Project' 'Text'
    Invoke-ProjectControl $process 'Phát video đã xuất' -Exact
    $null = Wait-Element $process 'Tệp hoặc thư mục đã được di chuyển hoặc không còn tồn tại.' 'Text'
    if (!$VerifyOnly) { Save-Window $process (Join-Path $Out '15-tep-ket-qua-bi-thieu.png') }
    Write-Output 'UI Automation nhận tên nút Phát, lỗi tệp thiếu hiện trong Tập phim.'

    Invoke-ProjectControl $process 'Tệp' -Exact
    Invoke-ProjectControl $process 'Lịch sử' -Exact
    $null = Wait-Element $process 'Lịch sử thuyết minh' 'Text'
    Invoke-ProjectControl $process 'Tệp' -Exact
    Invoke-ProjectControl $process 'Lịch sử' -Exact
    Invoke-ProjectControl $process 'Quay lại' -Exact
    $null = Wait-Element $process 'Các tập trong Project' 'Text'
    Write-Output 'Mở lại Lịch sử vẫn quay về đúng Project.'

    Invoke-ProjectControl $process 'Thư viện' -Exact
    $null = Wait-Element $process 'Thư viện Project' 'Text'
    $searchEdit = Wait-Element $process '' 'Edit' 10
    Set-EditText $process $searchEdit $savedName
    $null = Wait-Element $process $savedName 'Button' 10 -Exact
    Invoke-ProjectControl $process 'Tùy chọn Project'
    Invoke-ProjectControl $process 'Xóa Project…' -Exact
    $null = Wait-Element $process 'Project còn 1 tập chưa hoàn tất.' 'Text'
    $null = Wait-Element $process 'không thể tiếp tục các tập này trong ứng dụng' 'Text'
    if (!$VerifyOnly) { Save-Window $process (Join-Path $Out '13-xoa-project.png') }
    Invoke-ProjectControl $process 'Hủy' -Exact
    $null = Wait-Element $process $savedName 'Button' -Exact
    Invoke-ProjectControl $process 'Tùy chọn Project'
    Invoke-ProjectControl $process 'Xóa Project…' -Exact
    $null = Wait-Element $process 'Project còn 1 tập chưa hoàn tất.' 'Text'
    Invoke-ProjectControl $process 'Xóa Project' -Exact
    $null = Wait-Element $process 'Đã xóa Project khỏi thư viện.' 'Text'
    if (Find-Element (Get-Root $process) $savedName 'Button' -Exact) { throw 'Project vẫn còn trong thư viện' }
    & $python -I $seed check-project-regression $fixture $id $savedName
    if ($LASTEXITCODE -ne 0) { throw 'Mất bản ghi, Film Bible hoặc checkpoint' }
    Write-Output 'Cảnh báo tập tạm dừng, hủy xóa và giữ dữ liệu sau xóa đều đạt.'
    $null = $process.CloseMainWindow()
    $null = $process.WaitForExit(10000)

    # Opening an archived Project via --open-project must be rejected cleanly.
    $process = Start-Process $Exe -ArgumentList '--open-project',$id,'--tab','episodes' -PassThru
    $null = Wait-Element $process 'Project đã bị xóa khỏi thư viện.' 'Text' 12
    Write-Output 'Chặn mở lại Project đã xóa qua --open-project.'
    $null = $process.CloseMainWindow()
    $null = $process.WaitForExit(10000)

    # Legacy checkpoint-only fixture: opening twice creates no duplicates and offers Tiếp tục.
    $legacyFixture = Join-Path ([IO.Path]::GetTempPath()) ('pha-ngu-legacy-ui-' + [guid]::NewGuid())
    New-Item -ItemType Directory -Force (Join-Path $legacyFixture '500-1') | Out-Null
    $legacyJson = '{"id":"500-1","source":"Tap le.mp4","output":"Tap le - Thuyet minh.mp4","status":"Paused","stage":"Translate","progress":0.5,"checkpoint_at":1,"full_source":true,"source_length":1,"source_modified":1,"message":"Đã tạm dừng"}'
    [IO.File]::WriteAllText((Join-Path $legacyFixture '500-1/job.json'), $legacyJson, (New-Object Text.UTF8Encoding $false))
    $env:DUB_WORK_DIR = $legacyFixture
    for ($run = 1; $run -le 2; $run++) {
        $process = Start-Process $Exe -PassThru
        $legacyBtn = Wait-Element $process 'Phim lẻ (Lịch sử cũ)' 'Button' 12 -Exact
        $legacyBtn.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
        $null = Wait-Element $process 'Tap le.mp4' 'Text' 10
        $null = Wait-Element $process 'Tiếp tục' 'Button' 10 -Exact
        $null = $process.CloseMainWindow()
        $null = $process.WaitForExit(10000)
    }
    & $python -I -c "import sqlite3, sys; c=sqlite3.connect(sys.argv[1]+'/pha-ngu.sqlite3'); assert c.execute('SELECT COUNT(*) FROM projects WHERE id=?', ('legacy-standalone',)).fetchone()[0]==1; assert c.execute('SELECT COUNT(*) FROM jobs WHERE id=?', ('500-1',)).fetchone()[0]==1" $legacyFixture
    if ($LASTEXITCODE -ne 0) { throw 'Tạo trùng Project/job legacy khi mở lại app' }
    Write-Output 'Job lẻ checkpoint-only được ghép vào Project legacy không trùng lặp và có nút Tiếp tục.'
} finally {
    if ($process -and -not $process.HasExited) { $null = $process.CloseMainWindow() }
    if ($clipboard) { [System.Windows.Forms.Clipboard]::SetDataObject($clipboard, $true) }
    $env:DUB_WORK_DIR = $oldWork
    Write-Output "Dữ liệu QA: $fixture"
}
