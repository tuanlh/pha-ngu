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
    [Parameter(Mandatory = $true, ParameterSetName = 'Library')][switch]$LibraryDemo,
    [Parameter(Mandatory = $true, ParameterSetName = 'Library')][string]$LibrarySample,
    [Parameter(Mandatory = $true, ParameterSetName = 'Sync')][switch]$SyncDemo,
    [Parameter(Mandatory = $true, ParameterSetName = 'ProjectRegression')][switch]$ProjectRegression,
    [Parameter(Mandatory = $true, ParameterSetName = 'Workspace')][switch]$WorkspaceDemo,
    [Parameter(Mandatory = $true, ParameterSetName = 'Agy')][switch]$AgyDemo,
    [Parameter(Mandatory = $true, ParameterSetName = 'Agy')][string]$AgyFixture,
    [Parameter(ParameterSetName = 'Agy')][string]$AgyRecoverySource,
    [Parameter(ParameterSetName = 'Agy')][string]$AgyRecoveryProject,
    [Parameter(ParameterSetName = 'Sync')]
    [Parameter(ParameterSetName = 'ProjectRegression')][switch]$VerifyOnly,
    [string]$Start = '150',
    [string]$Duration = '75',
    [int]$ProcessStep = 4,
    [Parameter(ParameterSetName = 'Video')][switch]$PauseResume,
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
if ($AgyDemo) {
    . (Join-Path $PSScriptRoot 'screenshots-agy.ps1') -Exe $Exe -Out $Out -Fixture $AgyFixture `
        -RecoverySource $AgyRecoverySource -RecoveryProject $AgyRecoveryProject
    return
}
if ($ProjectRegression) {
    . (Join-Path $PSScriptRoot 'screenshots-project-regression.ps1') -Exe $Exe -Out $Out -VerifyOnly:$VerifyOnly
    return
}
if ($WorkspaceDemo) {
    $oldWork = $env:DUB_WORK_DIR
    $process = $null
    try {
        $fixture = Join-Path ([IO.Path]::GetTempPath()) ('pha-ngu-workspace-demo-' + [guid]::NewGuid())
        $env:DUB_WORK_DIR = $fixture
        New-Item -ItemType Directory -Force $fixture, $Out | Out-Null
        $qa = Join-Path (Split-Path $Exe) 'qa.exe'
        $created = & $qa project-create 'Linh Hồ Tiên Duyên · 灵狐仙缘' 'tien-hiep'
        if ($LASTEXITCODE -ne 0 -or $created -notmatch '^project_id=(proj-[0-9-]+)$') { throw 'Không tạo được Project workspace demo' }
        $projectId = $Matches[1]
        $python = Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'
        if (!(Test-Path $python)) { $python = 'python' }
        & $python -I (Join-Path $PSScriptRoot 'screenshots_seed.py') workspace-demo $fixture $projectId
        if ($LASTEXITCODE -ne 0) { throw 'Không tạo được dữ liệu workspace demo' }
        $process = Start-Process $Exe -ArgumentList '--open-project',$projectId,'--tab','characters' -PassThru
        $null = Wait-Element $process 'Lục Thanh Vân' 'Text' 15
        Start-Sleep -Milliseconds 600
        Save-Window $process (Join-Path $Out '16-nhan-vat.png')

        (Wait-Element $process 'Sơ đồ' 'Button' 10 -Exact).GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
        $null = Wait-Element $process 'Sơ đồ quan hệ' 'Text' 10
        Start-Sleep -Milliseconds 600
        Save-Window $process (Join-Path $Out '17-so-do-quan-he.png')

        (Wait-Element $process 'Bible' 'Button' 10 -Exact).GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
        $null = Wait-Element $process 'Tóm tắt tích lũy toàn phim' 'Text' 10
        Start-Sleep -Milliseconds 400
        Save-Window $process (Join-Path $Out '18-film-bible.png')
    } finally {
        if ($process -and -not $process.HasExited) { $null = $process.CloseMainWindow(); $null = $process.WaitForExit(10000) }
        $env:DUB_WORK_DIR = $oldWork
        Write-Output "Dữ liệu QA: $fixture"
    }
    return
}
if ($LibraryDemo) {
    $previousWork = $env:DUB_WORK_DIR
    $process = $null
    $previousClipboard = [System.Windows.Forms.Clipboard]::GetDataObject()
    $fixture = Join-Path ([IO.Path]::GetTempPath()) ("pha-ngu-library-" + [guid]::NewGuid())
    $env:DUB_WORK_DIR = Join-Path $fixture 'work'
    New-Item -ItemType Directory -Force $env:DUB_WORK_DIR, $Out | Out-Null
    $sample = Join-Path $fixture 'Tap 01 - Gap lai co nhan.mp4'
    Copy-Item -LiteralPath $LibrarySample -Destination $sample
    $projectNames = @('Chuyện xưa bên sông', 'Dưới bóng đèn lồng · 灯影', 'Trăng trên núi', 'Hẹn ngày trở lại')
    $profiles = @('tien-hiep', 'co-trang', 'xuyen-khong', 'auto')
    $qa = Join-Path (Split-Path $Exe) 'qa.exe'
    $python = Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'
    if (!(Test-Path $python)) { $python = 'python' }
    function Invoke-Native($Element) {
        $Element.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
    }
    function Select-NativeFile([string]$Title, [string]$Path) {
        $deadline = (Get-Date).AddSeconds(10)
        do {
            $dialogHandle = [Win32]::FindWindow('#32770', $Title)
            if ($dialogHandle -ne [IntPtr]::Zero) { break }
            Start-Sleep -Milliseconds 150
        } while ((Get-Date) -lt $deadline)
        if ($dialogHandle -eq [IntPtr]::Zero) { throw "Không tìm thấy hộp thoại: $Title" }
        [Win32]::SetForegroundWindow($dialogHandle) | Out-Null
        $dialog = [Windows.Automation.AutomationElement]::FromHandle($dialogHandle)
        $open = Find-Element $dialog 'Open' 'Button'
        $fieldName = New-Object Windows.Automation.PropertyCondition ([Windows.Automation.AutomationElement]::AutomationIdProperty, '1001')
        $field = $dialog.FindFirst([Windows.Automation.TreeScope]::Descendants, $fieldName)
        if ($field -and $open) {
            $field.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).SetValue($Path)
            Invoke-Native $open
        } else {
            [System.Windows.Forms.Clipboard]::SetText($Path)
            [System.Windows.Forms.SendKeys]::SendWait('%n')
            [System.Windows.Forms.SendKeys]::SendWait('^a')
            [System.Windows.Forms.SendKeys]::SendWait('^v')
            Start-Sleep -Milliseconds 250
            [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
        }
    }
    try {
        $projects = for ($i = 0; $i -lt $projectNames.Count; $i++) {
            $created = & $qa project-create $projectNames[$i] $profiles[$i]
            if ($LASTEXITCODE -ne 0 -or $created -notmatch '^project_id=(proj-[0-9-]+)$') { throw "Không tạo được Project mẫu $i" }
            $Matches[1]
        }
        & $python -I (Join-Path $PSScriptRoot 'screenshots_seed.py') library $env:DUB_WORK_DIR $sample @projects
        if ($LASTEXITCODE -ne 0) { throw 'Không tạo được thư viện mẫu' }
        $process = Start-Process $Exe -PassThru
        $card = Wait-Element $process $projectNames[0] 'Button'
        [Win32]::SetForegroundWindow($process.MainWindowHandle) | Out-Null
        Save-Window $process (Join-Path $Out '01-chon-phim.png')

        # At 125% display scale 1210 px is inside the two-column layout.
        [Win32]::SetWindowPos($process.MainWindowHandle, [IntPtr]::Zero, 35, 35, 1210, 910, 0x14) | Out-Null
        Save-Window $process (Join-Path $Out '12-thu-vien-hai-cot.png')
        [Win32]::SetWindowPos($process.MainWindowHandle, [IntPtr]::Zero, 20, 20, 1570, 1045, 0x14) | Out-Null
        Invoke-Native (Wait-Element $process 'Cài đặt' 'Button')
        $null = Wait-Element $process 'Nghe thử' 'Button'
        Save-Window $process (Join-Path $Out '02-giong-doc.png')
        Invoke-Native (Wait-Element $process 'Hủy' 'Button')

        $card = Wait-Element $process $projectNames[0] 'Button'
        Click-Element $card
        Start-Sleep -Milliseconds 550
        if (Find-Element (Get-Root $process) 'Chọn video' 'Button') { throw 'Nhấp đơn đã mở Project' }
        Click-Element $card
        Click-Element $card
        $null = Wait-Element $process 'Các tập trong Project' 'Text'
        Invoke-Native (Wait-Element $process 'Thư viện' 'Button')
        Click-Element (Wait-Element $process $projectNames[0] 'Button')
        Start-Sleep -Milliseconds 250
        [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
        $null = Wait-Element $process 'Các tập trong Project' 'Text'
        Write-Output 'Nhấp đơn chỉ nhận tiêu điểm. Nhấp đúp và Enter đều mở đúng Project.'

        Invoke-Native (Wait-Element $process 'Chọn video' 'Button')
        Select-NativeFile 'Chọn phim tiếng Trung' $sample
        $null = Wait-Element $process 'Sẵn sàng thuyết minh' 'Text'
        Save-Window $process (Join-Path $Out '03-san-sang.png')
        Save-Window $process (Join-Path $Out '10-phu-de-project.png')
        Invoke-Native (Wait-Element $process 'Chọn ảnh bìa' 'Button')
        Invoke-Native (Wait-Element $process 'Gợi ý khung hình' 'Button')
        $frame = Wait-Element $process 'Dùng khung' 'Button' 35
        Save-Window $process (Join-Path $Out '11-chon-anh-bia.png')
        Invoke-Native $frame
        $null = Wait-Element $process 'Đã lưu ảnh bìa' 'Text'
        Start-Sleep -Milliseconds 7500
        Invoke-Native (Wait-Element $process 'Chọn ảnh bìa' 'Button')
        Invoke-Native (Wait-Element $process 'Chọn JPG / PNG' 'Button')
        Select-NativeFile 'Chọn ảnh bìa Project' (Join-Path $fixture 'anh-bia.jpg')
        $null = Wait-Element $process 'Đã lưu ảnh bìa' 'Text'
        Write-Output 'Lấy khung từ tập và mở JPG bằng hộp thoại chọn tệp.'
        Start-Sleep -Milliseconds 7500

        [Win32]::SetForegroundWindow($process.MainWindowHandle) | Out-Null
        Click-Element (Wait-Element $process 'Kết quả' 'Button')
        $null = Wait-Element $process 'Video đã sẵn sàng' 'Text'
        Save-Window $process (Join-Path $Out '05-ket-qua.png')
        Invoke-Native (Wait-Element $process 'Đổi giọng đọc' 'Button')
        $null = Wait-Element $process 'Tạo lại với giọng này' 'Button'
        Save-Window $process (Join-Path $Out '07-doi-giong.png')
        Invoke-Native (Wait-Element $process 'Hủy' 'Button')
        Invoke-Native (Wait-Element $process 'Lịch sử' 'Button')
        $null = Wait-Element $process 'Lịch sử thuyết minh' 'Text'
        Save-Window $process (Join-Path $Out '06-lich-su.png')
        Invoke-Native (Wait-Element $process 'Quay lại' 'Button')
        Invoke-Native (Wait-Element $process 'Thư viện' 'Button')

        Invoke-Native (Wait-Element $process 'Tùy chọn Project' 'Button')
        Invoke-Native (Wait-Element $process 'Đổi tên' 'Button')
        $null = Wait-Element $process 'Đổi tên Project' 'Text'
        [Win32]::SetForegroundWindow($process.MainWindowHandle) | Out-Null
        [System.Windows.Forms.Clipboard]::SetText('Project đã đổi tên')
        [System.Windows.Forms.SendKeys]::SendWait('^a')
        [System.Windows.Forms.SendKeys]::SendWait('^v')
        Invoke-Native (Wait-Element $process 'Lưu tên' 'Button')
        $null = Wait-Element $process 'Project đã đổi tên' 'Button'
        $renamedId = $projects[-1]
        & $python -I (Join-Path $PSScriptRoot 'screenshots_seed.py') check-project $env:DUB_WORK_DIR $renamedId 'Project đã đổi tên' 0 0
        if ($LASTEXITCODE -ne 0) { throw 'Tên Project chưa được lưu' }
        Invoke-Native (Wait-Element $process 'Tùy chọn Project' 'Button')
        Invoke-Native (Wait-Element $process 'Xóa Project…' 'Button')
        $null = Wait-Element $process 'Xóa Project?' 'Text'
        Invoke-Native (Wait-Element $process 'Hủy' 'Button')
        $null = Wait-Element $process 'Project đã đổi tên' 'Button'
        Invoke-Native (Wait-Element $process 'Tùy chọn Project' 'Button')
        Invoke-Native (Wait-Element $process 'Xóa Project…' 'Button')
        Invoke-Native (Wait-Element $process 'Xóa Project' 'Button')
        $null = Wait-Element $process 'Đã xóa Project khỏi thư viện.' 'Text'
        if (Find-Element (Get-Root $process) 'Project đã đổi tên' 'Button') { throw 'Project vẫn còn trong thư viện' }
        & $python -I (Join-Path $PSScriptRoot 'screenshots_seed.py') check-project $env:DUB_WORK_DIR $renamedId 'Project đã đổi tên' 0 1
        if ($LASTEXITCODE -ne 0) { throw 'Xóa Project không giữ được dữ liệu mẫu' }
        Write-Output 'Đổi tên, hủy xóa và xác nhận xóa đã qua kiểm tra SQLite.'
        $null = $process.CloseMainWindow()
        if (!$process.WaitForExit(10000)) { throw 'Cửa sổ mẫu chưa đóng' }

        $env:DUB_QA_SCREENSHOT_SOURCE = $sample
        $env:DUB_QA_SCREENSHOT_OUTPUT = Join-Path $Out '04-dang-xu-ly.png'
        $env:DUB_QA_SCREENSHOT_VIEW = 'process'
        $process = Start-Process $Exe -ArgumentList '--open-project',$projects[0],'--tab','episodes' -PassThru
        if (!$process.WaitForExit(15000) -or !(Test-Path $env:DUB_QA_SCREENSHOT_OUTPUT)) {
            throw 'Không chụp được tiến độ mẫu'
        }
    } catch {
        if ($process -and -not $process.HasExited) { Save-Window $process (Join-Path $Out 'library-failure.png') }
        throw
    } finally {
        if ($process -and -not $process.HasExited) { $null = $process.CloseMainWindow() }
        if ($previousClipboard) { [System.Windows.Forms.Clipboard]::SetDataObject($previousClipboard, $true) }
        $env:DUB_WORK_DIR = $previousWork
        Remove-Item Env:DUB_QA_SCREENSHOT_SOURCE, Env:DUB_QA_SCREENSHOT_OUTPUT, Env:DUB_QA_SCREENSHOT_VIEW -ErrorAction SilentlyContinue
        Write-Output "Dữ liệu QA: $fixture"
    }
    return
}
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
$previousWork = $env:DUB_WORK_DIR
$demo = Join-Path $DemoRoot ("capture-" + [guid]::NewGuid())
$env:DUB_WORK_DIR = Join-Path $demo 'work'
$demoClip = Join-Path $demo 'Phim/Phim mau - Tap 1.mp4'
$demoDb = Join-Path $env:DUB_WORK_DIR 'pha-ngu.sqlite3'
$python = Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'
if (!(Test-Path $python)) { $python = 'python' }
$process = $null
try {
    New-Item -ItemType Directory -Force (Split-Path $demoClip), $env:DUB_WORK_DIR, $Out | Out-Null
    & ffmpeg -loglevel error -ss $Start -t $Duration -i $Source -c:v libx264 -preset veryfast -crf 20 -c:a aac $demoClip
    if ($LASTEXITCODE -ne 0) { throw 'ffmpeg không cắt được đoạn mẫu' }

    $qa = Join-Path (Split-Path $Exe) 'qa.exe'
    $created = & $qa project-create 'Chuyện xưa bên sông'
    if ($LASTEXITCODE -ne 0 -or $created -notmatch '^project_id=(proj-[0-9-]+)$') { throw 'Không tạo được Project mẫu' }
    $projectArgs = @('--open-project', $Matches[1], '--tab', 'episodes')
    if ($ProjectReady -or $SkipRun) {
        $env:DUB_QA_SCREENSHOT_SOURCE = $demoClip
        $name = if ($ProjectReady) { '10-phu-de-project.png' } else { '03-san-sang.png' }
        $env:DUB_QA_SCREENSHOT_OUTPUT = Join-Path $Out $name
        $process = Start-Process $Exe -ArgumentList $projectArgs -PassThru
        if (!$process.WaitForExit(60000) -or !(Test-Path $env:DUB_QA_SCREENSHOT_OUTPUT)) {
            throw "Không chụp được ảnh $name từ bộ đệm của ứng dụng"
        }
        Write-Output $env:DUB_QA_SCREENSHOT_OUTPUT
        return
    }

    & $python -I (Join-Path $PSScriptRoot 'screenshots_seed.py') cloud ([IO.Path]::GetFullPath($CloudSettingsDb)) $demoDb
    if ($LASTEXITCODE -ne 0) { throw 'Không chép được cấu hình dịch cloud' }
    $process = Start-Process $Exe -ArgumentList $projectArgs -PassThru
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
    $null = Wait-Element $process 'Thư viện' 'Button'
    if ($PauseResume) {
        $null = Wait-Element $process 'Bước 2 trên 6' 'Text' 60
        Click-Element (Wait-Element $process 'Tạm dừng' 'Button')
        $null = Wait-Element $process 'Đã tạm dừng' 'Text' 45
        Click-Element (Wait-Element $process 'Quay lại' 'Button')
        $null = Wait-Element $process 'Các tập trong Project' 'Text'
        Click-Element (Wait-Element $process 'Tiếp tục' 'Button')
        $null = Wait-Element $process 'Đang thuyết minh' 'Text'
        Write-Output 'Tạm dừng và tiếp tục từ danh sách tập trong Project.'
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
    if (Test-Path $demoDb) {
        & $python -I (Join-Path $PSScriptRoot 'screenshots_seed.py') clear-cloud $demoDb
    }
    Remove-Item Env:DUB_QA_SCREENSHOT_SOURCE, Env:DUB_QA_SCREENSHOT_OUTPUT -ErrorAction SilentlyContinue
    $env:DUB_WORK_DIR = $previousWork
    Write-Output "Dữ liệu QA: $demo"
}
