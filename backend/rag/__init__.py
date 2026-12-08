"""
SOVEREIGN AI - RAG Sub-package
Local Retrieval-Augmented Generation pipeline.
All embeddings, vector storage and inference run on-device.
"""

from backend.rag.chunker import chunk_document, DocumentChunk
from backend.rag.embedder import embed_texts, embed_query, check_embed_model
from backend.rag.vector_store import (
    get_collection, add_chunks, search_chunks,
    delete_document_chunks, collection_stats, chunk_exists,
)
from backend.rag.rag_manager import (
    ask, ask_stream, index_document, delete_from_index, clear_rag_cache, RAGResult,
)
from backend.rag.sync import (
    eligible_documents, reindex_document, purge_document_vectors,
    delete_document_everywhere, document_needs_reindex, compute_file_sha256,
)

__all__ = [
    "chunk_document", "DocumentChunk",
    "embed_texts", "embed_query", "check_embed_model",
    "get_collection", "add_chunks", "search_chunks",
    "delete_document_chunks", "collection_stats", "chunk_exists",
    "ask", "ask_stream", "index_document", "delete_from_index", "clear_rag_cache", "RAGResult",
    "eligible_documents", "reindex_document", "purge_document_vectors",
    "delete_document_everywhere", "document_needs_reindex", "compute_file_sha256",
]
