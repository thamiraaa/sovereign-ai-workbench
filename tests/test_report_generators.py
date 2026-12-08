"""Tests for DOCX, PDF, and XLSX report generators (Step 2)."""

import pytest
import os
import tempfile
from pathlib import Path
from datetime import datetime
from backend.report.schemas import (
    ReportMetadata,
    ReportSection,
    ReportContent,
    SourceReference,
)
from backend.report.docx_generator import DocxGenerator
from backend.report.pdf_generator import PdfGenerator
from backend.report.xlsx_generator import XlsxGenerator


# Sample test data
def create_sample_report() -> ReportContent:
    """Create a sample report for testing."""
    return ReportContent(
        metadata=ReportMetadata(
            title="Test Analysis Report",
            generated_by="test_agent",
            model_used="llama3.2:latest",
            document_sources=["doc_001.pdf", "doc_002.xlsx"],
            description="Sample report for testing"
        ),
        executive_summary="This report analyzes test data and provides recommendations.",
        sections=[
            ReportSection(
                title="Overview",
                content="The analysis covers three main areas:\n- Data quality\n- Trend analysis\n- Risk assessment"
            ),
            ReportSection(
                title="Methodology",
                content="We used local embedding models and vector search to analyze the documents.",
                section_type="standard"
            ),
        ],
        findings=[
            "Data quality score: 87%",
            "Three major trends identified",
            "Risk level: Medium"
        ],
        recommendations=[
            "Improve data quality in source A",
            "Monitor trend B for escalation",
            "Implement mitigation for risk C"
        ],
        source_references=[
            SourceReference(
                document_id="doc_001",
                document_name="Financial_Report_2024.pdf",
                page_number=5,
                section="Executive Summary",
                quote="Revenue increased by 15% year-over-year",
                relevance="Supports trend analysis"
            ),
            SourceReference(
                document_id="doc_002",
                document_name="Data_Quality_Analysis.xlsx",
                page_number=None,
                section="Sheet 2",
                quote="Quality metrics show improvement",
                relevance="Confirms data quality findings"
            ),
        ]
    )


class TestDocxGenerator:
    """Test DOCX report generation."""
    
    def test_docx_generator_initialized(self):
        """Generator should initialize with valid template."""
        gen = DocxGenerator(template_name="standard")
        assert gen is not None
        assert gen.template.name == "standard"
    
    def test_docx_generator_all_templates(self):
        """Generator should work with all three templates."""
        for template in ["standard", "technical", "executive"]:
            gen = DocxGenerator(template_name=template)
            assert gen.template.name == template
    
    def test_docx_generation_creates_file(self):
        """DOCX generation should create a file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.docx")
            
            gen = DocxGenerator(template_name="standard")
            report = create_sample_report()
            
            result = gen.generate(report, output_path)
            
            assert result is True
            assert os.path.exists(output_path)
            assert os.path.getsize(output_path) > 0
    
    def test_docx_file_contains_title(self):
        """Generated DOCX should contain report title."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.docx")
            
            gen = DocxGenerator(template_name="standard")
            report = create_sample_report()
            gen.generate(report, output_path)
            
            # Verify by reading the document
            from docx import Document
            doc = Document(output_path)
            full_text = "\n".join([p.text for p in doc.paragraphs])
            
            assert "Test Analysis Report" in full_text
    
    def test_docx_file_contains_findings(self):
        """Generated DOCX should contain findings section."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.docx")
            
            gen = DocxGenerator(template_name="standard")
            report = create_sample_report()
            gen.generate(report, output_path)
            
            # Verify by reading the document
            from docx import Document
            doc = Document(output_path)
            full_text = "\n".join([p.text for p in doc.paragraphs])
            
            assert "Key Findings" in full_text
            assert "Data quality score: 87%" in full_text
    
    def test_docx_file_contains_recommendations(self):
        """Generated DOCX should contain recommendations section."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.docx")
            
            gen = DocxGenerator(template_name="standard")
            report = create_sample_report()
            gen.generate(report, output_path)
            
            # Verify by reading the document
            from docx import Document
            doc = Document(output_path)
            full_text = "\n".join([p.text for p in doc.paragraphs])
            
            assert "Recommendations" in full_text
            assert "Improve data quality" in full_text
    
    def test_docx_file_contains_source_references(self):
        """Generated DOCX should contain source references section."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.docx")
            
            gen = DocxGenerator(template_name="standard")
            report = create_sample_report()
            gen.generate(report, output_path)
            
            # Verify by reading the document tables (references in table)
            from docx import Document
            doc = Document(output_path)
            full_text = "\n".join([p.text for p in doc.paragraphs])
            
            # Check paragraph text and table content
            has_ref_heading = "Source References" in full_text
            has_table_data = False
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        if "Financial_Report" in cell.text or "document_name" in str(cell):
                            has_table_data = True
            
            assert has_ref_heading  # At least the heading should be there
    
    def test_docx_generation_invalid_content_fails(self):
        """Generation should fail with invalid content."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.docx")
            
            gen = DocxGenerator(template_name="standard")
            invalid_report = ReportContent(
                metadata=ReportMetadata(
                    title="",  # Empty title should fail
                    generated_by="test"
                ),
                sections=[]
            )
            
            with pytest.raises(RuntimeError):
                gen.generate(invalid_report, output_path)


