[CmdletBinding()]
param([string]$Build = 'debug')

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$root = Join-Path $repo ('work/watchdog-' + [guid]::NewGuid().ToString('N'))
$backend = Join-Path $root 'backend'
$runner = Join-Path $repo "target/$Build/qa.exe"
if (-not (Test-Path -LiteralPath $runner)) { throw "Build the qa binary: cargo build --bin qa" }
New-Item -ItemType Directory -Path $backend -Force | Out-Null

@"
import sys
import time
for _ in range(1320):
    print("log line without progress", file=sys.stderr, flush=True)
    time.sleep(0.1)
raise SystemExit(4)
"@ | Set-Content -Encoding utf8 (Join-Path $backend 'worker.py')
@{python=(Get-Command python).Source} | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $root 'local-runtime.json')

$inputVideo = Join-Path $root 'tiny.mp4'
ffmpeg -hide_banner -loglevel error -y -f lavfi -i color=black:s=320x180:r=30 -f lavfi -i sine=frequency=440 -t 2 -c:v libx264 -c:a aac $inputVideo
if ($LASTEXITCODE -ne 0) { throw 'Fixture generation failed' }

$priorRoot = $env:DUB_ROOT
$priorWork = $env:DUB_WORK_DIR
try {
    $env:DUB_ROOT = $root
    $env:DUB_WORK_DIR = Join-Path $root 'jobs'
    $PSNativeCommandUseErrorActionPreference = $false
    & $runner preview $inputVideo
    if ($LASTEXITCODE -eq 0) { throw 'Synthetic stage failure did not propagate' }
    $jobDirectory = Get-ChildItem -LiteralPath $env:DUB_WORK_DIR -Directory | Select-Object -First 1
    $health = Get-Content -LiteralPath (Join-Path $jobDirectory.FullName 'health.log')
    $checkpoint = $health | Select-String 'process stage=separate elapsed=12[0-2]s no_progress=12[0-2]s stale=true'
    if (-not $checkpoint) { throw 'Missing 120-second checkpoint while stderr remained active' }
    $job = Get-Content -Raw -LiteralPath (Join-Path $jobDirectory.FullName 'job.json') | ConvertFrom-Json
    if ($job.status -ne 'Failed' -or $job.stage -ne 'Separate') { throw 'Wrong durable failure state' }
    "Verified checkpoint and durable failure in $($jobDirectory.FullName)"
    $health
}
finally {
    $env:DUB_ROOT = $priorRoot
    $env:DUB_WORK_DIR = $priorWork
}
