# Build TikTokUploader.exe next to the speed-clipper folder.
# Run from anywhere:  powershell -File scripts\build_tiktok_uploader.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
python -m pip install pyinstaller pyyaml python-dotenv
python -m PyInstaller `
  --noconfirm `
  --clean `
  --windowed `
  --onefile `
  --name TikTokUploader `
  --paths scripts `
  --paths src `
  --hidden-import tiktok_ui_upload `
  --hidden-import watch_studio_upload `
  --hidden-import speedclip.config `
  --hidden-import yaml `
  --hidden-import dotenv `
  scripts\tiktok_fast_ui.py
Copy-Item -Force (Join-Path $root "dist\TikTokUploader.exe") (Join-Path $root "TikTokUploader.exe")
Write-Host "Built $root\TikTokUploader.exe"
