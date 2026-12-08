"""
SOVEREIGN AI - Document Store
SQLite-backed metadata store for all uploaded and processed documents.
No cloud storage. All data stays local.
"""

from __future__ import annotations
import sqlite3
import json
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import dataclass, field

from backend.configuration import config
from backend.utils import get_logger

_log = get_logger(__name__)
_DB = config.paths.docs_db


# ── Schema ────────────────────────────────────────────────────────────────────

_DDL = """
CREATE TABLE IF NOT EXISTS documents (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    filename      TEXT    NOT NULL,
    safe_filename TEXT    NOT NULL,
    extension     TEXT    NOT NULL,
    size_bytes    INTEGER NOT NULL,
    sha256        TEXT    NOT NULL,
    upload_path   TEXT    NOT NULL,
    uploaded_at   TEXT    NOT NULL,
    page_count    INTEGER DEFAULT 0,
    word_count    INTEGER DEFAULT 0,
    extraction_ok INTEGER DEFAULT 0,
    warnings      TEXT    DEFAULT '[]',
    error         TEXT    DEFAULT '',
    ocr_used      INTEGER DEFAULT 0,
    vision_used   INTEGER DEFAULT 0,
    indexed_at    TEXT    DEFAULT '',
    chunk_count   INTEGER DEFAULT 0
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_documents_sha256 ON documents(sha256);
CREATE INDEX        IF NOT EXISTS idx_documents_uploaded ON documents(uploaded_at);
"""

# Columns added after initial release — migrated on first connection.
# Each entry: (column_name, SQL_type_and_default)
_MIGRATIONS: list[tuple[str, str]] = [
    ("indexed_at",  "TEXT    DEFAULT ''"),
    ("chunk_count", "INTEGER DEFAULT 0"),
]


# ── Record dataclass ──────────────────────────────────────────────────────────

@dataclass
class DocumentRecord:
    id:            int
    filename:      str
    safe_filename: str
    extension:     str
    size_bytes:    int
    sha256:        str
    upload_path:   str
    uploaded_at:   str
    page_count:    int   = 0
    word_count:    int   = 0
    extraction_ok: bool  = False
    warnings:      list  = field(default_factory=list)
    error:         str   = ""
    ocr_used:      bool  = False
    vision_used:   bool  = False
    indexed_at:    str   = ""    # ISO timestamp of last successful indexing
    chunk_count:   int   = 0     # number of chunks in vector store

    @property
    def size_kb(self) -> float:
        return round(self.size_bytes / 1024, 1)

    @property
    def size_mb(self) -> float:
        return round(self.size_bytes / (1024 * 1024), 2)

    @property
    def is_indexed(self) -> bool:
        return bool(self.indexed_at) and self.chunk_count > 0


# ── Connection ────────────────────────────────────────────────────────────────

def _migrate(c: sqlite3.Connection) -> None:
    """
    Safe, additive schema migration.
    Adds any column in _MIGRATIONS that is absent from the existing table.
    Never drops or modifies existing columns or data.
    Silently skips columns that already exist.
    """
    existing = {row[1] for row in c.execute("PRAGMA table_info(documents)").fetchall()}
    for col_name, col_def in _MIGRATIONS:
        if col_name not in existing:
            c.execute(f"ALTER TABLE documents ADD COLUMN {col_name} {col_def}")
            _log.info("Migration: added column '%s' to documents table.", col_name)
    c.commit()


def _conn():
    from backend.db_encryption import connect_db
    c = connect_db(_DB)
    c.executescript(_DDL)
    _migrate(c)
    c.commit()
    return c


# ── Public API ────────────────────────────────────────────────────────────────

