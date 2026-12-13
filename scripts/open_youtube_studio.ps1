# Open YouTube Studio in the Chrome profile named "areeb zs"
# (Local State profile.info_cache: name "zs", shortcut_name "Areeb (zs)" → folder Profile 4).
$ErrorActionPreference = "Stop"

$ProfileDirectory = "Profile 4"
$StudioUrl = "https://studio.youtube.com"

$ChromeCandidates = @(
    "${env:ProgramFiles}\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
)

$Chrome = $ChromeCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Chrome) {
    throw "chrome.exe not found"
}

Start-Process -FilePath $Chrome -ArgumentList @(
    "--profile-directory=$ProfileDirectory",
    $StudioUrl
)

Write-Host "Opened YouTube Studio with Chrome profile '$ProfileDirectory' (areeb zs)."
