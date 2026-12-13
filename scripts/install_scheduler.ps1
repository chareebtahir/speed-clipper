# Register a Windows Task Scheduler job to run Speed Clipper every 3 hours.
# Run from an elevated PowerShell if your policy requires it:
#   powershell -ExecutionPolicy Bypass -File D:\speed-clipper\scripts\install_scheduler.ps1

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$Pipeline = Join-Path $ProjectRoot "run_pipeline.py"
$TaskName = "SpeedClipperPipeline"

if (-not (Test-Path $Python)) {
    Write-Error "Venv python not found at $Python. Create the venv first."
    exit 1
}

$Action = New-ScheduledTaskAction `
    -Execute $Python `
    -Argument "`"$Pipeline`"" `
    -WorkingDirectory $ProjectRoot

$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddMinutes(5) `
    -RepetitionInterval (New-TimeSpan -Hours 3) `
    -RepetitionDuration ([TimeSpan]::MaxValue)

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Capture, clip, and upload IShowSpeed Shorts via Speed Clipper" `
    -Force | Out-Null

Write-Host "Scheduled task '$TaskName' registered to run every 3 hours."
Write-Host "Check with: Get-ScheduledTask -TaskName $TaskName"
Write-Host "Logs: $ProjectRoot\logs\pipeline.log"
Write-Host "Note: config.yaml currently has dry_run: true — set dry_run: false after YouTube OAuth is ready."
