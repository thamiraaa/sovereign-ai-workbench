"""
SOVEREIGN AI - Attachment Extraction Cache & Fast Top-K Retriever
Parses uploaded workbench attachments once per unique file hash and retrieves
only the top-K relevant chunks for each user query in milliseconds.
"""

from __future__ import annotations

import hashlib
import math
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

from backend.document_processor import extract, validate_upload
from backend.vision_manager import analyze_image

_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg"})

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
    "for", "from", "had", "has", "have", "how", "i", "in", "is", "it", "its",
    "me", "my", "of", "on", "or", "please", "tell", "that", "the", "their",
    "them", "there", "these", "this", "to", "us", "was", "we", "were", "what",
    "when", "where", "which", "who", "why", "will", "with", "would", "you",
    "your", "about", "into", "file", "document", "pdf", "attached",
})

_BROAD_QUERY_RE = re.compile(
    r"\b(?:summari[sz]e|summary|overview|highlights?|key\s+points|main\s+points|"
    r"key\s+takeaways|table\s+of\s+contents|contents|what\s+is\s+this|"
    r"what\s+does\s+this\s+(?:document|file|pdf)\s+cover)\b",
    re.IGNORECASE,
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_SECTION_SPLIT_RE = re.compile(r"\n\n(?=\[(?:Page \d+|Sheet: ))")
_HEADER_RE = re.compile(r"^(\[(?:Page \d+|Sheet: [^\]]+)\])\s*")

_MAX_CACHE_ENTRIES = 8
_CACHE_LOCK = threading.Lock()
_ATTACHMENT_CACHE: OrderedDict[str, "CachedAttachment"] = OrderedDict()


@dataclass
class CachedAttachment:
    """Cached extraction and pre-chunked representation of an attached file."""
    sha256: str
    filename: str
    size_bytes: int
    is_image: bool = False
    word_count: int = 0
    page_count: int = 0
    chunks: list[str] = field(default_factory=list)
    vision_model: str = ""
    parse_ms: float = 0.0
    error: str = ""
    success: bool = True


def compute_sha256(raw_bytes: bytes) -> str:
    """Return hex SHA-256 digest for raw file bytes."""
    return hashlib.sha256(raw_bytes).hexdigest()


def split_text_into_chunks(
    text: str,
    chunk_words: int = 220,
    overlap_words: int = 30,
) -> list[str]:
    """
    Split extracted document text into overlapping word-bounded chunks while
    preserving [Page N] and [Sheet: ...] provenance headers on every chunk.
    """
    if not text or not text.strip():
        return []

    if overlap_words >= chunk_words:
        overlap_words = max(0, chunk_words - 1)

    sections = _SECTION_SPLIT_RE.split(text.strip())
    chunks: list[str] = []

    for section in sections:
        sec = section.strip()
        if not sec:
            continue

        header_match = _HEADER_RE.match(sec)
        header = header_match.group(1) if header_match else ""
        body = sec[header_match.end():].strip() if header_match else sec

        words = body.split()
        if not words:
            if header:
                chunks.append(header)
            continue

        if len(words) <= chunk_words:
            chunks.append(f"{header}\n{body}".strip() if header else body)
            continue

        step = max(1, chunk_words - overlap_words)
        start = 0
        while start < len(words):
            end = min(start + chunk_words, len(words))
            piece = " ".join(words[start:end])
            chunks.append(f"{header}\n{piece}".strip() if header else piece)
            if end >= len(words):
                break
            start += step

    return chunks


def get_or_extract_attachment(
    raw_bytes: bytes,
    filename: str,
    file_hash: str | None = None,
) -> tuple[CachedAttachment, bool]:
    """
    Return (CachedAttachment, cache_hit) for the given file bytes.
    Parses and chunks the file only once per SHA-256 content hash.
    """
    err = validate_upload(filename, len(raw_bytes))
    if err:
        return CachedAttachment(
            sha256="",
            filename=filename,
            size_bytes=len(raw_bytes),
            error=err,
            success=False,
        ), False

    digest = file_hash or compute_sha256(raw_bytes)
    with _CACHE_LOCK:
        cached = _ATTACHMENT_CACHE.get(digest)
        if cached is not None:
            _ATTACHMENT_CACHE.move_to_end(digest)
            return cached, True

    t0 = time.perf_counter()
    ext = Path(filename).suffix.lower()

    if ext in _IMAGE_EXTENSIONS:
        vis = analyze_image(
            raw_bytes,
            prompt="Describe all industrial equipment, text, and observations in this image.",
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        if vis.get("verified"):
            summary_chunk = f"[Vision analysis of {filename} via {vis['model']}]:\n{vis['text']}"
            entry = CachedAttachment(
                sha256=digest,
                filename=filename,
                size_bytes=len(raw_bytes),
                is_image=True,
                word_count=len(vis["text"].split()),
                page_count=1,
                chunks=[summary_chunk],
                vision_model=vis.get("model", ""),
                parse_ms=elapsed_ms,
                success=True,
            )
            _store_cached(digest, entry)
            return entry, False
        return CachedAttachment(
            sha256=digest,
            filename=filename,
            size_bytes=len(raw_bytes),
            is_image=True,
            parse_ms=elapsed_ms,
            error=f"Image analysis unavailable: {vis.get('text', 'unknown error')}",
            success=False,
        ), False

    ext_res = extract(raw_bytes, filename)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    if not ext_res.success:
        return CachedAttachment(
            sha256=digest,
            filename=filename,
            size_bytes=len(raw_bytes),
            parse_ms=elapsed_ms,
            error=ext_res.error or "Could not extract text from file.",
            success=False,
        ), False

    chunks = split_text_into_chunks(ext_res.text)
    entry = CachedAttachment(
        sha256=digest,
        filename=filename,
        size_bytes=len(raw_bytes),
        is_image=False,
        word_count=ext_res.word_count,
        page_count=ext_res.page_count,
        chunks=chunks,
        parse_ms=elapsed_ms,
        success=True,
    )
    _store_cached(digest, entry)
    return entry, False


def _store_cached(digest: str, entry: CachedAttachment) -> None:
    with _CACHE_LOCK:
        _ATTACHMENT_CACHE[digest] = entry
        _ATTACHMENT_CACHE.move_to_end(digest)
        while len(_ATTACHMENT_CACHE) > _MAX_CACHE_ENTRIES:
            _ATTACHMENT_CACHE.popitem(last=False)


def clear_attachment_cache() -> None:
    """Clear the in-memory attachment cache (primarily for tests)."""
    with _CACHE_LOCK:
        _ATTACHMENT_CACHE.clear()


def _tokenize_query(text: str) -> list[str]:
    tokens = _TOKEN_RE.findall(text.lower())
    filtered = [t for t in tokens if len(t) > 1 and t not in _STOPWORDS]
    return filtered or tokens


def retrieve_relevant_chunks(
    chunks: list[str],
    query: str,
    top_k: int = 4,
    max_chars: int = 3_600,
) -> list[str]:
    """
    Select up to `top_k` relevant chunks bounded by `max_chars` using fast
    in-memory BM25 scoring. Falls back to evenly spaced representative chunks
    for broad summary queries or zero-overlap queries.
    """
    if not chunks:
        return []

    if len(chunks) <= top_k and sum(len(c) for c in chunks) <= max_chars:
        return list(chunks)

    query_terms = _tokenize_query(query)
    is_broad = bool(_BROAD_QUERY_RE.search(query))

    chosen_indices: list[int] = []
    if not is_broad and query_terms:
        n_docs = len(chunks)
        doc_tokens: list[list[str]] = []
        doc_tf: list[dict[str, int]] = []
        df: dict[str, int] = {}

        for ch in chunks:
            toks = _TOKEN_RE.findall(ch.lower())
            doc_tokens.append(toks)
            counts: dict[str, int] = {}
            for t in toks:
                counts[t] = counts.get(t, 0) + 1
            doc_tf.append(counts)
            for term in set(query_terms):
                if term in counts:
                    df[term] = df.get(term, 0) + 1

        avgdl = sum(len(t) for t in doc_tokens) / max(1, n_docs)
        k1 = 1.5
        b = 0.75
        q_lower = " ".join(query_terms)

        scored: list[tuple[float, int]] = []
        for idx, counts in enumerate(doc_tf):
            dl = len(doc_tokens[idx]) or 1
            score = 0.0
            for term in set(query_terms):
                tf = counts.get(term, 0)
                if tf == 0:
                    continue
                n_df = df.get(term, 0)
                idf = math.log((n_docs - n_df + 0.5) / (n_df + 0.5) + 1.0)
                denom = tf + k1 * (1.0 - b + b * (dl / avgdl))
                score += idf * (tf * (k1 + 1.0)) / denom
            if score > 0.0 and len(query_terms) >= 2 and q_lower in chunks[idx].lower():
                score *= 1.25
            if score > 0.0:
                scored.append((score, idx))

        if scored:
            scored.sort(key=lambda item: (-item[0], item[1]))
            chosen_indices = sorted(idx for _, idx in scored[:top_k])

    if not chosen_indices:
        # Representative sampling across document (beginning + evenly spaced sections)
        count = min(top_k, len(chunks))
        if count == 1:
            chosen_indices = [0]
        else:
            step = (len(chunks) - 1) / (count - 1)
            chosen_indices = sorted({round(i * step) for i in range(count)})

    selected: list[str] = []
    total_chars = 0
    for idx in chosen_indices:
        chunk_text = chunks[idx]
        if total_chars + len(chunk_text) <= max_chars:
            selected.append(chunk_text)
            total_chars += len(chunk_text) + 2
        elif not selected:
            selected.append(chunk_text[:max_chars].rstrip())
            break
        else:
            break

    return selected


def build_bounded_history(
    messages: list[dict],
    max_messages: int = 4,
    max_chars: int = 1_200,
) -> list[dict]:
    """
    Build a compact recent conversation history slice for Ollama /api/chat
    so multi-turn chat keeps context without bloating prompt prefill time.
    """
    if not messages or max_messages <= 0 or max_chars <= 0:
        return []

    recent = [
        m for m in messages[-max_messages:]
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]
    bounded: list[dict] = []
    total = 0
    for m in reversed(recent):
        content = str(m["content"]).strip()
        if len(content) > 500:
            content = content[:500].rstrip() + "..."
        if total + len(content) > max_chars and bounded:
            break
        bounded.append({"role": m["role"], "content": content})
        total += len(content)

    bounded.reverse()
    return bounded
