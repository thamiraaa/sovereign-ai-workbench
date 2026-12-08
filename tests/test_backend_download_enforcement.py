"""Direct backend download enforcement tests - verify download_report() method blocks unapproved."""

import pytest
from pathlib import Path
import tempfile
import os
from datetime import datetime
import uuid
from backend.report.report_manager import ReportManager
from backend.report.approval_manager import ApprovalManager
from backend.report.schemas import ReportContent, ReportMetadata, ReportRequest


def unique_filename(prefix="test", suffix=".docx"):
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    ms = str(datetime.now().microsecond)[:6]
    uid = str(uuid.uuid4())[:8]
    return f"{prefix}_{ts}_{ms}_{uid}{suffix}"


class TestBackendDownloadEnforcement:
    """Test download_report() method directly to verify approval gate."""
    
    def test_download_blocked_for_pending(self):
        """Direct test: download_report() blocks pending reports."""
        rm = ReportManager()
        am = ApprovalManager()
        
        # Create a test file
        fname = unique_filename("download_pending")
        test_path = rm.REPORTS_DIR / fname
        test_path.write_bytes(b"Test PDF content %PDF")
        
        try:
            # Register as pending
            am.register_report(fname, generated_by="test_user")
            
            # Verify status
            assert am.is_pending(fname), "Report should be pending"
            
            # Try to download - should be blocked
            success, message, file_bytes = rm.download_report(fname, user_id="test_downloader")
            
            assert not success, "SECURITY: Pending report should not be downloadable"
            assert file_bytes is None, "SECURITY: Pending report should return no bytes"
            assert "pending" in message.lower(), f"Message should indicate pending status: {message}"
            
        finally:
            if test_path.exists():
                test_path.unlink()
    
    def test_download_blocked_for_rejected(self):
        """Direct test: download_report() blocks rejected reports."""
        rm = ReportManager()
        am = ApprovalManager()
        
        # Create a test file
        fname = unique_filename("download_rejected")
        test_path = rm.REPORTS_DIR / fname
        test_path.write_bytes(b"Test PDF content %PDF")
        
        try:
            # Register and reject
            am.register_report(fname, generated_by="test_user")
            am.reject_report(fname, reviewed_by="reviewer", reason="Quality issue")
            
            # Verify status
            assert am.is_rejected(fname), "Report should be rejected"
            
            # Try to download - should be blocked
            success, message, file_bytes = rm.download_report(fname, user_id="test_downloader")
            
            assert not success, "SECURITY: Rejected report should not be downloadable"
            assert file_bytes is None, "SECURITY: Rejected report should return no bytes"
            assert "rejected" in message.lower(), f"Message should indicate rejected status: {message}"
            
        finally:
            if test_path.exists():
                test_path.unlink()
    
    def test_download_allowed_for_approved(self):
        """Direct test: download_report() allows approved reports."""
        rm = ReportManager()
        am = ApprovalManager()
        
        # Create a test file with known content
        fname = unique_filename("download_approved")
        test_content = b"Test PDF content %PDF - this is the actual file content"
        test_path = rm.REPORTS_DIR / fname
        test_path.write_bytes(test_content)
        
        try:
            # Register and approve
            am.register_report(fname, generated_by="test_user")
            am.approve_report(fname, reviewed_by="reviewer")
            
            # Verify status
            assert am.is_approved(fname), "Report should be approved"
            
            # Download - should succeed
            success, message, file_bytes = rm.download_report(fname, user_id="test_downloader")
            
            assert success, f"SECURITY: Approved report should be downloadable. Error: {message}"
            assert file_bytes is not None, "SECURITY: Approved report should return bytes"
            assert file_bytes == test_content, "Downloaded content should match original"
            
        finally:
            if test_path.exists():
                test_path.unlink()
    
    def test_download_blocked_for_missing_approval_record(self):
        """Direct test: download_report() blocks if report not in approval DB."""
        rm = ReportManager()
        
        # Create a file but DON'T register it
        fname = unique_filename("download_unregistered")
        test_path = rm.REPORTS_DIR / fname
        test_path.write_bytes(b"Test content %PDF")
        
        try:
            # Try to download unregistered report
            success, message, file_bytes = rm.download_report(fname, user_id="test_downloader")
            
            assert not success, "SECURITY: Unregistered report (not in approval DB) should not be downloadable"
            assert file_bytes is None, "SECURITY: Unregistered report should return no bytes"
            
        finally:
            if test_path.exists():
                test_path.unlink()
    
    def test_download_method_logs_success(self):
        """Test that download_report() logs successful downloads."""
        rm = ReportManager()
        am = ApprovalManager()
        
        # Create and approve test file
        fname = unique_filename("download_logged")
        test_path = rm.REPORTS_DIR / fname
        test_path.write_bytes(b"Test content")
        
        try:
            am.register_report(fname, generated_by="test_user")
            am.approve_report(fname, reviewed_by="reviewer")
            
            # Download (should log)
            success, message, file_bytes = rm.download_report(fname, user_id="test_downloader")
            
            assert success, "Download should succeed"
            # Audit logging happens internally - we're just verifying no exception
            
        finally:
            if test_path.exists():
                test_path.unlink()
    
    def test_download_method_logs_blocked(self):
        """Test that download_report() logs blocked downloads."""
        rm = ReportManager()
        am = ApprovalManager()
        
        # Create pending test file
        fname = unique_filename("download_blocked_logged")
        test_path = rm.REPORTS_DIR / fname
        test_path.write_bytes(b"Test content")
        
        try:
            am.register_report(fname, generated_by="test_user")
            
            # Download attempt (should log and block)
            success, message, file_bytes = rm.download_report(fname, user_id="test_downloader")
            
            assert not success, "Download should be blocked"
            # Audit logging happens internally - we're just verifying no exception
            
        finally:
            if test_path.exists():
                test_path.unlink()
    
    def test_download_persists_across_manager_instances(self):
        """Test approval status persists - one instance blocks, another also blocks."""
        rm1 = ReportManager()
        am = ApprovalManager()
        
        fname = unique_filename("download_persist")
        test_path = rm1.REPORTS_DIR / fname
        test_content = b"Persistent test content"
        test_path.write_bytes(test_content)
        
        try:
            # Register and leave as pending
            am.register_report(fname, generated_by="user1")
            
            # Manager 1 tries to download - blocked
            success1, msg1, bytes1 = rm1.download_report(fname, user_id="user1")
            assert not success1, "Manager 1: Pending report should be blocked"
            
            # Manager 2 (new instance) also tries - should also be blocked
            rm2 = ReportManager()
            success2, msg2, bytes2 = rm2.download_report(fname, user_id="user2")
            assert not success2, "Manager 2: Pending report should still be blocked (persisted)"
            
        finally:
            if test_path.exists():
                test_path.unlink()
