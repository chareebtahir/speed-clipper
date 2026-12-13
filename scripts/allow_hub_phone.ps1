# Run elevated: open hub to phones on same Wi-Fi (fixes Public-network python block).
$ErrorActionPreference = "Stop"
$Port = 8765
$Rule = "Speed Clipper Hub $Port"

# Prefer Private Wi-Fi so phones on home LAN work
Get-NetConnectionProfile | Where-Object { $_.InterfaceAlias -match 'Wi-?Fi' } | ForEach-Object {
  try { Set-NetConnectionProfile -InterfaceIndex $_.InterfaceIndex -NetworkCategory Private } catch {}
}

# Remove/disable inbound Block rules that kill python on Public
Get-NetFirewallRule -DisplayName 'python.exe' -ErrorAction SilentlyContinue |
  Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Block' } |
  ForEach-Object { Disable-NetFirewallRule -Name $_.Name -ErrorAction SilentlyContinue }

# Allow TCP 8765 (any profile)
if (Get-NetFirewallRule -DisplayName $Rule -ErrorAction SilentlyContinue) {
  Set-NetFirewallRule -DisplayName $Rule -Enabled True -Action Allow -Profile Any -Direction Inbound
} else {
  New-NetFirewallRule -DisplayName $Rule -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Any | Out-Null
}

# Also allow the hub python binaries
$pythons = @(
  "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
  "D:\speed-clipper\.venv\Scripts\python.exe"
) | Where-Object { Test-Path $_ }

foreach ($exe in $pythons) {
  $name = "Speed Clipper allow " + [IO.Path]::GetFileName($exe) + " " + ($exe.GetHashCode())
  if (-not (Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $name -Direction Inbound -Program $exe -Action Allow -Profile Any | Out-Null
  } else {
    Set-NetFirewallRule -DisplayName $name -Enabled True -Action Allow -Profile Any
  }
}

Write-Host "OK: phone can use http://$((Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -match 'Wi-?Fi' -and $_.IPAddress -notlike '169.*' } | Select-Object -First 1 -ExpandProperty IPAddress)):$Port/"
Write-Host "Press Enter to close..."
[void][Console]::ReadLine()
