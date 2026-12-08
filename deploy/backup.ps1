# SOVEREIGN AI - Database Backup (Windows PowerShell 5.1+)
# Creates WAL-safe, integrity-verified (and encrypted when key is set) database backups.

param(
    [string]$Description = "Scheduled/manual backup",
    [switch]$Verify = $true,
    [switch]$Cleanup = $false,
    [switch]$NoEncrypt = $false
)

$ErrorActionPreference = "Stop"
$script:ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:ProjectRoot = Split-Path -Parent $script:ScriptDir

$venvPython = Join-Path $script:ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    $venvPython = "python"
}

Write-Host "SOVEREIGN AI - Database Backup" -ForegroundColor Cyan
Write-Host "===============================" -ForegroundColor Cyan

$env:SV_ROOT = $script:ProjectRoot
$env:SV_BKP_DESC = $Description
$env:SV_BKP_VERIFY = if ($Verify.IsPresent) { "1" } else { "0" }
$env:SV_BKP_CLEANUP = if ($Cleanup.IsPresent) { "1" } else { "0" }
$env:SV_BKP_NOENC = if ($NoEncrypt.IsPresent) { "1" } else { "0" }

@'
import os, sys
sys.path.insert(0, os.environ["SV_ROOT"])
from backend.db_backup import BackupManager, default_backup_db_paths
from backend.db_encryption import get_encryption_key

mgr = BackupManager()
dbs = [p for p in default_backup_db_paths() if p.exists()]
if not dbs:
    print("No databases found to backup.")
    sys.exit(1)

use_enc = False if os.environ.get("SV_BKP_NOENC") == "1" else (get_encryption_key() is not None)
ok, msg, bpath = mgr.create_backup(dbs, description=os.environ.get("SV_BKP_DESC", ""), encrypt=use_enc)
print(msg)
if not ok or bpath is None:
    sys.exit(1)

if os.environ.get("SV_BKP_VERIFY") == "1":
    v_ok, v_msg = mgr.verify_backup(bpath)
    print("Verify:", v_msg)
    if not v_ok:
        sys.exit(1)

if os.environ.get("SV_BKP_CLEANUP") == "1":
    cnt, _ = mgr.cleanup_old_backups()
    print(f"Cleaned up {cnt} expired backup(s).")
'@ | & $venvPython -

if ($LASTEXITCODE -ne 0) {
    Write-Host "[ERROR] Backup failed." -ForegroundColor Red
    exit 1
}
Write-Host "[OK] Backup complete." -ForegroundColor Green
