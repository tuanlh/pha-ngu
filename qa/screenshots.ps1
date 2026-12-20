# Re-captures the GUI screenshots used by README.md into docs/images/.
#
# Run it after every change to the UI (colours, wording, layout, a new page or dialog), then commit the new images.
# It drives the real release build against a private work directory, so nothing from your own history,
# paths or API key reaches the images: the demo clip lives in `C:\PhaNguDemo\Phim` (the app shows real paths,
# so the folder must not sit under your user profile) and the history page is seeded with made-up entries
# (qa/screenshots_seed.py). The folder is deleted when the script ends.
#
#   cargo build --release
#   powershell -ExecutionPolicy Bypass -File qa\screenshots.ps1 -Source "<a Chinese .mp4 with hard subtitles>"
#
# The run is real (about 3 minutes for the 75 s clip on the RTX GPU), so do not start another GPU job meanwhile.
# Do not touch the mouse or keyboard while it runs: it clicks through the window. Save as UTF-8 with BOM.
param(
    [Parameter(Mandatory = $true, ParameterSetName = 'Video')][string]$Source,
    [Parameter(Mandatory = $true, ParameterSetName = 'Sync')][switch]$SyncDemo,
    [Parameter(ParameterSetName = 'Sync')][switch]$VerifyOnly,
    [string]$Start = '150',
    [string]$Duration = '75',
    [int]$ProcessStep = 4,
    [switch]$SkipRun,
    [Parameter(ParameterSetName = "Video")][switch]$ProjectReady,
    [string]$DemoRoot = 'C:\PhaNguDemo',
    [string]$Out = (Join-Path $PSScriptRoot '..\docs\images'),
    [string]$Exe = (Join-Path $PSScriptRoot '..\target\release\pha-ngu.exe'),
    [string]$CloudSettingsDb = (Join-Path $PSScriptRoot '..\work\pha-ngu.sqlite3')
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'screenshots-lib.ps1')

$Out = [IO.Path]::GetFullPath($Out)
$Exe = [IO.Path]::GetFullPath($Exe)
if ($SyncDemo) {
    # Offline fixture, independent of the GPU, API settings and the user's database.
    $oldWork = $env:DUB_WORK_DIR
    $process = $null
    try {
        $env:DUB_WORK_DIR = Join-Path ([IO.Path]::GetTempPath()) ("pha-ngu-sync-" + [guid]::NewGuid())
        $qa = Join-Path (Split-Path $Exe) 'qa.exe'
        $project = & $qa project-create 'Chuyện xưa bên sông'
        if ($LASTEXITCODE -ne 0 -or $project -notmatch '^project_id=(proj-[0-9-]+)$') { throw 'Project fixture failed' }
        $projectId = $Matches[1]
        $python = Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'
        & $python -I (Join-Path $PSScriptRoot 'screenshots_seed.py') sync $env:DUB_WORK_DIR $projectId
        if ($LASTEXITCODE -ne 0) { throw 'Sync fixture failed' }
        $process = Start-Process $Exe -WindowStyle Hidden -ArgumentList '--open-project',$projectId,'--tab','episodes' -PassThru
        $retry = Wait-Element $process 'Đồng bộ lại' $null 10
        if (-not $VerifyOnly) { Save-Window $process (Join-Path $Out '08-cho-dong-bo.png') }
        $invoke = $retry.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern)
        $invoke.Invoke()
        $null = Wait-Element $process 'Video thuyết minh đã sẵn sàng' $null 12
        if (-not $VerifyOnly) { Save-Window $process (Join-Path $Out '09-da-dong-bo.png') }
        $bible = Get-Content -Raw -Encoding utf8 (Join-Path $env:DUB_WORK_DIR "projects\$projectId\bible.json") | ConvertFrom-Json
        if ($bible.sync_receipts.Count -ne 1 -or $bible.story_memory.rolling_summary -ne 'Hai người bạn gặp lại nhau.') {
            throw 'Missing sync receipt or summary'
        }
    } finally {
        if ($process -and -not $process.HasExited) { $null = $process.CloseMainWindow() }
        $env:DUB_WORK_DIR = $oldWork
    }
    return
}
if ((Split-Path $DemoRoot -Leaf) -ne 'PhaNguDemo') { throw '-DemoRoot phải là thư mục tên PhaNguDemo vì script xóa cả thư mục này' }
$demo = $DemoRoot
Remove-Item -Recurse -Force $demo -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force (Join-Path $demo 'Phim') | Out-Null
$clip = Join-Path $demo 'Phim\Phim mau - Tap 1.mp4'
& ffmpeg -y -loglevel error -ss $Start -t $Duration -i $Source -c:v libx264 -preset veryfast -crf 20 -c:a aac $clip
if ($LASTEXITCODE -ne 0) { throw 'ffmpeg không cắt được đoạn mẫu' }

