"""HTTP Integration tests for Report API endpoints (Step 3)."""

import pytest
from fastapi.testclient import TestClient
from fastapi import FastAPI
import tempfile
import os
from pathlib import Path

# Import report components
from backend.report.report_manager import ReportManager
from backend.report.report_routes import router as report_router
from backend.report.schemas import (
    ReportMetadata,
    ReportSection,
    ReportContent,
    ReportRequest,
    SourceReference,
)


# Create a test FastAPI app that includes the report router
def create_test_app():
    """Create a FastAPI app with report routes for testing."""
    app = FastAPI()
    app.include_router(report_router)
    return app


@pytest.fixture
def client():
    """Create TestClient for the report API."""
    app = create_test_app()
    return TestClient(app)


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


class TestReportGenerationEndpoint:
    """Test POST /api/reports/generate endpoint."""
    
    def test_generate_docx_report_success(self, client):
        """Should generate DOCX report successfully via HTTP."""
        payload = {
            "format": "docx",
            "template": "standard",
            "title": "Test DOCX Report",
            "generated_by": "test_user",
            "model_used": "llama3.2",
            "executive_summary": "Executive summary here.",
            "sections": [
                {"title": "Section 1", "content": "Content 1", "section_type": "standard"}
            ],
            "findings": ["Finding 1"],
            "recommendations": ["Recommendation 1"],
            "source_references": [],
            "document_sources": []
        }
        
        response = client.post("/api/reports/generate", json=payload)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["filename"].endswith(".docx")
        assert data["download_url"] == f"/api/reports/download/{data['filename']}"
    
    def test_generate_pdf_report_success(self, client):
        """Should generate PDF report successfully via HTTP."""
        payload = {
            "format": "pdf",
            "template": "technical",
            "title": "Test PDF Report",
            "generated_by": "test_user",
            "model_used": "llama3.2",
            "executive_summary": "Technical summary here.",
            "sections": [
                {"title": "Method", "content": "Technical details here.", "section_type": "standard"}
            ],
            "findings": ["Technical Finding"],
            "recommendations": ["Technical Recommendation"],
            "source_references": [],
            "document_sources": []
        }
        
        response = client.post("/api/reports/generate", json=payload)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["filename"].endswith(".pdf")
    
    def test_generate_xlsx_report_success(self, client):
        """Should generate XLSX report successfully via HTTP."""
        payload = {
            "format": "xlsx",
            "template": "executive",
            "title": "Test XLSX Report",
            "generated_by": "test_user",
            "model_used": "llama3.2",
            "executive_summary": "Executive summary here.",
            "sections": [
                {"title": "Dashboard", "content": "Data here.", "section_type": "standard"}
            ],
            "findings": ["Finding 1"],
            "recommendations": ["Recommendation 1"],
            "source_references": [],
            "document_sources": []
        }
        
        response = client.post("/api/reports/generate", json=payload)
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["filename"].endswith(".xlsx")
    
    def test_generate_invalid_format_fails(self, client):
        """Should reject invalid format."""
        payload = {
            "format": "invalid_format",
            "template": "standard",
            "title": "Test Report",
            "generated_by": "test_user",
            "model_used": "llama3.2",
            "executive_summary": "Summary",
            "sections": [],
            "findings": [],
            "recommendations": [],
            "source_references": [],
            "document_sources": []
        }
        
        response = client.post("/api/reports/generate", json=payload)
        
        # FastAPI returns 422 for Pydantic validation errors
        assert response.status_code == 422
        detail = str(response.json()["detail"])
        assert "Invalid format" in detail or "value_error" in detail
    
    def test_generate_invalid_template_fails(self, client):
        """Should reject invalid template."""
        payload = {
            "format": "docx",
            "template": "invalid_template",
            "title": "Test Report",
            "generated_by": "test_user",
            "model_used": "llama3.2",
            "executive_summary": "Summary",
            "sections": [],
            "findings": [],
            "recommendations": [],
            "source_references": [],
            "document_sources": []
        }
        
        response = client.post("/api/reports/generate", json=payload)
        
        # FastAPI returns 422 for Pydantic validation errors
        assert response.status_code == 422
        detail = str(response.json()["detail"])
        assert "invalid_template" in detail or "value_error" in detail
    
    def test_generate_validation_error_422(self, client):
        """Should return 422 for validation errors."""
        # Missing required field
        payload = {
            "format": "docx",
            "template": "standard",
            # Missing title, generated_by, etc.
        }
        
        response = client.post("/api/reports/generate", json=payload)
        
        assert response.status_code == 422


