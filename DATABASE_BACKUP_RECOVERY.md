# SOVEREIGN AI Workbench — Database Backup & Recovery Guide

## 1. Database Inventory

| Database | Owner | Accessing Component | Encryption | Backup Method | Recovery Method |
|---|---|---|---|---|---|
| `logs/auth.db` | `backend/auth.py` | Auth & RBAC | SQLCipher 4 when key set | Online snapshot + `.tar.gz.enc` | `restore.ps1` / `BackupManager` |
| `logs/audit.db` | `backend/audit_logger.py` | Audit Trail | SQLite / SQLCipher 4 migration | Online snapshot + `.tar.gz.enc` | `restore.ps1` / `BackupManager` |
| `logs/documents.db` | `backend/document_store.py` | Document Store | SQLite / SQLCipher 4 migration | Online snapshot + `.tar.gz.enc` | `restore.ps1` / `BackupManager` |
| `logs/report_approvals.db` | `backend/report/approval_manager.py` | Approval Workflow | SQLite / SQLCipher 4 migration | Online snapshot + `.tar.gz.enc` | `restore.ps1` / `BackupManager` |
| `logs/agents.db` | `backend/agent/state.py` | Agent Runs | SQLite / SQLCipher 4 migration | Online snapshot + `.tar.gz.enc` | `restore.ps1` / `BackupManager` |
| `logs/sovereign.db` | `backend/utils.py` | System Metadata | SQLite / SQLCipher 4 migration | Online snapshot + `.tar.gz.enc` | `restore.ps1` / `BackupManager` |
| `knowledge_base/chroma/chroma.sqlite3` | `chromadb` (3rd-party) | RAG Vector Store | Standard SQLite + OS ACLs | Online snapshot + `.tar.gz.enc` | `restore.ps1` or re-index `uploads/` |

## 2. Key Management

- **Priority 1**: `SOVEREIGN_DB_KEY` environment variable (URL-safe base64 256-bit key).
- **Priority 2**: `~/.sovereign/db.key` (created by `.\deploy\configure.ps1 -Action generate-key` with restricted ACLs).
- SQLCipher derives a 256-bit raw hex key (`PRAGMA key = "x'...'"`) via SHA-256 of the decoded key bytes. Keys are never logged.

## 3. Safe Migration of Existing Plaintext SQLite Databases

Existing plaintext databases continue working without disruption. To encrypt them in-place with SQLCipher 4:
```powershell
.\deploy\configure.ps1 -Action generate-key
.\deploy\backup.ps1 -Description "Pre-SQLCipher migration"
.\deploy\configure.ps1 -Action encrypt-dbs
```
Each migration checkpoints WAL, writes `<db>.pre_sqlcipher.bak`, exports via `sqlcipher_export`, verifies every table's row count, and atomically replaces the file.

## 4. Backup & Recovery Commands

```powershell
# Create verified encrypted backup
.\deploy\backup.ps1 -Description "Daily backup" -Verify

# Restore safely to staging (never overwrites live DBs)
.\deploy\restore.ps1 -BackupPath ".\logs\backups\backup_YYYYMMDD_HHMMSS.tar.gz.enc"

# Restore live (creates automatic pre_restore snapshot first)
.\deploy\restore.ps1 -BackupPath ".\logs\backups\backup_YYYYMMDD_HHMMSS.tar.gz.enc" -Live -Force
```
