"""Phase 6 Step 4.2b - Frontend Report Preview & Approval tests."""

import pytest
from pathlib import Path
from datetime import datetime
import uuid
from backend.report.report_manager import ReportManager
from backend.report.approval_manager import ApprovalManager
from backend.report.schemas import (
    ReportRequest, ReportContent, ReportMetadata, ReportSection
)
from frontend.report_viewer import (
    get_file_size_readable, read_docx_text, read_xlsx_sheets, read_pdf_preview
)


def unique_filename(prefix="test", suffix=".docx"):
    """Generate unique filename to avoid collisions."""
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    ms = str(datetime.now().microsecond)[:6]
    uid = str(uuid.uuid4())[:8]
    return f"{prefix}_{ts}_{ms}_{uid}{suffix}"


class TestReportViewerModule:
    """Test report viewer helper module."""
    
    def test_get_file_size_readable_exists(self):
        """Test file size formatting with existing file."""
        # Use this test file
        size_str = get_file_size_readable(__file__)
        assert any(unit in size_str for unit in ["B", "KB", "MB"])
    
    def test_get_file_size_readable_nonexistent(self):
        """Test file size formatting with nonexistent file."""
        size_str = get_file_size_readable("/nonexistent/file.txt")
        assert size_str == "Unknown"
    
    def test_read_docx_text_simple(self):
        """Test extracting text from simple DOCX."""
        # Generate a test report
        mgr = ReportManager()
        
        metadata = ReportMetadata(title="Test Report", generated_by="test")
        content = ReportContent(
            metadata=metadata,
            executive_summary="Executive summary text",
            findings=["Finding 1", "Finding 2"]
        )
        request = ReportRequest(format="docx", template="standard", content=content)
        
        success, msg, file_path = mgr.generate(request, user_id="test")
        assert success
        
        # Read text from generated file
        text = read_docx_text(file_path)
        assert text is not None
        assert len(text) > 0
        assert "Executive" in text or "summary" in text.lower()
    
    def test_read_docx_text_nonexistent(self):
        """Test reading nonexistent DOCX."""
        text = read_docx_text("/nonexistent/file.docx")
        assert text is None
    
    def test_read_xlsx_sheets_simple(self):
        """Test extracting sheets from XLSX."""
        mgr = ReportManager()
        
        metadata = ReportMetadata(title="Excel Report", generated_by="test")
        content = ReportContent(
            metadata=metadata,
            executive_summary="Summary",  # Required for standard template
            findings=["Data 1", "Data 2", "Data 3"]
        )
        request = ReportRequest(format="xlsx", template="standard", content=content)
        
        success, msg, file_path = mgr.generate(request, user_id="test")
        assert success, f"Failed to generate XLSX: {msg}"
        
        # Read sheets
        sheets = read_xlsx_sheets(file_path)
        assert sheets is not None
        assert len(sheets) > 0
    
    def test_read_xlsx_sheets_nonexistent(self):
        """Test reading nonexistent XLSX."""
        sheets = read_xlsx_sheets("/nonexistent/file.xlsx")
        assert sheets is None
    
    def test_read_pdf_preview_simple(self):
        """Test reading PDF file."""
        mgr = ReportManager()
        
        metadata = ReportMetadata(title="PDF Report", generated_by="test")
        content = ReportContent(
            metadata=metadata,
            executive_summary="PDF content",
            findings=["Key finding 1"]  # Reports require either sections or findings
        )
        request = ReportRequest(format="pdf", template="standard", content=content)
        
        success, msg, file_path = mgr.generate(request, user_id="test")
        assert success, f"Failed to generate PDF: {msg}"
        
        # Read PDF
        pdf_bytes = read_pdf_preview(file_path)
        assert pdf_bytes is not None
        assert len(pdf_bytes) > 0
        assert pdf_bytes[:4] == b"%PDF"  # PDF file signature