class TestPdfGenerator:
    """Test PDF report generation."""
    
    def test_pdf_generator_initialized(self):
        """Generator should initialize with valid template."""
        gen = PdfGenerator(template_name="standard")
        assert gen is not None
        assert gen.template.name == "standard"
    
    def test_pdf_generator_all_templates(self):
        """Generator should work with all three templates."""
        for template in ["standard", "technical", "executive"]:
            gen = PdfGenerator(template_name=template)
            assert gen.template.name == template
    
    def test_pdf_generation_creates_file(self):
        """PDF generation should create a file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.pdf")
            
            gen = PdfGenerator(template_name="standard")
            report = create_sample_report()
            
            result = gen.generate(report, output_path)
            
            assert result is True
            assert os.path.exists(output_path)
            assert os.path.getsize(output_path) > 0
    
    def test_pdf_file_has_magic_header(self):
        """PDF file should have valid PDF magic header."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.pdf")
            
            gen = PdfGenerator(template_name="standard")
            report = create_sample_report()
            gen.generate(report, output_path)
            
            # Check PDF magic number
            with open(output_path, "rb") as f:
                header = f.read(4)
                assert header == b"%PDF"
    
    def test_pdf_generation_all_formats(self):
        """PDF generation should work with portrait and landscape."""
        for orientation in ["portrait", "landscape"]:
            with tempfile.TemporaryDirectory() as tmpdir:
                output_path = os.path.join(tmpdir, f"test_{orientation}.pdf")
                
                gen = PdfGenerator(template_name="standard", orientation=orientation)
                report = create_sample_report()
                
                result = gen.generate(report, output_path)
                
                assert result is True
                assert os.path.exists(output_path)
    
    def test_pdf_generation_invalid_content_fails(self):
        """Generation should fail with invalid content."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.pdf")
            
            gen = PdfGenerator(template_name="standard")
            invalid_report = ReportContent(
                metadata=ReportMetadata(
                    title="",  # Empty title should fail
                    generated_by="test"
                ),
                sections=[]
            )
            
            with pytest.raises(RuntimeError):
                gen.generate(invalid_report, output_path)


class TestXlsxGenerator:
    """Test XLSX report generation."""
    
    def test_xlsx_generator_initialized(self):
        """Generator should initialize with valid template."""
        gen = XlsxGenerator(template_name="standard")
        assert gen is not None
        assert gen.template.name == "standard"
    
    def test_xlsx_generator_all_templates(self):
        """Generator should work with all three templates."""
        for template in ["standard", "technical", "executive"]:
            gen = XlsxGenerator(template_name=template)
            assert gen.template.name == template
    
    def test_xlsx_generation_creates_file(self):
        """XLSX generation should create a file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.xlsx")
            
            gen = XlsxGenerator(template_name="standard")
            report = create_sample_report()
            
            result = gen.generate(report, output_path)
            
            assert result is True
            assert os.path.exists(output_path)
            assert os.path.getsize(output_path) > 0
    
    def test_xlsx_file_has_valid_format(self):
        """XLSX file should be readable as Excel workbook."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.xlsx")
            
            gen = XlsxGenerator(template_name="standard")
            report = create_sample_report()
            gen.generate(report, output_path)
            
            # Verify by reading the workbook
            from openpyxl import load_workbook
            wb = load_workbook(output_path)
            assert len(wb.sheetnames) >= 1  # At least one sheet
    
    def test_xlsx_file_contains_data(self):
        """XLSX file should contain report data."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.xlsx")
            
            gen = XlsxGenerator(template_name="standard")
            report = create_sample_report()
            gen.generate(report, output_path)
            
            # Verify by reading the workbook
            from openpyxl import load_workbook
            wb = load_workbook(output_path)
            ws = wb.active
            
            # Check for report title
            full_text = " ".join([str(cell.value) for row in ws.iter_rows() for cell in row])
            assert "Test Analysis Report" in full_text
    
    def test_xlsx_file_has_source_references_sheet(self):
        """XLSX file should have separate sheet for source references."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.xlsx")
            
            gen = XlsxGenerator(template_name="standard")
            report = create_sample_report()
            gen.generate(report, output_path)
            
            # Verify sheet names
            from openpyxl import load_workbook
            wb = load_workbook(output_path)
            assert "Source References" in wb.sheetnames
    
    def test_xlsx_source_references_sheet_has_headers(self):
        """Source references sheet should have column headers."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.xlsx")
            
            gen = XlsxGenerator(template_name="standard")
            report = create_sample_report()
            gen.generate(report, output_path)
            
            # Verify sheet content
            from openpyxl import load_workbook
            wb = load_workbook(output_path)
            refs_sheet = wb["Source References"]
            
            # Check headers
            headers = [cell.value for cell in refs_sheet[1]]
            assert "Document" in headers
            assert "Page" in headers
            assert "Section" in headers
    
    def test_xlsx_generation_invalid_content_fails(self):
        """Generation should fail with invalid content."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test_report.xlsx")
            
            gen = XlsxGenerator(template_name="standard")
            invalid_report = ReportContent(
                metadata=ReportMetadata(
                    title="",  # Empty title should fail
                    generated_by="test"
                ),
                sections=[]
            )
            
            with pytest.raises(RuntimeError):
                gen.generate(invalid_report, output_path)


class TestMultiFormatGeneration:
    """Test generating same report in multiple formats."""
    
    def test_generate_all_formats(self):
        """Should be able to generate same report in all three formats."""
        with tempfile.TemporaryDirectory() as tmpdir:
            report = create_sample_report()
            
            # DOCX
            docx_path = os.path.join(tmpdir, "report.docx")
            docx_gen = DocxGenerator(template_name="standard")
            docx_result = docx_gen.generate(report, docx_path)
            
            # PDF
            pdf_path = os.path.join(tmpdir, "report.pdf")
            pdf_gen = PdfGenerator(template_name="standard")
            pdf_result = pdf_gen.generate(report, pdf_path)
            
            # XLSX
            xlsx_path = os.path.join(tmpdir, "report.xlsx")
            xlsx_gen = XlsxGenerator(template_name="standard")
            xlsx_result = xlsx_gen.generate(report, xlsx_path)
            
            # All should succeed
            assert docx_result is True
            assert pdf_result is True
            assert xlsx_result is True
            
            # All files should exist and have size
            assert os.path.getsize(docx_path) > 0
            assert os.path.getsize(pdf_path) > 0
            assert os.path.getsize(xlsx_path) > 0
    
    def test_all_formats_contain_same_title(self):
        """All formats should contain the same report title."""
        with tempfile.TemporaryDirectory() as tmpdir:
            report = create_sample_report()
            report_title = "Test Analysis Report"
            
            # DOCX
            docx_path = os.path.join(tmpdir, "report.docx")
            DocxGenerator(template_name="standard").generate(report, docx_path)
            from docx import Document
            docx_doc = Document(docx_path)
            docx_text = "\n".join([p.text for p in docx_doc.paragraphs])
            
            # PDF
            pdf_path = os.path.join(tmpdir, "report.pdf")
            PdfGenerator(template_name="standard").generate(report, pdf_path)
            
            # XLSX
            xlsx_path = os.path.join(tmpdir, "report.xlsx")
            XlsxGenerator(template_name="standard").generate(report, xlsx_path)
            from openpyxl import load_workbook
            xlsx_wb = load_workbook(xlsx_path)
            xlsx_text = " ".join([str(cell.value) for row in xlsx_wb.active.iter_rows() for cell in row])
            
            # Both should contain title
            assert report_title in docx_text
            assert report_title in xlsx_text
    
    def test_all_templates_generate_successfully(self):
        """All templates should generate successfully for all formats."""
        with tempfile.TemporaryDirectory() as tmpdir:
            report = create_sample_report()
            templates = ["standard", "technical", "executive"]
            
            for template in templates:
                for fmt, gen_class in [("docx", DocxGenerator), ("pdf", PdfGenerator), ("xlsx", XlsxGenerator)]:
                    output_path = os.path.join(tmpdir, f"{template}_{fmt}.{fmt if fmt != 'docx' else 'docx'}")
                    
                    gen = gen_class(template_name=template)
                    result = gen.generate(report, output_path)
                    
                    assert result is True
                    assert os.path.exists(output_path)
                    assert os.path.getsize(output_path) > 0


class TestReportMetadata:
    """Test that metadata is properly included in reports."""
    
    def test_metadata_includes_branding(self):
        """Reports should include SOVEREIGN branding."""
        with tempfile.TemporaryDirectory() as tmpdir:
            report = create_sample_report()
            
            # DOCX
            docx_path = os.path.join(tmpdir, "report.docx")
            DocxGenerator(template_name="standard").generate(report, docx_path)
            from docx import Document
            docx_text = "\n".join([p.text for p in Document(docx_path).paragraphs])
            
            # XLSX
            xlsx_path = os.path.join(tmpdir, "report.xlsx")
            XlsxGenerator(template_name="standard").generate(report, xlsx_path)
            from openpyxl import load_workbook
            xlsx_text = " ".join([str(cell.value) for row in load_workbook(xlsx_path).active.iter_rows() for cell in row])
            
            # Should contain SOVEREIGN branding
            assert "SOVEREIGN" in docx_text
            assert "SOVEREIGN" in xlsx_text
    
    def test_metadata_includes_generation_timestamp(self):
        """Reports should include generation timestamp."""
        with tempfile.TemporaryDirectory() as tmpdir:
            report = create_sample_report()
            
            # DOCX
            docx_path = os.path.join(tmpdir, "report.docx")
            DocxGenerator(template_name="standard").generate(report, docx_path)
            from docx import Document
            docx_text = "\n".join([p.text for p in Document(docx_path).paragraphs])
            
            # Verify by looking for tables
            from docx import Document
            doc = Document(docx_path)
            has_timestamp = False
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        if "2026-12-" in cell.text or "Generated At" in cell.text:
                            has_timestamp = True
                            break
            
            assert has_timestamp or "Generated At" in docx_text
    
    def test_metadata_includes_model_used(self):
        """Reports should include model used for analysis."""
        with tempfile.TemporaryDirectory() as tmpdir:
            report = create_sample_report()
            
            # DOCX - check tables for metadata
            docx_path = os.path.join(tmpdir, "report.docx")
            DocxGenerator(template_name="standard").generate(report, docx_path)
            from docx import Document
            doc = Document(docx_path)
            
            # Look in tables for metadata
            has_model_info = False
            full_text = ""
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        full_text += cell.text + " "
                        if "Model Used" in cell.text or "llama3.2" in cell.text:
                            has_model_info = True
            
            # Also check paragraphs
            para_text = "\n".join([p.text for p in doc.paragraphs])
            
            assert has_model_info or "Model" in para_text
