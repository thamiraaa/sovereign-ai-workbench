# SOVEREIGN AI - Start Application (Windows PowerShell 5.1+)
# Validates configuration, detects Ollama & local models, and launches Streamlit.

param(
    [string]$Port = "8501",
    [switch]$NoValidation = $false,
    [switch]$Headless = $false,
    [switch]$Background = $false
)

$ErrorActionPreference = "Stop"
$script:ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:ProjectRoot = Split-Path -Parent $script:ScriptDir

Write-Host "SOVEREIGN AI - Startup" -ForegroundColor Cyan
Write-Host "======================" -ForegroundColor Cyan

$venvPython = Join-Path $script:ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "[ERROR] Virtual environment not found at $venvPython. Run .\deploy\install.ps1 first." -ForegroundColor Red
    exit 1
}

if (-not $NoValidation) {
    Write-Host "Step 1: Running Startup Validation..." -ForegroundColor Yellow
    & $venvPython -c "import sys; sys.path.insert(0, r'$script:ProjectRoot'); from backend.config_validation import ConfigValidator; v = ConfigValidator(); ok, res = v.validate_all(); [print('ERROR:', e) for e in res['errors']]; [print('WARN:', w) for w in res['warnings']]; sys.exit(0 if ok else 1)"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Configuration validation failed. Check Ollama or run .\deploy\configure.ps1" -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] Configuration validated." -ForegroundColor Green
}

$frontendPath = Join-Path $script:ProjectRoot "frontend\app.py"
$pidFile = Join-Path $script:ProjectRoot "logs\sovereign.pid"
$headlessVal = if ($Headless -or $Background) { "true" } else { "false" }

Write-Host ""
Write-Host "Step 2: Launching SOVEREIGN AI on http://localhost:$Port ..." -ForegroundColor Yellow

if ($Background) {
    $proc = Start-Process -FilePath $venvPython -ArgumentList @("-m", "streamlit", "run", $frontendPath, "--server.port=$Port", "--server.headless=$headlessVal") -WorkingDirectory $script:ProjectRoot -PassThru -WindowStyle Hidden
    $proc.Id | Out-File -FilePath $pidFile -Encoding ascii -Force
    Write-Host "[OK] Started in background (PID: $($proc.Id)). Stop with .\deploy\stop.ps1" -ForegroundColor Green
} else {
    $PID | Out-File -FilePath $pidFile -Encoding ascii -Force
    try {
        & $venvPython -m streamlit run $frontendPath --server.port=$Port --server.headless=$headlessVal
    } finally {
        if (Test-Path $pidFile) { Remove-Item $pidFile -Force -ErrorAction SilentlyContinue }
    }
}
