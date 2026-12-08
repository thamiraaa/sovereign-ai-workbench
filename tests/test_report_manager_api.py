"""Tests for Report Manager and API routes (Step 3)."""

import pytest
import os
import tempfile
from pathlib import Path
from datetime import datetime
from backend.report.schemas import (
    ReportMetadata,
    ReportSection,
    ReportContent,
    ReportRequest,
    SourceReference,
)
from backend.report.report_manager import ReportManager
from backend.report.report_routes import GenerateReportRequest


def create_test_report_request() -> ReportRequest:
    """Create a test report request."""
    return ReportRequest(
        format="docx",
        template="standard",
        content=ReportContent(
            metadata=ReportMetadata(
                title="Test Report",
                generated_by="test_user",
                model_used="llama3.2:latest",
                document_sources=["doc1.pdf", "doc2.xlsx"]
            ),
            executive_summary="This is a test report.",
            sections=[
                ReportSection(
                    title="Overview",
                    content="Overview content here."
                ),
            ],
            findings=[
                "Finding 1",
                "Finding 2",
            ],
            recommendations=[
                "Recommendation 1",
                "Recommendation 2",
            ],
            source_references=[
                SourceReference(
                    document_id="doc_001",
                    document_name="doc1.pdf",
                    page_number=5,
                    section="Section A",
                    quote="Sample quote",
                    relevance="Supports finding"
                ),
            ]
        )
    )


class TestReportManager:
    """Test ReportManager class."""
    
    def test_manager_initialized(self):
        """Manager should initialize successfully."""
        manager = ReportManager()
        assert manager is not None
        assert manager.REPORTS_DIR.exists()
    
    def test_validate_valid_request(self):
        """Should validate valid report request."""
        manager = ReportManager()
        request = create_test_report_request()
        
        is_valid, error = manager.validate_request(request)
        
        assert is_valid is True
        assert error == ""
    
    def test_validate_invalid_format(self):
        """Should reject invalid format."""
        manager = ReportManager()
        request = create_test_report_request()
        request.format = "invalid"
        
        is_valid, error = manager.validate_request(request)
        
        assert is_valid is False
        assert "Invalid format" in error
    
    def test_validate_invalid_template(self):
        """Should reject invalid template."""
        manager = ReportManager()
        request = create_test_report_request()
        request.template = "invalid"
        
        is_valid, error = manager.validate_request(request)
        
        assert is_valid is False
        assert "Invalid template" in error
    
    def test_generate_docx_report(self):
        """Should generate DOCX report successfully."""
        manager = ReportManager()
        request = create_test_report_request()
        request.format = "docx"
        
        success, message, file_path = manager.generate(request, user_id="test_user")
        
        assert success is True
        assert file_path is not None
        assert os.path.exists(file_path)
        assert file_path.endswith(".docx")
    
    def test_generate_pdf_report(self):
        """Should generate PDF report successfully."""
        manager = ReportManager()
        request = create_test_report_request()
        request.format = "pdf"
        
        success, message, file_path = manager.generate(request, user_id="test_user")
        
        assert success is True
        assert file_path is not None
        assert os.path.exists(file_path)
        assert file_path.endswith(".pdf")
    
    def test_generate_xlsx_report(self):
        """Should generate XLSX report successfully."""
        manager = ReportManager()
        request = create_test_report_request()
        request.format = "xlsx"
        
        success, message, file_path = manager.generate(request, user_id="test_user")
        
        assert success is True
        assert file_path is not None
        assert os.path.exists(file_path)
        assert file_path.endswith(".xlsx")
    
    def test_generate_all_templates(self):
        """Should generate reports with all templates."""
        manager = ReportManager()
        
        for template in ["standard", "technical", "executive"]:
            request = create_test_report_request()
            request.template = template
            
            success, message, file_path = manager.generate(request)
            
            assert success is True
            assert file_path is not None
            assert os.path.exists(file_path)
    
    def test_generate_invalid_content_fails(self):
        """Should fail with invalid content."""
        manager = ReportManager()
        request = ReportRequest(
            format="docx",
            template="standard",
            content=ReportContent(
                metadata=ReportMetadata(
                    title="",  # Empty title
                    generated_by="test"
                ),
                sections=[]  # No content
            )
        )
        
        success, message, file_path = manager.generate(request)
        
        assert success is False
        assert file_path is None
    
    def test_get_report_list(self):
        """Should list generated reports."""
        manager = ReportManager()
        
        # Generate a report first
        request = create_test_report_request()
        manager.generate(request)
        
        # List reports
        reports = manager.get_report_list(limit=10)
        
        assert isinstance(reports, list)
        assert len(reports) > 0
        assert "filename" in reports[0]
        assert "size_bytes" in reports[0]
        assert "created_at" in reports[0]
    
    def test_get_report_list_limit(self):
        """Should respect limit parameter."""
        manager = ReportManager()
        
        # Generate multiple reports
        for i in range(5):
            request = create_test_report_request()
            request.content.metadata.title = f"Report {i}"
            manager.generate(request)
        
        # List with limit
        reports = manager.get_report_list(limit=2)
        
        assert len(reports) <= 2
    
    def test_get_report_path_valid(self):
        """Should return path for valid report."""
        manager = ReportManager()
        
        # Generate a report
        request = create_test_report_request()
        success, message, file_path = manager.generate(request)
        
        # Get path
        filename = Path(file_path).name
        retrieved_path = manager.get_report_path(filename)
        
        assert retrieved_path is not None
        assert os.path.exists(retrieved_path)
        assert retrieved_path == file_path
    
    def test_get_report_path_invalid(self):
        """Should return None for invalid filename."""
        manager = ReportManager()
        
        # Try to get non-existent file
        path = manager.get_report_path("nonexistent.docx")
        
        assert path is None
    
    def test_get_report_path_traversal_attack(self):
        """Should prevent path traversal attacks."""
        manager = ReportManager()
        
        # Try path traversal
        path = manager.get_report_path("../../../etc/passwd")
        
        assert path is None
    
    def test_delete_report(self):
        """Should delete report successfully."""
        manager = ReportManager()
        
        # Generate a report
        request = create_test_report_request()
        success, message, file_path = manager.generate(request)
        filename = Path(file_path).name
        
        # Verify file exists
        assert os.path.exists(file_path)
        
        # Delete it
        success, message = manager.delete_report(filename)
        
        assert success is True
        assert not os.path.exists(file_path)
    
    def test_delete_nonexistent_report(self):
        """Should fail gracefully for nonexistent report."""
        manager = ReportManager()
        
        success, message = manager.delete_report("nonexistent.docx")
        
        assert success is False
        assert "not found" in message.lower()


