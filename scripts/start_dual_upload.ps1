# Start YouTube-only Studio uploader (schedules approved Shorts 1–4 PM PKT).
# Continues from output/schedule_state.json. TikTok is disabled.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { $Python = "python" }
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

# Stop old uploaders
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
  Where-Object {
    $_.CommandLine -and
    ($_.CommandLine -match 'auto_upload_on_approve\.py' -or $_.CommandLine -match 'dual_upload_on_approve\.py')
  } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

Start-Sleep -Seconds 1

# Open YouTube Studio only (Profile 4)
powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "scripts\open_youtube_studio.ps1") | Out-Host
Start-Sleep -Seconds 4

$env:PYTHONPATH = Join-Path $Root "src"
$env:PYTHONUNBUFFERED = "1"

$Out = Join-Path $LogDir "dual_upload_stdout.log"
$Err = Join-Path $LogDir "dual_upload_stderr.log"
$Args = @(
  "-u", (Join-Path $Root "scripts\dual_upload_on_approve.py"),
  "--poll", "20",
  "--idle", "90",
  "--platforms", "youtube"
)

$proc = Start-Process -FilePath $Python -ArgumentList $Args `
  -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
  -RedirectStandardOutput $Out -RedirectStandardError $Err

Write-Host "YOUTUBE-UPLOAD PID $($proc.Id)"
Write-Host "YouTube only — resume schedule_state.json"
Write-Host "Logs: $Out / $Err"
