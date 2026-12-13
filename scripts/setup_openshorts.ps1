# Setup OpenShorts (self-hosted OpusClip alternative) under vendor\openshorts
$ErrorActionPreference = "Stop"
$root = "D:\speed-clipper"
$dir = Join-Path $root "vendor\openshorts"

if (-not (Test-Path (Join-Path $dir "docker-compose.yml")) -and -not (Test-Path (Join-Path $dir "compose.yaml"))) {
  Write-Host "OpenShorts not found — cloning..."
  git clone --depth 1 https://github.com/mutonby/openshorts.git $dir
}

Set-Location $dir
if ((Test-Path .env.example) -and -not (Test-Path .env)) {
  Copy-Item .env.example .env
  Add-Content .env "`n# Local Ollama (Docker Desktop on Windows)`nLLM_BASE_URL=http://host.docker.internal:11434/v1`nLLM_MODEL=qwen2.5:7b`n"
}

$docker = Get-Command docker -ErrorAction SilentlyContinue
if (-not $docker) {
  Write-Host "Docker Desktop is required. Install it, start it, then re-run this script."
  Write-Host "  winget install Docker.DockerDesktop"
  exit 1
}

Write-Host "Building and starting OpenShorts (first build is large)..."
docker compose up --build -d
Write-Host ""
Write-Host "Dashboard: http://localhost:5175"
Write-Host "Add GEMINI_API_KEY in Settings (required for AI clip picking)."
Write-Host "Optional local LLM already pointed at Ollama qwen2.5:7b via .env"
