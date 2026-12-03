"""
SOVEREIGN AI - RAG Manager
Orchestrates the full Retrieval-Augmented Generation pipeline:
  chunk → embed → store → retrieve → answer

All inference and storage is local. No cloud APIs.
Source references are only included when evidence was actually retrieved.
"""

from __future__ import annotations
from dataclasses import dataclass, field

import requests

from backend.configuration import config
from backend.utils import get_logger
from backend.audit_logger import log_event
from backend.rag.chunker import chunk_extraction_result, DocumentChunk
from backend.rag.embedder import embed_texts, embed_query
from backend.rag.vector_store import (
    add_chunks, search_chunks, delete_document_chunks,
    collection_stats, SearchResult,
)

_log = get_logger(__name__)


# ── Result types ──────────────────────────────────────────────────────────────

@dataclass
class RAGResult:
    answer:      str
    sources:     list[dict]   = field(default_factory=list)
    chunks_used: int          = 0
    model:       str          = ""
    has_evidence: bool        = False
    error:       str          = ""

    @property
    def success(self) -> bool:
        return not self.error


# ── Public API ────────────────────────────────────────────────────────────────

def index_document(
    doc_id:      int,
    filename:    str,
    text:        str,
    sheet_names: list[str] | None = None,
    chunk_size:  int | None = None,
    overlap:     int | None = None,
) -> dict:
    """
    Full indexing pipeline: chunk → embed → store.

    Returns:
        {"success": bool, "chunks_added": int, "chunks_total": int, "error": str}
    Never raises.
    """
    if not text or not text.strip():
        return {"success": False, "chunks_added": 0, "chunks_total": 0,
                "error": "Empty document text — nothing to index."}

    # 1. Chunk
    try:
        chunks = chunk_extraction_result(
            doc_id=doc_id, filename=filename, text=text,
            sheet_names=sheet_names,
            chunk_size=chunk_size, overlap=overlap,
        )
    except Exception as exc:
        return {"success": False, "chunks_added": 0, "chunks_total": 0,
                "error": f"Chunking failed: {exc}"}

    if not chunks:
        return {"success": False, "chunks_added": 0, "chunks_total": 0,
                "error": "Chunking produced no chunks."}

    # 2. Embed — do not log chunk text
    try:
        texts      = [c.text for c in chunks]
        embeddings = embed_texts(texts)
    except RuntimeError as exc:
        return {"success": False, "chunks_added": 0, "chunks_total": len(chunks),
                "error": f"Embedding failed: {exc}"}

    # 3. Store
    try:
        added = add_chunks(chunks, embeddings)
    except Exception as exc:
        return {"success": False, "chunks_added": 0, "chunks_total": len(chunks),
                "error": f"Vector store write failed: {exc}"}

    log_event("knowledge_base", "index_document",
              {"doc_id": doc_id, "filename": filename,
               "chunks_total": len(chunks), "chunks_added": added})

    _log.info("Indexed doc_id=%d '%s': %d/%d chunks added",
              doc_id, filename, added, len(chunks))
    return {"success": True, "chunks_added": added,
            "chunks_total": len(chunks), "error": ""}


def delete_from_index(doc_id: int, filename: str = "") -> dict:
    """
    Remove all vector entries for a document.

    Returns:
        {"success": bool, "chunks_deleted": int, "error": str}
    Never raises.
    """
    try:
        deleted = delete_document_chunks(doc_id)
        log_event("knowledge_base", "delete_from_index",
                  {"doc_id": doc_id, "filename": filename, "chunks_deleted": deleted})
        return {"success": True, "chunks_deleted": deleted, "error": ""}
    except Exception as exc:
        return {"success": False, "chunks_deleted": 0, "error": str(exc)}


