# SOVEREIGN AI - Health Check (Windows PowerShell 5.1+)
# Reports Python environment, dependencies, SQLCipher/DB status, Ollama, models, OCR, and backups.

$ErrorActionPreference = "Stop"
$script:ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:ProjectRoot = Split-Path -Parent $script:ScriptDir

$venvPython = Join-Path $script:ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    $venvPython = "python"
}

Write-Host "SOVEREIGN AI - Health Check" -ForegroundColor Cyan
Write-Host "============================" -ForegroundColor Cyan

$env:SV_ROOT = $script:ProjectRoot

@'
import os, sys
sys.path.insert(0, os.environ["SV_ROOT"])
from backend.config_validation import ConfigValidator, get_hardware_summary
from backend.db_backup import BackupManager
from backend.db_encryption import get_application_db_specs, get_encryption_status

validator = ConfigValidator()
ok, results = validator.validate_all()
validator.print_report()

print("\nHardware Summary:")
for k, v in get_hardware_summary().items():
    print(f"  {k}: {v}")

print("\nDatabase Inventory:")
specs = get_application_db_specs()
enc = get_encryption_status([s["path"] for s in specs])
for s in specs:
    st = enc.get(str(s["path"]), {})
    print(f"  {s['name']:22s} | mode={st.get('mode', 'missing'):16s} | owner={s['owner']}")

bm = BackupManager()
b_list = bm.list_backups()
print(f"\nBackups: {len(b_list)} recorded")
if b_list:
    latest = b_list[-1]
    print(f"  Latest: {latest['name']} ({latest['created_at']})")

sys.exit(0 if ok else 1)
'@ | & $venvPython -

exit $LASTEXITCODE
