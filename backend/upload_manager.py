"""
SOVEREIGN AI - Upload Manager
Secure file upload handling: safe filenames, duplicate detection,
local disk persistence, metadata storage, and deletion.
No cloud storage. All files stay in uploads/.
"""

from __future__ import annotations
import hashlib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from backend.configuration import config
from backend.document_store import (
    insert_document, get_document_by_sha256,
    get_document_by_id, delete_document, DocumentRecord,
)
from backend.utils import get_logger

_log = get_logger(__name__)


# ── Result types ──────────────────────────────────────────────────────────────

@dataclass
class UploadResult:
    success:       bool
    doc_id:        int | None
    safe_filename: str
    upload_path:   str
    sha256:        str
    duplicate:     bool   = False
    error:         str    = ""


# ── Helpers ───────────────────────────────────────────────────────────────────

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_filename(filename: str) -> str:
    """
    Sanitise a filename for safe local storage:
    - Normalise unicode to ASCII
    - Replace spaces and unsafe chars with underscores
    - Strip leading dots and dashes
    - Truncate stem to 100 chars
    """
    p = Path(filename)
    stem = p.stem
    suffix = p.suffix.lower()

    # Normalise unicode
    stem = unicodedata.normalize("NFKD", stem)
    stem = stem.encode("ascii", "ignore").decode("ascii")

    # Replace unsafe characters
    stem = re.sub(r"[^\w\-]", "_", stem)
    stem = re.sub(r"_+", "_", stem).strip("_-")
    stem = stem[:100] or "document"

    return stem + suffix


def _unique_path(directory: Path, safe_name: str) -> Path:
    """
    Return a path that does not already exist.
    Appends _1, _2, ... to the stem if needed.
    """
    candidate = directory / safe_name
    if not candidate.exists():
        return candidate

    p = Path(safe_name)
    stem, suffix = p.stem, p.suffix
    counter = 1
    while True:
        candidate = directory / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


# ── Public API ────────────────────────────────────────────────────────────────

def validate_upload(filename: str, size_bytes: int) -> str:
    """
    Validate filename and size against config rules.
    Returns an error string, or empty string if valid.
    """
    ext = Path(filename).suffix.lower()
    if ext not in config.documents.allowed_extensions:
        allowed = ", ".join(sorted(config.documents.allowed_extensions))
        return f"Unsupported file type '{ext}'. Allowed: {allowed}"
    if size_bytes > config.documents.max_upload_bytes:
        mb = size_bytes / (1024 * 1024)
        limit_mb = config.documents.max_upload_bytes / (1024 * 1024)
        return f"File exceeds {limit_mb:.0f} MB limit ({mb:.1f} MB)."
    return ""


def save_upload(file_bytes: bytes, filename: str) -> UploadResult:
    """
    Persist an uploaded file to uploads/ and record metadata in the document store.

    - Validates extension and size.
    - Detects duplicates by SHA-256.
    - Generates a safe filename.
    - Writes bytes to disk.
    - Inserts a DocumentRecord (extraction fields populated later).

    Returns UploadResult with success/error details.
    """
    # Validate
    err = validate_upload(filename, len(file_bytes))
    if err:
        return UploadResult(
            success=False, doc_id=None,
            safe_filename="", upload_path="", sha256="", error=err,
        )

    sha = _sha256(file_bytes)

    # Duplicate check
    existing = get_document_by_sha256(sha)
    if existing:
        _log.info("Duplicate upload detected: %s (sha256=%s)", filename, sha[:12])
        return UploadResult(
            success=True,
            doc_id=existing.id,
            safe_filename=existing.safe_filename,
            upload_path=existing.upload_path,
            sha256=sha,
            duplicate=True,
        )

    # Prepare path
    config.paths.uploads.mkdir(parents=True, exist_ok=True)
    safe_name = _safe_filename(filename)
    dest = _unique_path(config.paths.uploads, safe_name)

    # Write to disk
    try:
        dest.write_bytes(file_bytes)
    except OSError as exc:
        return UploadResult(
            success=False, doc_id=None,
            safe_filename=safe_name, upload_path="", sha256=sha,
            error=f"Failed to write file: {exc}",
        )

    ext = Path(filename).suffix.lower()
    doc_id = insert_document(
        filename=filename,
        safe_filename=dest.name,
        extension=ext,
        size_bytes=len(file_bytes),
        sha256=sha,
        upload_path=str(dest),
    )

    _log.info("Saved upload: %s → %s (id=%s)", filename, dest.name, doc_id)
    return UploadResult(
        success=True,
        doc_id=doc_id,
        safe_filename=dest.name,
        upload_path=str(dest),
        sha256=sha,
    )


def delete_upload(doc_id: int) -> tuple[bool, str]:
    """
    Delete a document's file from disk and its record from the store.
    Returns (success, message).
    """
    record = get_document_by_id(doc_id)
    if record is None:
        return False, f"No document with id={doc_id}."

    # Remove file
    p = Path(record.upload_path)
    if p.exists():
        try:
            p.unlink()
        except OSError as exc:
            return False, f"Could not delete file: {exc}"

    # Remove DB record
    delete_document(doc_id)
    _log.info("Deleted document id=%d (%s)", doc_id, record.filename)
    return True, f"Deleted '{record.filename}'."


def process_upload(file_bytes: bytes, filename: str) -> dict:
    """
    Full pipeline: save → extract → update store.
    Returns a dict with keys: success, doc_id, result, upload, error.
    """
    from backend.document_processor import extract
    from backend.document_store import get_document_by_id
    import sqlite3

    upload = save_upload(file_bytes, filename)
    if not upload.success:
        return {"success": False, "error": upload.error, "upload": upload, "result": None}

    if upload.duplicate:
        record = get_document_by_id(upload.doc_id)
        return {
            "success": True,
            "doc_id": upload.doc_id,
            "duplicate": True,
            "upload": upload,
            "result": None,
            "record": record,
        }

    # Extract
    result = extract(file_bytes, filename)

    # Update store with extraction results
    try:
        from backend.document_store import _conn
        with _conn() as c:
            c.execute(
                """UPDATE documents SET
                   page_count=?, word_count=?, extraction_ok=?,
                   warnings=?, error=?, ocr_used=?
                   WHERE id=?""",
                (
                    result.page_count,
                    result.word_count,
                    int(result.success),
                    __import__("json").dumps(result.warnings),
                    result.error,
                    int(any("OCR" in w for w in result.warnings)),
                    upload.doc_id,
                ),
            )
            c.commit()
    except Exception as exc:
        _log.warning("Could not update extraction metadata: %s", exc)

    return {
        "success": result.success or not result.error,
        "doc_id": upload.doc_id,
        "duplicate": False,
        "upload": upload,
        "result": result,
        "error": result.error,
    }