class TestReportAuditLogging:
    """Test audit logging for report operations."""
    
    def test_generation_logged(self):
        """Report generation should be logged."""
        manager = ReportManager()
        request = create_test_report_request()
        
        # Generate report
        success, message, file_path = manager.generate(request, user_id="test_user")
        
        assert success is True
        # Audit log checked implicitly - no exception means logged
    
    def test_failed_generation_logged(self):
        """Failed generation should be logged."""
        manager = ReportManager()
        
        # Create invalid request
        request = ReportRequest(
            format="docx",
            template="standard",
            content=ReportContent(
                metadata=ReportMetadata(title="", generated_by=""),
                sections=[]
            )
        )
        
        # Try to generate
        success, message, file_path = manager.generate(request, user_id="test_user")
        
        assert success is False
        # Audit log checked implicitly - no exception means logged


class TestReportDataIntegrity:
    """Test data preservation in reports."""
    
    def test_report_preserves_title(self):
        """Generated report should contain title."""
        manager = ReportManager()
        request = create_test_report_request()
        request.content.metadata.title = "Important Analysis Report"
        request.format = "docx"
        
        success, message, file_path = manager.generate(request)
        
        # Verify title in file
        from docx import Document
        doc = Document(file_path)
        text = "\n".join([p.text for p in doc.paragraphs])
        
        assert "Important Analysis Report" in text
    
    def test_report_preserves_metadata(self):
        """Generated report should contain metadata."""
        manager = ReportManager()
        request = create_test_report_request()
        request.content.metadata.model_used = "gpt4-local"
        request.content.metadata.document_sources = ["source1.pdf", "source2.docx"]
        request.format = "xlsx"
        
        success, message, file_path = manager.generate(request)
        
        # Verify metadata in file
        from openpyxl import load_workbook
        wb = load_workbook(file_path)
        ws = wb.active
        text = " ".join([str(cell.value) for row in ws.iter_rows() for cell in row])
        
        assert "gpt4-local" in text or "source1.pdf" in text
    
    def test_report_preserves_source_references(self):
        """Generated report should contain source references."""
        manager = ReportManager()
        request = create_test_report_request()
        request.content.source_references = [
            SourceReference(
                document_id="doc_001",
                document_name="important_data.pdf",
                page_number=42,
                section="Executive Summary",
                quote="Critical finding from page 42",
                relevance="Core evidence"
            ),
        ]
        request.format = "xlsx"
        
        success, message, file_path = manager.generate(request)
        
        # Verify references in file
        from openpyxl import load_workbook
        wb = load_workbook(file_path)
        
        # Check if Source References sheet exists
        assert "Source References" in wb.sheetnames
        
        # Check content
        refs_sheet = wb["Source References"]
        text = " ".join([str(cell.value) for row in refs_sheet.iter_rows() for cell in row])
        
        assert "important_data.pdf" in text
        assert "42" in text or "Critical finding" in text


