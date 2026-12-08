"""
SOVEREIGN AI - RAG Manager
Orchestrates the full Retrieval-Augmented Generation pipeline:
  chunk → embed → store → retrieve → answer

All inference and storage is local. No cloud APIs.
Source references are only included when evidence was actually retrieved.
"""

from __future__ import annotations
from collections import OrderedDict
from dataclasses import dataclass, field
import json
import re
import threading
import time
from typing import Iterator

import requests

from backend.configuration import config
from backend.utils import get_logger
from backend.audit_logger import log_event
from backend.model_router import (
    _ThinkStreamFilter,
    _build_chat_payload,
    _request_timeout_tuple,
    _strip_think_tags,
)
from backend.rag.chunker import chunk_extraction_result, DocumentChunk
from backend.rag.embedder import embed_texts, embed_query
from backend.rag.vector_store import (
    add_chunks, search_chunks, delete_document_chunks,
    collection_stats, SearchResult,
)

_log = get_logger(__name__)

_QUERY_NORM_RE = re.compile(r"[a-z0-9]+")
_RAG_CACHE_LOCK = threading.Lock()
_RAG_RETRIEVAL_CACHE: OrderedDict[tuple, tuple[float, str, list[dict], int]] = OrderedDict()
_RAG_CACHE_MAX = 32


def clear_rag_cache() -> None:
    """Invalidate cached RAG retrieval results."""
    with _RAG_CACHE_LOCK:
        _RAG_RETRIEVAL_CACHE.clear()


def _normalize_query(question: str) -> str:
    tokens = _QUERY_NORM_RE.findall(question.lower())
    return " ".join(tokens) if tokens else question.strip().lower()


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

    clear_rag_cache()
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
        clear_rag_cache()
        log_event("knowledge_base", "delete_from_index",
                  {"doc_id": doc_id, "filename": filename, "chunks_deleted": deleted})
        return {"success": True, "chunks_deleted": deleted, "error": ""}
    except Exception as exc:
        return {"success": False, "chunks_deleted": 0, "error": str(exc)}


def _retrieve_context(
    question: str,
    top_k: int,
    doc_id_filter: int | None,
) -> tuple[str, list[dict], int, bool, str]:
    """
    Embed query (unless cached for an identical/normalized query against the
    same ChromaDB collection state), retrieve top_k chunks, and format bounded
    context. Returns (context, sources, chunks_used, cache_hit, error).
    """
    stats = collection_stats()
    col_count = int(stats.get("count", 0))
    if col_count == 0:
        return "", [], 0, False, ""

    norm_q = _normalize_query(question)
    cache_key = (str(config.rag.chroma_path), col_count, norm_q, top_k, doc_id_filter)
    ttl = getattr(config.rag, "query_cache_ttl", 120)
    now = time.monotonic()

    if ttl > 0:
        with _RAG_CACHE_LOCK:
            cached = _RAG_RETRIEVAL_CACHE.get(cache_key)
            if cached is not None:
                ts, ctx, srcs, used = cached
                if (now - ts) < ttl:
                    _RAG_RETRIEVAL_CACHE.move_to_end(cache_key)
                    return ctx, list(srcs), used, True, ""
                _RAG_RETRIEVAL_CACHE.pop(cache_key, None)

    try:
        q_embedding = embed_query(question)
    except RuntimeError as exc:
        return "", [], 0, False, str(exc)

    results = search_chunks(q_embedding, top_k=top_k, doc_id_filter=doc_id_filter)
    if not results:
        return "", [], 0, False, ""

    max_chars = getattr(config.rag, "max_context_chars", 3_600)
    context_parts: list[str] = []
    sources: list[dict] = []
    seen_sources: set[str] = set()
    total_chars = 0

    for i, r in enumerate(results, start=1):
        ref = _format_source_ref(r)
        block = f"[{i}] Source: {ref}\n{r.text}"
        if total_chars + len(block) > max_chars and context_parts:
            break
        if len(block) > max_chars and not context_parts:
            block = block[:max_chars].rstrip()
        context_parts.append(block)
        total_chars += len(block) + 2

        source_key = f"{r.doc_id}_{r.chunk_index}"
        if source_key not in seen_sources:
            seen_sources.add(source_key)
            sources.append({
                "doc_id": r.doc_id,
                "filename": r.filename,
                "chunk_index": r.chunk_index,
                "page_number": r.page_number,
                "sheet_name": r.sheet_name,
                "distance": round(r.distance, 4),
                "ref": ref,
            })

    context = "\n\n".join(context_parts)
    used = len(context_parts)

    if ttl > 0 and used > 0:
        with _RAG_CACHE_LOCK:
            _RAG_RETRIEVAL_CACHE[cache_key] = (now, context, list(sources), used)
            _RAG_RETRIEVAL_CACHE.move_to_end(cache_key)
            while len(_RAG_RETRIEVAL_CACHE) > _RAG_CACHE_MAX:
                _RAG_RETRIEVAL_CACHE.popitem(last=False)

    return context, sources, used, False, ""