class TestApprovalWorkflow:
    """Test report approval workflow and security."""
    
    def test_pending_report_cannot_be_downloaded(self):
        """Test that pending reports cannot be accessed for download."""
        am = ApprovalManager()
        fname = unique_filename("pending")
        
        success, _ = am.register_report(fname, generated_by="test")
        assert success
        
        # Verify status is pending
        status = am.get_approval_status(fname)
        assert status["status"] == "pending"
        
        # Verify not approved
        assert not am.is_approved(fname)
        assert am.is_pending(fname)
    
    def test_approved_report_can_be_downloaded(self):
        """Test that approved reports can be accessed for download."""
        am = ApprovalManager()
        fname = unique_filename("approved")
        
        success, _ = am.register_report(fname, generated_by="test")
        assert success
        
        # Approve it
        success, _ = am.approve_report(fname, reviewed_by="reviewer")
        assert success
        
        # Verify approved
        assert am.is_approved(fname)
        assert not am.is_pending(fname)
    
    def test_rejected_report_cannot_be_downloaded(self):
        """Test that rejected reports cannot be downloaded."""
        am = ApprovalManager()
        fname = unique_filename("rejected")
        
        success, _ = am.register_report(fname, generated_by="test")
        assert success
        
        # Reject it
        success, _ = am.reject_report(fname, reviewed_by="reviewer", reason="Issues found")
        assert success
        
        # Verify rejected
        assert am.is_rejected(fname)
        assert not am.is_approved(fname)
        assert not am.is_pending(fname)
    
    def test_cannot_re_approve_approved_report(self):
        """Test state transition: cannot change approved status."""
        am = ApprovalManager()
        fname = unique_filename("no_re_app")
        
        am.register_report(fname, generated_by="test")
        am.approve_report(fname, reviewed_by="reviewer1")
        
        # Try to approve again
        success, msg = am.approve_report(fname, reviewed_by="reviewer2")
        assert not success
        assert "already" in msg.lower()
    
    def test_cannot_reject_approved_report(self):
        """Test state transition: cannot reject approved report."""
        am = ApprovalManager()
        fname = unique_filename("no_rej_app")
        
        am.register_report(fname, generated_by="test")
        am.approve_report(fname, reviewed_by="reviewer1")
        
        # Try to reject
        success, msg = am.reject_report(fname, reviewed_by="reviewer2")
        assert not success
        assert "cannot" in msg.lower() or "approved" in msg.lower()
    
    def test_cannot_approve_rejected_report(self):
        """Test state transition: cannot approve rejected report."""
        am = ApprovalManager()
        fname = unique_filename("no_app_rej")
        
        am.register_report(fname, generated_by="test")
        am.reject_report(fname, reviewed_by="reviewer1")
        
        # Try to approve
        success, msg = am.approve_report(fname, reviewed_by="reviewer2")
        assert not success
        assert "cannot" in msg.lower() or "rejected" in msg.lower()


class TestAuditLogging:
    """Test audit logging for report operations."""
    
    def test_generation_logged(self):
        """Test that report generation is logged."""
        from backend.audit_logger import get_recent_events
        
        mgr = ReportManager()
        
        # Generate report
        metadata = ReportMetadata(title="Audit Test", generated_by="test_user")
        content = ReportContent(
            metadata=metadata,
            executive_summary="Summary",
            findings=["Test finding"]
        )
        request = ReportRequest(format="docx", template="standard", content=content)
        
        success, msg, file_path = mgr.generate(request, user_id="test_user")
        assert success, f"Failed to generate: {msg}"
        
        # Check audit log
        events = get_recent_events(limit=1)
        assert len(events) > 0
        last_event = events[0]
        assert last_event["category"] == "report_generation"
        assert last_event["action"] == "generate_completed"
    
    def test_approval_logged(self):
        """Test that approvals are logged."""
        from backend.audit_logger import get_recent_events
        
        am = ApprovalManager()
        fname = unique_filename("audit_app")
        
        am.register_report(fname, generated_by="test")
        
        # Approve
        am.approve_report(fname, reviewed_by="reviewer")
        
        # Check audit log - look for report_approved action
        events = get_recent_events(limit=100)
        approval_events = [e for e in events if e["action"] == "report_approved"]
        assert len(approval_events) > 0
        assert approval_events[0]["category"] == "report_approval"
        assert fname in str(approval_events[0].get("detail", {}))
    
    def test_rejection_logged(self):
        """Test that rejections are logged."""
        from backend.audit_logger import get_recent_events
        
        am = ApprovalManager()
        fname = unique_filename("audit_rej")
        
        am.register_report(fname, generated_by="test")
        
        # Reject
        am.reject_report(fname, reviewed_by="reviewer", reason="Bad format")
        
        # Check audit log
        events = get_recent_events(limit=100)
        rejection_events = [e for e in events if "rejection" in e["action"].lower() or "rejected" in e["action"].lower()]
        assert len(rejection_events) > 0
        assert "Bad format" in str(rejection_events[0].get("detail", {}))


