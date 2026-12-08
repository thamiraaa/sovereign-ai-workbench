"""
SOVEREIGN AI - Database Encryption & Connection Management

Provides real page-level database encryption at rest via SQLCipher 4
(sqlcipher3.dbapi2 / rotki-pysqlcipher3) for application-owned SQLite
databases, plus safe key management, WAL-mode configuration, encrypted
database migration, and Fernet-based encrypted archive support for backups.

Architecture notes:
- Application-owned SQLite databases (auth.db, audit.db, documents.db,
  report_approvals.db, agents.db, sovereign.db) connect through connect_db().
- Third-party vector store databases (ChromaDB's chroma.sqlite3) require
  standard SQLite compatibility and are NOT forced into SQLCipher; they are
  protected via filesystem ACLs and encrypted backup archives.
- Existing plaintext SQLite databases remain readable and writable without
  destructive auto-migration until an administrator explicitly runs
  migrate_to_sqlcipher() (which creates a verified backup first).
- No hardcoded keys. No secrets logged.
"""

from __future__ import annotations

import base64
import hashlib
import os
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Tuple

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from backend.configuration import config
from backend.utils import get_logger

_log = get_logger(__name__)

# Optional SQLCipher driver
try:
    from sqlcipher3 import dbapi2 as _sqlcipher  # type: ignore
    SQLCIPHER_AVAILABLE = True
    DB_INTEGRITY_ERRORS = (sqlite3.IntegrityError, _sqlcipher.IntegrityError)
    DB_OPERATIONAL_ERRORS = (sqlite3.OperationalError, _sqlcipher.OperationalError)
except ImportError:
    _sqlcipher = None
    SQLCIPHER_AVAILABLE = False
    DB_INTEGRITY_ERRORS = (sqlite3.IntegrityError,)
    DB_OPERATIONAL_ERRORS = (sqlite3.OperationalError,)

_SQLITE_MAGIC = b"SQLite format 3\x00"


# ── SQLCipher availability & helpers ──────────────────────────────────────────

def get_sqlcipher_version() -> Optional[str]:
    """Return the linked SQLCipher version string, or None if unavailable."""
    if not SQLCIPHER_AVAILABLE or _sqlcipher is None:
        return None
    try:
        conn = _sqlcipher.connect(":memory:")
        row = conn.execute("PRAGMA cipher_version").fetchone()
        conn.close()
        return str(row[0]) if row else "unknown"
    except Exception:
        return None


def _derive_sqlcipher_hex_key(key: bytes) -> str:
    """
    Derive a 256-bit (64-hex-char) SQLCipher raw key from a Fernet/raw key.
    Uses SHA-256 over the decoded key material so SQLCipher receives a
    fixed-length hex key (`PRAGMA key = "x'...'"`) without SQL quoting issues.
    """
    raw = key
    try:
        # Standard 44-byte URL-safe base64 Fernet key -> 32 raw bytes
        decoded = base64.urlsafe_b64decode(key)
        if len(decoded) >= 16:
            raw = decoded
    except Exception:
        pass
    return hashlib.sha256(raw).hexdigest()


# ── Key Management ────────────────────────────────────────────────────────────

def _derive_key_from_password(password: str, salt: bytes) -> bytes:
    """
    Derive a 32-byte encryption key from a password using PBKDF2-HMAC-SHA256.
    Returns URL-safe base64 key suitable for Fernet and SQLCipher derivation.
    """
    if len(salt) != 16:
        raise ValueError("Salt must be exactly 16 bytes")

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=100_000,
    )
    key_bytes = kdf.derive(password.encode("utf-8"))
    return base64.urlsafe_b64encode(key_bytes)


def get_encryption_key() -> Optional[bytes]:
    """
    Get encryption key from environment or key file.

    Priority:
    1. SOVEREIGN_DB_KEY env var (base64-encoded 32-byte Fernet key)
    2. ~/.sovereign/db.key file

    Returns:
        Key bytes, or None if not configured / invalid.
    """
    env_key = os.environ.get("SOVEREIGN_DB_KEY")
    if env_key:
        try:
            key = env_key.strip().encode("utf-8") if isinstance(env_key, str) else env_key
            Fernet(key)
            return key
        except (InvalidToken, ValueError, TypeError):
            _log.error("SOVEREIGN_DB_KEY is not a valid encryption key")
            return None

    key_file = Path.home() / ".sovereign" / "db.key"
    if key_file.exists():
        try:
            key = key_file.read_bytes().strip()
            Fernet(key)
            return key
        except (InvalidToken, ValueError, OSError) as exc:
            _log.error("Failed to load encryption key from %s: %s", key_file, exc)
            return None

    return None


