"""API routes for report generation.

⚠️  IMPORTANT: These routes are DEFINED for future API deployment but are
currently TEST-ONLY and NOT REGISTERED in the production Streamlit application.

Current Status:
- Routes are defined using FastAPI APIRouter pattern
- Routes are tested via FastAPI TestClient in test harness only
- Production uses report_manager.py directly (no HTTP layer)
- Streamlit frontend does NOT expose these HTTP endpoints
- Access control must be implemented in Streamlit UI (Step 4), not here

Future Deployment:
To deploy these routes as a production HTTP API, create a separate FastAPI app:
    from fastapi import FastAPI
    from backend.report.report_routes import router as report_router
    
    app = FastAPI()
    app.include_router(report_router)
    # Then run: uvicorn app:app --host 0.0.0.0 --port 8000

Security Notes:
- These routes have NO authentication or authorization checks
- They are suitable for local/offline deployments only
- Access control must be implemented at the application level (Streamlit session)
- Do NOT expose these routes to untrusted networks without authentication
"""

import json
from pathlib import Path
from datetime import datetime
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, ValidationError
from backend.report.schemas import (
    ReportRequest,
    ReportContent,
    ReportMetadata,
    ReportSection,
    SourceReference,
)
from backend.report.report_manager import ReportManager
from backend.audit_logger import log_event

# Initialize router
# ⚠️ IMPORTANT: This router is NOT registered in production.
# It is defined for future API deployment or testing only.
# To use in production, explicitly create a FastAPI app and call:
#    app.include_router(router)
# This prevents accidental exposure to untrusted networks.
router = APIRouter(prefix="/api/reports", tags=["reports"])
manager = ReportManager()


class GenerateReportRequest(BaseModel):
    """Request body for report generation."""
    format: str  # docx, pdf, xlsx
    template: str = "standard"  # standard, technical, executive
    title: str
    generated_by: str
    model_used: str = "local_analysis"
    executive_summary: str
    sections: list[dict] = []  # {title, content}
    findings: list[str] = []
    recommendations: list[str] = []
    source_references: list[dict] = []  # {document_id, document_name, page_number, section, quote, relevance}
    document_sources: list[str] = []


class ReportListResponse(BaseModel):
    """Response for report list."""
    reports: list[dict]
    count: int


@router.post("/generate")
async def generate_report(request: GenerateReportRequest) -> dict:
    """Generate a report in requested format.
    
    Parameters:
    - format: "docx", "pdf", or "xlsx"
    - template: "standard", "technical", or "executive"
    - title: Report title
    - generated_by: User or agent name (for audit logging only)
    - model_used: AI model used for analysis
    - executive_summary: Executive summary text
    - sections: List of {title, content} dicts
    - findings: List of finding strings
    - recommendations: List of recommendation strings
    - source_references: List of reference objects
    - document_sources: List of source document names
    
    Returns:
    - success: bool
    - message: str
    - file_path: str (if successful)
    - download_url: str (if successful)
    """
    try:
        # Build ReportContent from request
        sections = [
            ReportSection(
                title=s.get("title", ""),
                content=s.get("content", ""),
                section_type=s.get("section_type", "standard")
            )
            for s in request.sections
        ]
        
        source_refs = [
            SourceReference(
                document_id=ref.get("document_id", ""),
                document_name=ref.get("document_name", ""),
                page_number=ref.get("page_number"),
                section=ref.get("section"),
                quote=ref.get("quote"),
                relevance=ref.get("relevance")
            )
            for ref in request.source_references
        ]
        
        metadata = ReportMetadata(
            title=request.title,
            generated_by=request.generated_by,
            model_used=request.model_used,
            document_sources=request.document_sources
        )
        
        content = ReportContent(
            metadata=metadata,
            executive_summary=request.executive_summary,
            sections=sections,
            findings=request.findings,
            recommendations=request.recommendations,
            source_references=source_refs
        )
        
        # Create ReportRequest
        report_request = ReportRequest(
            format=request.format,
            template=request.template,
            content=content
        )
        
        # Generate report
        success, message, file_path = manager.generate(
            report_request,
            user_id=request.generated_by
        )
        
        if not success:
            raise HTTPException(status_code=400, detail=message)
        
        # Return response with file path
        filename = Path(file_path).name if file_path else ""
        
        return {
            "success": True,
            "message": message,
            "file_path": file_path,
            "filename": filename,
            "download_url": f"/api/reports/download/{filename}"
        }
        
    except ValidationError as e:
        log_event(
            category="report_generation",
            action="api_validation_failed",
            detail={"error": str(e)},
            status="error"
        )
        raise HTTPException(status_code=422, detail=f"Validation error: {str(e)}")
    except Exception as e:
        log_event(
            category="report_generation",
            action="api_error",
            detail={"error": str(e)},
            status="error"
        )
        raise HTTPException(status_code=500, detail=f"Server error: {str(e)}")


