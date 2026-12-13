# Install / wire FFmpeg + Ollama for Speed Clipper.
# Run in PowerShell:
#   powershell -ExecutionPolicy Bypass -File D:\speed-clipper\scripts\setup_tools.ps1

$ErrorActionPreference = "Stop"
$Tools = Join-Path (Split-Path -Parent $PSScriptRoot) "tools"
New-Item -ItemType Directory -Force -Path $Tools | Out-Null

function Ensure-OnPath([string]$Dir) {
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if ($userPath -notlike "*$Dir*") {
        [Environment]::SetEnvironmentVariable("Path", "$userPath;$Dir", "User")
        $env:Path = "$env:Path;$Dir"
        Write-Host "Added to user PATH: $Dir"
    }
}

Write-Host "=== FFmpeg ==="
$ffmpegExe = Get-Command ffmpeg -ErrorAction SilentlyContinue
if ($ffmpegExe) {
    Write-Host "FFmpeg already available: $($ffmpegExe.Source)"
} else {
    $zip = Join-Path $Tools "ffmpeg-essentials.zip"
    $url = "https://github.com/GyanD/codexffmpeg/releases/download/8.0/ffmpeg-8.0-essentials_build.zip"
    if (-not (Test-Path $zip) -or (Get-Item $zip).Length -lt 10MB) {
        Write-Host "Downloading FFmpeg essentials..."
        curl.exe -L --retry 10 --retry-delay 3 -o $zip $url
    }
    $extract = Join-Path $Tools "ffmpeg"
    if (Test-Path $extract) { Remove-Item $extract -Recurse -Force }
    Expand-Archive -Path $zip -DestinationPath $extract -Force
    $bin = Get-ChildItem -Path $extract -Recurse -Filter ffmpeg.exe | Select-Object -First 1
    if (-not $bin) { throw "ffmpeg.exe not found after extract" }
    Ensure-OnPath $bin.Directory.FullName
    Write-Host "FFmpeg installed at $($bin.FullName)"
}

Write-Host "=== Ollama ==="
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($ollama) {
    Write-Host "Ollama already available: $($ollama.Source)"
} else {
    $setup = Join-Path $Tools "OllamaSetup.exe"
    $url = "https://ollama.com/download/OllamaSetup.exe"
    if (-not (Test-Path $setup) -or (Get-Item $setup).Length -lt 50MB) {
        Write-Host "Downloading Ollama installer (large file)..."
        Write-Host "If this is slow, open https://ollama.com/download in your browser instead,"
        Write-Host "install it, then re-run this script."
        curl.exe -L --retry 20 --retry-delay 5 -C - -o $setup $url
    }
    Write-Host "Launching Ollama installer (follow the GUI)..."
    Start-Process -FilePath $setup -Wait
}

Write-Host "=== Pull local model (llama3.1:8b) ==="
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($ollama) {
    ollama pull llama3.1:8b
} else {
    Write-Host "Ollama still not on PATH. Restart the terminal after install, then run:"
    Write-Host "  ollama pull llama3.1:8b"
}

Write-Host "Done. Open a NEW PowerShell window so PATH updates apply."
