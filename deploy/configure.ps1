# SOVEREIGN AI - Configuration Script (Windows PowerShell 5.1+)
# Actions: validate | generate-key | setup-admin | encrypt-dbs

param(
    [ValidateSet("validate", "generate-key", "setup-admin", "encrypt-dbs")]
    [string]$Action = "validate",
    [switch]$Force = $false
)

$ErrorActionPreference = "Stop"
$script:ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:ProjectRoot = Split-Path -Parent $script:ScriptDir

$venvPython = Join-Path $script:ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    $venvPython = "python"
}

Write-Host "SOVEREIGN AI - Configuration ($Action)" -ForegroundColor Cyan
Write-Host "======================================" -ForegroundColor Cyan

switch ($Action) {
    "validate" {
        & $venvPython -c "import sys; sys.path.insert(0, r'$script:ProjectRoot'); from backend.config_validation import ConfigValidator; v = ConfigValidator(); ok, _ = v.validate_all(); v.print_report(); sys.exit(0 if ok else 1)"
        if ($LASTEXITCODE -ne 0) { exit 1 }
    }
    "generate-key" {
        & $venvPython -c "import sys; sys.path.insert(0, r'$script:ProjectRoot'); from backend.db_encryption import generate_new_key, save_key_to_file, get_encryption_key; existing = get_encryption_key(); print('Key already configured.' if (existing and not $($Force.IsPresent)) else f'Generated and saved key: {save_key_to_file(generate_new_key())}')"
        if ($LASTEXITCODE -ne 0) { exit 1 }
    }
    "setup-admin" {
        & $venvPython (Join-Path $script:ProjectRoot "setup_admin.py")
        if ($LASTEXITCODE -ne 0) { exit 1 }
    }
    "encrypt-dbs" {
        if (-not $Force) {
            Write-Host "WARNING: This will migrate existing plaintext application SQLite DBs to SQLCipher 4 (with pre-migration backups)." -ForegroundColor Yellow
            $confirm = Read-Host "Type YES to proceed"
            if ($confirm -ne "YES") {
                Write-Host "Aborted." -ForegroundColor Yellow
                exit 0
            }
        }
        & $venvPython -c "import sys; sys.path.insert(0, r'$script:ProjectRoot'); from backend.db_encryption import get_application_db_specs, is_plaintext_sqlite, migrate_to_sqlcipher; [print(s['name'], migrate_to_sqlcipher(s['path'])) for s in get_application_db_specs() if s['sqlcipher_compatible'] and s['path'].exists() and is_plaintext_sqlite(s['path'])]"
        if ($LASTEXITCODE -ne 0) { exit 1 }
    }
}

Write-Host "[OK] Action '$Action' completed." -ForegroundColor Green
