"""Report generation module for SOVEREIGN workbench."""

from backend.report.schemas import (
    ReportMetadata,
    ReportSection,
    ReportContent,
    ReportRequest,
)
from backend.report.templates import ReportTemplate, TemplateManager
from backend.report.styles import StyleConfig, Branding
from backend.report.docx_generator import DocxGenerator
from backend.report.pdf_generator import PdfGenerator
from backend.report.xlsx_generator import XlsxGenerator

__all__ = [
    "ReportMetadata",
    "ReportSection",
    "ReportContent",
    "ReportRequest",
    "ReportTemplate",
    "TemplateManager",
    "StyleConfig",
    "Branding",
    "DocxGenerator",
    "PdfGenerator",
    "XlsxGenerator",
]
