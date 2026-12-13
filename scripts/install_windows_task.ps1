# Register a Windows Task Scheduler job to run the pipeline every N hours.
# Run in elevated PowerShell from the project root if needed.

param(
    [string]$TaskName = "SpeedClipperPipeline",
    [int]$EveryHours = 4
)

$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Script = Join-Path $Root "run_pipeline.py"
$Logs = Join-Path $Root "logs"

if (-not (Test-Path $Python)) {
    Write-Error "venv python not found at $Python — create the venv first."
    exit 1
}

New-Item -ItemType Directory -Force -Path $Logs | Out-Null

$Action = New-ScheduledTaskAction `
    -Execute $Python `
    -Argument "`"$Script`" --stages capture,clip,upload,learn --max-videos 1 --dry-run" `
    -WorkingDirectory $Root

$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) `
    -RepetitionInterval (New-TimeSpan -Hours $EveryHours) `
    -RepetitionDuration ([TimeSpan]::MaxValue)

$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Write-Host "Scheduled task '$TaskName' registered every $EveryHours hour(s)."
Write-Host "Edit the task in Task Scheduler to remove --dry-run after OAuth + review flow is ready."
