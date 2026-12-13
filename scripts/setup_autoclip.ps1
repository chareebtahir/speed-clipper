# Setup AutoClip (local OpusClip-style tool) under vendor\autoclip
$ErrorActionPreference = "Stop"
$root = "D:\speed-clipper"
$dir = Join-Path $root "vendor\autoclip"
if (-not (Test-Path $dir)) {
  git clone --depth 1 https://github.com/artbyjazi/autoclip.git $dir
}
Set-Location $dir
$env:Path = [System.Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [System.Environment]::GetEnvironmentVariable('Path','User')

if (-not (Test-Path .\.venv\Scripts\python.exe)) {
  py -3.12 -m venv .venv
  .\.venv\Scripts\python.exe -m ensurepip --upgrade
}
& .\.venv\Scripts\python.exe -m pip install -U pip
& .\.venv\Scripts\python.exe -m pip install -e ".[dev]"

if (Get-Command npm -ErrorAction SilentlyContinue) {
  Push-Location frontend
  npm install
  npm run build
  Pop-Location
} else {
  Write-Warning "Node/npm missing — install Node LTS, then: cd frontend; npm install; npm run build"
}

Write-Host ""
Write-Host "Run doctor:"
& .\.venv\Scripts\autoclip.exe doctor
Write-Host "Start UI:  .\.venv\Scripts\autoclip.exe serve   →  http://localhost:8000"
Write-Host "Ollama model already available: qwen2.5:7b"
