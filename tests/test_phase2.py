"""
SOVEREIGN AI - Phase 2 Tests
Run: python -m pytest tests/test_phase2.py -v
"""

import sys
import io
import hashlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest


# ══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION — Phase 2 sections
# ══════════════════════════════════════════════════════════════════════════════

class TestConfigPhase2:
    def setup_method(self):
        from backend.configuration import config
        self.cfg = config

    def test_docs_db_under_logs(self):
        assert self.cfg.paths.docs_db.parent == self.cfg.paths.logs

    def test_allowed_extensions_has_xlsx(self):
        assert ".xlsx" in self.cfg.documents.allowed_extensions

    def test_allowed_extensions_complete(self):
        required = {".pdf", ".docx", ".txt", ".csv", ".xlsx", ".png", ".jpg", ".jpeg"}
        assert required.issubset(self.cfg.documents.allowed_extensions)

    def test_ocr_section_exists(self):
        assert hasattr(self.cfg, "ocr")
        assert hasattr(self.cfg.ocr, "tesseract_cmd")
        assert hasattr(self.cfg.ocr, "dpi")

    def test_vision_section_exists(self):
        assert hasattr(self.cfg, "vision")
        assert self.cfg.vision.model == "moondream:1.8b"

    def test_documents_section_exists(self):
        assert hasattr(self.cfg, "documents")
        assert self.cfg.documents.max_upload_bytes == 50 * 1024 * 1024

    def test_toml_file_exists(self):
        from backend.configuration import _ROOT
        assert (_ROOT / "sovereign.toml").exists()

    def test_ollama_url_from_config(self):
        assert self.cfg.ollama.base_url == "http://localhost:11434"
        assert self.cfg.ollama.chat_url.startswith("http://localhost")


# ══════════════════════════════════════════════════════════════════════════════
# OCR MANAGER
# ══════════════════════════════════════════════════════════════════════════════

class TestOCRManager:
    def test_returns_ocrstatus(self):
        from backend.ocr_manager import check_ocr_status, OCRStatus
        assert isinstance(check_ocr_status(), OCRStatus)

    def test_has_required_fields(self):
        from backend.ocr_manager import check_ocr_status
        s = check_ocr_status()
        for attr in ("available", "version", "executable_path", "message", "install_cmd"):
            assert hasattr(s, attr)

    def test_available_is_bool(self):
        from backend.ocr_manager import check_ocr_status
        assert isinstance(check_ocr_status().available, bool)

    def test_install_cmd_is_winget(self):
        from backend.ocr_manager import check_ocr_status
        s = check_ocr_status()
        assert "winget" in s.install_cmd.lower()
        assert "Tesseract" in s.install_cmd

    def test_configure_pytesseract_returns_bool(self):
        from backend.ocr_manager import configure_pytesseract
        assert isinstance(configure_pytesseract(), bool)

    def test_ocr_image_bytes_returns_string(self):
        from backend.ocr_manager import ocr_image_bytes
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (100, 30), color=(255, 255, 255)).save(buf, format="PNG")
        result = ocr_image_bytes(buf.getvalue())
        assert isinstance(result, str)

    def test_ocr_pil_image_returns_string(self):
        from backend.ocr_manager import ocr_pil_image
        from PIL import Image
        img = Image.new("RGB", (100, 30), color=(255, 255, 255))
        assert isinstance(ocr_pil_image(img), str)

    def test_not_installed_message_helpful(self):
        from backend.ocr_manager import check_ocr_status
        s = check_ocr_status()
        if not s.available:
            assert "Tesseract" in s.message
            assert "install" in s.message.lower()

    def test_installed_has_version_and_path(self):
        from backend.ocr_manager import check_ocr_status
        s = check_ocr_status()
        if s.available:
            assert len(s.version) > 0
            assert len(s.executable_path) > 0


# ══════════════════════════════════════════════════════════════════════════════
# VISION MANAGER
# ══════════════════════════════════════════════════════════════════════════════

