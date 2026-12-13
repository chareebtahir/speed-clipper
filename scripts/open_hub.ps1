# Start the full Speed Clipper hub and open it in Chrome.
# Binds 0.0.0.0 so phones on the same Wi-Fi can open http://<PC-LAN-IP>:8765/
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$BindHost = "0.0.0.0"
$Port = 8765
$LocalUrl = "http://127.0.0.1:${Port}/"
$ProfileDirectory = "Profile 4"
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$OutLog = Join-Path $LogDir "hub_ui_stdout.log"
$ErrLog = Join-Path $LogDir "hub_ui_stderr.log"

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { $Python = "python" }

function Test-PortOpen([string]$H, [int]$P) {
  try {
    $c = New-Object System.Net.Sockets.TcpClient
    $iar = $c.BeginConnect($H, $P, $null, $null)
    $ok = $iar.AsyncWaitHandle.WaitOne(400)
    if ($ok -and $c.Connected) { $c.Close(); return $true }
    $c.Close()
  } catch {}
  return $false
}

function Get-LanIp {
  try {
    $ip = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
      Where-Object { $_.IPAddress -notlike '127.*' -and $_.InterfaceAlias -match 'Wi-?Fi|Ethernet|WLAN' } |
      Select-Object -First 1 -ExpandProperty IPAddress
    if ($ip) { return $ip }
  } catch {}
  return $null
}

# Allow phone access through Windows Firewall (best-effort; may need Admin)
try {
  $ruleName = "Speed Clipper Hub 8765"
  if (-not (Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Private -ErrorAction SilentlyContinue | Out-Null
  }
} catch {}

# Replace old review-only server if present
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -and $_.CommandLine -match 'review_ui\.py|hub_ui\.py' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Milliseconds 400

$proc = Start-Process -FilePath $Python -ArgumentList @(
  (Join-Path $Root "hub_ui.py"), "--host", $BindHost, "--port", "$Port"
) -WorkingDirectory $Root -RedirectStandardOutput $OutLog -RedirectStandardError $ErrLog -WindowStyle Hidden -PassThru

$deadline = (Get-Date).AddSeconds(25)
while (-not (Test-PortOpen "127.0.0.1" $Port)) {
  if ($proc.HasExited) {
    Get-Content $ErrLog -ErrorAction SilentlyContinue
    throw "Hub UI exited early. See $ErrLog"
  }
  if ((Get-Date) -gt $deadline) { throw "Hub did not start on $LocalUrl" }
  Start-Sleep -Milliseconds 250
}

$Chrome = @(
  "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
  "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
  "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($Chrome) {
  Start-Process -FilePath $Chrome -ArgumentList @("--new-window", "--profile-directory=$ProfileDirectory", $LocalUrl)
}
Start-Process $LocalUrl

$LanIp = Get-LanIp
Write-Host "HUB OPEN (this PC): $LocalUrl"
Write-Host "Review:             ${LocalUrl}review"
if ($LanIp) {
  Write-Host "PHONE (same Wi-Fi): http://${LanIp}:${Port}/"
} else {
  Write-Host "PHONE: use this PC's Wi-Fi IP, port ${Port}"
}