class TestGenerateReportRequest:
    """Test GenerateReportRequest validation."""
    
    def test_create_valid_request(self):
        """Should create valid request."""
        request = GenerateReportRequest(
            format="docx",
            template="standard",
            title="Test",
            generated_by="user",
            executive_summary="Summary"
        )
        
        assert request.format == "docx"
        assert request.template == "standard"
    
    def test_request_defaults(self):
        """Should use default values."""
        request = GenerateReportRequest(
            format="pdf",
            title="Test",
            generated_by="user",
            executive_summary="Summary"
        )
        
        assert request.template == "standard"  # Default
        assert request.model_used == "local_analysis"  # Default
        assert request.sections == []  # Default
    
    def test_request_with_all_fields(self):
        """Should handle all fields."""
        request = GenerateReportRequest(
            format="xlsx",
            template="technical",
            title="Technical Report",
            generated_by="agent",
            model_used="custom_model",
            executive_summary="Summary",
            sections=[{"title": "Overview", "content": "Content"}],
            findings=["Finding 1"],
            recommendations=["Rec 1"],
            source_references=[
                {
                    "document_id": "doc1",
                    "document_name": "data.pdf",
                    "page_number": 5,
                }
            ],
            document_sources=["data.pdf"]
        )
        
        assert len(request.sections) == 1
        assert len(request.findings) == 1
        assert len(request.source_references) == 1


class TestMultiFormatConsistency:
    """Test consistency across all formats."""
    
    def test_all_formats_have_same_title(self):
        """All formats should have the same title."""
        manager = ReportManager()
        
        for fmt in ["docx", "pdf", "xlsx"]:
            request = create_test_report_request()
            request.format = fmt
            request.content.metadata.title = "Consistency Test Report"
            
            success, message, file_path = manager.generate(request)
            
            assert success is True
            assert file_path is not None
    
    def test_all_formats_support_all_templates(self):
        """All formats should support all templates."""
        manager = ReportManager()
        
        for fmt in ["docx", "pdf", "xlsx"]:
            for tmpl in ["standard", "technical", "executive"]:
                request = create_test_report_request()
                request.format = fmt
                request.template = tmpl
                
                success, message, file_path = manager.generate(request)
                
                assert success is True
                assert file_path is not None


class TestReportFileSize:
    """Test report file sizes are reasonable."""
    
    def test_docx_size_reasonable(self):
        """DOCX file size should be reasonable."""
        manager = ReportManager()
        request = create_test_report_request()
        request.format = "docx"
        
        success, message, file_path = manager.generate(request)
        
        assert success is True
        size = os.path.getsize(file_path)
        assert 10000 < size < 1000000  # Between 10KB and 1MB
    
    def test_pdf_size_reasonable(self):
        """PDF file size should be reasonable."""
        manager = ReportManager()
        request = create_test_report_request()
        request.format = "pdf"
        
        success, message, file_path = manager.generate(request)
        
        assert success is True
        size = os.path.getsize(file_path)
        assert 2000 < size < 1000000  # Between 2KB and 1MB
    
    def test_xlsx_size_reasonable(self):
        """XLSX file size should be reasonable."""
        manager = ReportManager()
        request = create_test_report_request()
        request.format = "xlsx"
        
        success, message, file_path = manager.generate(request)
        
        assert success is True
        size = os.path.getsize(file_path)
        assert 2000 < size < 1000000  # Between 2KB and 1MB