@router.get("/list")
async def list_reports(limit: int = Query(20, ge=1, le=100)) -> ReportListResponse:
    """List recent generated reports.
    
    Parameters:
    - limit: Maximum number of reports (default: 20, max: 100)
    
    Returns:
    - reports: list of report metadata
    - count: number of reports
    """
    try:
        reports = manager.get_report_list(limit=limit)
        
        return ReportListResponse(
            reports=reports,
            count=len(reports)
        )
        
    except Exception as e:
        log_event(
            category="report_generation",
            action="list_failed",
            detail={"error": str(e)},
            status="error"
        )
        raise HTTPException(status_code=500, detail=f"Failed to list reports: {str(e)}")


@router.get("/download/{filename}")
async def download_report(filename: str) -> FileResponse:
    """Download a generated report file.
    
    Parameters:
    - filename: Report filename to download
    
    Returns:
    - File response with appropriate content type
    
    Note: Access control should be implemented at the API gateway or Streamlit frontend level.
    """
    try:
        # Security: Get validated file path (prevents path traversal)
        file_path = manager.get_report_path(filename)
        if not file_path:
            raise HTTPException(status_code=404, detail="Report not found")
        
        # Determine content type
        suffix = Path(file_path).suffix.lower()
        content_types = {
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".pdf": "application/pdf",
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        }
        
        media_type = content_types.get(suffix, "application/octet-stream")
        
        # Log download
        log_event(
            category="report_generation",
            action="report_downloaded",
            detail={"filename": filename},
            status="ok"
        )
        
        return FileResponse(
            path=file_path,
            media_type=media_type,
            filename=filename
        )
        
    except HTTPException:
        raise
    except Exception as e:
        log_event(
            category="report_generation",
            action="download_failed",
            detail={"filename": filename, "error": str(e)},
            status="error"
        )
        raise HTTPException(status_code=500, detail=f"Download failed: {str(e)}")


@router.delete("/delete/{filename}")
async def delete_report(filename: str) -> dict:
    """Delete a generated report.
    
    Parameters:
    - filename: Report filename to delete
    
    Returns:
    - success: bool
    - message: str
    
    Note: Access control should be implemented at the API gateway or Streamlit frontend level.
    """
    try:
        success, message = manager.delete_report(filename)
        
        if not success:
            raise HTTPException(status_code=404, detail=message)
        
        return {
            "success": True,
            "message": message,
            "filename": filename
        }
        
    except HTTPException:
        raise
    except Exception as e:
        log_event(
            category="report_generation",
            action="delete_error",
            detail={"filename": filename, "error": str(e)},
            status="error"
        )
        raise HTTPException(status_code=500, detail=f"Delete failed: {str(e)}")


@router.get("/templates")
async def get_templates() -> dict:
    """Get available report templates.
    
    Returns:
    - templates: list of available templates with descriptions
    """
    try:
        from backend.report.templates import TemplateManager
        templates = TemplateManager.list_templates()
        
        return {
            "templates": templates,
            "count": len(templates)
        }
        
    except Exception as e:
        log_event(
            category="report_generation",
            action="templates_error",
            detail={"error": str(e)},
            status="error"
        )
        raise HTTPException(status_code=500, detail=f"Failed to get templates: {str(e)}")


@router.get("/preview/{filename}")
async def preview_report(filename: str) -> dict:
    """Get a preview of a generated report (metadata + preview info).
    
    Parameters:
    - filename: Report filename to preview
    
    Returns:
    - filename: str
    - format: str (docx, pdf, xlsx)
    - size_bytes: int
    - created_at: ISO timestamp
    - preview: dict with available sections
    """
    try:
        # Security: Get validated file path (prevents path traversal)
        file_path = manager.get_report_path(filename)
        if not file_path:
            raise HTTPException(status_code=404, detail="Report not found")
        
        file_obj = Path(file_path)
        stat = file_obj.stat()
        
        # Log preview access
        log_event(
            category="report_generation",
            action="report_preview_accessed",
            detail={"filename": filename},
            status="ok"
        )
        
        return {
            "success": True,
            "filename": filename,
            "format": file_obj.suffix.lstrip("."),
            "size_bytes": stat.st_size,
            "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "preview": {
                "available": True,
                "note": "Full content requires download",
                "file_path": str(file_path),
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        log_event(
            category="report_generation",
            action="preview_failed",
            detail={"filename": filename, "error": str(e)},
            status="error"
        )
        raise HTTPException(status_code=500, detail=f"Preview failed: {str(e)}")
