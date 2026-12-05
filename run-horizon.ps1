$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $repoRoot

$uvCommand = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uvCommand) {
    throw "uv was not found on PATH. Install uv or add it to PATH before running Horizon."
}
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"
chcp 65001 > $null

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env. Fill your AI API key, then run this script again." -ForegroundColor Yellow
    exit 1
}

$envText = Get-Content ".env" -Raw
if ($envText -match "(?m)^DEEPSEEK_API_KEY=\s*$") {
    Write-Host "DEEPSEEK_API_KEY is empty in .env." -ForegroundColor Yellow
    Write-Host "Open .env, paste your key after DEEPSEEK_API_KEY=, then run again." -ForegroundColor Yellow
    exit 1
}

uv run horizon --hours 24

$digestDir = Join-Path $repoRoot "data\summaries"
New-Item -ItemType Directory -Force -Path $digestDir | Out-Null

$today = Get-Date -Format "yyyy-MM-dd"
$summaryDir = Join-Path $repoRoot "data\summaries"
$zhSummary = Join-Path $summaryDir "horizon-$today-zh.md"
$enSummary = Join-Path $summaryDir "horizon-$today-en.md"

if (Test-Path $zhSummary) {
    Copy-Item $zhSummary (Join-Path $digestDir "$today-AI行业财经日报-中文.md") -Force
    Copy-Item $zhSummary (Join-Path $digestDir "最新-AI行业财经日报-中文.md") -Force
}

if (Test-Path $enSummary) {
    Copy-Item $enSummary (Join-Path $digestDir "$today-AI行业财经日报-English.md") -Force
}

Write-Host "Daily AI finance digest copied to: $digestDir" -ForegroundColor Green
