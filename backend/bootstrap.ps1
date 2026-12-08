[CmdletBinding()]
param([switch]$SkipModelDownloads)

$ErrorActionPreference = 'Stop'
if (!(Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'Install uv and make it available on PATH before running bootstrap.'
}
$root = Split-Path -Parent $PSScriptRoot
$venv = Join-Path $root '.venv'
$python = Join-Path $venv 'Scripts\python.exe'
$requirements = Join-Path $PSScriptRoot 'requirements.txt'
$cudaRequirements = Join-Path $PSScriptRoot 'requirements-cuda.txt'

if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
    uv venv --python 3.12 $venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not prepare Python 3.12.' }
}

uv pip install --python $python --index 'https://download.pytorch.org/whl/cu128' `
    --requirements $cudaRequirements
if ($LASTEXITCODE -ne 0) { throw 'Could not install the PyTorch CUDA 12.8 runtime.' }
uv pip install --python $python --constraints $cudaRequirements --requirements $requirements
if ($LASTEXITCODE -ne 0) { throw 'Could not install the model worker packages.' }
& $python -c 'import torch; assert torch.cuda.is_available(), "NVIDIA CUDA unavailable"; print(torch.cuda.get_device_name())'
if ($LASTEXITCODE -ne 0) { throw 'PyTorch could not reach the NVIDIA GPU.' }

if (!$SkipModelDownloads) {
    & $python (Join-Path $PSScriptRoot 'prepare_models.py')
    if ($LASTEXITCODE -ne 0) { throw 'Model download failed. Bootstrap can be safely retried.' }
}
Write-Output 'CUDA workers are ready. Run cargo run from the project root.'
