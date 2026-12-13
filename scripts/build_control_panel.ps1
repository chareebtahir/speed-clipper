# Build SplitPeakAutopilot.exe (desktop control center) into the project folder.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Src = Join-Path $Root "control_panel"
$Build = Join-Path $Root "build\control_panel"

& $Python -m pip install --disable-pip-version-check -q pyinstaller | Out-Null
& $Python (Join-Path $Src "make_icon.py") | Out-Null

& $Python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name SplitPeakAutopilot `
  --icon (Join-Path $Src "app.ico") `
  --add-data "$(Join-Path $Src 'app.ico');." `
  --version-file (Join-Path $Src "version_info.txt") `
  --distpath (Join-Path $Build "dist") `
  --workpath (Join-Path $Build "work") `
  --specpath $Build `
  (Join-Path $Src "splitpeak_autopilot.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$Exe = Join-Path $Root "SplitPeakAutopilot.exe"
Copy-Item (Join-Path $Build "dist\SplitPeakAutopilot.exe") $Exe -Force
Write-Host "Built $Exe"
