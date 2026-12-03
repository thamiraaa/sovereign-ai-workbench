"""
SOVEREIGN AI - Document Chunker
Splits extracted document text into overlapping chunks for RAG ingestion.
Preserves document ID, filename, page number, sheet name and chunk index.
No external API calls.
"""

from __future__ import annotations
from dataclasses import dataclass, field

from backend.configuration import config
from backend.utils import get_logger

_log = get_logger(__name__)


@dataclass
class DocumentChunk:
    """A single text chunk with full provenance metadata."""
    chunk_id:   str        # unique: "{doc_id}_{chunk_index}"
    doc_id:     int
    filename:   str
    text:       str
    chunk_index: int
    page_number: int       = 0    # 0 = unknown
    sheet_name:  str       = ""   # XLSX only
    word_count:  int       = 0
    char_count:  int       = 0

    def metadata(self) -> dict:
        """Return a flat dict suitable for ChromaDB metadata storage."""
        return {
            "doc_id":      self.doc_id,
            "filename":    self.filename,
            "chunk_index": self.chunk_index,
            "page_number": self.page_number,
            "sheet_name":  self.sheet_name,
            "word_count":  self.word_count,
            "char_count":  self.char_count,
        }


def chunk_document(
    doc_id:     int,
    filename:   str,
    text:       str,
    chunk_size: int | None = None,
    overlap:    int | None = None,
    page_number: int = 0,
    sheet_name:  str = "",
) -> list[DocumentChunk]:
    """
    Split document text into overlapping word-based chunks.

    - chunk_size: max words per chunk (default from config)
    - overlap: words shared between consecutive chunks (default from config)
    - page_number: page number from extraction (0 = unknown)
    - sheet_name: sheet name for XLSX documents

    Returns a list of DocumentChunk objects. Empty text returns [].
    Never raises.
    """
    chunk_size = chunk_size or config.rag.chunk_size
    overlap    = overlap    if overlap is not None else config.rag.chunk_overlap

    if overlap >= chunk_size:
        _log.warning("overlap (%d) >= chunk_size (%d); clamping overlap to chunk_size-1",
                     overlap, chunk_size)
        overlap = chunk_size - 1

    words = text.split()
    if not words:
        return []

    chunks: list[DocumentChunk] = []
    start = 0
    idx   = 0

    while start < len(words):
        end        = min(start + chunk_size, len(words))
        chunk_text = " ".join(words[start:end])
        chunks.append(DocumentChunk(
            chunk_id    = f"{doc_id}_{idx}",
            doc_id      = doc_id,
            filename    = filename,
            text        = chunk_text,
            chunk_index = idx,
            page_number = page_number,
            sheet_name  = sheet_name,
            word_count  = end - start,
            char_count  = len(chunk_text),
        ))
        idx   += 1
        start += chunk_size - overlap
        if start >= len(words):
            break

    _log.debug("Chunked doc_id=%d '%s' into %d chunks", doc_id, filename, len(chunks))
    return chunks


def chunk_extraction_result(
    doc_id:   int,
    filename: str,
    text:     str,
    sheet_names: list[str] | None = None,
    chunk_size:  int | None = None,
    overlap:     int | None = None,
) -> list[DocumentChunk]:
    """
    Chunk a full extraction result, splitting by sheet for XLSX documents.
    For non-XLSX documents, delegates directly to chunk_document.
    """
    if not sheet_names:
        return chunk_document(doc_id, filename, text,
                              chunk_size=chunk_size, overlap=overlap)

    all_chunks: list[DocumentChunk] = []
    global_idx = 0

    for sheet_name in sheet_names:
        # Extract the section for this sheet from the combined text
        marker = f"[Sheet: {sheet_name}]"
        start  = text.find(marker)
        if start == -1:
            continue
        # Find the next sheet marker or end of text
        next_markers = [text.find(f"[Sheet: {s}]", start + 1)
                        for s in sheet_names if s != sheet_name]
        next_pos = min((p for p in next_markers if p > start), default=len(text))
        section  = text[start:next_pos].strip()

        sheet_chunks = chunk_document(
            doc_id, filename, section,
            chunk_size=chunk_size, overlap=overlap,
            sheet_name=sheet_name,
        )
        # Re-index to maintain global uniqueness
        for c in sheet_chunks:
            c.chunk_index = global_idx
            c.chunk_id    = f"{doc_id}_{global_idx}"
            global_idx   += 1
        all_chunks.extend(sheet_chunks)

    return all_chunks
