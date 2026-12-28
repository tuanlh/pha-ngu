# Re-captures the GUI screenshots used by README.md into docs/images/.
#
# Run it after every change to the UI (colours, wording, layout, a new page or dialog), then commit the new images.
# It drives the real release build against a private work directory, so nothing from your own history,
# paths or API key reaches the images. Each run retains its isolated QA workspace.
#
#   cargo build --release
#   powershell -ExecutionPolicy Bypass -File qa\screenshots.ps1 -Source "<a Chinese .mp4 with hard subtitles>"
#
# The run is real (about 3 minutes for the 75 s clip on the RTX GPU), so do not start another GPU job meanwhile.
# Do not touch the mouse or keyboard while it runs: it clicks through the window. Save as UTF-8 with BOM.
param(
    [Parameter(Mandatory = $true, ParameterSetName = 'Video')][string]$Source,
    [Parameter(Mandatory = $true, ParameterSetName = 'Demo')][switch]$Demo,
    [Parameter(Mandatory = $true, ParameterSetName = 'Agy')][switch]$AgyDemo,
    [Parameter(Mandatory = $true, ParameterSetName = 'Agy')][string]$AgyFixture,
    [Parameter(ParameterSetName = 'Agy')][string]$AgyRecoverySource,
    [string]$Start = '150',
    [string]$Duration = '75',
    [int]$ProcessStep = 4,
    [Parameter(ParameterSetName = 'Video')][switch]$PauseResume,
    [switch]$SkipRun,
    [string]$DemoRoot = 'C:\PhaNguDemo',
    [string]$Out,
    [string]$Exe,
    [string]$CloudSettingsDb
)
if (!$Out) { $Out = Join-Path $PSScriptRoot '..\docs\images' }
if (!$Exe) { $Exe = Join-Path $PSScriptRoot '../target/release/pha-ngu.exe' }
if (!$CloudSettingsDb) { $CloudSettingsDb = Join-Path $PSScriptRoot '..\work\pha-ngu.sqlite3' }
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'screenshots-lib.ps1')