def ask(
    question:      str,
    top_k:         int | None = None,
    doc_id_filter: int | None = None,
    model:         str | None = None,
    think:         bool = False,
) -> RAGResult:
    """
    Answer a question using retrieved document evidence.

    Workflow:
      1. Embed the question (or reuse cached retrieval for repeated/similar queries).
      2. Retrieve top_k relevant chunks from ChromaDB (context-bounded).
      3. Build a grounded prompt with retrieved evidence.
      4. Call the local model (with bounded context and fast defaults).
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

    context, sources, chunks_used, _cache_hit, embed_err = _retrieve_context(
        question=question, top_k=top_k, doc_id_filter=doc_id_filter
    )
    if embed_err:
        return RAGResult(
            answer=f"Could not generate query embedding: {embed_err}",
            error=embed_err,
        )

    if chunks_used == 0:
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

    prompt = _build_rag_prompt(question, context, chunks_used)
    payload = _build_chat_payload(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        stream=False,
        think=think,
    )

    try:
        from backend.network_monitor import record_local_call
        record_local_call(config.ollama.chat_url, bytes_sent=len(prompt))
        resp = requests.post(
            config.ollama.chat_url,
            json=payload,
            timeout=_request_timeout_tuple(config.ollama.request_timeout),
        )
        resp.raise_for_status()
        answer = _strip_think_tags(resp.json()["message"]["content"])
    except requests.exceptions.ConnectionError:
        return RAGResult(
            answer="Ollama is not running. Start with: ollama serve",
            error="Ollama offline",
            sources=sources,
            chunks_used=chunks_used,
            model=model,
            has_evidence=True,
        )
    except requests.exceptions.Timeout:
        return RAGResult(
            answer=f"Model timed out after {config.ollama.request_timeout}s.",
            error="Timeout",
            sources=sources,
            chunks_used=chunks_used,
            model=model,
            has_evidence=True,
        )
    except Exception as exc:
        return RAGResult(
            answer=f"LLM call failed: {exc}",
            error=str(exc),
            sources=sources,
            chunks_used=chunks_used,
            model=model,
            has_evidence=True,
        )

    log_event("knowledge_base", "rag_query",
              {"question_len": len(question), "chunks_retrieved": chunks_used,
               "model": model, "answer_len": len(answer)})

    return RAGResult(
        answer       = answer,
        sources      = sources,
        chunks_used  = chunks_used,
        model        = model,
        has_evidence = True,
    )


def ask_stream(
    question:      str,
    top_k:         int | None = None,
    doc_id_filter: int | None = None,
    model:         str | None = None,
    think:         bool = False,
    meta_out:      dict | None = None,
) -> Iterator[str]:
    """
    Streaming version of ask() for responsive Streamlit UI output.
    Populates `meta_out` with answer, sources, chunks_used, model, has_evidence,
    duration_ms, ttft_ms, cache_hit, and error.
    """
    top_k = top_k or config.rag.top_k
    model = model or config.models.reasoning
    meta = meta_out if meta_out is not None else {}
    meta.update({
        "answer": "",
        "sources": [],
        "chunks_used": 0,
        "model": model,
        "has_evidence": False,
        "duration_ms": 0.0,
        "ttft_ms": 0.0,
        "cache_hit": False,
        "error": "",
    })

    if not question.strip():
        meta["error"] = "Empty question."
        meta["answer"] = "Please enter a question."
        return

    t0 = time.perf_counter()
    context, sources, chunks_used, cache_hit, embed_err = _retrieve_context(
        question=question, top_k=top_k, doc_id_filter=doc_id_filter
    )
    meta["cache_hit"] = cache_hit

    if embed_err:
        meta["error"] = embed_err
        meta["answer"] = f"Could not generate query embedding: {embed_err}"
        return

    if chunks_used == 0:
        log_event("knowledge_base", "rag_query",
                  {"question_len": len(question), "chunks_retrieved": 0})
        msg = (
            "No relevant passages were found in the knowledge base for this question. "
            "Please index documents first, or rephrase your question."
        )
        meta["answer"] = msg
        meta["has_evidence"] = False
        yield msg
        return

    meta["sources"] = sources
    meta["chunks_used"] = chunks_used
    meta["has_evidence"] = True

    prompt = _build_rag_prompt(question, context, chunks_used)
    payload = _build_chat_payload(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        stream=True,
        think=think,
    )

    think_filter = _ThinkStreamFilter()
    emitted: list[str] = []
    ttft_ms = 0.0

    try:
        from backend.network_monitor import record_local_call
        record_local_call(config.ollama.chat_url, bytes_sent=len(prompt))
        with requests.post(
            config.ollama.chat_url,
            json=payload,
            timeout=_request_timeout_tuple(config.ollama.request_timeout),
            stream=True,
        ) as resp:
            resp.raise_for_status()
            for raw_line in resp.iter_lines(decode_unicode=True):
                if not raw_line:
                    continue
                try:
                    chunk_obj = json.loads(raw_line)
                except ValueError:
                    continue
                if chunk_obj.get("error"):
                    raise ValueError(chunk_obj["error"])
                piece = (chunk_obj.get("message") or {}).get("content") or ""
                visible = think_filter.feed(piece)
                if visible:
                    if not emitted:
                        ttft_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                    emitted.append(visible)
                    yield visible
                if chunk_obj.get("done"):
                    break

        tail = think_filter.flush()
        if tail:
            if not emitted:
                ttft_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            emitted.append(tail)
            yield tail

        answer = "".join(emitted).strip()
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        meta["answer"] = answer
        meta["duration_ms"] = elapsed_ms
        meta["ttft_ms"] = ttft_ms
        log_event("knowledge_base", "rag_query",
                  {"question_len": len(question), "chunks_retrieved": chunks_used,
                   "model": model, "answer_len": len(answer)})
    except requests.exceptions.ConnectionError:
        meta["error"] = "Ollama offline"
        meta["answer"] = "Ollama is not running. Start with: ollama serve"
    except requests.exceptions.Timeout:
        meta["error"] = "Timeout"
        meta["answer"] = f"Model timed out after {config.ollama.request_timeout}s."
    except Exception as exc:
        meta["error"] = str(exc)
        meta["answer"] = f"LLM call failed: {exc}"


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
