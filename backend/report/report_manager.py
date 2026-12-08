"""Report Manager - orchestrates report generation across all formats."""

import os
from pathlib import Path
from typing import Optional, Tuple
from datetime import datetime
from backend.report.schemas import ReportContent, ReportRequest
from backend.report.templates import TemplateManager
from backend.report.docx_generator import DocxGenerator
from backend.report.pdf_generator import PdfGenerator
from backend.report.pptx_generator import PptxGenerator
from backend.report.xlsx_generator import XlsxGenerator
from backend.audit_logger import log_event
from backend.configuration import config


class ReportManager:
    """Manager for coordinating report generation.
    
    LIMITATION: Reviewer identity in the approval workflow is not authenticated.
    For production systems, integrate external authentication (LDAP, OAuth2, Kerberos)
    to verify reviewer identity before allowing approval/rejection actions.
    
    The download_report() method enforces approval status at the backend level to prevent
    bypass attempts via direct API calls. Only explicitly approved reports can be downloaded.
    """
    
    # Output directory for generated reports
    REPORTS_DIR = Path(config.paths.outputs) / "reports"
    
    def __init__(self):
        """Initialize report manager."""
        self.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    
    def validate_request(self, request: ReportRequest) -> Tuple[bool, str]:
        """Validate report generation request.
        
        Args:
            request: ReportRequest with format, template, content
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Validate format
        if request.format not in {"docx", "pdf", "xlsx", "pptx"}:
            return False, f"Invalid format: {request.format}. Must be docx, pdf, xlsx, or pptx"
        
        # Validate template
        if request.template not in {"standard", "technical", "executive"}:
            return False, f"Invalid template: {request.template}"
        
        # Validate content structure
        template = TemplateManager.get_template(request.template)
        errors = TemplateManager.validate_content_structure(request.content, template)
        if errors:
            return False, f"Content validation failed: {'; '.join(errors)}"
        
        return True, ""
    
    def generate(
        self,
        request: ReportRequest,
        user_id: str = "system"
    ) -> Tuple[bool, str, Optional[str]]:
        """Generate a report in requested format.
        
        Args:
            request: ReportRequest with all report details
            user_id: User ID for audit logging (not for authentication)
            
        Returns:
            Tuple of (success, message, file_path)
        """
        try:
            # Validate request
            is_valid, error_msg = self.validate_request(request)
            if not is_valid:
                log_event(
                    category="report_generation",
                    action="generate_failed",
                    detail={"user_id": user_id, "reason": error_msg},
                    status="error"
                )
                return False, error_msg, None
            
            # Log generation start
            log_event(
                category="report_generation",
                action="generate_started",
                detail={
                    "user_id": user_id,
                    "format": request.format,
                    "template": request.template,
                    "title": request.content.metadata.title,
                },
                status="info"
            )
            
            # Generate report
            file_path = self._generate_file(request)
            
            if not file_path or not os.path.exists(file_path):
                raise RuntimeError("File generation failed")
            
            # Log success
            file_size = os.path.getsize(file_path)
            log_event(
                category="report_generation",
                action="generate_completed",
                detail={
                    "user_id": user_id,
                    "format": request.format,
                    "template": request.template,
                    "file_path": str(file_path),
                    "size_bytes": file_size,
                },
                status="ok"
            )
            
            return True, f"Report generated successfully", file_path
            
        except Exception as e:
            log_event(
                category="report_generation",
                action="generate_failed",
                detail={"user_id": user_id, "error": str(e)},
                status="error"
            )
            return False, f"Report generation failed: {str(e)}", None
    
    def _generate_file(self, request: ReportRequest) -> Optional[str]:
        """Generate the actual report file.
        
        Args:
            request: ReportRequest with all details
            
        Returns:
            Path to generated file or None on failure
        """
        # Create filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        title_safe = request.content.metadata.title.replace(" ", "_")[:30]
        filename = f"{title_safe}_{timestamp}.{request.format}"
        file_path = self.REPORTS_DIR / filename
        
        # Select generator based on format
        generators = {
            "docx": DocxGenerator,
            "pdf": PdfGenerator,
            "xlsx": XlsxGenerator,
            "pptx": PptxGenerator,
        }
        
        generator_class = generators.get(request.format)
        if not generator_class:
            raise ValueError(f"Unknown format: {request.format}")
        
        # Generate report
        generator = generator_class(template_name=request.template)
        success = generator.generate(request.content, str(file_path))
        
        if success and os.path.exists(file_path):
            return str(file_path)
        
        return None
    
    def get_report_list(self, limit: int = 20) -> list[dict]:
        """List recent generated reports.
        
        Args:
            limit: Maximum number of reports to return
            
        Returns:
            List of report metadata dicts
        """
        try:
            reports = []
            
            # Get report files sorted by modification time (newest first)
            if self.REPORTS_DIR.exists():
                files = sorted(
                    self.REPORTS_DIR.glob("*"),
                    key=lambda x: x.stat().st_mtime,
                    reverse=True
                )[:limit]
                
                for file_path in files:
                    stat = file_path.stat()
                    reports.append({
                        "filename": file_path.name,
                        "path": str(file_path),
                        "size_bytes": stat.st_size,
                        "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                        "format": file_path.suffix.lstrip("."),
                    })
            
            return reports
            
        except Exception as e:
            raise RuntimeError(f"Failed to list reports: {str(e)}")
    
    def get_report_path(self, filename: str) -> Optional[str]:
        """Get full path to a report file.
        
        Args:
            filename: Report filename
            
        Returns:
            Full path if file exists and is in reports directory, None otherwise
        """
        try:
            file_path = self.REPORTS_DIR / filename
            
            # Security: Ensure path is within reports directory
            if not str(file_path.resolve()).startswith(str(self.REPORTS_DIR.resolve())):
                return None
            
            if file_path.exists() and file_path.is_file():
                return str(file_path)
            
            return None
            
        except Exception:
            return None
    
    def delete_report(self, filename: str, user_id: str = "system") -> Tuple[bool, str]:
        """Delete a generated report.
        
        Args:
            filename: Report filename to delete
            user_id: User ID for audit logging (not for authorization)
            
        Returns:
            Tuple of (success, message)
        """
        try:
            file_path = self.get_report_path(filename)
            if not file_path:
                return False, "Report not found"
            
            os.remove(file_path)
            
            log_event(
                category="report_generation",
                action="report_deleted",
                detail={"user_id": user_id, "filename": filename},
                status="ok"
            )
            
            return True, "Report deleted"
            
        except Exception as e:
            log_event(
                category="report_generation",
                action="delete_failed",
                detail={"user_id": user_id, "filename": filename, "error": str(e)},
                status="error"
            )
            return False, f"Delete failed: {str(e)}"
    
    def download_report(self, filename: str, user_id: str = "system") -> Tuple[bool, str, Optional[bytes]]:
        """Download a report with approval gate enforcement.
        
        SECURITY: This method enforces that only APPROVED reports can be downloaded.
        Pending and rejected reports are blocked at the backend level, preventing
        bypass via direct API calls.
        
        Args:
            filename: Report filename to download
            user_id: User ID for audit logging (not for authorization)
            
        Returns:
            Tuple of (success, message, file_bytes)
            - success: True if file can be downloaded, False otherwise
            - message: Descriptive message (approval status, file not found, etc.)
            - file_bytes: File contents if approved, None otherwise
        """
        try:
            # Import ApprovalManager to check approval status
            from backend.report.approval_manager import ApprovalManager
            
            # Verify file exists first
            file_path = self.get_report_path(filename)
            if not file_path:
                log_event(
                    category="report_download",
                    action="download_failed",
                    detail={"user_id": user_id, "filename": filename, "reason": "File not found"},
                    status="error"
                )
                return False, "Report file not found", None
            
            # Create approval manager and check approval status
            approval_manager = ApprovalManager()
            
            # Check if report is approved
            if not approval_manager.is_approved(filename):
                # Get current status for detailed error message
                status_info = approval_manager.get_approval_status(filename)
                
                if status_info is None:
                    reason = "Not found in approval database"
                    status_detail = "not_registered"
                elif status_info["status"] == "pending":
                    reason = "Report is pending approval"
                    status_detail = "pending"
                elif status_info["status"] == "rejected":
                    reason = f"Report was rejected: {status_info.get('rejection_reason', 'No reason provided')}"
                    status_detail = "rejected"
                else:
                    reason = f"Invalid approval status: {status_info['status']}"
                    status_detail = "invalid_status"
                
                log_event(
                    category="report_download",
                    action="download_blocked",
                    detail={
                        "user_id": user_id,
                        "filename": filename,
                        "approval_status": status_detail,
                        "reason": reason
                    },
                    status="warn"
                )
                return False, reason, None
            
            # Read file bytes
            with open(file_path, "rb") as f:
                file_bytes = f.read()
            
            # Log successful download
            log_event(
                category="report_download",
                action="report_downloaded",
                detail={
                    "user_id": user_id,
                    "filename": filename,
                    "approval_status": "approved",
                    "size_bytes": len(file_bytes)
                },
                status="ok"
            )
            
            return True, "Download approved", file_bytes
            
        except Exception as e:
            log_event(
                category="report_download",
                action="download_failed",
                detail={"user_id": user_id, "filename": filename, "error": str(e)},
                status="error"
            )
            return False, f"Download error: {str(e)}", None
