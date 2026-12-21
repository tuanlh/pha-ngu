# Helpers for qa/screenshots.ps1: drive the Pha Ngu window through UI Automation and capture it.
# Save as UTF-8 with BOM: the element names are Vietnamese.
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Drawing, System.Windows.Forms
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices;
public static class Win32 {
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr FindWindow(string cls, string title);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int w, int hgt, uint flags);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, int dx, int dy, uint data, UIntPtr extra);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr h, int attr, out RECT rect, int size);
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
}
'@
[Win32]::SetProcessDPIAware() | Out-Null
$script:AE = [Windows.Automation.AutomationElement]
$script:TS = [Windows.Automation.TreeScope]

function Get-Root([System.Diagnostics.Process]$Process) {
    $Process.Refresh()
    if ($Process.MainWindowHandle -eq 0) { return $null }
    $script:AE::FromHandle($Process.MainWindowHandle)
}

function Find-Element($Root, [string]$Text, [string]$Type = $null) {
    $all = $Root.FindAll($script:TS::Descendants, [Windows.Automation.Condition]::TrueCondition)
    foreach ($e in $all) {
        if ($Type -and $e.Current.ControlType.ProgrammaticName -ne "ControlType.$Type") { continue }
        if ($e.Current.Name -like "*$Text*") { return $e }
    }
    $null
}

function Wait-Element($Process, [string]$Text, [string]$Type = $null, [int]$Seconds = 30) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        $root = Get-Root $Process
        if ($root) {
            $e = Find-Element $root $Text $Type
            if ($e) { return $e }
        }
        Start-Sleep -Milliseconds 400
    }
    throw "Không thấy '$Text' sau $Seconds giây"
}

function Click-Element($Element) {
    $rect = $Element.Current.BoundingRectangle
    $x = [int]($rect.X + $rect.Width / 2); $y = [int]($rect.Y + $rect.Height / 2)
    [Win32]::SetCursorPos($x, $y) | Out-Null
    Start-Sleep -Milliseconds 120
    [Win32]::mouse_event(0x2, 0, 0, 0, [UIntPtr]::Zero)
    [Win32]::mouse_event(0x4, 0, 0, 0, [UIntPtr]::Zero)
}

function Scroll-Down([System.Diagnostics.Process]$Process, [int]$Notches = 10) {
    $r = New-Object Win32+RECT
    [Win32]::DwmGetWindowAttribute($Process.MainWindowHandle, 9, [ref]$r, 16) | Out-Null
    [Win32]::SetCursorPos([int](($r.Left + $r.Right) / 2), [int](($r.Top + $r.Bottom) / 2)) | Out-Null
    for ($i = 0; $i -lt $Notches; $i++) {
        [Win32]::mouse_event(0x800, 0, 0, [uint32]([uint32]::MaxValue - 119), [UIntPtr]::Zero)  # wheel by -120
        Start-Sleep -Milliseconds 80
    }
    Start-Sleep -Milliseconds 400
}

function Move-Away { [Win32]::SetCursorPos(5, 5) | Out-Null }

function Save-Window([System.Diagnostics.Process]$Process, [string]$Path) {
    $handle = $Process.MainWindowHandle
    [Win32]::SetWindowPos($handle, [IntPtr](-1), 0, 0, 0, 0, 0x13) | Out-Null
    try {
        [Win32]::SetForegroundWindow($handle) | Out-Null
        Move-Away
        Start-Sleep -Milliseconds 400
        $r = New-Object Win32+RECT
        [Win32]::DwmGetWindowAttribute($handle, 9, [ref]$r, 16) | Out-Null
        $r.Left += 1; $r.Right -= 1; $r.Bottom -= 1
        $w = $r.Right - $r.Left; $h = $r.Bottom - $r.Top
        $bitmap = New-Object System.Drawing.Bitmap $w, $h
        $g = [System.Drawing.Graphics]::FromImage($bitmap)
        try {
            $g.CopyFromScreen($r.Left, $r.Top, 0, 0, $bitmap.Size)
            $dir = Split-Path $Path
            if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force $dir | Out-Null }
            $bitmap.Save($Path, [System.Drawing.Imaging.ImageFormat]::Png)
        } finally {
            $g.Dispose()
            $bitmap.Dispose()
        }
    } finally {
        [Win32]::SetWindowPos($handle, [IntPtr](-2), 0, 0, 0, 0, 0x13) | Out-Null
    }
    "{0} ({1}x{2})" -f $Path, $w, $h
}
