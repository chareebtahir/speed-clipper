# Start Studio auto-upload watcher (emoji+#Shorts titles, tags, 1-4 PM PKT schedule).
# Keep Chrome Profile 4 / zs signed into YouTube Studio.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { $Python = "python" }
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
  Where-Object {
    $_.CommandLine -and
    $_.CommandLine -match 'auto_upload_on_approve'
  } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

$env:PYTHONPATH = Join-Path $Root "src"
$env:PYTHONUNBUFFERED = "1"

$Out = Join-Path $LogDir "auto_upload_stdout.log"
$Err = Join-Path $LogDir "auto_upload_stderr.log"
$proc = Start-Process -FilePath $Python -ArgumentList @(
  "-u", (Join-Path $Root "scripts\auto_upload_on_approve.py"),
  "--poll", "20",
  "--idle", "90"
) -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
  -RedirectStandardOutput $Out -RedirectStandardError $Err

Write-Host "AUTO-UPLOAD PID $($proc.Id)"
Write-Host "Watches: output\approved -> Studio upload + schedule"
Write-Host "Needs: Chrome Profile 4 (zs) signed into studio.youtube.com"
Write-Host "Logs: $Err"
