param(
    [string]$Exe,
    [string]$Out,
    [string]$Fixture,
    [string]$RecoverySource,
    [string]$RecoveryProject
)

$oldWork = $env:DUB_WORK_DIR
$oldBin = $env:DUB_AGY_BIN
$oldMode = $env:PHA_NGU_AGY_FIXTURE
$report = [Collections.Generic.List[object]]::new()
$fixturePath = [IO.Path]::GetFullPath($Fixture)
$env:DUB_WORK_DIR = Join-Path $fixturePath 'gui-work'
$env:PHA_NGU_AGY_FIXTURE = Join-Path $fixturePath 'gui-agy-mode.txt'
$env:DUB_AGY_BIN = Join-Path $fixturePath 'fake-agy.cmd'
New-Item -ItemType Directory -Path $env:DUB_WORK_DIR -Force | Out-Null
$python = (Resolve-Path (Join-Path $PSScriptRoot '../.venv/Scripts/python.exe')).Path
$fake = Join-Path $PSScriptRoot 'screenshots-agy-fixture.py'
Set-Content -LiteralPath $env:DUB_AGY_BIN -Encoding Ascii -Value ('@"{0}" -X utf8 "{1}" %*' -f $python, $fake)
Set-Content -LiteralPath $env:PHA_NGU_AGY_FIXTURE -Encoding Ascii -Value 'ready'
$process = $null
$total = [Diagnostics.Stopwatch]::StartNew()
function Invoke-AgyControl($Element) {
    $invoke = $null
    if ($Element.TryGetCurrentPattern([Windows.Automation.InvokePattern]::Pattern, [ref]$invoke)) {
        $invoke.Invoke()
    } else {
        Click-Element $Element
    }
}
try {
    $process = Start-Process $Exe -PassThru
    Invoke-AgyControl (Wait-Element $process 'Tệp' 'Button' 20 -Exact)
    Invoke-AgyControl (Wait-Element $process 'Cấu hình Antigravity (agy)…' 'Button' 10 -Exact)
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $null = Wait-Element $process 'Sẵn sàng' 'Text' 15 -Exact
    $report.Add(@{ state = 'ready'; ms = $clock.ElapsedMilliseconds })
    Save-Window $process (Join-Path $Out '19-antigravity-agy.png')
    foreach ($case in @(
        @('login_required', 'Chưa đăng nhập', 'Đăng nhập'),
        @('session_expired', 'Phiên đăng nhập đã hết hạn', 'Đăng nhập lại'),
        @('quota_exhausted', 'Hết hạn mức', ''),
        @('model_error', 'Model gặp lỗi', '')
    )) {
        Set-Content -LiteralPath $env:PHA_NGU_AGY_FIXTURE -Encoding Ascii -Value $case[0]
        $clock.Restart()
        Invoke-AgyControl (Wait-Element $process 'Kiểm tra lại' 'Button' 10 -Exact)
        $null = Wait-Element $process $case[1] 'Text' 15 -Exact
        $report.Add(@{ state = $case[0]; ms = $clock.ElapsedMilliseconds })
        if ($case[2]) { $null = Wait-Element $process $case[2] 'Button' 5 -Exact }
        Save-Window $process (Join-Path $fixturePath ('gui-{0}.png' -f $case[0]))
        if ($case[2]) {
            $clock.Restart()
            Invoke-AgyControl (Wait-Element $process $case[2] 'Button' 5 -Exact)
            $null = Wait-Element $process 'Sẵn sàng' 'Text' 15 -Exact
            $report.Add(@{ state = ('fixed_' + $case[0]); ms = $clock.ElapsedMilliseconds })
        }
    }
    Set-Content -LiteralPath $env:PHA_NGU_AGY_FIXTURE -Encoding Ascii -Value 'slow'
    $clock.Restart()
    Invoke-AgyControl (Wait-Element $process 'Kiểm tra lại' 'Button' 10 -Exact)
    $cancel = Wait-Element $process 'Hủy thao tác' 'Button' 10 -Exact
    Save-Window $process (Join-Path $fixturePath 'gui-checking.png')
    Invoke-AgyControl $cancel
    $null = Wait-Element $process 'Đã hủy thao tác.' 'Text' 5
    $report.Add(@{ state = 'cancelled'; ms = $clock.ElapsedMilliseconds })
    Invoke-AgyControl (Wait-Element $process 'Giọng đọc' 'Button' 5 -Exact)
    $null = Wait-Element $process 'Hải Đăng' -Seconds 5 -Exact
    Save-Window $process (Join-Path $Out '02-giong-doc.png')
    $null = $process.CloseMainWindow()
    if (!$process.WaitForExit(10000)) { throw 'Không đóng được cửa sổ Cài đặt mẫu' }

    $env:DUB_AGY_BIN = Join-Path $fixturePath 'agy-missing.exe'
    $process = Start-Process $Exe -PassThru
    Invoke-AgyControl (Wait-Element $process 'Tệp' 'Button' 20 -Exact)
    $clock.Restart()
    Invoke-AgyControl (Wait-Element $process 'Cấu hình Antigravity (agy)…' 'Button' 10 -Exact)
    $null = Wait-Element $process 'Thiếu Antigravity CLI' 'Text' 15 -Exact
    $null = Wait-Element $process 'Cài Antigravity CLI' 'Button' 5 -Exact
    $report.Add(@{ state = 'missing_cli'; ms = $clock.ElapsedMilliseconds })
    Save-Window $process (Join-Path $fixturePath 'gui-missing-cli.png')
    $null = $process.CloseMainWindow()
    if (!$process.WaitForExit(10000)) { throw 'Không đóng được cửa sổ thử thiếu CLI' }

    if ($RecoverySource -and $RecoveryProject) {
        $env:DUB_WORK_DIR = Join-Path $fixturePath 'recovery-work'
        if (!(Test-Path (Join-Path $env:DUB_WORK_DIR 'pha-ngu.sqlite3'))) { throw 'Thiếu bản sao Project đã xác nhận' }
        $env:DUB_AGY_BIN = Join-Path $fixturePath 'fake-agy.cmd'
        Set-Content -LiteralPath $env:PHA_NGU_AGY_FIXTURE -Encoding Ascii -Value 'session_expired'
        $process = Start-Process $Exe -ArgumentList '--open-project',$RecoveryProject,'--tab','episodes' -PassThru
        Invoke-AgyControl (Wait-Element $process 'Chọn video' 'Button' 20)
        Start-Sleep -Milliseconds 1100
        $clipboard = [System.Windows.Forms.Clipboard]::GetDataObject()
        try {
            [System.Windows.Forms.Clipboard]::SetText([IO.Path]::GetFullPath($RecoverySource))
            [System.Windows.Forms.SendKeys]::SendWait('^v')
            Start-Sleep -Milliseconds 250
            [System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
        } finally {
            if ($clipboard) { [System.Windows.Forms.Clipboard]::SetDataObject($clipboard, $true) }
        }
        $null = Wait-Element $process 'Sẵn sàng thuyết minh' 'Text' 30
        $clock.Restart()
        Invoke-AgyControl (Wait-Element $process 'Bắt đầu thuyết minh' 'Button' 10)
        $null = Wait-Element $process 'Khôi phục kết nối Antigravity' 'Text' 15 -Exact
        $null = Wait-Element $process 'Đăng nhập lại' 'Button' 15 -Exact
        $report.Add(@{ state = 'recovery'; ms = $clock.ElapsedMilliseconds })
        Save-Window $process (Join-Path $Out '20-antigravity-khoi-phuc.png')

        Set-Content -LiteralPath $env:PHA_NGU_AGY_FIXTURE -Encoding Ascii -Value 'reauth_cancel'
        $clock.Restart()
        Invoke-AgyControl (Wait-Element $process 'Đăng nhập lại' 'Button' 5 -Exact)
        $cancel = Wait-Element $process 'Hủy thao tác' 'Button' 5 -Exact
        $deadline = (Get-Date).AddSeconds(5)
        while ((Get-Content -LiteralPath $env:PHA_NGU_AGY_FIXTURE -Raw).Trim() -ne 'login_required') {
            if ((Get-Date) -gt $deadline) { throw 'CLI giả chưa bắt đầu chờ đăng nhập' }
            Start-Sleep -Milliseconds 50
        }
        Invoke-AgyControl $cancel
        $null = Wait-Element $process 'Đã hủy thao tác.' 'Text' 5
        Invoke-AgyControl (Wait-Element $process 'Kiểm tra lại' 'Button' 5 -Exact)
        $null = Wait-Element $process 'Chưa đăng nhập' 'Text' 5 -Exact
        $report.Add(@{ state = 'cancelled_reauth_checked_signed_out'; ms = $clock.ElapsedMilliseconds })
    }
} finally {
    if ($process -and -not $process.HasExited) {
        $null = $process.CloseMainWindow()
        $null = $process.WaitForExit(10000)
    }
    $env:DUB_WORK_DIR = $oldWork
    $env:DUB_AGY_BIN = $oldBin
    $env:PHA_NGU_AGY_FIXTURE = $oldMode
    @{
        steps = $report
        total_ms = $total.ElapsedMilliseconds
        cpu = (Get-CimInstance Win32_Processor).Name
        ram_bytes = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory
        gpu = $(if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
            nvidia-smi --query-gpu=name,memory.total,memory.used,utilization.gpu --format=csv,noheader
        })
    } | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 (Join-Path $fixturePath 'gui-timing.json')
}
