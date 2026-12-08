# SOVEREIGN AI - Installation Script (Windows PowerShell 5.1+)
# Supports both online and offline (-Wheelhouse) installation.

param(
    [string]$PythonPath = "python",
    [string]$VenvDir = ".\.venv",
    [string]$Wheelhouse = "",
    [switch]$SkipDeps = $false
)

$ErrorActionPreference = "Stop"
$script:ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:ProjectRoot = Split-Path -Parent $script:ScriptDir

Write-Host "SOVEREIGN AI - Installation Script" -ForegroundColor Cyan
Write-Host "==================================" -ForegroundColor Cyan

# Step 1: Check Python
Write-Host ""
Write-Host "Step 1: Checking Python Installation..." -ForegroundColor Yellow
try {
    $pythonVersion = & $PythonPath --version 2>&1
    Write-Host "[OK] Found: $pythonVersion" -ForegroundColor Green
} catch {
    Write-Host "[ERROR] Python not found in PATH." -ForegroundColor Red
    exit 1
}

# Step 2: Create virtual environment
Write-Host ""
Write-Host "Step 2: Checking Virtual Environment..." -ForegroundColor Yellow
$resolvedVenv = if ([System.IO.Path]::IsPathRooted($VenvDir)) { $VenvDir } else { Join-Path $script:ProjectRoot $VenvDir }
if (Test-Path $resolvedVenv) {
    Write-Host "  Virtual environment already exists: $resolvedVenv" -ForegroundColor Gray
} else {
    & $PythonPath -m venv $resolvedVenv
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Failed to create virtual environment." -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] Created virtual environment: $resolvedVenv" -ForegroundColor Green
}

$venvPython = Join-Path $resolvedVenv "Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "[ERROR] venv python executable missing: $venvPython" -ForegroundColor Red
    exit 1
}

# Step 3: Create required directories
Write-Host ""
Write-Host "Step 3: Ensuring Required Directories..." -ForegroundColor Yellow
foreach ($dir in @("logs", "logs\backups", "uploads", "outputs", "outputs\reports", "knowledge_base", "models", "tools")) {
    $full = Join-Path $script:ProjectRoot $dir
    if (-not (Test-Path $full)) {
        New-Item -ItemType Directory -Path $full -Force | Out-Null
    }
}
Write-Host "[OK] Required directories verified." -ForegroundColor Green

# Step 4: Install Dependencies
if (-not $SkipDeps) {
    Write-Host ""
    Write-Host "Step 4: Installing Dependencies..." -ForegroundColor Yellow
    $requirementsFile = Join-Path $script:ProjectRoot "requirements.txt"
    if (-not (Test-Path $requirementsFile)) {
        Write-Host "[ERROR] requirements.txt not found." -ForegroundColor Red
        exit 1
    }

    $localWheelDir = $Wheelhouse
    if (-not $localWheelDir) {
        $defaultWheelDir = Join-Path $script:ProjectRoot "wheelhouse"
        if (Test-Path $defaultWheelDir) {
            $localWheelDir = $defaultWheelDir
        }
    }

    if ($localWheelDir) {
        Write-Host "  Installing OFFLINE from wheelhouse: $localWheelDir" -ForegroundColor Cyan
        & $venvPython -m pip install --no-index --find-links "$localWheelDir" -r "$requirementsFile"
    } else {
        Write-Host "  Installing from configured pip index (requirements.txt)..." -ForegroundColor Gray
        & $venvPython -m pip install -r "$requirementsFile"
    }

    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Dependency installation failed." -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] Dependencies installed." -ForegroundColor Green
} else {
    Write-Host ""
    Write-Host "Step 4: Skipping dependency installation (-SkipDeps)." -ForegroundColor Yellow
}

# Step 5: Verify core imports & SQLCipher
Write-Host ""
Write-Host "Step 5: Verifying Installed Packages..." -ForegroundColor Yellow
& $venvPython -c "import sqlite3, sqlcipher3, cryptography, streamlit, fastapi, chromadb, pandas, openpyxl, reportlab, docx, pymupdf; print('[OK] Core imports verified (including sqlcipher3)')"
if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Verification failed." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "==================================" -ForegroundColor Cyan
Write-Host "[OK] Installation Complete!" -ForegroundColor Green
Write-Host "Next: .\deploy\configure.ps1 -Action generate-key" -ForegroundColor Cyan
Write-Host "      .\deploy\configure.ps1 -Action setup-admin" -ForegroundColor Cyan
Write-Host "      .\deploy\start.ps1" -ForegroundColor Cyan