$env:DUB_WORK_DIR = Join-Path $demo 'work'
$python = Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { $python = 'python' }
New-Item -ItemType Directory -Force $env:DUB_WORK_DIR | Out-Null
& $python -I (Join-Path $PSScriptRoot 'screenshots_seed.py') cloud ([IO.Path]::GetFullPath($CloudSettingsDb)) (Join-Path $env:DUB_WORK_DIR 'pha-ngu.sqlite3')
if ($LASTEXITCODE -ne 0) { throw 'Không chép được cấu hình dịch cloud' }
$demoClip = $clip
$process = $null
try {
    if ($ProjectReady -or $SkipRun) {
        $argsForCapture = @()
        $file = '03-san-sang.png'
        if ($ProjectReady) {
            $qa = Join-Path (Split-Path $Exe) 'qa.exe'
            $created = & $qa project-create 'Chuyện xưa bên sông'
            if ($LASTEXITCODE -ne 0 -or $created -notmatch '^project_id=(proj-[0-9-]+)$') { throw 'Không tạo được Project mẫu' }
            $argsForCapture = @('--open-project', $Matches[1], '--tab', 'episodes')
            $file = '10-phu-de-project.png'
        }
        New-Item -ItemType Directory -Force $Out | Out-Null
        $env:DUB_QA_SCREENSHOT_SOURCE = $demoClip
        $env:DUB_QA_SCREENSHOT_OUTPUT = Join-Path $Out $file
        try {
            $startArgs = @{FilePath = $Exe; PassThru = $true}
            if ($argsForCapture.Count) { $startArgs.ArgumentList = $argsForCapture }
            $process = Start-Process @startArgs
            if (!$process.WaitForExit(60000) -or !(Test-Path $env:DUB_QA_SCREENSHOT_OUTPUT)) {
                throw "Không chụp được ảnh $file từ bộ đệm của ứng dụng"
            }
            Write-Output $env:DUB_QA_SCREENSHOT_OUTPUT
        }
        finally {
            Remove-Item Env:DUB_QA_SCREENSHOT_SOURCE, Env:DUB_QA_SCREENSHOT_OUTPUT -ErrorAction SilentlyContinue
        }
        return
    }

    $process = Start-Process $Exe -PassThru
    $null = Wait-Element $process 'Chọn phim tiếng Trung' 'Text' 60
    Start-Sleep 3
    Save-Window $process (Join-Path $Out '01-chon-phim.png')

    Click-Element (Wait-Element $process 'Giọng đọc:' 'Button')
    $null = Wait-Element $process 'Nghe thử' 'Button'
    Start-Sleep 1
    Save-Window $process (Join-Path $Out '02-giong-doc.png')
    Click-Element (Wait-Element $process 'Hủy' 'Button')
    Start-Sleep 1

    Click-Element (Wait-Element $process 'Chọn video' 'Button')
    Start-Sleep 2.5
    [System.Windows.Forms.SendKeys]::SendWait($demoClip)
    Start-Sleep 0.5
    [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
    $null = Wait-Element $process 'Sẵn sàng thuyết minh' 'Text' 30
    Start-Sleep 4
    Save-Window $process (Join-Path $Out '03-san-sang.png')

    Click-Element (Wait-Element $process 'Thuyết minh video' 'Button')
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
    Scroll-Down $process  # a long description pushes the buttons below the window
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
    if ($process -and -not $process.HasExited) { $process.Kill() }
    Start-Sleep 2
    Remove-Item -Recurse -Force $demo -ErrorAction SilentlyContinue  # also removes the copied API settings
}