$Out = [IO.Path]::GetFullPath($Out)
$Exe = [IO.Path]::GetFullPath($Exe)
if ($AgyDemo) {
    . (Join-Path $PSScriptRoot 'screenshots-agy.ps1') -Exe $Exe -Out $Out -Fixture $AgyFixture `
        -RecoverySource $AgyRecoverySource
    return
}
$previousWork = $env:DUB_WORK_DIR
$oldBin = $env:DUB_AGY_BIN
$oldFixture = $env:PHA_NGU_AGY_FIXTURE
$captureDir = Join-Path $DemoRoot ("capture-" + [guid]::NewGuid())
$env:DUB_WORK_DIR = Join-Path $captureDir 'work'
$demoClip = Join-Path $captureDir 'Phim/Phim mau - Tap 1.mp4'
$demoDb = Join-Path $env:DUB_WORK_DIR 'pha-ngu.sqlite3'
$python = Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'
if (!(Test-Path $python)) { $python = 'python' }
$process = $null
try {
    if ($Demo) {
        $null = New-Item -ItemType Directory -Force -Path $Out
        & $python -I (Join-Path $PSScriptRoot 'screenshots_seed.py') demo $env:DUB_WORK_DIR
        if ($LASTEXITCODE) { throw 'Không tạo được dữ liệu mẫu' }
        $env:DUB_QA_SCREENSHOT_SOURCE = Join-Path $captureDir 'Linh Hồ Tiên Duyên · 灵狐仙缘.mp4'
        $pages = [ordered]@{home='01-chon-phim'; ready='03-san-sang'; process='04-dang-xu-ly'; result='05-ket-qua'; history='06-lich-su'}
        $pages['voices'] = '02-giong-doc'
        $pages['revoice'] = '07-doi-giong'
        $pages['agy'] = '19-antigravity-agy'
        $pages['recovery'] = '20-antigravity-khoi-phuc'
        foreach ($view in $pages.Keys) {
            if ($view -in 'agy', 'recovery') {
                $env:PHA_NGU_AGY_FIXTURE = Join-Path $captureDir 'gui-agy-mode.txt'
                $env:DUB_AGY_BIN = Join-Path $captureDir 'fake-agy.cmd'
                $fake = Join-Path $PSScriptRoot 'screenshots-agy-fixture.py'
                Set-Content -LiteralPath $env:DUB_AGY_BIN -Encoding Ascii -Value ('@"{0}" -X utf8 "{1}" %*' -f $python, $fake)
                $state = if ($view -eq 'recovery') { 'session_expired' } else { 'ready' }
                Set-Content -LiteralPath $env:PHA_NGU_AGY_FIXTURE -Encoding Ascii -Value $state
            }
            $env:DUB_QA_SCREENSHOT_VIEW = $view
            $env:DUB_QA_SCREENSHOT_OUTPUT = Join-Path $captureDir ($pages[$view] + '.png')
            $process = Start-Process $Exe -WindowStyle Hidden -PassThru
            if (!$process.WaitForExit(30000) -or !(Test-Path $env:DUB_QA_SCREENSHOT_OUTPUT)) { throw "Không chụp được $view" }
            Copy-Item -LiteralPath $env:DUB_QA_SCREENSHOT_OUTPUT -Destination $Out
            Write-Output $env:DUB_QA_SCREENSHOT_OUTPUT
        }
        return
    }
    New-Item -ItemType Directory -Force (Split-Path $demoClip), $env:DUB_WORK_DIR, $Out | Out-Null
    & ffmpeg -loglevel error -ss $Start -t $Duration -i $Source -c:v libx264 -preset veryfast -crf 20 -c:a aac $demoClip
    if ($LASTEXITCODE -ne 0) { throw 'ffmpeg không cắt được đoạn mẫu' }

    if ($SkipRun) {
        $env:DUB_QA_SCREENSHOT_SOURCE = $demoClip
        $name = '03-san-sang.png'
        $env:DUB_QA_SCREENSHOT_OUTPUT = Join-Path $Out $name
        $process = Start-Process $Exe -WindowStyle Hidden -PassThru
        if (!$process.WaitForExit(60000) -or !(Test-Path $env:DUB_QA_SCREENSHOT_OUTPUT)) {
            throw "Không chụp được ảnh $name từ bộ đệm của ứng dụng"
        }
        Write-Output $env:DUB_QA_SCREENSHOT_OUTPUT
        return
    }

    & $python -I (Join-Path $PSScriptRoot 'screenshots_seed.py') cloud ([IO.Path]::GetFullPath($CloudSettingsDb)) $demoDb
    if ($LASTEXITCODE -ne 0) { throw 'Không chép được cấu hình dịch cloud' }
    $process = Start-Process $Exe -PassThru
    Click-Element (Wait-Element $process 'Chọn video' 'Button')
    Start-Sleep -Milliseconds 1200
    $previousClipboard = [System.Windows.Forms.Clipboard]::GetDataObject()
    try {
        [System.Windows.Forms.Clipboard]::SetText($demoClip)
        [System.Windows.Forms.SendKeys]::SendWait('^v')
        Start-Sleep -Milliseconds 250
        [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
    } finally {
        if ($previousClipboard) { [System.Windows.Forms.Clipboard]::SetDataObject($previousClipboard, $true) }
    }
    $null = Wait-Element $process 'Sẵn sàng thuyết minh' 'Text' 30
    Save-Window $process (Join-Path $Out '03-san-sang.png')
    Click-Element (Wait-Element $process 'Bắt đầu thuyết minh' 'Button')
    $null = Wait-Element $process 'Đang thuyết minh' 'Text'
    if ($PauseResume) {
        $null = Wait-Element $process 'Bước 2 trên 6' 'Text' 60
        Click-Element (Wait-Element $process 'Tạm dừng' 'Button')
        $null = Wait-Element $process 'Đã tạm dừng' 'Text' 45
        Click-Element (Wait-Element $process 'Quay lại' 'Button')
        $null = Wait-Element $process 'Chọn phim tiếng Trung' 'Text'
        Click-Element (Wait-Element $process 'Tiếp tục phiên trước' 'Button')
        $null = Wait-Element $process 'Đang thuyết minh' 'Text'
        Write-Output 'Tạm dừng và tiếp tục từ trang chọn video.'
    }
    $captured = $false
    $deadline = (Get-Date).AddMinutes(25)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep 2
        $root = Get-Root $process
        if (-not $root) { throw 'Cửa sổ Phá Ngữ đã đóng' }
        if (Find-Element $root 'Video đã sẵn sàng' 'Text') { break }
        if (Find-Element $root 'Cần xử lý lỗi' 'Text') { throw 'Lượt thuyết minh mẫu bị lỗi; xem màn hình để biết lý do' }
        if (Find-Element $root 'Cấu hình API dịch cloud' 'Text') { throw 'API dịch cloud trong DB mẫu chưa dùng được hoặc đã hết hạn mức' }
        $step = Find-Element $root 'Bước ' 'Text'
        $percent = Find-Element $root '% hoàn thành' 'Text'
        if ($step -and $percent -and -not $captured) {
            $number = [int](($step.Current.Name -replace '\D+', ' ').Trim().Split(' ')[0])
            $value = [int](($percent.Current.Name -replace '\D+', ' ').Trim().Split(' ')[0])
            if ($number -eq $ProcessStep -and $value -ge 35 -and $value -le 85) {
                Save-Window $process (Join-Path $Out '04-dang-xu-ly.png')
                $captured = $true
            }
        }
    }
    if (-not $captured) { Write-Warning "Không bắt được trang xử lý ở bước $ProcessStep; chụp tay hoặc đổi -ProcessStep." }
    $null = Wait-Element $process 'Video đã sẵn sàng' 'Text' 5
    Start-Sleep 3
    Save-Window $process (Join-Path $Out '05-ket-qua.png')

    # The voice dialog of a finished video (only the dialog opens; nothing is re-run).
    Click-Element (Wait-Element $process 'Đổi giọng đọc' 'Button')
    $null = Wait-Element $process 'Tạo lại với giọng này' 'Button'
    Start-Sleep 1
    Save-Window $process (Join-Path $Out '07-doi-giong.png')
    Click-Element (Wait-Element $process 'Hủy' 'Button')
    Start-Sleep 1

    & $python -I (Join-Path $PSScriptRoot 'screenshots_seed.py') history (Join-Path $env:DUB_WORK_DIR 'pha-ngu.sqlite3')
    if ($LASTEXITCODE -ne 0) { throw 'screenshots_seed.py lỗi' }
    Click-Element (Wait-Element $process 'Lịch sử' 'Button')
    $null = Wait-Element $process 'Lịch sử thuyết minh' 'Text'
    Start-Sleep 2
    Save-Window $process (Join-Path $Out '06-lich-su.png')
}
catch {
    if ($process -and -not $process.HasExited) { Save-Window $process (Join-Path $env:TEMP 'pha-ngu-screenshot-failure.png') }
    throw
}
finally {
    if ($process -and -not $process.HasExited) {
        $null = $process.CloseMainWindow()
        $null = $process.WaitForExit(15000)
    }
    if (!$Demo -and (Test-Path $demoDb)) {
        & $python -I (Join-Path $PSScriptRoot 'screenshots_seed.py') clear-cloud $demoDb
    }
    Remove-Item Env:DUB_QA_SCREENSHOT_SOURCE, Env:DUB_QA_SCREENSHOT_OUTPUT, Env:DUB_QA_SCREENSHOT_VIEW -ErrorAction SilentlyContinue
    if ($Demo) {
        $env:DUB_AGY_BIN = $oldBin
        $env:PHA_NGU_AGY_FIXTURE = $oldFixture
    }
    $env:DUB_WORK_DIR = $previousWork
    Write-Output "Dữ liệu QA: $captureDir"
}