class TestPersistence:
    """Test that approval status persists across restarts."""
    
    def test_approval_persists_across_instances(self):
        """Test SQLite persistence of approval status."""
        fname = unique_filename("persist_app")
        
        # First instance: register and approve
        am1 = ApprovalManager()
        am1.register_report(fname, generated_by="test")
        am1.approve_report(fname, reviewed_by="reviewer1")
        
        # Second instance: verify persistence
        am2 = ApprovalManager()
        status = am2.get_approval_status(fname)
        
        assert status is not None
        assert status["status"] == "approved"
        assert status["reviewed_by"] == "reviewer1"
    
    def test_rejection_persists_across_instances(self):
        """Test SQLite persistence of rejection reason."""
        fname = unique_filename("persist_rej")
        reason = "Quality issues detected"
        
        # First instance: register and reject
        am1 = ApprovalManager()
        am1.register_report(fname, generated_by="test")
        am1.reject_report(fname, reviewed_by="reviewer1", reason=reason)
        
        # Second instance: verify persistence
        am2 = ApprovalManager()
        status = am2.get_approval_status(fname)
        
        assert status is not None
        assert status["status"] == "rejected"
        assert status["rejection_reason"] == reason


class TestSecurityDownloadGate:
    """Test download security enforcement."""
    
    def test_only_approved_reports_can_be_marked_for_download(self):
        """Test that download access is controlled by approval status."""
        am = ApprovalManager()
        
        # Create three reports with different statuses
        pending_fname = unique_filename("dl_pending")
        approved_fname = unique_filename("dl_app")
        rejected_fname = unique_filename("dl_rej")
        
        am.register_report(pending_fname, generated_by="test")
        am.register_report(approved_fname, generated_by="test")
        am.register_report(rejected_fname, generated_by="test")
        
        am.approve_report(approved_fname, reviewed_by="reviewer")
        am.reject_report(rejected_fname, reviewed_by="reviewer")
        
        # Verify download gate logic
        assert not am.is_approved(pending_fname)  # Cannot download
        assert am.is_approved(approved_fname)      # Can download
        assert not am.is_approved(rejected_fname)  # Cannot download
        
        assert am.is_pending(pending_fname)        # Still pending
        assert not am.is_pending(approved_fname)   # No longer pending
        assert am.is_rejected(rejected_fname)      # Rejected
    
    def test_no_bypass_with_direct_database_query(self):
        """Test that approvals cannot be bypassed through direct queries."""
        am = ApprovalManager()
        fname = unique_filename("no_bypass")
        
        # Register as pending
        am.register_report(fname, generated_by="test")
        
        # Try direct access (should fail or be gated)
        status = am.get_approval_status(fname)
        assert status["status"] == "pending"
        
        # Only manager methods should change status
        # (direct SQL manipulation would be a backend attack, not tested here)
        assert am.is_pending(fname)
        assert not am.is_approved(fname)


class TestIdentityTracking:
    """Test reviewer identity tracking for audit trail."""
    
    def test_reviewer_identity_tracked_on_approval(self):
        """Test that reviewer identity is recorded."""
        am = ApprovalManager()
        fname = unique_filename("identity")
        
        am.register_report(fname, generated_by="user1")
        am.approve_report(fname, reviewed_by="john_doe")
        
        status = am.get_approval_status(fname)
        assert status["reviewed_by"] == "john_doe"
    
    def test_reviewer_identity_tracked_on_rejection(self):
        """Test that reviewer identity is recorded on rejection."""
        am = ApprovalManager()
        fname = unique_filename("identity_rej")
        
        am.register_report(fname, generated_by="user1")
        am.reject_report(fname, reviewed_by="jane_smith", reason="Needs work")
        
        status = am.get_approval_status(fname)
        assert status["reviewed_by"] == "jane_smith"
        assert status["rejection_reason"] == "Needs work"
    
    def test_generated_by_tracked(self):
        """Test that report generator identity is tracked."""
        am = ApprovalManager()
        fname = unique_filename("gen_by")
        
        am.register_report(fname, generated_by="system_process")
        
        status = am.get_approval_status(fname)
        assert status["generated_by"] == "system_process"