class TestVisionManager:
    def test_returns_visionstatus(self):
        from backend.vision_manager import check_vision_status, VisionStatus
        assert isinstance(check_vision_status(), VisionStatus)

    def test_has_required_fields(self):
        from backend.vision_manager import check_vision_status
        s = check_vision_status()
        for attr in ("available", "model", "message"):
            assert hasattr(s, attr)

    def test_model_is_moondream(self):
        from backend.vision_manager import check_vision_status
        assert check_vision_status().model == "moondream:1.8b"

    def test_available_is_bool(self):
        from backend.vision_manager import check_vision_status
        assert isinstance(check_vision_status().available, bool)

    def test_not_installed_has_pull_cmd(self):
        from backend.vision_manager import check_vision_status
        s = check_vision_status()
        if not s.available:
            assert "ollama pull" in s.pull_cmd
            assert "moondream" in s.pull_cmd

    def test_analyze_image_ollama_offline_returns_dict(self):
        from backend.vision_manager import analyze_image
        from unittest.mock import patch
        import requests as req
        with patch("requests.get", side_effect=req.exceptions.ConnectionError("offline")):
            result = analyze_image(b"fake_bytes")
        assert isinstance(result, dict)
        assert result["verified"] is False

    def test_analyze_image_not_installed_no_raise(self):
        from backend.vision_manager import check_vision_status, analyze_image
        if not check_vision_status().available:
            result = analyze_image(b"fake_bytes")
            assert result["success"] is False
            assert isinstance(result["text"], str)


# ══════════════════════════════════════════════════════════════════════════════
# DOCUMENT STORE
# ══════════════════════════════════════════════════════════════════════════════

class TestDocumentStore:
    def setup_method(self):
        from backend.document_store import _conn
        with _conn() as c:
            c.execute("DELETE FROM documents WHERE filename LIKE 'test_%'")
            c.commit()

    def test_insert_and_retrieve_by_sha256(self):
        from backend.document_store import insert_document, get_document_by_sha256
        sha = hashlib.sha256(b"store_test_1").hexdigest()
        doc_id = insert_document(
            filename="test_doc.txt", safe_filename="test_doc.txt",
            extension=".txt", size_bytes=100, sha256=sha,
            upload_path="/tmp/test_doc.txt",
        )
        assert doc_id is not None
        record = get_document_by_sha256(sha)
        assert record is not None
        assert record.filename == "test_doc.txt"

    def test_duplicate_sha256_returns_none(self):
        from backend.document_store import insert_document
        sha = hashlib.sha256(b"store_dup_test").hexdigest()
        insert_document(
            filename="test_dup.txt", safe_filename="test_dup.txt",
            extension=".txt", size_bytes=50, sha256=sha,
            upload_path="/tmp/test_dup.txt",
        )
        result = insert_document(
            filename="test_dup.txt", safe_filename="test_dup.txt",
            extension=".txt", size_bytes=50, sha256=sha,
            upload_path="/tmp/test_dup.txt",
        )
        assert result is None

    def test_get_by_id(self):
        from backend.document_store import insert_document, get_document_by_id
        sha = hashlib.sha256(b"store_by_id_test").hexdigest()
        doc_id = insert_document(
            filename="test_byid.txt", safe_filename="test_byid.txt",
            extension=".txt", size_bytes=80, sha256=sha,
            upload_path="/tmp/test_byid.txt",
        )
        record = get_document_by_id(doc_id)
        assert record is not None
        assert record.id == doc_id

    def test_list_documents_returns_list(self):
        from backend.document_store import list_documents
        assert isinstance(list_documents(limit=10), list)

    def test_delete_document(self):
        from backend.document_store import insert_document, delete_document, get_document_by_id
        sha = hashlib.sha256(b"store_delete_test").hexdigest()
        doc_id = insert_document(
            filename="test_delete.txt", safe_filename="test_delete.txt",
            extension=".txt", size_bytes=60, sha256=sha,
            upload_path="/tmp/test_delete.txt",
        )
        assert delete_document(doc_id) is True
        assert get_document_by_id(doc_id) is None

    def test_document_count_is_int(self):
        from backend.document_store import document_count
        assert isinstance(document_count(), int)

    def test_record_fields_stored_correctly(self):
        from backend.document_store import insert_document, get_document_by_id
        sha = hashlib.sha256(b"store_fields_test").hexdigest()
        doc_id = insert_document(
            filename="test_fields.pdf", safe_filename="test_fields.pdf",
            extension=".pdf", size_bytes=2048, sha256=sha,
            upload_path="/tmp/test_fields.pdf",
            page_count=3, word_count=500, extraction_ok=True,
        )
        r = get_document_by_id(doc_id)
        assert r.page_count == 3
        assert r.word_count == 500
        assert r.extraction_ok is True
        assert r.size_kb == pytest.approx(2.0, abs=0.1)

    def test_missing_id_returns_none(self):
        from backend.document_store import get_document_by_id
        assert get_document_by_id(999999) is None


