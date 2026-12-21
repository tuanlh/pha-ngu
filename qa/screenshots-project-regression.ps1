param([string]$Exe, [string]$Out, [switch]$VerifyOnly)

function Invoke-ProjectControl($Process, [string]$Name) {
    $control = Wait-Element $Process $Name 'Button' 12
    $control.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
}

function Set-ProjectTestName($Process, [string]$Name) {
    $inputField = Wait-Element $Process 'Tên Project' 'Edit' 12
    $null = [Win32]::SetForegroundWindow($Process.MainWindowHandle)
    Click-Element $inputField
    [System.Windows.Forms.Clipboard]::SetText($Name)
    [System.Windows.Forms.SendKeys]::SendWait('^a')
    [System.Windows.Forms.SendKeys]::SendWait('^v')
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
    Invoke-ProjectControl $process 'Cài đặt'
    $null = Wait-Element $process 'Thiết lập Project' 'Text'
    Set-ProjectTestName $process 'Tên chỉ có trong bản nháp'
    $null = Wait-Element $process 'Thay đổi chưa lưu' 'Text'
    if (!$VerifyOnly) { Save-Window $process (Join-Path $Out '14-cai-dat-project.png') }
    Invoke-ProjectControl $process 'Tập phim'
    $null = Wait-Element $process 'Các tập trong Project' 'Text'
    $null = Wait-Element $process $originalName 'Text'
    if (Find-Element (Get-Root $process) 'Tên chỉ có trong bản nháp' 'Text') { throw 'Tên nháp đã thay tên đang dùng' }

    Invoke-ProjectControl $process 'Cài đặt'
    $null = Wait-Element $process 'Thiết lập Project' 'Text'
    Set-ProjectTestName $process ' '
    $null = Wait-Element $process 'Tên Project không được để trống.' 'Text'
    $save = Wait-Element $process 'Lưu cài đặt Project' 'Button'
    if ($save.Current.IsEnabled) { throw 'Có thể lưu tên trống' }
    Invoke-ProjectControl $process 'Bỏ thay đổi'
    Set-ProjectTestName $process $savedName
    $null = Wait-Element $process 'Thay đổi chưa lưu' 'Text'
    Invoke-ProjectControl $process 'Lưu cài đặt Project'
    $null = Wait-Element $process 'Đã lưu cài đặt Project.' 'Text'
    Write-Output 'Bản nháp giữ riêng, chặn tên trống, bỏ thay đổi và lưu hợp lệ.'

    Invoke-ProjectControl $process 'Tập phim'
    $null = Wait-Element $process 'Các tập trong Project' 'Text'
    Invoke-ProjectControl $process 'Phát video đã xuất'
    $null = Wait-Element $process 'Tệp hoặc thư mục đã được di chuyển hoặc không còn tồn tại.' 'Text'
    if (!$VerifyOnly) { Save-Window $process (Join-Path $Out '15-tep-ket-qua-bi-thieu.png') }
    Write-Output 'UI Automation nhận tên nút Phát, lỗi tệp thiếu hiện trong Tập phim.'

    Invoke-ProjectControl $process 'Tệp'
    Invoke-ProjectControl $process 'Lịch sử'
    $null = Wait-Element $process 'Lịch sử thuyết minh' 'Text'
    Invoke-ProjectControl $process 'Tệp'
    Invoke-ProjectControl $process 'Lịch sử'
    Invoke-ProjectControl $process 'Quay lại'
    $null = Wait-Element $process 'Các tập trong Project' 'Text'
    Write-Output 'Mở lại Lịch sử vẫn quay về đúng Project.'

    Invoke-ProjectControl $process 'Thư viện'
    $null = Wait-Element $process 'Thư viện Project' 'Text'
    Invoke-ProjectControl $process 'Tùy chọn Project'
    Invoke-ProjectControl $process 'Xóa Project…'
    $null = Wait-Element $process 'Project còn 1 tập chưa hoàn tất.' 'Text'
    $null = Wait-Element $process 'không thể tiếp tục các tập này trong ứng dụng' 'Text'
    if (!$VerifyOnly) { Save-Window $process (Join-Path $Out '13-xoa-project.png') }
    Invoke-ProjectControl $process 'Hủy'
    $null = Wait-Element $process $savedName 'Button'
    Invoke-ProjectControl $process 'Tùy chọn Project'
    Invoke-ProjectControl $process 'Xóa Project…'
    $null = Wait-Element $process 'Project còn 1 tập chưa hoàn tất.' 'Text'
    Invoke-ProjectControl $process 'Xóa Project'
    $null = Wait-Element $process 'Đã xóa Project khỏi thư viện.' 'Text'
    if (Find-Element (Get-Root $process) $savedName 'Button') { throw 'Project vẫn còn trong thư viện' }
    & $python -I $seed check-project-regression $fixture $id $savedName
    if ($LASTEXITCODE -ne 0) { throw 'Mất bản ghi, Film Bible hoặc checkpoint' }
    Write-Output 'Cảnh báo tập tạm dừng, hủy xóa và giữ dữ liệu sau xóa đều đạt.'
} finally {
    if ($process -and -not $process.HasExited) { $null = $process.CloseMainWindow() }
    if ($clipboard) { [System.Windows.Forms.Clipboard]::SetDataObject($clipboard, $true) }
    $env:DUB_WORK_DIR = $oldWork
    Write-Output "Dữ liệu QA: $fixture"
}