class TestReportListEndpoint:
    """Test GET /api/reports/list endpoint."""
    
    def test_list_reports_empty(self, client):
        """Should list reports (may be empty)."""
        response = client.get("/api/reports/list")
        
        assert response.status_code == 200
        data = response.json()
        assert "reports" in data
        assert "count" in data
        assert isinstance(data["reports"], list)
        assert data["count"] == len(data["reports"])
    
    def test_list_reports_with_limit(self, client):
        """Should respect limit parameter."""
        # First generate a few reports
        for i in range(3):
            payload = {
                "format": "docx",
                "template": "standard",
                "title": f"Report {i}",
                "generated_by": "test_user",
                "model_used": "llama3.2",
                "executive_summary": "Summary",
                "sections": [{"title": "S1", "content": "C1", "section_type": "standard"}],
                "findings": [],
                "recommendations": [],
                "source_references": [],
                "document_sources": []
            }
            client.post("/api/reports/generate", json=payload)
        
        # List with limit
        response = client.get("/api/reports/list?limit=2")
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["reports"]) <= 2
    
    def test_list_reports_limit_validation(self, client):
        """Should validate limit parameter."""
        # Limit too high
        response = client.get("/api/reports/list?limit=200")
        assert response.status_code == 422
        
        # Limit too low
        response = client.get("/api/reports/list?limit=0")
        assert response.status_code == 422


class TestReportPreviewEndpoint:
    """Test GET /api/reports/preview/{filename} endpoint."""
    
    def test_preview_report_success(self, client):
        """Should preview report successfully."""
        # First generate a report
        payload = {
            "format": "docx",
            "template": "standard",
            "title": "Report to Preview",
            "generated_by": "test_user",
            "model_used": "llama3.2",
            "executive_summary": "Executive summary here.",
            "sections": [
                {"title": "Section 1", "content": "Content 1", "section_type": "standard"}
            ],
            "findings": ["Finding 1"],
            "recommendations": ["Recommendation 1"],
            "source_references": [],
            "document_sources": []
        }
        gen_response = client.post("/api/reports/generate", json=payload)
        assert gen_response.status_code == 200
        filename = gen_response.json()["filename"]
        
        # Preview it
        response = client.get(f"/api/reports/preview/{filename}")
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["filename"] == filename
        assert "format" in data
        assert "size_bytes" in data
        assert "created_at" in data
        assert "preview" in data
    
    def test_preview_nonexistent_report(self, client):
        """Should return 404 for nonexistent report."""
        response = client.get("/api/reports/preview/nonexistent_file.docx")
        
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()
    
    def test_preview_path_traversal_attack(self, client):
        """Should prevent path traversal attacks."""
        response = client.get("/api/reports/preview/../../etc/passwd")
        
        assert response.status_code == 404


class TestReportDownloadEndpoint:
    """Test GET /api/reports/download/{filename} endpoint."""
    
    def test_download_report_success(self, client):
        """Should download report successfully."""
        # Generate a report
        payload = {
            "format": "docx",
            "template": "standard",
            "title": "Report to Download",
            "generated_by": "test_user",
            "model_used": "llama3.2",
            "executive_summary": "Summary here.",
            "sections": [
                {"title": "Section 1", "content": "Content 1", "section_type": "standard"}
            ],
            "findings": ["Finding 1"],
            "recommendations": ["Recommendation 1"],
            "source_references": [],
            "document_sources": []
        }
        gen_response = client.post("/api/reports/generate", json=payload)
        assert gen_response.status_code == 200
        filename = gen_response.json()["filename"]
        
        # Download (no auth required - access control at frontend level)
        response = client.get(f"/api/reports/download/{filename}")
        
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        assert len(response.content) > 0
    
    def test_download_pdf_report(self, client):
        """Should download PDF report with correct content type."""
        payload = {
            "format": "pdf",
            "template": "standard",
            "title": "PDF Report",
            "generated_by": "test_user",
            "model_used": "llama3.2",
            "executive_summary": "Summary here.",
            "sections": [
                {"title": "Section 1", "content": "Content 1", "section_type": "standard"}
            ],
            "findings": ["Finding 1"],
            "recommendations": ["Recommendation 1"],
            "source_references": [],
            "document_sources": []
        }
        gen_response = client.post("/api/reports/generate", json=payload)
        assert gen_response.status_code == 200
        filename = gen_response.json()["filename"]
        
        response = client.get(f"/api/reports/download/{filename}")
        
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
    
    def test_download_nonexistent_report(self, client):
        """Should return 404 for nonexistent report."""
        response = client.get("/api/reports/download/nonexistent.docx")
        
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()
    
    def test_download_path_traversal_attack(self, client):
        """Should prevent path traversal attacks."""
        response = client.get("/api/reports/download/../../etc/passwd")
        
        assert response.status_code == 404


