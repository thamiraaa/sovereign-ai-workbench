"""Security tests for download enforcement - approve status gate."""

import pytest
from pathlib import Path
from datetime import datetime
import uuid
from backend.report.approval_manager import ApprovalManager


def unique_filename(prefix="test", suffix=".docx"):
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    ms = str(datetime.now().microsecond)[:6]
    uid = str(uuid.uuid4())[:8]
    return f"{prefix}_{ts}_{ms}_{uid}{suffix}"


class TestDownloadSecurity:
    """Test download enforcement at the backend level."""
    
    def test_pending_report_not_approved(self):
        """Security test: Pending reports cannot be marked as approved."""
        am = ApprovalManager()
        fname = unique_filename("security_pending")
        
        am.register_report(fname, generated_by="user1")
        
        # Verify NOT approved
        assert not am.is_approved(fname), \
            "SECURITY FAILURE: Pending report should not be approved"
        assert am.is_pending(fname), \
            "SECURITY FAILURE: New report should be pending"
    
    def test_only_approved_can_download(self):
        """Security test: Only explicitly approved reports can be downloaded."""
        am = ApprovalManager()
        fname = unique_filename("security_app")
        
        am.register_report(fname, generated_by="user1")
        
        # Before approval
        assert not am.is_approved(fname), \
            "SECURITY FAILURE: Unapproved report marked as approved"
        
        # Approve
        success, msg = am.approve_report(fname, reviewed_by="reviewer")
        assert success
        
        # After approval
        assert am.is_approved(fname), \
            "SECURITY FAILURE: Approved report not marked as approved"
        assert not am.is_pending(fname)
    
    def test_rejected_report_not_approved(self):
        """Security test: Rejected reports cannot be downloaded."""
        am = ApprovalManager()
        fname = unique_filename("security_rej")
        
        am.register_report(fname, generated_by="user1")
        
        # Reject it
        success, msg = am.reject_report(fname, reviewed_by="reviewer", reason="Fail")
        assert success
        
        # Verify NOT approved
        assert not am.is_approved(fname), \
            "SECURITY FAILURE: Rejected report marked as approved"
        assert am.is_rejected(fname), \
            "SECURITY FAILURE: Rejected report not marked as rejected"
    
    def test_approval_persists_to_database(self):
        """Security test: Approval status is persisted in SQLite (not volatile)."""
        fname = unique_filename("security_persist")
        
        # Manager 1: Create and approve
        am1 = ApprovalManager()
        am1.register_report(fname, generated_by="user1")
        am1.approve_report(fname, reviewed_by="reviewer")
        
        # Verify via Manager 1
        assert am1.is_approved(fname), \
            "Manager 1: Report should be approved"
        
        # Manager 2 (new instance): Verify persistence
        am2 = ApprovalManager()
        status = am2.get_approval_status(fname)
        
        assert status is not None, \
            "SECURITY FAILURE: Approval status not persisted to database"
        assert status["status"] == "approved", \
            "SECURITY FAILURE: Approval status corrupted across instances"
        assert am2.is_approved(fname), \
            "SECURITY FAILURE: New manager instance cannot see approved status"
    
    def test_cannot_bypass_approval_state_machine(self):
        """Security test: Cannot transition to approved without calling approve()."""
        am = ApprovalManager()
        fname = unique_filename("security_bypass")
        
        am.register_report(fname, generated_by="user1")
        
        # Try direct access to database (this would be a backend attack)
        # We verify the state machine prevents invalid transitions
        
        # Try to approve a report that's already in an invalid state
        # (This tests that only approve() method changes status)
        status1 = am.get_approval_status(fname)
        assert status1["status"] == "pending"
        
        # Reject it
        am.reject_report(fname, reviewed_by="reviewer")
        status2 = am.get_approval_status(fname)
        assert status2["status"] == "rejected"
        
        # Try to approve the rejected report
        success, msg = am.approve_report(fname, reviewed_by="reviewer2")
        assert not success, \
            "SECURITY FAILURE: Allowed approval of rejected report"
        
        # Verify status unchanged
        status3 = am.get_approval_status(fname)
        assert status3["status"] == "rejected", \
            "SECURITY FAILURE: Approval state machine corrupted"
    
    def test_reviewer_identity_logged_for_audit(self):
        """Security test: Reviewer identity is logged for all decisions."""
        am = ApprovalManager()
        fname = unique_filename("security_identity")
        
        am.register_report(fname, generated_by="user1")
        
        # Approve with specific reviewer
        am.approve_report(fname, reviewed_by="john_smith")
        
        # Verify reviewer is recorded
        status = am.get_approval_status(fname)
        assert status["reviewed_by"] == "john_smith", \
            "SECURITY FAILURE: Reviewer identity not recorded"
        assert status["reviewed_at"] is not None, \
            "SECURITY FAILURE: Review timestamp not recorded"
    
    def test_rejection_reason_recorded(self):
        """Security test: Rejection reasons are logged for accountability."""
        am = ApprovalManager()
        fname = unique_filename("security_reason")
        
        am.register_report(fname, generated_by="user1")
        
        reason = "Data inconsistency detected"
        am.reject_report(fname, reviewed_by="reviewer", reason=reason)
        
        status = am.get_approval_status(fname)
        assert status["rejection_reason"] == reason, \
            "SECURITY FAILURE: Rejection reason not recorded"
    
    def test_cannot_re_approve_approved(self):
        """Security test: Cannot accidentally re-approve an already-approved report."""
        am = ApprovalManager()
        fname = unique_filename("security_reapp")
        
        am.register_report(fname, generated_by="user1")
        am.approve_report(fname, reviewed_by="reviewer1")
        
        # Try to approve again with different reviewer
        success, msg = am.approve_report(fname, reviewed_by="reviewer2")
        
        assert not success, \
            "SECURITY FAILURE: Allowed re-approval of approved report"
        
        # Verify reviewer1 still recorded (not overwritten)
        status = am.get_approval_status(fname)
        assert status["reviewed_by"] == "reviewer1", \
            "SECURITY FAILURE: Reviewer identity could be overwritten"
    
    def test_cannot_re_reject_rejected(self):
        """Security test: Cannot accidentally re-reject an already-rejected report."""
        am = ApprovalManager()
        fname = unique_filename("security_rerej")
        
        am.register_report(fname, generated_by="user1")
        am.reject_report(fname, reviewed_by="reviewer1", reason="Issue A")
        
        # Try to reject again with different reason
        success, msg = am.reject_report(fname, reviewed_by="reviewer2", reason="Issue B")
        
        assert not success, \
            "SECURITY FAILURE: Allowed re-rejection of rejected report"
        
        # Verify original rejection reason preserved
        status = am.get_approval_status(fname)
        assert status["rejection_reason"] == "Issue A", \
            "SECURITY FAILURE: Rejection reason could be overwritten"
        assert status["reviewed_by"] == "reviewer1", \
            "SECURITY FAILURE: Reviewer identity could be overwritten"
    
    def test_download_gate_logic(self):
        """Security test: Verify complete download gate logic."""
        am = ApprovalManager()
        
        pending_fname = unique_filename("gate_pending")
        approved_fname = unique_filename("gate_app")
        rejected_fname = unique_filename("gate_rej")
        
        # Setup three reports
        am.register_report(pending_fname, generated_by="user1")
        am.register_report(approved_fname, generated_by="user1")
        am.register_report(rejected_fname, generated_by="user1")
        
        am.approve_report(approved_fname, reviewed_by="reviewer")
        am.reject_report(rejected_fname, reviewed_by="reviewer", reason="Bad")
        
        # Download gate enforcement matrix
        # Only approved reports can pass the gate
        assert not am.is_approved(pending_fname), \
            "Pending: Should NOT be approved for download"
        assert am.is_approved(approved_fname), \
            "Approved: Should be approved for download"
        assert not am.is_approved(rejected_fname), \
            "Rejected: Should NOT be approved for download"
        
        # Verify rejection reason exists for audit
        rejected_status = am.get_approval_status(rejected_fname)
        assert rejected_status["rejection_reason"] == "Bad", \
            "Rejection reason should be auditable"