def generate_new_key() -> bytes:
    """Generate a new 256-bit base64-encoded encryption key."""
    return Fernet.generate_key()


def save_key_to_file(key: bytes, file_path: Optional[Path] = None) -> Path:
    """Save encryption key to file with restricted permissions."""
    if file_path is None:
        file_path = Path.home() / ".sovereign" / "db.key"

    file_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(file_path, "wb") as f:
        f.write(key)

    try:
        os.chmod(file_path, 0o600)
    except Exception as exc:
        _log.warning("Could not set POSIX permissions on %s: %s", file_path, exc)

    # On Windows, also attempt icacls restriction to current user if possible
    if os.name == "nt":
        try:
            import subprocess
            username = os.environ.get("USERNAME")
            if username:
                subprocess.run(
                    ["icacls", str(file_path), "/inheritance:r", "/grant:r", f"{username}:(R,W)"],
                    capture_output=True,
                    timeout=5,
                    check=False,
                )
        except Exception:
            pass

    _log.info("Encryption key saved to %s", file_path)
    return file_path


# ── Database Format Detection ─────────────────────────────────────────────────

def is_plaintext_sqlite(db_path: Path) -> bool:
    """Return True if db_path exists and starts with the standard SQLite header."""
    if not db_path.exists() or db_path.stat().st_size < 16:
        return False
    try:
        with open(db_path, "rb") as f:
            return f.read(16) == _SQLITE_MAGIC
    except OSError:
        return False


def is_fernet_encrypted(db_path: Path) -> bool:
    """Return True if db_path is a standalone Fernet-encrypted blob."""
    if not db_path.exists() or db_path.stat().st_size < 16:
        return False
    try:
        with open(db_path, "rb") as f:
            header = f.read(16)
        return header.startswith(b"gAAAAAA")
    except OSError:
        return False


def is_sqlcipher_encrypted(db_path: Path) -> bool:
    """
    Return True if db_path exists, is non-empty, and is neither plaintext SQLite
    nor a raw Fernet blob (i.e. SQLCipher encrypted pages).
    """
    if not db_path.exists() or db_path.stat().st_size < 16:
        return False
    return not is_plaintext_sqlite(db_path) and not is_fernet_encrypted(db_path)


def is_encrypted(db_path: Path) -> bool:
    """
    Check whether a database file is encrypted on disk (SQLCipher or Fernet).
    Returns False if missing or plaintext SQLite.
    """
    if not db_path.exists() or db_path.stat().st_size == 0:
        return False
    return not is_plaintext_sqlite(db_path)


# ── Unified Live Connection Factory ───────────────────────────────────────────

def connect_db(
    db_path: Path,
    key: Optional[bytes] = None,
    row_factory: Any = sqlite3.Row,
    enable_wal: bool = True,
) -> Any:
    """
    Open a live connection to an application-owned SQLite/SQLCipher database.

    Behavior:
    1. Existing plaintext SQLite DB (`SQLite format 3`) -> opens with standard
       sqlite3 so existing data is never overwritten or corrupted.
    2. Existing SQLCipher-encrypted DB -> requires SQLCipher + valid key;
       applies `PRAGMA key` and verifies decryption immediately.
    3. New DB (missing or 0 bytes) -> if encryption key is configured and
       SQLCipher is available, creates a SQLCipher-encrypted DB; otherwise
       creates a standard WAL-enabled SQLite DB.

    Raises:
        RuntimeError: If an encrypted database cannot be opened (missing driver,
            missing key, or invalid key).
    """
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    active_key = key if key is not None else get_encryption_key()

    # Existing non-empty file
    if db_path.exists() and db_path.stat().st_size > 0:
        if is_plaintext_sqlite(db_path):
            conn = sqlite3.connect(str(db_path), timeout=30.0)
            if row_factory is not None:
                conn.row_factory = row_factory
            _configure_pragmas(conn, enable_wal=enable_wal)
            return conn

        if is_fernet_encrypted(db_path):
            raise RuntimeError(
                f"Database '{db_path.name}' is a legacy Fernet-encrypted blob and "
                "cannot be opened live. Decrypt or restore it before connecting."
            )

        # Must be SQLCipher-encrypted
        if not SQLCIPHER_AVAILABLE or _sqlcipher is None:
            raise RuntimeError(
                f"Database '{db_path.name}' is SQLCipher-encrypted, but sqlcipher3 is not installed."
            )
        if not active_key:
            raise RuntimeError(
                f"Database '{db_path.name}' is SQLCipher-encrypted, but no encryption key is configured."
            )

        return _open_sqlcipher_conn(db_path, active_key, row_factory=row_factory, enable_wal=enable_wal)

    # New database file
    if active_key and SQLCIPHER_AVAILABLE and _sqlcipher is not None:
        return _open_sqlcipher_conn(db_path, active_key, row_factory=row_factory, enable_wal=enable_wal)

    conn = sqlite3.connect(str(db_path), timeout=30.0)
    if row_factory is not None:
        conn.row_factory = row_factory
    _configure_pragmas(conn, enable_wal=enable_wal)
    return conn


