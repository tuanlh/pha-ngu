# Offline Rust and Python unit tests for Windows.
param([string]$Python = (Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe'))

$ErrorActionPreference = 'Stop'
$Python = (Resolve-Path -LiteralPath $Python).Path
Push-Location (Join-Path $PSScriptRoot '..')
try {
    cargo test --locked --all-targets
    if ($LASTEXITCODE -ne 0) { throw "Rust tests failed ($LASTEXITCODE)" }
    & $Python -X utf8 -B -m unittest discover -s qa -p test_telemetry.py
    if ($LASTEXITCODE -ne 0) { throw "QA telemetry tests failed ($LASTEXITCODE)" }
    & $Python -X utf8 -B -m unittest discover -s qa -p test_agy_timing_report.py
    if ($LASTEXITCODE -ne 0) { throw "AGY timing tests failed ($LASTEXITCODE)" }
    & $Python -X utf8 -B -m unittest discover -s backend
    if ($LASTEXITCODE -ne 0) { throw "Python tests failed ($LASTEXITCODE)" }
} finally {
    Pop-Location
}
