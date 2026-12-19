<#
.SYNOPSIS
    Starts ATLAS FastAPI backend (port 8080) and React Vite frontend (port 3000) on Windows.
#>
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RootDir

$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[INFO] .venv not found. Running scripts\setup_windows.ps1 first..." -ForegroundColor Yellow
    & (Join-Path $RootDir "scripts\setup_windows.ps1")
}

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " Starting ATLAS - Know the consequences before you change the cloud." -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# Start Backend API on Port 8080
$BackendProc = Start-Process -FilePath $VenvPython `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8080" `
    -WorkingDirectory (Join-Path $RootDir "backend") `
    -PassThru

# Wait briefly for backend health check
$BackendReady = $false
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Seconds 1
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:8080/api/v1/health" -UseBasicParsing -TimeoutSec 2
        if ($resp.StatusCode -eq 200) {
            $BackendReady = $true
            break
        }
    } catch { }
}

if (-not $BackendReady) {
    Write-Host "[WARN] Backend is still initializing on http://127.0.0.1:8080 (PID $($BackendProc.Id)). Check terminal logs if needed." -ForegroundColor Yellow
} else {
    Write-Host "[OK] Backend API running at http://127.0.0.1:8080 (API docs: /api/docs)" -ForegroundColor Green
}

# Start Frontend on Port 3000
$FrontendProc = Start-Process -FilePath "cmd.exe" `
    -ArgumentList "/c", "pnpm run dev" `
    -WorkingDirectory (Join-Path $RootDir "frontend") `
    -PassThru

Write-Host "[OK] Frontend starting at http://localhost:3000 (PID $($FrontendProc.Id))" -ForegroundColor Green
Write-Host ""
Write-Host " Open ATLAS in your browser: http://localhost:3000/welcome" -ForegroundColor Cyan
Write-Host " Demo Admin Login: admin@atlas.local / Admin12345!" -ForegroundColor Gray
Write-Host " Run .\stop_atlas.ps1 to stop both services cleanly." -ForegroundColor Gray

