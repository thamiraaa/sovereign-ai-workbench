# SOVEREIGN AI Workbench — Administrator Guide

## 1. Initial Provisioning

```powershell
cd "C:\Users\Thamira\OneDrive\Desktop\LLM\sovereign-ai-workbench"
.\deploy\configure.ps1 -Action generate-key
.\deploy\configure.ps1 -Action setup-admin
.\deploy\health_check.ps1
```

## 2. User Management (RBAC)

Administrators manage users in **System Settings → User Management**:
- **Create Users**: Assign `administrator`, `analyst`, or `reviewer` role. Passwords require at least 12 characters.
- **Enable / Disable Accounts**: Disabled accounts cannot authenticate or create sessions.
- **Update Roles / Reset Passwords**: All changes are recorded in `auth.db` (`auth_audit`).

## 3. Database Security & SQLCipher Migration

In **System Settings → Database Security & Backups** (or via PowerShell):
- Inspect encryption status across all 7 databases (`auth.db`, `audit.db`, `documents.db`, `report_approvals.db`, `agents.db`, `sovereign.db`, and third-party `chroma.sqlite3`).
- New databases created when an encryption key (`SOVEREIGN_DB_KEY` or `~/.sovereign/db.key`) is configured use **SQLCipher 4** automatically.
- Existing plaintext SQLite databases can be safely migrated to SQLCipher 4 using:
  ```powershell
  .\deploy\configure.ps1 -Action encrypt-dbs
  ```
  Migration checkpoints WAL journals, creates a `.pre_sqlcipher.bak` backup, runs `sqlcipher_export`, verifies row counts per table, and swaps atomically.

## 4. Backups, Verification & Recovery

```powershell
# Create verified (and encrypted if key is set) backup
.\deploy\backup.ps1 -Description "Daily backup" -Verify

# Cleanup backups older than 30 days
.\deploy\backup.ps1 -Cleanup

# Safe restore to staging directory
.\deploy\restore.ps1 -BackupPath ".\logs\backups\backup_YYYYMMDD_HHMMSS.tar.gz.enc"

# Live restore (creates automatic pre-restore safety backup first)
.\deploy\restore.ps1 -BackupPath ".\logs\backups\backup_YYYYMMDD_HHMMSS.tar.gz.enc" -Live -Force
```

## 5. Audit Monitoring

Navigate to **Audit Logs** to inspect operational events (`audit.db`) and authentication/authorization events (`auth.db`), filter by category/status, and export CSV reports to `outputs/audit_export.csv`.
