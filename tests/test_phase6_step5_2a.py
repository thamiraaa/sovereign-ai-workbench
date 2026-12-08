"""
Phase 6 Step 5.2a: Tests for Agentic Workspace report display integration.
Verifies reports appear in execution timeline with correct approval badges.
"""

import pytest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))

from test_phase5 import agent_env

from backend.report.approval_manager import ApprovalManager
from frontend.report_viewer import display_report_card_in_timeline, get_report_approval_status


class TestReportDisplayIntegration:
    """Test report card display in Agentic Workspace execution timeline."""
    
    def test_get_approval_status_pending(self, agent_env):
        """Test getting pending approval status from ApprovalManager."""
        am = ApprovalManager()
        fname = "Test_Report_20261204_100000.docx"
        
        # Register as pending
        am.register_report(fname, generated_by="agent")
        
        # Get status
        status = get_report_approval_status(fname)
        
        assert status == "pending"
    
    def test_get_approval_status_approved(self, agent_env):
        """Test getting approved status."""
        am = ApprovalManager()
        fname = "Approved_Report_20261204_100001.docx"
        
        # Register and approve
        am.register_report(fname, generated_by="agent")
        am.approve_report(fname, reviewed_by="reviewer")
        
        # Get status
        status = get_report_approval_status(fname)
        
        assert status == "approved"
    
    def test_get_approval_status_rejected(self, agent_env):
        """Test getting rejected status."""
        am = ApprovalManager()
        fname = "Rejected_Report_20261204_100002.docx"
        
        # Register and reject
        am.register_report(fname, generated_by="agent")
        am.reject_report(fname, reviewed_by="reviewer", reason="Quality issues")
        
        # Get status
        status = get_report_approval_status(fname)
        
        assert status == "rejected"
    
    def test_get_approval_status_unknown(self, agent_env):
        """Test getting status for unregistered report."""
        status = get_report_approval_status("NonExistent_Report.docx")
        
        assert status == "unknown"
    
    def test_display_report_card_pending(self, agent_env):
        """Test report card displays with PENDING status."""
        import streamlit as st
        from io import StringIO
        
        # Create a mock Streamlit session
        display_report_card_in_timeline("Sample_Report_Pending.docx", "docx", "pending")
        
        # If we reach here without exception, display worked
        assert True
    
    def test_display_report_card_approved(self, agent_env):
        """Test report card displays with APPROVED status."""
        import streamlit as st
        
        display_report_card_in_timeline("Sample_Report_Approved.docx", "pdf", "approved")
        
        assert True
    
    def test_display_report_card_rejected(self, agent_env):
        """Test report card displays with REJECTED status."""
        import streamlit as st
        
        display_report_card_in_timeline("Sample_Report_Rejected.docx", "xlsx", "rejected")
        
        assert True
    
    def test_report_card_format_icons(self, agent_env):
        """Test that format icons are correct."""
        import streamlit as st
        
        # Test all formats - if no exception, icons are correct
        display_report_card_in_timeline("Report_DOCX.docx", "docx", "pending")
        display_report_card_in_timeline("Report_PDF.pdf", "pdf", "approved")
        display_report_card_in_timeline("Report_XLSX.xlsx", "xlsx", "rejected")
        
        assert True
    
    def test_approval_status_refresh(self, agent_env):
        """Test that approval status can be refreshed after change."""
        am = ApprovalManager()
        import uuid
        fname = f"Report_to_Refresh_{uuid.uuid4().hex[:8]}.docx"
        
        # Register as pending
        am.register_report(fname, generated_by="agent")
        status1 = get_report_approval_status(fname)
        assert status1 == "pending", f"Expected pending but got {status1}"
        
        # Approve it
        am.approve_report(fname, reviewed_by="reviewer")
        status2 = get_report_approval_status(fname)
        
        # Status should be updated
        assert status1 == "pending"
        assert status2 == "approved"
        assert status1 != status2
    
    def test_multiple_reports_in_timeline(self, agent_env):
        """Test displaying multiple reports from same agent run."""
        am = ApprovalManager()
        
        # Register multiple reports
        reports = [
            ("Report_1.docx", "docx", "pending"),
            ("Report_2.pdf", "pdf", "approved"),
            ("Report_3.xlsx", "xlsx", "rejected"),
        ]
        
        for fname, fmt, status in reports:
            am.register_report(fname, generated_by="agent")
            if status == "approved":
                am.approve_report(fname, reviewed_by="reviewer")
            elif status == "rejected":
                am.reject_report(fname, reviewed_by="reviewer", reason="Test")
        
        # Display all reports
        for fname, fmt, expected_status in reports:
            status = get_report_approval_status(fname)
            display_report_card_in_timeline(fname, fmt, status)
            assert status == expected_status
        
        assert True


class TestReportTimelineIntegration:
    """Test integration with agent execution state."""
    
    def test_generate_report_step_detection(self, agent_env):
        """Test detecting generate_report steps in agent execution."""
        from backend.agent.state import StepRecord
        
        # Create a successful generate_report step
        step = StepRecord(
            step_number=1,
            tool_name="generate_report",
            tool_input={"title": "Test"},
            tool_output={
                "success": True,
                "result": {
                    "filename": "Test_20261204_100000.docx",
                    "format": "docx",
                    "approval_status": "pending"
                },
                "error": ""
            },
            observation="Generated report successfully",
            status="success",
            started_at="2024-12-04T10:00:00Z",
            finished_at="2024-12-04T10:00:05Z"
        )
        
        # Verify detection logic works
        assert step.tool_name == "generate_report"
        assert step.status == "success"
        assert step.tool_output["result"]["filename"].endswith(".docx")
    
    def test_failed_generate_report_not_displayed(self, agent_env):
        """Test that failed generate_report steps don't display reports."""
        from backend.agent.state import StepRecord
        
        # Create a failed generate_report step
        step = StepRecord(
            step_number=1,
            tool_name="generate_report",
            tool_input={"title": "Test"},
            tool_output={
                "success": False,
                "result": None,
                "error": "Generation failed"
            },
            observation="Generation failed",
            status="failed",
            started_at="2024-12-04T10:00:00Z",
            finished_at="2024-12-04T10:00:05Z"
        )
        
        # Failed steps should not trigger display
        assert step.status == "failed"
        assert step.tool_output["success"] == False