def _open_sqlcipher_conn(
    db_path: Path,
    key: bytes,
    row_factory: Any = sqlite3.Row,
    enable_wal: bool = True,
):
    """Open and authenticate a SQLCipher connection."""
    hex_key = _derive_sqlcipher_hex_key(key)
    conn = _sqlcipher.connect(str(db_path), timeout=30.0)
    try:
        conn.execute(f"PRAGMA key = \"x'{hex_key}'\"")
        # Force page-1 read/decrypt immediately so wrong keys fail fast
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
        if row_factory is sqlite3.Row:
            conn.row_factory = _sqlcipher.Row
        elif row_factory is not None:
            conn.row_factory = row_factory
        _configure_pragmas(conn, enable_wal=enable_wal)
        return conn
    except Exception as exc:
        conn.close()
        raise RuntimeError(f"Failed to unlock SQLCipher database '{db_path.name}': {exc}") from exc


def _configure_pragmas(conn: Any, enable_wal: bool = True) -> None:
    """Apply safe concurrency and integrity PRAGMAs."""
    try:
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA foreign_keys = ON")
        if enable_wal:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
    except Exception as exc:
        _log.debug("Could not apply PRAGMA settings: %s", exc)


# ── Safe Plaintext -> SQLCipher Migration ─────────────────────────────────────

def migrate_to_sqlcipher(db_path: Path, key: Optional[bytes] = None) -> Tuple[bool, str]:
    """
    Safely migrate an existing plaintext SQLite database to SQLCipher 4.

    Steps:
    1. Validate SQLCipher availability and key.
    2. Checkpoint WAL so all committed transactions are in the main file.
    3. Create a verified pre-migration backup copy (`<name>.pre_sqlcipher.bak`).
    4. Export schema + data into a temp encrypted file via `sqlcipher_export`.
    5. Verify table list and row counts match between plaintext and encrypted DBs.
    6. Atomically replace original file and remove stale WAL/SHM files.
    """
    db_path = Path(db_path)
    if not db_path.exists():
        return False, f"Database not found: {db_path}"
    if is_sqlcipher_encrypted(db_path):
        return True, f"Database '{db_path.name}' is already SQLCipher-encrypted."
    if not is_plaintext_sqlite(db_path):
        return False, f"Database '{db_path.name}' is not a valid plaintext SQLite file."
    if not SQLCIPHER_AVAILABLE or _sqlcipher is None:
        return False, "SQLCipher driver (rotki-pysqlcipher3 / sqlcipher3) is not installed."

    active_key = key if key is not None else get_encryption_key()
    if not active_key:
        return False, "No encryption key configured. Set SOVEREIGN_DB_KEY or ~/.sovereign/db.key."

    temp_enc = db_path.with_suffix(db_path.suffix + ".sqlcipher_tmp")
    backup_path = db_path.with_suffix(db_path.suffix + ".pre_sqlcipher.bak")

    try:
        # 1. Checkpoint WAL on source DB and record row counts
        src_conn = sqlite3.connect(str(db_path), timeout=30.0)
        try:
            src_conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            tables = [
                r[0]
                for r in src_conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                ).fetchall()
            ]
            src_counts = {
                t: src_conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
                for t in tables
            }
        finally:
            src_conn.close()

        # 2. Create pre-migration backup
        shutil.copy2(db_path, backup_path)

        # 3. Export to temp encrypted DB
        if temp_enc.exists():
            temp_enc.unlink()

        hex_key = _derive_sqlcipher_hex_key(active_key)
        exp_conn = _sqlcipher.connect(str(db_path), timeout=30.0)
        try:
            exp_conn.execute(f"ATTACH DATABASE '{temp_enc.as_posix()}' AS encrypted KEY \"x'{hex_key}'\"")
            exp_conn.execute("SELECT sqlcipher_export('encrypted')")
            exp_conn.execute("DETACH DATABASE encrypted")
        finally:
            exp_conn.close()

        # 4. Verify encrypted DB opens with key and row counts match
        ver_conn = _open_sqlcipher_conn(temp_enc, active_key, row_factory=None, enable_wal=False)
        try:
            for t, expected_cnt in src_counts.items():
                actual_cnt = ver_conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
                if actual_cnt != expected_cnt:
                    raise RuntimeError(
                        f"Row count mismatch on table '{t}': expected {expected_cnt}, got {actual_cnt}"
                    )
        finally:
            ver_conn.close()

        if not is_sqlcipher_encrypted(temp_enc):
            raise RuntimeError("Encrypted output still has plaintext SQLite header")

        # 5. Clean stale WAL/SHM and atomically swap
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(db_path) + suffix)
            if sidecar.exists():
                sidecar.unlink()

        os.replace(temp_enc, db_path)

        _log.info("Migrated '%s' to SQLCipher 4 (backup: %s)", db_path.name, backup_path.name)
        return True, f"Migrated '{db_path.name}' to SQLCipher 4. Backup: {backup_path.name}"

    except Exception as exc:
        if temp_enc.exists():
            try:
                temp_enc.unlink()
            except OSError:
                pass
        _log.error("SQLCipher migration failed for %s: %s", db_path.name, exc)
        return False, str(exc)


