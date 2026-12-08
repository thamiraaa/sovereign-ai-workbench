# SOVEREIGN AI - Database Recovery Script (Windows PowerShell 5.1+)
# Verifies backup integrity before restoring. Restores to staging by default.
# Pass -Live -Force to replace live databases (creates automatic pre-restore snapshot first).

param(
    [Parameter(Mandatory=$true)]
    [string]$BackupPath,
    [string]$RestoreDir = "",
    [switch]$Live = $false,
    [switch]$Force = $false
)

$ErrorActionPreference = "Stop"
$script:ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:ProjectRoot = Split-Path -Parent $script:ScriptDir

$venvPython = Join-Path $script:ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    $venvPython = "python"
}

Write-Host "SOVEREIGN AI - Database Restore" -ForegroundColor Cyan
Write-Host "================================" -ForegroundColor Cyan

if (-not (Test-Path $BackupPath)) {
    Write-Host "[ERROR] Backup file not found: $BackupPath" -ForegroundColor Red
    exit 1
}

$stagingDefault = Join-Path $script:ProjectRoot "logs\backups\restored_staging"
$targetDir = if ($RestoreDir) { $RestoreDir } else { $stagingDefault }

$env:SV_ROOT = $script:ProjectRoot
$env:SV_RST_BKP = (Resolve-Path $BackupPath).Path
$env:SV_RST_DIR = $targetDir
$env:SV_RST_LIVE = if ($Live.IsPresent) { "1" } else { "0" }
$env:SV_RST_FORCE = if ($Force.IsPresent) { "1" } else { "0" }

@'
import os, sys
from pathlib import Path
sys.path.insert(0, os.environ["SV_ROOT"])
from backend.db_backup import BackupManager

mgr = BackupManager()
bpath = Path(os.environ["SV_RST_BKP"])

valid, vmsg = mgr.verify_backup(bpath)
print("Verification:", vmsg)
if not valid:
    sys.exit(1)

force = os.environ.get("SV_RST_FORCE") == "1"
if os.environ.get("SV_RST_LIVE") == "1":
    ok, msg = mgr.restore_live(bpath, force=force)
else:
    ok, msg = mgr.restore_backup(bpath, Path(os.environ["SV_RST_DIR"]), force=force)

print(msg)
sys.exit(0 if ok else 1)
'@ | & $venvPython -

if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Restore failed." -ForegroundColor Red
    exit 1
}
Write-Host "[OK] Restore complete." -ForegroundColor Green
