# Open TikTok Studio upload in Chrome Profile 4 (areeb zs).
$ErrorActionPreference = "Stop"

$ProfileDirectory = "Profile 4"
$UploadUrl = "https://www.tiktok.com/tiktokstudio/upload"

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
    $UploadUrl
)

Write-Host "Opened TikTok Studio upload with Chrome profile '$ProfileDirectory'."