# ── Snapshot Helper (WAL-safe) ────────────────────────────────────────────────

def snapshot_database(db_path: Path, dest_path: Path, key: Optional[bytes] = None) -> Tuple[bool, str]:
    """
    Create a transactionally consistent snapshot of a live SQLite or SQLCipher
    database (including WAL contents) using the SQLite/SQLCipher online backup API.
    """
    db_path = Path(db_path)
    dest_path = Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    if not db_path.exists():
        return False, f"Database not found: {db_path}"

    try:
        if is_plaintext_sqlite(db_path):
            src = sqlite3.connect(str(db_path), timeout=30.0)
            dst = sqlite3.connect(str(dest_path))
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
            return True, "SQLite online backup completed"

        if is_sqlcipher_encrypted(db_path):
            active_key = key if key is not None else get_encryption_key()
            if not active_key or not SQLCIPHER_AVAILABLE or _sqlcipher is None:
                # Fall back to checkpoint-free raw file copy (still encrypted at rest)
                shutil.copy2(db_path, dest_path)
                for suffix in ("-wal", "-shm"):
                    sidecar = Path(str(db_path) + suffix)
                    if sidecar.exists():
                        shutil.copy2(sidecar, Path(str(dest_path) + suffix))
                return True, "Raw encrypted copy completed"

            hex_key = _derive_sqlcipher_hex_key(active_key)
            src = _open_sqlcipher_conn(db_path, active_key, row_factory=None, enable_wal=False)
            try:
                # Checkpoint WAL into main DB file, then copy verified consistent DB
                src.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                if hasattr(src, "backup"):
                    dst = _sqlcipher.connect(str(dest_path))
                    try:
                        dst.execute(f"PRAGMA key = \"x'{hex_key}'\"")
                        src.backup(dst)
                    finally:
                        dst.close()
                else:
                    shutil.copy2(db_path, dest_path)
            finally:
                src.close()
            return True, "SQLCipher online backup completed"

        # Legacy Fernet blob
        shutil.copy2(db_path, dest_path)
        return True, "File copy completed"

    except Exception as exc:
        _log.error("Snapshot failed for %s: %s", db_path.name, exc)
        return False, str(exc)


# ── Legacy Fernet File Helpers (preserved for backup/test compatibility) ────────

def encrypt_database(db_path: Path, key: bytes) -> Tuple[bool, str]:
    """
    Encrypt a file using Fernet (used for archive encryption and legacy tests).
    For live SQLite encryption, prefer SQLCipher via connect_db() / migrate_to_sqlcipher().
    """
    if not db_path.exists():
        return False, f"Database not found: {db_path}"
    if not key:
        return False, "No encryption key provided"

    try:
        cipher = Fernet(key)
        plaintext = db_path.read_bytes()
        ciphertext = cipher.encrypt(plaintext)
        backup_path = db_path.with_suffix(db_path.suffix + ".bak")
        shutil.copy2(db_path, backup_path)
        db_path.write_bytes(ciphertext)
        _log.info("File encrypted (Fernet): %s (%d -> %d bytes)", db_path, len(plaintext), len(ciphertext))
        return True, f"Database encrypted. Backup: {backup_path}"
    except Exception as exc:
        _log.error("Database encryption failed: %s", exc)
        return False, str(exc)


