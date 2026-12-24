# Run on a disposable Windows runner. Stop at the first-run prompt before model downloads.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$installer = @(Get-ChildItem (Join-Path $root 'target\installer') -Filter 'PhaNgu-Setup-*.exe')
if ($installer.Count -ne 1) { throw 'Expected exactly one installer in target/installer.' }
$recorded = ((Get-Content -LiteralPath ($installer[0].FullName + '.sha256') -Raw).Trim() -split '\s+')[0]
if ((Get-FileHash -LiteralPath $installer[0].FullName).Hash -ne $recorded) {
    throw 'Installer SHA-256 does not match its checksum file.'
}
Add-Type -Namespace PhaNguSmoke -Name NativeWindow -MemberDefinition @'
[DllImport("user32.dll", CharSet = CharSet.Unicode)]
public static extern int GetClassName(IntPtr window, System.Text.StringBuilder name, int capacity);
'@

$sandbox = Join-Path ([IO.Path]::GetTempPath()) ('pha-ngu-install-' + [guid]::NewGuid())
$installDir = Join-Path $sandbox 'application'
$profile = Join-Path $sandbox 'profile'
$null = New-Item -ItemType Directory -Path $profile -Force
$savedLocal = $env:LOCALAPPDATA
$savedPath = $env:PATH
$env:LOCALAPPDATA = $profile
$env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
$app = $null
$uninstaller = Join-Path $installDir 'unins000.exe'
$quiet = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NOCLOSEAPPLICATIONS'
try {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $installArgs = "$quiet /NOICONS /DIR=`"$installDir`" /LOG=`"$sandbox\install.log`""
    $setup = Start-Process -FilePath $installer[0].FullName -ArgumentList $installArgs -Wait -PassThru
    if ($setup.ExitCode -ne 0) { throw "Installer exited with code $($setup.ExitCode)." }
    "Installed in $($timer.ElapsedMilliseconds) ms."

    foreach ($name in 'pha-ngu.exe','pha-ngu-setup.exe','vcruntime140.dll','bin\ffmpeg.exe','bin\ffprobe.exe','bin\uv.exe','backend\agy_client.py') {
        if (!(Test-Path -LiteralPath (Join-Path $installDir $name) -PathType Leaf)) {
            throw "Missing installed file $name."
        }
    }
    $runtime = Join-Path $installDir 'vcruntime140.dll'
    $stagedRuntime = Join-Path $root 'target\stage\vcruntime140.dll'
    if ((Get-FileHash -LiteralPath $runtime).Hash -ne (Get-FileHash -LiteralPath $stagedRuntime).Hash) {
        throw 'Installed MSVC runtime differs from the staged DLL.'
    }

    $timer.Restart()
    $app = Start-Process -FilePath (Join-Path $installDir 'pha-ngu.exe') -WorkingDirectory $installDir -PassThru
    do {
        Start-Sleep -Milliseconds 150
        $app.Refresh()
        if ($app.HasExited) { throw "Phá Ngữ exited before the first-run prompt (code $($app.ExitCode))." }
    } until ($app.MainWindowTitle -eq 'Phá Ngữ' -or $timer.Elapsed.TotalSeconds -ge 20)
    if ($app.MainWindowTitle -ne 'Phá Ngữ') { throw 'The first-run prompt did not open.' }
    $className = [System.Text.StringBuilder]::new(64)
    $null = [PhaNguSmoke.NativeWindow]::GetClassName($app.MainWindowHandle, $className, $className.Capacity)
    if ($className.ToString() -ne '#32770') { throw 'Expected the native first-run dialog.' }
    $loadedRuntime = $app.Modules | Where-Object ModuleName -EQ 'vcruntime140.dll'
    if ($loadedRuntime.FileName -ne $runtime) { throw 'Phá Ngữ did not load the app-local MSVC runtime.' }
    "Opened first-run prompt and loaded packaged MSVC in $($timer.ElapsedMilliseconds) ms."
} finally {
    try {
        if ($app -and !$app.HasExited) {
            Stop-Process -Id $app.Id -Force
            $app.WaitForExit()
        }
        if (Test-Path -LiteralPath $uninstaller) {
            $timer.Restart()
            $remove = Start-Process -FilePath $uninstaller -ArgumentList "$quiet /LOG=`"$sandbox\uninstall.log`"" -Wait -PassThru
            if ($remove.ExitCode -ne 0 -or (Test-Path -LiteralPath (Join-Path $installDir 'pha-ngu.exe'))) {
                throw "Uninstall did not remove Phá Ngữ (code $($remove.ExitCode))."
            }
            "Uninstalled in $($timer.ElapsedMilliseconds) ms."
        }
    } finally {
        $env:PATH = $savedPath
        $env:LOCALAPPDATA = $savedLocal
    }
}
