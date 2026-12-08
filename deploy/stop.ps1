# SOVEREIGN AI - Stop Application (Windows PowerShell 5.1+)
# Safely stops running SOVEREIGN Streamlit processes and cleans PID file.

param(
    [int]$Port = 8501
)

$ErrorActionPreference = "Stop"
$script:ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:ProjectRoot = Split-Path -Parent $script:ScriptDir
$pidFile = Join-Path $script:ProjectRoot "logs\sovereign.pid"

Write-Host "SOVEREIGN AI - Safe Shutdown" -ForegroundColor Cyan
Write-Host "============================" -ForegroundColor Cyan

$stopped = $false

if (Test-Path $pidFile) {
    $rawPid = (Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1).Trim()
    if ($rawPid -match '^\d+$') {
        $proc = Get-Process -Id ([int]$rawPid) -ErrorAction SilentlyContinue
        if ($proc) {
            Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
            Write-Host "[OK] Stopped SOVEREIGN process PID $($proc.Id)." -ForegroundColor Green
            $stopped = $true
        }
    }
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}

# Also check for any python/streamlit listening on the configured port
try {
    $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        if ($c.OwningProcess -gt 0) {
            $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
            if ($p -and $p.ProcessName -match "python|streamlit") {
                Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
                Write-Host "[OK] Stopped listener on port $Port (PID $($p.Id))." -ForegroundColor Green
                $stopped = $true
            }
        }
    }
} catch {
    # Get-NetTCPConnection may not be available in restricted environments
}

if (-not $stopped) {
    Write-Host "No active SOVEREIGN process found on port $Port." -ForegroundColor Yellow
}