# ══════════════════════════════════════════════════════════════════════════════
# UPLOAD MANAGER
# ══════════════════════════════════════════════════════════════════════════════

class TestUploadManager:
    def test_validate_valid_pdf(self):
        from backend.upload_manager import validate_upload
        assert validate_upload("report.pdf", 1024) == ""

    def test_validate_valid_xlsx(self):
        from backend.upload_manager import validate_upload
        assert validate_upload("data.xlsx", 2048) == ""

    def test_validate_invalid_extension(self):
        from backend.upload_manager import validate_upload
        err = validate_upload("file.exe", 100)
        assert err != "" and ".exe" in err

    def test_validate_too_large(self):
        from backend.upload_manager import validate_upload
        err = validate_upload("big.pdf", 60 * 1024 * 1024)
        assert err != "" and "50 MB" in err

    def test_safe_filename_spaces(self):
        from backend.upload_manager import _safe_filename
        assert _safe_filename("My Report 2024.pdf") == "My_Report_2024.pdf"

    def test_safe_filename_preserves_extension(self):
        from backend.upload_manager import _safe_filename
        assert _safe_filename("test file.xlsx").endswith(".xlsx")

    def test_safe_filename_strips_unsafe_chars(self):
        from backend.upload_manager import _safe_filename
        result = _safe_filename('file<>:"/\\|?*.txt')
        for ch in '<>:"/\\|?*':
            assert ch not in result

    def test_safe_filename_truncates_long_stem(self):
        from backend.upload_manager import _safe_filename
        result = _safe_filename("a" * 200 + ".pdf")
        assert len(Path(result).stem) <= 100

    def test_process_upload_invalid_extension(self):
        from backend.upload_manager import process_upload
        result = process_upload(b"data", "file.exe")
        assert result["success"] is False
        assert result["error"] != ""

    def test_process_upload_oversized(self):
        from backend.upload_manager import process_upload
        result = process_upload(b"x" * (51 * 1024 * 1024), "big.pdf")
        assert result["success"] is False
        assert "50 MB" in result["error"]

    def test_process_upload_txt_succeeds(self):
        from backend.upload_manager import process_upload, delete_upload
        from backend.document_store import get_document_by_sha256, delete_document
        content = b"SOVEREIGN Phase 2 upload test content unique 99887"
        sha = hashlib.sha256(content).hexdigest()
        existing = get_document_by_sha256(sha)
        if existing:
            delete_document(existing.id)
            Path(existing.upload_path).unlink(missing_ok=True)
        result = process_upload(content, "test_upload_p2.txt")
        assert result["success"] is True
        assert result["doc_id"] is not None
        assert result["result"].success is True
        delete_upload(result["doc_id"])

    def test_process_upload_duplicate_detected(self):
        from backend.upload_manager import process_upload, delete_upload
        from backend.document_store import get_document_by_sha256, delete_document
        content = b"SOVEREIGN duplicate detection test content unique 55443"
        sha = hashlib.sha256(content).hexdigest()
        existing = get_document_by_sha256(sha)
        if existing:
            delete_document(existing.id)
            Path(existing.upload_path).unlink(missing_ok=True)
        r1 = process_upload(content, "test_dup_p2.txt")
        assert r1["success"] is True
        r2 = process_upload(content, "test_dup_p2.txt")
        assert r2["success"] is True
        assert r2["duplicate"] is True
        delete_upload(r1["doc_id"])

    def test_delete_upload_removes_file_and_record(self):
        from backend.upload_manager import process_upload, delete_upload
        from backend.document_store import get_document_by_sha256, delete_document, get_document_by_id
        content = b"SOVEREIGN delete test content unique 77665"
        sha = hashlib.sha256(content).hexdigest()
        existing = get_document_by_sha256(sha)
        if existing:
            delete_document(existing.id)
            Path(existing.upload_path).unlink(missing_ok=True)
        result = process_upload(content, "test_del_p2.txt")
        assert result["success"] is True
        doc_id = result["doc_id"]
        upload = result["upload"]          # UploadResult dataclass
        upload_path = Path(upload.upload_path)
        ok, msg = delete_upload(doc_id)
        assert ok is True
        assert not upload_path.exists()
        assert get_document_by_id(doc_id) is None


