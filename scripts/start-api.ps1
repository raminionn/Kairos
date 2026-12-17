# Starts the Kairos API (long to short) with the venv and, if installed, the NVIDIA GPU libraries.
# Run from anywhere:  .\scripts\start-api.ps1
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

& "$repo\.venv\Scripts\Activate.ps1"

$nvidia = "$repo\.venv\Lib\site-packages\nvidia"
foreach ($lib in "cublas", "cudnn") {
    if (Test-Path "$nvidia\$lib\bin") { $env:PATH = "$nvidia\$lib\bin;$env:PATH" }
}

uvicorn api.app:app --port 8000 --reload
