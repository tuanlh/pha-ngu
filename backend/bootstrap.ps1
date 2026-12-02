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

if (!$env:DUB_LLAMA_SERVER) {
    $tag = 'b12810'
    $directory = Join-Path $root '.runtime\llama.cpp'
    $exe = Join-Path $directory 'llama-server.exe'
    $cudaDll = Join-Path $directory 'cublas64_13.dll'
    if (!(Test-Path -LiteralPath $exe -PathType Leaf) -or !(Test-Path -LiteralPath $cudaDll -PathType Leaf)) {
        $release = Invoke-RestMethod -Uri "https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/$tag"
        $archives = @("llama-$tag-bin-win-cuda-13.5-x64.zip", 'cudart-llama-bin-win-cuda-13.5-x64.zip')
        New-Item -ItemType Directory -Force -Path $directory | Out-Null
        foreach ($name in $archives) {
            $asset = $release.assets | Where-Object name -eq $name
            if (!$asset -or $asset.digest -notmatch '^sha256:[0-9a-f]{64}$') {
                throw "Missing official SHA-256 for $name."
            }
            $archive = Join-Path $directory $name
            try {
                Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $archive
                if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $asset.digest.Substring(7)) {
                    throw "Checksum mismatch for $name."
                }
                Expand-Archive -LiteralPath $archive -DestinationPath $directory -Force
            }
            finally {
                if (Test-Path -LiteralPath $archive -PathType Leaf) { Remove-Item -LiteralPath $archive }
            }
        }
    }
}

if (!$SkipModelDownloads) {
    & $python (Join-Path $PSScriptRoot 'prepare_models.py')
    if ($LASTEXITCODE -ne 0) { throw 'Model download failed. Bootstrap can be safely retried.' }
}
Write-Output 'CUDA workers are ready. Run cargo run from the project root.'