# ══════════════════════════════════════════════════════════════════════════════
# DOCUMENT PROCESSOR — XLSX + updated extractors
# ══════════════════════════════════════════════════════════════════════════════

class TestDocumentProcessorPhase2:
    def _make_xlsx(self, sheets: dict) -> bytes:
        import openpyxl
        wb = openpyxl.Workbook()
        first = True
        for name, rows in sheets.items():
            if first:
                ws = wb.active
                ws.title = name
                first = False
            else:
                ws = wb.create_sheet(name)
            for row in rows:
                ws.append(row)
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def test_xlsx_single_sheet(self):
        from backend.document_processor import extract
        data = self._make_xlsx({"Equipment": [["Name", "Status"], ["Pump A", "OK"], ["Valve B", "WARN"]]})
        result = extract(data, "equip.xlsx")
        assert result.success
        assert "Equipment" in result.text
        assert "Pump A" in result.text
        assert result.page_count == 1
        assert "Equipment" in result.sheet_names

    def test_xlsx_multi_sheet(self):
        from backend.document_processor import extract
        data = self._make_xlsx({
            "Sheet1": [["alpha", "beta"]],
            "Sheet2": [["gamma", "delta"]],
        })
        result = extract(data, "multi.xlsx")
        assert result.success
        assert "Sheet1" in result.text
        assert "Sheet2" in result.text
        assert result.page_count == 2
        assert len(result.sheet_names) == 2

    def test_xlsx_empty_workbook_warns(self):
        import openpyxl
        wb = openpyxl.Workbook()
        buf = io.BytesIO()
        wb.save(buf)
        from backend.document_processor import extract
        result = extract(buf.getvalue(), "empty.xlsx")
        assert not result.success
        assert len(result.warnings) > 0

    def test_supported_extensions_has_xlsx(self):
        from backend.document_processor import SUPPORTED_EXTENSIONS
        assert ".xlsx" in SUPPORTED_EXTENSIONS

    def test_validate_upload_xlsx(self):
        from backend.document_processor import validate_upload
        assert validate_upload("data.xlsx", 1024) == ""

    def test_pdf_extractor_uses_pymupdf(self):
        import inspect
        import backend.document_processor as dp
        src = inspect.getsource(dp._extract_pdf)
        assert "pymupdf" in src
        # Confirm the actual import statement uses pymupdf, not fitz
        import_lines = [l.strip() for l in src.splitlines() if l.strip().startswith("import ")]
        assert any("pymupdf" in l for l in import_lines)
        assert not any(l == "import fitz" for l in import_lines)

    def test_txt_extraction_works(self):
        from backend.document_processor import extract
        result = extract(b"Hello SOVEREIGN Phase 2", "test.txt")
        assert result.success
        assert "SOVEREIGN" in result.text

    def test_csv_extraction_works(self):
        from backend.document_processor import extract
        result = extract(b"col1,col2\nval1,val2", "test.csv")
        assert result.success
        assert "val1" in result.text

    def test_docx_extraction_works(self):
        from docx import Document
        from backend.document_processor import extract
        doc = Document()
        doc.add_paragraph("SOVEREIGN Phase 2 DOCX test.")
        buf = io.BytesIO()
        doc.save(buf)
        result = extract(buf.getvalue(), "test.docx")
        assert result.success
        assert "SOVEREIGN" in result.text

    def test_image_without_tesseract_returns_error(self):
        from backend.ocr_manager import check_ocr_status
        from backend.document_processor import extract
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (100, 30), color=(255, 255, 255)).save(buf, format="PNG")
        result = extract(buf.getvalue(), "test.png")
        if not check_ocr_status().available:
            assert result.error != ""
            assert "Tesseract" in result.error
        else:
            assert isinstance(result.text, str)

    def test_unsupported_extension_errors(self):
        from backend.document_processor import extract
        result = extract(b"data", "file.xyz")
        assert result.error != ""
        assert not result.success

    def test_extraction_result_has_ocr_used(self):
        from backend.document_processor import ExtractionResult
        r = ExtractionResult(filename="f.txt", extension=".txt", text="hello")
        assert hasattr(r, "ocr_used")
        assert r.ocr_used is False

    def test_extraction_result_has_sheet_names(self):
        from backend.document_processor import ExtractionResult
        r = ExtractionResult(filename="f.xlsx", extension=".xlsx", text="data")
        assert hasattr(r, "sheet_names")
        assert isinstance(r.sheet_names, list)


