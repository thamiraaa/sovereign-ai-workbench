# SOVEREIGN AI Workbench — Security Architecture

## 1. Air-Gapped & Local-Only Execution

- **No Cloud AI APIs**: Zero imports or calls to OpenAI, Anthropic, Google Gemini, or AWS Bedrock.
- **Local Endpoint Enforcement**: `backend/config_validation.is_local_endpoint()` validates `config.ollama.base_url` before inference in `backend/model_router.py` and `backend/agent/orchestrator.py`. Non-local hosts are rejected.
- **Proxy & Telemetry Suppression**: `backend/configuration.py` sets `NO_PROXY=localhost,127.0.0.1,::1` so local Ollama traffic never routes through system HTTP proxies, and sets `ANONYMIZED_TELEMETRY=False` before ChromaDB initialization.

## 2. Authentication & RBAC

- **Password Hashing**: PBKDF2-HMAC-SHA256 with 100,000 iterations and per-user 32-byte cryptographic random salt (`secrets.token_bytes(32)`), verified with constant-time `secrets.compare_digest()`.
- **Sessions**: 32-byte URL-safe random tokens (`secrets.token_urlsafe(32)`), 8-hour expiration (`expires_at`), validated on every app load.
- **Backend Enforcement**:
  - `authorize_action()` checks user enabled state and role permissions and logs denials.
  - `ApprovalManager.approve_report()` / `reject_report()` enforce `Permission.APPROVE_REPORTS`.
  - `ReportManager.download_report()` blocks `pending`, `rejected`, or unregistered reports at the backend layer.
  - `delete_document_everywhere()` enforces `Permission.UPLOAD_DOCUMENTS`.

## 3. Data-at-Rest Protection

| Database | Owner / Component | Engine | Protection Strategy |
|---|---|---|---|
| `logs/auth.db` | `backend/auth.py` | SQLCipher 4 (`sqlcipher3.dbapi2`) | Page-level AES-256 + HMAC, WAL mode, encrypted backups |
| `logs/audit.db` | `backend/audit_logger.py` | SQLCipher 4 / SQLite | Parameterized SQL, WAL mode, SQLCipher migration supported |
| `logs/documents.db` | `backend/document_store.py` | SQLCipher 4 / SQLite | Parameterized SQL, WAL mode, SQLCipher migration supported |
| `logs/report_approvals.db` | `backend/report/approval_manager.py` | SQLCipher 4 / SQLite | Parameterized SQL, WAL mode, SQLCipher migration supported |
| `logs/agents.db` | `backend/agent/state.py` | SQLCipher 4 / SQLite | Parameterized SQL, WAL mode, SQLCipher migration supported |
| `logs/sovereign.db` | `backend/utils.py` | SQLCipher 4 / SQLite | Parameterized SQL, WAL mode, SQLCipher migration supported |
| `knowledge_base/chroma/chroma.sqlite3` | `chromadb` (third-party) | Standard SQLite | Protected via OS ACLs + encrypted backup archives (do not force SQLCipher on ChromaDB) |

## 4. Input, Path & Execution Sandboxing

- **Uploads**: Extension allowlist (`.pdf`, `.docx`, `.txt`, `.csv`, `.xlsx`, `.png`, `.jpg`, `.jpeg`), 50 MB size limit, Unicode normalization + filename sanitization, SHA-256 deduplication.
- **Path Traversal Guard**: `_safe_path()` in `backend/agent/tools.py` and `ReportManager.get_report_path()` resolve paths and verify containment inside approved directories.
- **AST Calculator Sandbox**: `_safe_eval()` parses pure arithmetic ASTs with strict node/function whitelisting; `eval`/`exec`/`__import__`/attribute calls are rejected.
- **No Secrets in Logs**: Audit logs and application logs never record passwords, session tokens, or encryption keys.
