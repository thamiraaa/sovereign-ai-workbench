"""
SOVEREIGN AI - Vector Store
ChromaDB PersistentClient wrapper for local RAG storage.
All vectors stored on-disk inside the project. No cloud storage.
Uses ChromaDB v1.5.9 API.
"""

from __future__ import annotations
from dataclasses import dataclass, field

import chromadb

from backend.configuration import config
from backend.utils import get_logger
from backend.rag.chunker import DocumentChunk

_log = get_logger(__name__)

# Module-level client and collection cache
_client:     chromadb.PersistentClient | None = None
_collection: chromadb.Collection | None       = None


# ── Client / collection access ────────────────────────────────────────────────

def _get_client() -> chromadb.PersistentClient:
    global _client
    if _client is None:
        path = str(config.rag.chroma_path)
        config.rag.chroma_path.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=path)
        _log.debug("ChromaDB PersistentClient opened at %s", path)
    return _client


def get_collection() -> chromadb.Collection:
    """
    Return (or create) the persistent ChromaDB collection.
    Collection is created with cosine distance metric.
    """
    global _collection
    if _collection is None:
        client = _get_client()
        _collection = client.get_or_create_collection(
            name=config.rag.collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        _log.debug("Collection '%s' ready (%d items)",
                   config.rag.collection_name, _collection.count())
    return _collection


# ── Write operations ──────────────────────────────────────────────────────────

def add_chunks(
    chunks:     list[DocumentChunk],
    embeddings: list[list[float]],
) -> int:
    """
    Add chunks and their embeddings to the collection.
    Skips chunks whose chunk_id already exists (duplicate prevention).
    Returns the number of chunks actually added.
    """
    if not chunks or not embeddings:
        return 0
    if len(chunks) != len(embeddings):
        raise ValueError(
            f"chunks ({len(chunks)}) and embeddings ({len(embeddings)}) length mismatch"
        )

    col = get_collection()

    # Filter out already-indexed chunks
    new_chunks:     list[DocumentChunk]  = []
    new_embeddings: list[list[float]]    = []
    for chunk, emb in zip(chunks, embeddings):
        if not chunk_exists(chunk.chunk_id):
            new_chunks.append(chunk)
            new_embeddings.append(emb)

    if not new_chunks:
        _log.debug("All %d chunks already indexed — skipping.", len(chunks))
        return 0

    col.add(
        ids        = [c.chunk_id for c in new_chunks],
        embeddings = new_embeddings,
        documents  = [c.text for c in new_chunks],
        metadatas  = [c.metadata() for c in new_chunks],
    )
    _log.info("Added %d chunks to collection '%s'",
              len(new_chunks), config.rag.collection_name)
    return len(new_chunks)


def delete_document_chunks(doc_id: int) -> int:
    """
    Delete all chunks belonging to a document from the collection.
    Returns the number of chunks deleted.
    """
    col = get_collection()
    try:
        results = col.get(where={"doc_id": doc_id})
        ids     = results.get("ids", [])
        if ids:
            col.delete(ids=ids)
            _log.info("Deleted %d chunks for doc_id=%d", len(ids), doc_id)
        return len(ids)
    except Exception as exc:
        _log.error("delete_document_chunks failed for doc_id=%d: %s", doc_id, exc)
        return 0


# ── Read operations ───────────────────────────────────────────────────────────

@dataclass
class SearchResult:
    chunk_id:    str
    doc_id:      int
    filename:    str
    text:        str
    distance:    float
    chunk_index: int
    page_number: int  = 0
    sheet_name:  str  = ""


def search_chunks(
    query_embedding: list[float],
    top_k:           int | None = None,
    doc_id_filter:   int | None = None,
) -> list[SearchResult]:
    """
    Retrieve the top_k most similar chunks to the query embedding.

    - doc_id_filter: restrict results to a single document (optional)
    - Returns SearchResult list ordered by ascending distance (most similar first)
    - Returns [] on empty collection or no results
    """
    top_k = top_k or config.rag.top_k
    col   = get_collection()
    total_count = col.count()

    if total_count == 0:
        return []

    where = {"doc_id": doc_id_filter} if doc_id_filter is not None else None

    try:
        kwargs: dict = dict(
            query_embeddings = [query_embedding],
            n_results        = min(top_k, total_count),
            include          = ["documents", "metadatas", "distances"],
        )
        if where:
            kwargs["where"] = where

        results = col.query(**kwargs)
    except Exception as exc:
        _log.error("search_chunks failed: %s", exc)
        return []

    ids       = results.get("ids",       [[]])[0]
    docs      = results.get("documents", [[]])[0]
    metas     = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    output: list[SearchResult] = []
    for cid, doc, meta, dist in zip(ids, docs, metas, distances):
        output.append(SearchResult(
            chunk_id    = cid,
            doc_id      = int(meta.get("doc_id", 0)),
            filename    = str(meta.get("filename", "")),
            text        = doc,
            distance    = float(dist),
            chunk_index = int(meta.get("chunk_index", 0)),
            page_number = int(meta.get("page_number", 0)),
            sheet_name  = str(meta.get("sheet_name", "")),
        ))

    return output


def chunk_exists(chunk_id: str) -> bool:
    """Return True if a chunk with this ID is already in the collection."""
    try:
        col = get_collection()
        result = col.get(ids=[chunk_id])
        return len(result.get("ids", [])) > 0
    except Exception:
        return False


def collection_stats() -> dict:
    """
    Return basic statistics about the collection.
    Returns {"count": int, "collection": str, "path": str}
    """
    try:
        col   = get_collection()
        count = col.count()
    except Exception as exc:
        _log.error("collection_stats failed: %s", exc)
        count = 0
    return {
        "count":      count,
        "collection": config.rag.collection_name,
        "path":       str(config.rag.chroma_path),
    }