def decrypt_database(db_path: Path, key: bytes) -> Tuple[bool, bytes, str]:
    """Decrypt a Fernet-encrypted file and return plaintext bytes."""
    if not db_path.exists():
        return False, b"", f"Database not found: {db_path}"
    if not key:
        return False, b"", "No encryption key provided"

    try:
        cipher = Fernet(key)
        ciphertext = db_path.read_bytes()
        plaintext = cipher.decrypt(ciphertext)
        return True, plaintext, "Database decrypted successfully"
    except InvalidToken:
        _log.error("Decryption failed: Invalid key or corrupted file")
        return False, b"", "Invalid encryption key or corrupted database"
    except Exception as exc:
        _log.error("Database decryption failed: %s", exc)
        return False, b"", str(exc)


def open_encrypted_db(db_path: Path, key: Optional[bytes] = None) -> Optional[Any]:
    """
    Open a live database connection (SQLCipher or plaintext SQLite).
    Preserved for backward compatibility; delegates to connect_db().
    """
    try:
        return connect_db(db_path, key=key)
    except Exception as exc:
        _log.error("open_encrypted_db failed for %s: %s", db_path, exc)
        return None


# ── Database Inventory & Status ───────────────────────────────────────────────

def get_application_db_specs() -> list[dict]:
    """Return canonical metadata for every database in SOVEREIGN."""
    return [
        {
            "name": "auth.db",
            "path": config.paths.logs / "auth.db",
            "owner": "backend/auth.py",
            "component": "Authentication & RBAC",
            "criticality": "CRITICAL",
            "sqlcipher_compatible": True,
            "recovery": "BackupManager + SQLCipher key",
        },
        {
            "name": "audit.db",
            "path": config.paths.audit_db,
            "owner": "backend/audit_logger.py",
            "component": "Operation Audit Trail",
            "criticality": "HIGH",
            "sqlcipher_compatible": True,
            "recovery": "BackupManager + SQLCipher key",
        },
        {
            "name": "documents.db",
            "path": config.paths.docs_db,
            "owner": "backend/document_store.py",
            "component": "Document Metadata Store",
            "criticality": "HIGH",
            "sqlcipher_compatible": True,
            "recovery": "BackupManager + SQLCipher key",
        },
        {
            "name": "report_approvals.db",
            "path": config.paths.logs / "report_approvals.db",
            "owner": "backend/report/approval_manager.py",
            "component": "Report Approval Workflow",
            "criticality": "HIGH",
            "sqlcipher_compatible": True,
            "recovery": "BackupManager + SQLCipher key",
        },
        {
            "name": "agents.db",
            "path": config.agent.agent_db,
            "owner": "backend/agent/state.py",
            "component": "Agent Execution State",
            "criticality": "MEDIUM",
            "sqlcipher_compatible": True,
            "recovery": "BackupManager + SQLCipher key",
        },
        {
            "name": "sovereign.db",
            "path": config.paths.app_db,
            "owner": "backend/utils.py",
            "component": "Application Metadata",
            "criticality": "LOW",
            "sqlcipher_compatible": True,
            "recovery": "BackupManager + SQLCipher key",
        },
        {
            "name": "chroma.sqlite3",
            "path": config.rag.chroma_path / "chroma.sqlite3",
            "owner": "chromadb (third-party)",
            "component": "RAG Vector Store",
            "criticality": "HIGH",
            "sqlcipher_compatible": False,
            "recovery": "OS ACLs + encrypted backup archive + re-index from uploads/",
        },
    ]


def get_encryption_status(db_paths: Optional[list[Path]] = None) -> dict:
    """Get detailed encryption and WAL status for databases."""
    if db_paths is None:
        db_paths = [spec["path"] for spec in get_application_db_specs()]

    status = {}
    for db_path in db_paths:
        db_path = Path(db_path)
        if db_path.exists():
            if is_sqlcipher_encrypted(db_path):
                mode = "sqlcipher"
            elif is_fernet_encrypted(db_path):
                mode = "fernet"
            elif is_plaintext_sqlite(db_path):
                mode = "plaintext_sqlite"
            else:
                mode = "empty"

            wal_exists = Path(str(db_path) + "-wal").exists()
            status[str(db_path)] = {
                "exists": True,
                "encrypted": mode in ("sqlcipher", "fernet"),
                "mode": mode,
                "wal_active": wal_exists,
                "size_bytes": db_path.stat().st_size,
                "modified": datetime.fromtimestamp(db_path.stat().st_mtime, tz=timezone.utc).isoformat(),
            }
        else:
            status[str(db_path)] = {"exists": False, "encrypted": False, "mode": "not_created"}
    return status
