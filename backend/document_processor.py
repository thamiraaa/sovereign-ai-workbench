"""
SOVEREIGN AI - Document Processor
Local extraction pipeline: PDF, DOCX, TXT, CSV, XLSX, PNG/JPG.
No external API calls. All processing is on-device.
"""

from __future__ import annotations
import io
from pathlib import Path
from dataclasses import dataclass, field

from backend.configuration import config

# Derive constants from config so document_processor stays in sync
SUPPORTED_EXTENSIONS: frozenset = config.documents.allowed_extensions
MAX_FILE_BYTES: int = config.documents.max_upload_bytes


# ── Result type ───────────────────────────────────────────────────────────────

@dataclass
class ExtractionResult:
    filename:   str
    extension:  str
    text:       str
    page_count: int        = 0
    word_count: int        = 0
    warnings:   list[str]  = field(default_factory=list)
    error:      str        = ""
    ocr_used:   bool       = False
    sheet_names: list[str] = field(default_factory=list)  # XLSX only

    @property
    def success(self) -> bool:
        return not self.error and bool(self.text.strip())


# ── Validation ────────────────────────────────────────────────────────────────

def validate_upload(filename: str, size_bytes: int) -> str:
    """Return an error string or empty string if valid."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        return (
            f"Unsupported file type '{ext}'. "
            f"Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )
    if size_bytes > MAX_FILE_BYTES:
        limit_mb = MAX_FILE_BYTES / (1024 * 1024)
        actual_mb = size_bytes / (1024 * 1024)
        return f"File exceeds {limit_mb:.0f} MB limit ({actual_mb:.1f} MB)."
    return ""


# ── Dispatch ──────────────────────────────────────────────────────────────────

def extract(file_bytes: bytes, filename: str) -> ExtractionResult:
    """
    Dispatch to the correct extractor based on file extension.
    Returns ExtractionResult with .text populated or .error set.
    """
    ext = Path(filename).suffix.lower()
    result = ExtractionResult(filename=filename, extension=ext, text="")

    try:
        if ext == ".pdf":
            _extract_pdf(file_bytes, result)
        elif ext == ".txt":
            _extract_txt(file_bytes, result)
        elif ext == ".docx":
            _extract_docx(file_bytes, result)
        elif ext == ".csv":
            _extract_csv(file_bytes, result)
        elif ext == ".xlsx":
            _extract_xlsx(file_bytes, result)
        elif ext in {".png", ".jpg", ".jpeg"}:
            _extract_image(file_bytes, result)
        else:
            result.error = f"No extractor for extension '{ext}'."
    except Exception as exc:
        result.error = f"Extraction failed: {exc}"

    if result.text:
        result.word_count = len(result.text.split())

    return result


# ── Extractors ────────────────────────────────────────────────────────────────

def _extract_pdf(data: bytes, result: ExtractionResult) -> None:
    import pymupdf  # replaces deprecated `import fitz`

    doc = pymupdf.open(stream=data, filetype="pdf")
    result.page_count = len(doc)
    pages = []
    for page_num, page in enumerate(doc, start=1):
        text = page.get_text("text").strip()
        if text:
            pages.append(f"[Page {page_num}]\n{text}")
    doc.close()

    if pages:
        result.text = "\n\n".join(pages)
    else:
        result.warnings.append(
            "No selectable text found. Attempting OCR on rendered pages."
        )
        result.text = _ocr_pdf(data, result)


def _ocr_pdf(data: bytes, result: ExtractionResult) -> str:
    from backend.ocr_manager import check_ocr_status, ocr_pil_image

    if not check_ocr_status().available:
        result.warnings.append(
            "Tesseract not installed — OCR skipped. "
            "Install with: winget install UB-Mannheim.TesseractOCR"
        )
        return ""

    try:
        import pymupdf
        from PIL import Image

        doc = pymupdf.open(stream=data, filetype="pdf")
        pages = []
        for page_num, page in enumerate(doc, start=1):
            pix = page.get_pixmap(dpi=config.ocr.dpi)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            text = ocr_pil_image(img)
            if text:
                pages.append(f"[Page {page_num} — OCR]\n{text}")
        doc.close()
        if pages:
            result.ocr_used = True
        return "\n\n".join(pages)
    except Exception as exc:
        result.warnings.append(f"OCR error: {exc}")
        return ""


def _extract_txt(data: bytes, result: ExtractionResult) -> None:
    for encoding in ("utf-8", "latin-1", "cp1252"):
        try:
            result.text = data.decode(encoding)
            result.page_count = 1
            return
        except UnicodeDecodeError:
            continue
    result.error = "Could not decode text file with utf-8, latin-1, or cp1252."


def _extract_docx(data: bytes, result: ExtractionResult) -> None:
    from docx import Document

    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            row_cells = [c.text.strip().replace("\n", " ") for c in row.cells]
            if any(row_cells):
                parts.append(" | ".join(row_cells))
    result.text = "\n".join(parts)
    result.page_count = 1  # python-docx does not expose page count


def _extract_csv(data: bytes, result: ExtractionResult) -> None:
    import pandas as pd

    df = pd.read_csv(io.BytesIO(data))
    result.text = df.to_string(index=False)
    result.page_count = 1


def _extract_xlsx(data: bytes, result: ExtractionResult) -> None:
    """
    Extract text from all sheets of an XLSX workbook using openpyxl.
    Preserves sheet names and row/column structure.
    """
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    result.sheet_names = wb.sheetnames
    result.page_count = len(wb.sheetnames)

    sections = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = []
        for row in ws.iter_rows(values_only=True):
            # Skip entirely empty rows
            if any(cell is not None for cell in row):
                rows.append("\t".join("" if c is None else str(c) for c in row))
        if rows:
            sections.append(f"[Sheet: {sheet_name}]\n" + "\n".join(rows))

    wb.close()
    result.text = "\n\n".join(sections)
    if not result.text.strip():
        result.warnings.append("XLSX workbook appears to be empty.")


def _extract_image(data: bytes, result: ExtractionResult) -> None:
    from backend.ocr_manager import check_ocr_status, ocr_image_bytes

    status = check_ocr_status()
    if not status.available:
        result.error = (
            "Tesseract OCR is required for image text extraction but is not installed. "
            "Install with: winget install UB-Mannheim.TesseractOCR"
        )
        return

    text = ocr_image_bytes(data)
    result.text = text
    result.page_count = 1
    result.ocr_used = True
    if not text:
        result.warnings.append("OCR returned no text from image.")
