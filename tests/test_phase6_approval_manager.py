"""Phase 6 - Report Approval Manager tests."""

import pytest
from backend.report.approval_manager import ApprovalManager
from datetime import datetime
import uuid


def unique_filename(prefix="test", suffix=".docx"):
    """Generate a unique filename to avoid collisions in persistent test DB."""
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    ms = str(datetime.now().microsecond)[:6]
    uid = str(uuid.uuid4())[:8]
    return f"{prefix}_{ts}_{ms}_{uid}{suffix}"


class TestApprovalManager:
    """Test ApprovalManager persistence and workflow."""
    
    def test_manager_initializes(self):
        """Test that manager initializes without error."""
        am = ApprovalManager()
        assert am is not None
    
    def test_register_report(self):
        """Test registering a report."""
        am = ApprovalManager()
        fname = unique_filename("reg")
        success, msg = am.register_report(fname, "user1")
        assert success
        assert "registered" in msg.lower()
    
    def test_register_duplicate_fails(self):
        """Test that registering same report twice fails."""
        am = ApprovalManager()
        fname = unique_filename("dup")
        success1, _ = am.register_report(fname, "user1")
        assert success1
        
        success2, msg = am.register_report(fname, "user1")
        assert not success2
        assert "already" in msg.lower()
    
    def test_get_approval_status_pending(self):
        """Test getting status of pending report."""
        am = ApprovalManager()
        fname = unique_filename("stat")
        am.register_report(fname, "user1")
        
        status = am.get_approval_status(fname)
        assert status is not None
        assert status["status"] == "pending"
        assert status["generated_by"] == "user1"
        assert status["reviewed_by"] is None
    
    def test_get_approval_status_not_found(self):
        """Test getting status of nonexistent report."""
        am = ApprovalManager()
        status = am.get_approval_status("definitely_does_not_exist_xyz_123.docx")
        assert status is None
    
    def test_approve_pending_report(self):
        """Test approving a pending report."""
        am = ApprovalManager()
        fname = unique_filename("app")
        am.register_report(fname, "user1")
        
        success, msg = am.approve_report(fname, "reviewer1")
        assert success
        assert "approved" in msg.lower()
        
        status = am.get_approval_status(fname)
        assert status["status"] == "approved"
        assert status["reviewed_by"] == "reviewer1"
        assert status["reviewed_at"] is not None
    
    def test_approve_nonexistent_fails(self):
        """Test approving nonexistent report fails."""
        am = ApprovalManager()
        success, msg = am.approve_report("nonexistent_xyz_999.docx", "reviewer")
        assert not success
        assert "not found" in msg.lower()
    
    def test_approve_already_approved_fails(self):
        """Test approving already approved report fails."""
        am = ApprovalManager()
        fname = unique_filename("already")
        am.register_report(fname, "user1")
        am.approve_report(fname, "reviewer1")
        
        success, msg = am.approve_report(fname, "reviewer2")
        assert not success
        assert "already" in msg.lower()
    
    def test_reject_pending_report(self):
        """Test rejecting a pending report."""
        am = ApprovalManager()
        fname = unique_filename("rej")
        am.register_report(fname, "user1")
        
        success, msg = am.reject_report(fname, "reviewer1", reason="Needs revisions")
        assert success
        assert "rejected" in msg.lower()
        
        status = am.get_approval_status(fname)
        assert status["status"] == "rejected"
        assert status["reviewed_by"] == "reviewer1"
        assert status["rejection_reason"] == "Needs revisions"
    
    def test_reject_nonexistent_fails(self):
        """Test rejecting nonexistent report fails."""
        am = ApprovalManager()
        success, msg = am.reject_report("nonexistent_xyz_999.docx", "reviewer")
        assert not success
    
    def test_reject_already_rejected_fails(self):
        """Test rejecting already rejected report fails."""
        am = ApprovalManager()
        fname = unique_filename("already_rej")
        am.register_report(fname, "user1")
        am.reject_report(fname, "reviewer1")
        
        success, msg = am.reject_report(fname, "reviewer2")
        assert not success
        assert "already" in msg.lower()
    
    def test_cannot_approve_rejected(self):
        """Test that rejected reports cannot be approved."""
        am = ApprovalManager()
        fname = unique_filename("cantapp")
        am.register_report(fname, "user1")
        am.reject_report(fname, "reviewer1")
        
        success, msg = am.approve_report(fname, "reviewer2")
        assert not success
        assert "cannot" in msg.lower() or "rejected" in msg.lower()
    
    def test_cannot_reject_approved(self):
        """Test that approved reports cannot be rejected."""
        am = ApprovalManager()
        fname = unique_filename("cantrej")
        am.register_report(fname, "user1")
        am.approve_report(fname, "reviewer1")
        
        success, msg = am.reject_report(fname, "reviewer2")
        assert not success
        assert "cannot" in msg.lower() or "approved" in msg.lower()
    
    def test_is_approved(self):
        """Test is_approved check."""
        am = ApprovalManager()
        fname = unique_filename("isapp")
        am.register_report(fname, "user1")
        
        assert not am.is_approved(fname)
        am.approve_report(fname, "reviewer")
        assert am.is_approved(fname)
    
    def test_is_rejected(self):
        """Test is_rejected check."""
        am = ApprovalManager()
        fname = unique_filename("isrej")
        am.register_report(fname, "user1")
        
        assert not am.is_rejected(fname)
        am.reject_report(fname, "reviewer")
        assert am.is_rejected(fname)
    
    def test_is_pending(self):
        """Test is_pending check."""
        am = ApprovalManager()
        fname = unique_filename("ispend")
        am.register_report(fname, "user1")
        
        assert am.is_pending(fname)
        am.approve_report(fname, "reviewer")
        assert not am.is_pending(fname)
    
    def test_get_pending_reports(self):
        """Test getting pending reports."""
        am = ApprovalManager()
        f1, f2, f3 = unique_filename("p1"), unique_filename("p2"), unique_filename("app")
        
        am.register_report(f1, "user1")
        am.register_report(f2, "user1")
        am.register_report(f3, "user1")
        am.approve_report(f3, "reviewer")
        
        pending = am.get_pending_reports(100)
        assert any(r["filename"] == f1 for r in pending)
        assert any(r["filename"] == f2 for r in pending)
        assert all(r["status"] == "pending" for r in pending)
    
    def test_get_all_reports(self):
        """Test getting all reports."""
        am = ApprovalManager()
        filenames = [unique_filename(f"all_{i}") for i in range(3)]
        
        for f in filenames:
            am.register_report(f, "user1")
        
        all_reports = am.get_all_reports(100)
        for fname in filenames:
            assert any(r["filename"] == fname for r in all_reports)
        assert all("filename" in r for r in all_reports)
        assert all("status" in r for r in all_reports)
    
    def test_approval_persistence(self):
        """Test that approvals persist across manager instances."""
        fname = unique_filename("persist")
        
        am1 = ApprovalManager()
        am1.register_report(fname, "user1")
        am1.approve_report(fname, "reviewer1")
        
        am2 = ApprovalManager()
        status = am2.get_approval_status(fname)
        assert status is not None
        assert status["status"] == "approved"
        assert status["reviewed_by"] == "reviewer1"
