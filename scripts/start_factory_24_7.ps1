# Start hub + 24/7 USA Shorts factory (no AI / no Ducky).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { $Python = "python" }
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

# Stop old factory / overnight / clip / download / auto-upload jobs (keep hub)
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
  Where-Object {
    $_.CommandLine -and
    $_.CommandLine -match 'auto_factory_24_7|overnight_batch|auto_download_creators|clip_one_url|auto_upload_on_approve' -and
    $_.CommandLine -notmatch 'hub_ui'
  } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

Start-Sleep -Seconds 2
# Second pass — kill any stragglers (venv stub + system python pairs)
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
  Where-Object {
    $_.CommandLine -and
    $_.CommandLine -match 'auto_factory_24_7|overnight_batch|auto_download_creators|clip_one_url|auto_upload_on_approve' -and
    $_.CommandLine -notmatch 'hub_ui'
  } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

Remove-Item (Join-Path $LogDir "factory24.lock") -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 1

# Ensure hub is up on LAN
$hubUp = $false
try {
  $null = Invoke-RestMethod 'http://127.0.0.1:8765/api/status' -TimeoutSec 2
  $hubUp = $true
} catch {}
if (-not $hubUp) {
  powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "scripts\open_hub.ps1") | Out-Null
}

$env:SPEEDCLIP_FAST_REFRAME = "1"
$env:SPEEDCLIP_FAST_LLM = "1"
$env:SPEEDCLIP_AUTO_APPROVE = "1"
$env:DRY_RUN = "true"
$env:PYTHONPATH = Join-Path $Root "src"
$env:PYTHONUNBUFFERED = "1"

$Out = Join-Path $LogDir "factory24_stdout.log"
$Err = Join-Path $LogDir "factory24_stderr.log"
$proc = Start-Process -FilePath $Python -ArgumentList @(
  "-u", (Join-Path $Root "scripts\auto_factory_24_7.py")
) -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
  -RedirectStandardOutput $Out -RedirectStandardError $Err

# Dual upload: each approved Short → YouTube schedule + TikTok, then delete local mp4
powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "scripts\start_dual_upload.ps1") | Out-Host

Write-Host "FACTORY 24/7 PID $($proc.Id)"
Write-Host "USA only: ishowspeed, mrbeast, kaicenat"
Write-Host "No AI (signals + Whisper tiny only)"
Write-Host "Dual upload: approved → YouTube schedule + TikTok, delete local after both"
Write-Host "Logs: $Err"
Write-Host "Hub:  http://127.0.0.1:8765/"