def insert_document(
    filename:      str,
    safe_filename: str,
    extension:     str,
    size_bytes:    int,
    sha256:        str,
    upload_path:   str,
    page_count:    int  = 0,
    word_count:    int  = 0,
    extraction_ok: bool = False,
    warnings:      list | None = None,
    error:         str  = "",
    ocr_used:      bool = False,
    vision_used:   bool = False,
) -> int | None:
    """
    Insert a document record. Returns the new row id, or None if sha256 duplicate.
    """
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with _conn() as c:
            cur = c.execute(
                """INSERT INTO documents
                   (filename, safe_filename, extension, size_bytes, sha256,
                    upload_path, uploaded_at, page_count, word_count,
                    extraction_ok, warnings, error, ocr_used, vision_used)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    filename, safe_filename, extension, size_bytes, sha256,
                    upload_path, ts, page_count, word_count,
                    int(extraction_ok),
                    json.dumps(warnings or []),
                    error,
                    int(ocr_used), int(vision_used),
                ),
            )
            c.commit()
            return cur.lastrowid
    except Exception as exc:
        from backend.db_encryption import DB_INTEGRITY_ERRORS
        if isinstance(exc, DB_INTEGRITY_ERRORS):
            _log.debug("Duplicate sha256 for %s — skipping insert.", filename)
            return None
        _log.error("insert_document failed: %s", exc)
        return None


def get_document_by_sha256(sha256: str) -> DocumentRecord | None:
    """Return the document record matching this hash, or None."""
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT * FROM documents WHERE sha256=?", (sha256,)
            ).fetchone()
        return _row_to_record(row) if row else None
    except Exception as exc:
        _log.error("get_document_by_sha256 failed: %s", exc)
        return None


def get_document_by_id(doc_id: int) -> DocumentRecord | None:
    try:
        with _conn() as c:
            row = c.execute(
                "SELECT * FROM documents WHERE id=?", (doc_id,)
            ).fetchone()
        return _row_to_record(row) if row else None
    except Exception as exc:
        _log.error("get_document_by_id failed: %s", exc)
        return None


def list_documents(limit: int = 200) -> list[DocumentRecord]:
    """Return all documents ordered by upload time descending."""
    try:
        with _conn() as c:
            rows = c.execute(
                "SELECT * FROM documents ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [_row_to_record(r) for r in rows]
    except Exception as exc:
        _log.error("list_documents failed: %s", exc)
        return []


def delete_document(doc_id: int) -> bool:
    """Delete a document record by id. Returns True on success."""
    try:
        with _conn() as c:
            c.execute("DELETE FROM documents WHERE id=?", (doc_id,))
            c.commit()
        return True
    except Exception as exc:
        _log.error("delete_document failed: %s", exc)
        return False


def update_index_status(doc_id: int, chunk_count: int) -> bool:
    """
    Record that a document has been indexed into the vector store.
    Sets indexed_at to current UTC time and stores chunk_count.
    Returns True on success.
    """
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with _conn() as c:
            c.execute(
                "UPDATE documents SET indexed_at=?, chunk_count=? WHERE id=?",
                (ts, chunk_count, doc_id),
            )
            c.commit()
        return True
    except Exception as exc:
        _log.error("update_index_status failed for doc_id=%d: %s", doc_id, exc)
        return False


def clear_index_status(doc_id: int) -> bool:
    """Clear indexing metadata when a document is removed from the vector store."""
    try:
        with _conn() as c:
            c.execute(
                "UPDATE documents SET indexed_at='', chunk_count=0 WHERE id=?",
                (doc_id,),
            )
            c.commit()
        return True
    except Exception as exc:
        _log.error("clear_index_status failed for doc_id=%d: %s", doc_id, exc)
        return False


def document_count() -> int:
    try:
        with _conn() as c:
            return c.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    except Exception:
        return 0


# ── Internal ──────────────────────────────────────────────────────────────────

def _row_to_record(row: sqlite3.Row) -> DocumentRecord:
    keys = row.keys()
    return DocumentRecord(
        id=row["id"],
        filename=row["filename"],
        safe_filename=row["safe_filename"],
        extension=row["extension"],
        size_bytes=row["size_bytes"],
        sha256=row["sha256"],
        upload_path=row["upload_path"],
        uploaded_at=row["uploaded_at"],
        page_count=row["page_count"],
        word_count=row["word_count"],
        extraction_ok=bool(row["extraction_ok"]),
        warnings=json.loads(row["warnings"] or "[]"),
        error=row["error"] or "",
        ocr_used=bool(row["ocr_used"]),
        vision_used=bool(row["vision_used"]),
        indexed_at=row["indexed_at"] if "indexed_at" in keys else "",
        chunk_count=row["chunk_count"] if "chunk_count" in keys else 0,
    )