def ask(
    question:      str,
    top_k:         int | None = None,
    doc_id_filter: int | None = None,
    model:         str | None = None,
) -> RAGResult:
    """
    Answer a question using retrieved document evidence.

    Workflow:
      1. Embed the question.
      2. Retrieve top_k relevant chunks from ChromaDB.
      3. Build a grounded prompt with retrieved evidence.
      4. Call the local reasoning model.
      5. Return the answer with source references.

    Critical guarantees:
    - If no relevant chunks are found, the answer explicitly says so.
    - Source references are only included for actually retrieved chunks.
    - The model is instructed not to invent document names or page numbers.
    Never raises.
    """
    top_k = top_k or config.rag.top_k
    model = model or config.models.reasoning

    if not question.strip():
        return RAGResult(answer="Please enter a question.", error="Empty question.")

    # 1. Embed query
    try:
        q_embedding = embed_query(question)
    except RuntimeError as exc:
        return RAGResult(
            answer=f"Could not generate query embedding: {exc}",
            error=str(exc),
        )

    # 2. Retrieve
    results = search_chunks(q_embedding, top_k=top_k, doc_id_filter=doc_id_filter)

    if not results:
        log_event("knowledge_base", "rag_query",
                  {"question_len": len(question), "chunks_retrieved": 0})
        return RAGResult(
            answer=(
                "No relevant passages were found in the knowledge base for this question. "
                "Please index documents first, or rephrase your question."
            ),
            has_evidence=False,
            model=model,
        )

    # 3. Build context — do not log chunk text
    context_parts: list[str] = []
    sources:       list[dict] = []
    seen_sources:  set[str]   = set()

    for i, r in enumerate(results, start=1):
        ref = _format_source_ref(r)
        context_parts.append(f"[{i}] Source: {ref}\n{r.text}")
        source_key = f"{r.doc_id}_{r.chunk_index}"
        if source_key not in seen_sources:
            seen_sources.add(source_key)
            sources.append({
                "doc_id":      r.doc_id,
                "filename":    r.filename,
                "chunk_index": r.chunk_index,
                "page_number": r.page_number,
                "sheet_name":  r.sheet_name,
                "distance":    round(r.distance, 4),
                "ref":         ref,
            })

    context = "\n\n".join(context_parts)

    # 4. Build grounded prompt
    prompt = _build_rag_prompt(question, context, len(results))

    # 5. Call local LLM
    try:
        resp = requests.post(
            config.ollama.chat_url,
            json={
                "model":    model,
                "messages": [{"role": "user", "content": prompt}],
                "stream":   False,
            },
            timeout=config.ollama.request_timeout,
        )
        resp.raise_for_status()
        answer = resp.json()["message"]["content"]
    except requests.exceptions.ConnectionError:
        return RAGResult(
            answer="Ollama is not running. Start with: ollama serve",
            error="Ollama offline",
            sources=sources,
            chunks_used=len(results),
            model=model,
            has_evidence=True,
        )
    except requests.exceptions.Timeout:
        return RAGResult(
            answer=f"Model timed out after {config.ollama.request_timeout}s.",
            error="Timeout",
            sources=sources,
            chunks_used=len(results),
            model=model,
            has_evidence=True,
        )
    except Exception as exc:
        return RAGResult(
            answer=f"LLM call failed: {exc}",
            error=str(exc),
            sources=sources,
            chunks_used=len(results),
            model=model,
            has_evidence=True,
        )

    log_event("knowledge_base", "rag_query",
              {"question_len": len(question), "chunks_retrieved": len(results),
               "model": model, "answer_len": len(answer)})

    return RAGResult(
        answer      = answer,
        sources     = sources,
        chunks_used = len(results),
        model       = model,
        has_evidence= True,
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _format_source_ref(r: SearchResult) -> str:
    """Build a human-readable source reference string."""
    ref = r.filename
    if r.sheet_name:
        ref += f" [Sheet: {r.sheet_name}]"
    elif r.page_number > 0:
        ref += f" [Page {r.page_number}]"
    return ref


def _build_rag_prompt(question: str, context: str, n_chunks: int) -> str:
    return (
        f"You are a precise document analysis assistant. "
        f"Answer the question using ONLY the {n_chunks} retrieved passages below. "
        f"For each factual claim, cite the source reference in square brackets (e.g. [1]). "
        f"If the passages do not contain sufficient information to answer the question, "
        f"say so explicitly — do not invent facts, document names, or page numbers.\n\n"
        f"RETRIEVED PASSAGES:\n{context}\n\n"
        f"QUESTION: {question}\n\n"
        f"ANSWER (cite sources):"
    )