# ══════════════════════════════════════════════════════════════════════════════
# FRONTEND — hardcoded URL removal verification
# ══════════════════════════════════════════════════════════════════════════════

class TestFrontendConfigCleanup:
    def test_app_py_no_hardcoded_ollama_url(self):
        from backend.configuration import _ROOT
        src = (_ROOT / "frontend" / "app.py").read_text(encoding="utf-8")
        assert 'OLLAMA_URL = "http://localhost:11434"' not in src

    def test_app_py_imports_config(self):
        from backend.configuration import _ROOT
        src = (_ROOT / "frontend" / "app.py").read_text(encoding="utf-8")
        assert "from backend.configuration import config" in src

    def test_app_py_uses_config_chat_url(self):
        from backend.configuration import _ROOT
        src = (_ROOT / "frontend" / "app.py").read_text(encoding="utf-8")
        assert "config.ollama.chat_url" in src

    def test_health_py_no_hardcoded_base(self):
        from backend.configuration import _ROOT
        src = (_ROOT / "frontend" / "health.py").read_text(encoding="utf-8")
        assert 'OLLAMA_BASE = "http://localhost:11434"' not in src

    def test_health_py_imports_config(self):
        from backend.configuration import _ROOT
        src = (_ROOT / "frontend" / "health.py").read_text(encoding="utf-8")
        assert "from backend.configuration import config" in src

    def test_app_py_accepts_multiple_uploads(self):
        from backend.configuration import _ROOT
        src = (_ROOT / "frontend" / "app.py").read_text(encoding="utf-8")
        assert "accept_multiple_files=True" in src

    def test_app_py_supports_xlsx_upload(self):
        from backend.configuration import _ROOT
        src = (_ROOT / "frontend" / "app.py").read_text(encoding="utf-8")
        assert "xlsx" in src
