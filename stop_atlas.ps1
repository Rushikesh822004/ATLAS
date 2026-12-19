<#
.SYNOPSIS
    Cleanly stops ATLAS local backend (port 8080) and frontend (port 3000) listeners.
#>
$Ports = @(8080, 3000)
foreach ($Port in $Ports) {
    $Conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($Conns) {
        $Pids = $Conns | Select-Object -ExpandProperty OwningProcess -Unique
        foreach ($TargetPid in $Pids) {
            if ($TargetPid -gt 0) {
                try {
                    Stop-Process -Id $TargetPid -Force -ErrorAction Stop
                    Write-Host "[OK] Stopped process PID $TargetPid listening on port $Port" -ForegroundColor Green
                } catch {
                    Write-Host "[WARN] Could not stop PID $TargetPid on port ${Port}: $_" -ForegroundColor Yellow
                }
            }
        }
    } else {
        Write-Host "[INFO] No active ATLAS listener on port $Port" -ForegroundColor Gray
    }
}

