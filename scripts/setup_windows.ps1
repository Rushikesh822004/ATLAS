<#
.SYNOPSIS
    Beginner-friendly Windows setup script for ATLAS.
.DESCRIPTION
    Checks Python, Node.js, and pnpm; creates Python virtual environment if missing;
    installs dependencies; initializes .env from .env.example; applies Alembic migrations;
    and seeds initial demo data cleanly without overwriting existing user data.
#>
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $RootDir

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " ATLAS - Windows Local Environment Setup" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# 1. Verify Python
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] Python 3.11+ was not found on PATH. Install Python from https://www.python.org/downloads/" -ForegroundColor Red
    exit 1
}
$pyVer = python --version
Write-Host "[OK] Found $pyVer" -ForegroundColor Green

# 2. Verify Node.js & pnpm
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] Node.js 18+ was not found on PATH. Install Node.js from https://nodejs.org/" -ForegroundColor Red
    exit 1
}
Write-Host "[OK] Found Node $(node --version)" -ForegroundColor Green

if (-not (Get-Command pnpm -ErrorAction SilentlyContinue)) {
    Write-Host "[INFO] pnpm not found; attempting install via npm install -g pnpm..." -ForegroundColor Yellow
    npm install -g pnpm
}
Write-Host "[OK] Found pnpm $(pnpm --version)" -ForegroundColor Green

# 3. Create / reuse Python venv
$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[INFO] Creating Python virtual environment at .venv..." -ForegroundColor Yellow
    python -m venv (Join-Path $RootDir ".venv")
    & $VenvPython -m pip install --upgrade pip
    & $VenvPython -m pip install -r (Join-Path $RootDir "backend\requirements.txt")
} else {
    Write-Host "[OK] Using existing virtual environment (.venv)" -ForegroundColor Green
}

# 4. Install frontend dependencies if node_modules missing
$NodeModules = Join-Path $RootDir "frontend\node_modules"
if (-not (Test-Path $NodeModules)) {
    Write-Host "[INFO] Installing frontend packages with pnpm..." -ForegroundColor Yellow
    Push-Location (Join-Path $RootDir "frontend")
    pnpm install
    Pop-Location
} else {
    Write-Host "[OK] Frontend node_modules already present" -ForegroundColor Green
}

# 5. Create .env from .env.example if missing
$EnvFile = Join-Path $RootDir ".env"
$EnvExample = Join-Path $RootDir ".env.example"
if (-not (Test-Path $EnvFile) -and (Test-Path $EnvExample)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "[INFO] Created .env from .env.example. Change secrets before any non-local deployment." -ForegroundColor Yellow
} else {
    Write-Host "[OK] .env already exists (preserved)" -ForegroundColor Green
}

# 6. Ensure data directory exists & run Alembic migrations
New-Item -ItemType Directory -Path (Join-Path $RootDir "data") -Force | Out-Null
Write-Host "[INFO] Running database migrations (alembic upgrade head)..." -ForegroundColor Yellow
Push-Location (Join-Path $RootDir "backend")
& $VenvPython -m alembic upgrade head
Pop-Location

# 7. Seed demo data safely if requested or if database is brand new
$DbFile = Join-Path $RootDir "data\atlas_persistent.db"
if (-not (Test-Path $DbFile) -or ((Get-Item $DbFile).Length -lt 32768)) {
    Write-Host "[INFO] Initializing demo users, topology, scenarios, and sample Passport..." -ForegroundColor Yellow
    $env:PYTHONPATH = Join-Path $RootDir "backend"
    & $VenvPython (Join-Path $RootDir "scripts\seed_demo_data.py")
} else {
    Write-Host "[OK] Existing database preserved at data\atlas_persistent.db" -ForegroundColor Green
}

Write-Host ""
Write-Host "Setup complete! Run .\start_atlas.bat or .\start_atlas.ps1 to start ATLAS." -ForegroundColor Green

