"""
SOVEREIGN AI - Backend Package
Exposes the public API for all backend modules.
"""

from backend.configuration import config
from backend.model_registry import registry
from backend.model_router import detect_task_type, generate_response, check_model_availability
from backend.audit_logger import log_event, get_recent_events, export_csv
from backend.document_processor import extract, validate_upload, ExtractionResult
from backend.document_store import (
    insert_document, get_document_by_sha256, get_document_by_id,
    list_documents, delete_document, document_count, DocumentRecord,
    update_index_status, clear_index_status,
)
from backend.upload_manager import save_upload, delete_upload, process_upload, UploadResult
from backend.ocr_manager import check_ocr_status, configure_pytesseract, OCRStatus
from backend.vision_manager import check_vision_status, analyze_image, VisionStatus
from backend.rag import (
    chunk_document, DocumentChunk,
    embed_texts, embed_query, check_embed_model,
    get_collection, add_chunks, search_chunks,
    delete_document_chunks, collection_stats, chunk_exists,
    ask, index_document, delete_from_index, RAGResult,
)

__all__ = [
    # Phase 1
    "config", "registry",
    "detect_task_type", "generate_response", "check_model_availability",
    "log_event", "get_recent_events", "export_csv",
    # Phase 2
    "extract", "validate_upload", "ExtractionResult",
    "insert_document", "get_document_by_sha256", "get_document_by_id",
    "list_documents", "delete_document", "document_count", "DocumentRecord",
    "update_index_status", "clear_index_status",
    "save_upload", "delete_upload", "process_upload", "UploadResult",
    "check_ocr_status", "configure_pytesseract", "OCRStatus",
    # Phase 3
    "check_vision_status", "analyze_image", "VisionStatus",
    # Phase 4
    "chunk_document", "DocumentChunk",
    "embed_texts", "embed_query", "check_embed_model",
    "get_collection", "add_chunks", "search_chunks",
    "delete_document_chunks", "collection_stats", "chunk_exists",
    "ask", "index_document", "delete_from_index", "RAGResult",
]
