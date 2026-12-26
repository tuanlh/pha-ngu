<#
.SYNOPSIS
  Builds the thin Pha Ngu installer: PhaNgu-Setup-<version>.exe (about 150 MB), unsigned.

.DESCRIPTION
  1. cargo build --release (pha-ngu.exe, pha-ngu-setup.exe)
  2. stages target\stage: the two exes, Visual C++ runtime, backend\ (no tests or caches), assets\, LICENSE, THIRD_PARTY_NOTICES.md,
     bin\ffmpeg.exe, bin\ffprobe.exe, bin\uv.exe
  3. compiles release\setup.iss with Inno Setup (iscc) and prints the SHA-256 of the installer

  FFmpeg must be a GPL build with h264_nvenc and CUDA decoding (the gyan.dev "full" build qualifies).
#>
[CmdletBinding()]
param(
    [string]$FfmpegDir,
    [string]$Uv,
    [string]$Iscc,
    [string]$VcRuntimeDir,
    [switch]$SkipBuild,
    [switch]$StageOnly
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$version = ((Select-String -Path Cargo.toml -Pattern '^version\s*=\s*"([^"]+)"' | Select-Object -First 1).Matches.Groups[1].Value)
if (!$version) { throw 'Cannot read the version from Cargo.toml.' }

function Resolve-Tool([string]$Name, [string]$Given) {
    if ($Given) { return (Resolve-Path -LiteralPath $Given).Path }
    $command = Get-Command $Name -ErrorAction SilentlyContinue
    if (!$command) { throw "Cannot find $Name. Pass its path as a parameter." }
    $path = $command.Source
    # winget exposes tools through link shims; copy the real file.
    $item = Get-Item -LiteralPath $path
    if ($item.LinkType -and $item.Target) { return (Resolve-Path -LiteralPath ($item.Target | Select-Object -First 1)).Path }
    return $path
}

if (!$VcRuntimeDir) {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (Test-Path -LiteralPath $vswhere) {
        $vsRoot = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
        if ($vsRoot) {
            $redistRoot = Join-Path $vsRoot 'VC\Redist\MSVC'
            $VcRuntimeDir = Get-ChildItem -LiteralPath $redistRoot -Directory -ErrorAction SilentlyContinue |
                Where-Object Name -Match '^\d+(\.\d+){1,3}$' |
                Sort-Object { [version]$_.Name } -Descending |
                ForEach-Object { Get-ChildItem -Path (Join-Path $_.FullName 'x64\Microsoft.VC*.CRT') -Directory -ErrorAction SilentlyContinue } |
                Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'vcruntime140.dll') -PathType Leaf } |
                Select-Object -First 1 -ExpandProperty FullName
        }
    }
}
if (!$VcRuntimeDir -or !(Test-Path -LiteralPath (Join-Path $VcRuntimeDir 'vcruntime140.dll') -PathType Leaf)) {
    throw 'The x64 Visual C++ runtime is missing. Install the Visual Studio x64 C++ Redistributable component or pass -VcRuntimeDir pointing to its x64 Microsoft.VC*.CRT directory.'
}
$vcRuntime = Join-Path $VcRuntimeDir 'vcruntime140.dll'

if (!$SkipBuild) {
    # cargo reports progress on stderr; cmd keeps Windows PowerShell 5.1 from showing that as an error.
    cmd /c 'cargo build --locked --release --bin pha-ngu --bin pha-ngu-setup 2>&1'
    if ($LASTEXITCODE -ne 0) { throw 'cargo build failed.' }
}

$stage = Join-Path $root 'target\stage'
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force -Path $stage, "$stage\bin" | Out-Null
Copy-Item target\release\pha-ngu.exe, target\release\pha-ngu-setup.exe $stage
Copy-Item -LiteralPath $vcRuntime -Destination $stage
# Only tracked, unchanged runtime files belong in a release.
git diff --quiet HEAD -- backend assets
if ($LASTEXITCODE -ne 0) { throw 'Build from a clean Git checkout (backend/assets changed).' }
$inputs = git -c core.quotepath=false ls-files -- backend assets
if ($LASTEXITCODE -ne 0 -or !$inputs) { throw 'Cannot list tracked release files.' }
foreach ($file in $inputs) {
    if ($file -match '(^|/)(__pycache__/|test_[^/]+\.py$|bootstrap\.ps1$)') { continue }
    $dest = Join-Path $stage $file
    $null = New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest)
    Copy-Item -LiteralPath $file -Destination $dest
}
foreach ($file in 'backend/agy_autonomous.py','backend/autonomous_translate.py','backend/grid4.py','backend/grid4_templates/task.txt','backend/grid4_templates/rules.txt','backend/worker.py','assets/voices/catalog.json') {
    if (!(Test-Path -LiteralPath (Join-Path $stage $file) -PathType Leaf)) { throw "Missing tracked release file $file" }
}
Copy-Item LICENSE, THIRD_PARTY_NOTICES.md $stage

$ffmpeg = if ($FfmpegDir) { Join-Path $FfmpegDir 'ffmpeg.exe' } else { Resolve-Tool 'ffmpeg' '' }
$ffprobe = if ($FfmpegDir) { Join-Path $FfmpegDir 'ffprobe.exe' } else { Resolve-Tool 'ffprobe' '' }
$buildConf = & $ffmpeg -hide_banner -buildconf 2>&1 | Out-String
foreach ($needed in '--enable-nvenc', '--enable-gpl', '--enable-libass') {
    if ($buildConf -notmatch [regex]::Escape($needed)) { throw "FFmpeg build lacks $needed." }
}
Copy-Item $ffmpeg, $ffprobe "$stage\bin"
Copy-Item (Resolve-Tool 'uv' $Uv) "$stage\bin\uv.exe"

$size = (Get-ChildItem $stage -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
'{0:N0} MB staged in {1}' -f $size, $stage
if ($StageOnly) { return }

if (!$Iscc) {
    $candidates = @(
        (Get-Command iscc -ErrorAction SilentlyContinue).Source,
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
    ) | Where-Object { $_ -and (Test-Path $_) }
    $Iscc = $candidates | Select-Object -First 1
}
if (!$Iscc) { throw 'Inno Setup 6 not found. Install it (winget install JRSoftware.InnoSetup) or pass -Iscc.' }

$icon = Get-ChildItem target\release\build -Recurse -Filter pha-ngu.ico -ErrorAction SilentlyContinue | Select-Object -First 1
if ($icon) { Copy-Item $icon.FullName release\pha-ngu.ico -Force }
& $Iscc "/DVersion=$version" "/DStage=$stage" "/DOutDir=$root\target\installer" release\setup.iss
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup failed.' }

$installer = Join-Path $root "target\installer\PhaNgu-Setup-$version.exe"
$hash = (Get-FileHash $installer -Algorithm SHA256).Hash.ToLower()
"$hash  PhaNgu-Setup-$version.exe" | Set-Content -Encoding ascii "$installer.sha256"
'{0:N0} MB  {1}' -f ((Get-Item $installer).Length / 1MB), $installer
"SHA-256: $hash"
