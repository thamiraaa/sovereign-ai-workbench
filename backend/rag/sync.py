"""
SOVEREIGN AI - Document Synchronization
Keeps the vector index in sync with the document store:
- Deletion cascade: document removed → vector entries removed.
- SHA-256 change detection: modified files are re-indexed.
- Eligibility listing for the Knowledge Base UI.
No cloud APIs. No confidential text in logs.
"""

from __future__ import annotations
import hashlib
from pathlib import Path

from backend.configuration import config
from backend.utils import get_logger
from backend.document_store import (
    get_document_by_id, list_documents, clear_index_status,
    update_index_status, DocumentRecord,
)
from backend.rag.rag_manager import index_document, delete_from_index

_log = get_logger(__name__)


# ── Change detection ──────────────────────────────────────────────────────────

def compute_file_sha256(path: Path) -> str | None:
    """Return the SHA-256 hex digest of a file, or None if unreadable."""
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(65536), b""):
                h.update(block)
        return h.hexdigest()
    except OSError as exc:
        _log.warning("Could not hash %s: %s", path.name, exc)
        return None


def document_needs_reindex(record: DocumentRecord) -> dict:
    """
    Determine whether a document's index is stale.

    Reasons a document needs (re-)indexing:
    - extraction succeeded but it has never been indexed
    - the on-disk file's SHA-256 no longer matches the stored hash

    Returns {"needs": bool, "reason": str}.
    Never raises.
    """
    if not record.extraction_ok:
        return {"needs": False, "reason": "extraction failed"}

    if not record.is_indexed:
        return {"needs": True, "reason": "not indexed yet"}

    path = Path(record.upload_path)
    if not path.exists():
        return {"needs": False, "reason": "file missing on disk"}

    current = compute_file_sha256(path)
    if current is not None and current != record.sha256:
        return {"needs": True, "reason": "file changed (SHA-256 mismatch)"}

    return {"needs": False, "reason": "index up to date"}


# ── Eligibility ───────────────────────────────────────────────────────────────

def eligible_documents(limit: int = 200) -> list[DocumentRecord]:
    """
    Documents that can be indexed right now:
    extraction succeeded, and either never indexed or detected as changed.
    """
    out: list[DocumentRecord] = []
    for rec in list_documents(limit=limit):
        if document_needs_reindex(rec)["needs"]:
            out.append(rec)
    return out


# ── Indexing pipeline ────────────────────────────────────────────────────────

def reindex_document(doc_id: int, force: bool = False) -> dict:
    """
    (Re-)index a document from its file on disk.

    Steps:
      1. Load the record; verify the file exists.
      2. If not forced, skip when the index is already up to date.
      3. Re-extract text from the file.
      4. Remove old vector entries (if any) before adding new ones.
      5. Chunk, embed and store via rag_manager.index_document.
      6. Persist indexing status and refresh the stored SHA-256.

    Returns:
        {"success": bool, "chunks_added": int, "skipped": bool,
         "reason": str, "error": str}
    Never raises.
    """
    record = get_document_by_id(doc_id)
    if record is None:
        return {"success": False, "chunks_added": 0, "skipped": False,
                "reason": "", "error": f"No document with id={doc_id}."}

    if not force:
        check = document_needs_reindex(record)
        if not check["needs"]:
            return {"success": True, "chunks_added": 0, "skipped": True,
                    "reason": check["reason"], "error": ""}

    path = Path(record.upload_path)
    if not path.exists():
        return {"success": False, "chunks_added": 0, "skipped": False,
                "reason": "", "error": f"File missing on disk: {record.filename}"}

    # Extract fresh text
    try:
        from backend.document_processor import extract
        result = extract(path.read_bytes(), record.filename)
    except Exception as exc:
        return {"success": False, "chunks_added": 0, "skipped": False,
                "reason": "", "error": f"Extraction failed: {exc}"}

    if not result.success:
        return {"success": False, "chunks_added": 0, "skipped": False,
                "reason": "", "error": f"Extraction failed: {result.error}"}

    # Remove stale vectors so re-indexing cannot leave duplicates
    if record.is_indexed:
        try:
            delete_from_index(doc_id, record.filename)
            clear_index_status(doc_id)
        except Exception as exc:
            _log.warning("Could not clear old vectors for doc_id=%d: %s", doc_id, exc)

    idx = index_document(
        doc_id    = doc_id,
        filename  = record.filename,
        text      = result.text,
        sheet_names = result.sheet_names if result.sheet_names else None,
    )

    if idx["success"]:
        update_index_status(doc_id, idx["chunks_added"])
        # Refresh stored hash so the file is not flagged as changed again
        new_sha = compute_file_sha256(path)
        if new_sha:
            _update_document_sha(doc_id, new_sha)
    else:
        # Failed indexing must not corrupt existing data — the old
        # vectors were already removed only when extraction succeeded,
        # which it did here, so the store is simply empty for this doc.
        pass

    return {
        "success": idx["success"], "chunks_added": idx["chunks_added"],
        "skipped": False, "reason": "", "error": idx["error"],
    }


# ── Deletion cascade ──────────────────────────────────────────────────────────

def purge_document_vectors(doc_id: int, filename: str = "") -> int:
    """
    Remove all vector entries for a document and clear its index status.
    Returns the number of chunks removed. Never raises.
    """
    removed = 0
    try:
        res = delete_from_index(doc_id, filename)
        if res["success"]:
            removed = res["chunks_deleted"]
        clear_index_status(doc_id)
    except Exception as exc:
        _log.error("purge_document_vectors failed for doc_id=%d: %s", doc_id, exc)
    return removed


def delete_document_everywhere(doc_id: int, user_role=None) -> tuple[bool, str, int]:
    """
    Full deletion: vectors → file → record.
    Enforces UPLOAD_DOCUMENTS permission when user_role is provided.
    Returns (success, message, chunks_removed).
    """
    if user_role is not None:
        from backend.auth import Permission, has_permission
        if not has_permission(user_role, Permission.UPLOAD_DOCUMENTS):
            return False, f"Permission denied: role '{user_role.value}' cannot delete documents.", 0

    record = get_document_by_id(doc_id)
    if record is None:
        return False, f"No document with id={doc_id}.", 0

    removed = purge_document_vectors(doc_id, record.filename)

    from backend.upload_manager import delete_upload
    ok, msg = delete_upload(doc_id)
    if ok:
        msg = f"{msg} Removed {removed} vector chunks."
    return ok, msg, removed


# ── Internal ──────────────────────────────────────────────────────────────────

def _update_document_sha(doc_id: int, sha256: str) -> None:
    """Refresh the stored SHA-256 for a document after a verified re-read."""
    try:
        from backend.document_store import _conn
        with _conn() as c:
            c.execute("UPDATE documents SET sha256=? WHERE id=?", (sha256, doc_id))
            c.commit()
    except Exception as exc:
        _log.warning("Could not update sha256 for doc_id=%d: %s", doc_id, exc)