class TestReportDeleteEndpoint:
    """Test DELETE /api/reports/delete/{filename} endpoint."""
    
    def test_delete_report(self, client):
        """Should delete report successfully."""
        # Generate a report
        payload = {
            "format": "docx",
            "template": "standard",
            "title": "Report to Delete",
            "generated_by": "test_user",
            "model_used": "llama3.2",
            "executive_summary": "Summary here.",
            "sections": [
                {"title": "Section 1", "content": "Content 1", "section_type": "standard"}
            ],
            "findings": ["Finding 1"],
            "recommendations": ["Recommendation 1"],
            "source_references": [],
            "document_sources": []
        }
        gen_response = client.post("/api/reports/generate", json=payload)
        assert gen_response.status_code == 200
        filename = gen_response.json()["filename"]
        
        # Delete (access control at frontend level)
        response = client.delete(f"/api/reports/delete/{filename}")
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["filename"] == filename
        
        # Verify it's gone
        list_response = client.get(f"/api/reports/preview/{filename}")
        assert list_response.status_code == 404
    
    def test_delete_nonexistent_report(self, client):
        """Should return 404 when deleting nonexistent report."""
        response = client.delete("/api/reports/delete/nonexistent.docx")
        
        assert response.status_code == 404


class TestReportTemplatesEndpoint:
    """Test GET /api/reports/templates endpoint."""
    
    def test_get_templates(self, client):
        """Should return available templates."""
        response = client.get("/api/reports/templates")
        
        assert response.status_code == 200
        data = response.json()
        assert "templates" in data
        assert "count" in data
        assert data["count"] > 0
        assert len(data["templates"]) == data["count"]


class TestReportEndToEndFlow:
    """Test complete report generation flow."""
    
    def test_generate_preview_download_workflow(self, client):
        """Test complete workflow: generate → preview → download."""
        # 1. Generate
        gen_payload = {
            "format": "docx",
            "template": "standard",
            "title": "E2E Test Report",
            "generated_by": "test_user",
            "model_used": "llama3.2",
            "executive_summary": "Executive summary content.",
            "sections": [
                {"title": "Section 1", "content": "Content 1", "section_type": "standard"},
                {"title": "Section 2", "content": "Content 2", "section_type": "standard"}
            ],
            "findings": ["Finding 1", "Finding 2"],
            "recommendations": ["Rec 1", "Rec 2"],
            "source_references": [
                {
                    "document_id": "doc_001",
                    "document_name": "source.pdf",
                    "page_number": 5,
                    "section": "Section A",
                    "quote": "Quote here",
                    "relevance": "Relevant"
                }
            ],
            "document_sources": ["source.pdf"]
        }
        
        gen_response = client.post("/api/reports/generate", json=gen_payload)
        assert gen_response.status_code == 200
        gen_data = gen_response.json()
        assert gen_data["success"] is True
        filename = gen_data["filename"]
        
        # 2. Preview
        preview_response = client.get(f"/api/reports/preview/{filename}")
        assert preview_response.status_code == 200
        preview_data = preview_response.json()
        assert preview_data["filename"] == filename
        assert preview_data["format"] == "docx"
        assert preview_data["size_bytes"] > 0
        
        # 3. Download
        download_response = client.get(f"/api/reports/download/{filename}")
        assert download_response.status_code == 200
        assert len(download_response.content) > 0
        
        # 4. List should show it
        list_response = client.get("/api/reports/list")
        assert list_response.status_code == 200
        list_data = list_response.json()
        filenames = [r["filename"] for r in list_data["reports"]]
        assert filename in filenames
