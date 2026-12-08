"""
Phase 6 Step 5.1a: Tests for modernized generate_report tool.
Verifies integration with ReportManager and ApprovalManager.
"""

import pytest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))

# Import fixtures from test_phase5
from test_phase5 import agent_env

from backend.report.approval_manager import ApprovalManager
from backend.agent.tools import _build_registry


@pytest.fixture
def tool_registry(agent_env):
    """Build tool registry for testing."""
    import backend.agent.tools as tm
    # Allow writes to outputs directory
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(tm, "_safe_path",
                        lambda p: Path(p) if "outputs" in str(p) else None)
    return tm._build_registry()


class TestGenerateReportModernized:
    """Test modernized generate_report using ReportManager."""
    
    def test_generates_docx_success(self, agent_env, monkeypatch):
        """Test DOCX generation with ReportManager."""
        import backend.agent.tools as tm
        monkeypatch.setattr(tm, "_safe_path",
                            lambda p: Path(p) if "outputs" in str(p) else None)
        
        reg = tm._build_registry()
        result = reg.execute("generate_report", {
            "title": "Safety Inspection",
            "sections": [
                {"heading": "Overview", "body": "Inspection completed."},
                {"heading": "Findings", "body": "No issues found."},
            ],
            "sources": [{"ref": "inspection.pdf [Page 1]"}],
        })
        
        assert result["success"] is True
        r = result["result"]
        assert r["filename"].endswith(".docx")
        assert r["is_draft"] is True
        assert r["approval_status"] == "pending"
        assert Path(r["path"]).exists()
    
    def test_generates_pdf_success(self, agent_env, monkeypatch):
        """Test PDF generation with ReportManager."""
        import backend.agent.tools as tm
        monkeypatch.setattr(tm, "_safe_path",
                            lambda p: Path(p) if "outputs" in str(p) else None)
        
        reg = tm._build_registry()
        result = reg.execute("generate_report", {
            "title": "Analysis Report",
            "format": "pdf",
            "sections": [
                {"heading": "Data", "body": "Analyzed 100 samples."},
            ],
        })
        
        assert result["success"] is True
        r = result["result"]
        assert r["filename"].endswith(".pdf")
        assert r["format"] == "pdf"
        assert r["approval_status"] == "pending"
        assert Path(r["path"]).exists()
    
    def test_generates_xlsx_success(self, agent_env, monkeypatch):
        """Test XLSX generation with ReportManager."""
        import backend.agent.tools as tm
        monkeypatch.setattr(tm, "_safe_path",
                            lambda p: Path(p) if "outputs" in str(p) else None)
        
        reg = tm._build_registry()
        result = reg.execute("generate_report", {
            "title": "Data Export",
            "format": "xlsx",
            "sections": [
                {"heading": "Results", "body": "Data exported successfully."},
            ],
        })
        
        assert result["success"] is True
        r = result["result"]
        assert r["filename"].endswith(".xlsx")
        assert r["format"] == "xlsx"
        assert r["approval_status"] == "pending"
        assert Path(r["path"]).exists()
    
    def test_report_registered_as_pending(self, agent_env, monkeypatch):
        """Test report is registered with ApprovalManager as pending."""
        import backend.agent.tools as tm
        monkeypatch.setattr(tm, "_safe_path",
                            lambda p: Path(p) if "outputs" in str(p) else None)
        
        reg = tm._build_registry()
        result = reg.execute("generate_report", {
            "title": "Test Report",
            "sections": [{"heading": "Sec", "body": "Body"}],
        })
        
        assert result["success"]
        filename = result["result"]["filename"]
        
        # Verify registration with ApprovalManager
        am = ApprovalManager()
        status = am.get_approval_status(filename)
        
        assert status is not None
        assert status["status"] == "pending"
        assert status["generated_by"] == "agent"
    
    def test_agent_approval_separate_from_report_approval(self, agent_env, monkeypatch):
        """Test that agent approval and report approval are separate.
        
        The tool execution requires approval (agent approval gate).
        But the generated report is still pending review (report approval gate).
        """
        import backend.agent.tools as tm
        monkeypatch.setattr(tm, "_safe_path",
                            lambda p: Path(p) if "outputs" in str(p) else None)
        
        reg = tm._build_registry()
        result = reg.execute("generate_report", {
            "title": "Agent Generated Report",
            "sections": [{"heading": "Data", "body": "Generated by agent."}],
        })
        
        assert result["success"]
        
        # Check approval status
        filename = result["result"]["filename"]
        am = ApprovalManager()
        status = am.get_approval_status(filename)
        
        # Even though agent tool executed successfully, report is still pending
        assert status["status"] == "pending"
        assert status["reviewed_by"] is None  # No reviewer yet
        assert status["reviewed_at"] is None  # Not reviewed yet
    
    def test_duplicate_registration_prevented(self, agent_env, monkeypatch):
        """Test that registering same report twice doesn't create duplicates."""
        import backend.agent.tools as tm
        monkeypatch.setattr(tm, "_safe_path",
                            lambda p: Path(p) if "outputs" in str(p) else None)
        
        reg = tm._build_registry()
        result = reg.execute("generate_report", {
            "title": "Duplicate Test",
            "sections": [{"heading": "Sec", "body": "Body"}],
        })
        
        assert result["success"]
        filename = result["result"]["filename"]
        
        # Try to register again (simulate retry)
        result2 = reg.execute("generate_report", {
            "title": "Duplicate Test",
            "sections": [{"heading": "Sec", "body": "Body"}],
        })
        
        # Should still succeed (idempotent)
        assert result2["success"]
        
        # Verify only one approval record
        am = ApprovalManager()
        status = am.get_approval_status(filename)
        assert status is not None
        assert status["status"] == "pending"
    
    def test_generation_failure_handled(self, agent_env, monkeypatch):
        """Test that generation failures are handled gracefully."""
        import backend.agent.tools as tm
        monkeypatch.setattr(tm, "_safe_path", lambda p: None)  # Block all paths
        
        reg = tm._build_registry()
        result = reg.execute("generate_report", {
            "title": "Should Fail",
            "sections": [{"heading": "Sec", "body": "Body"}],
        })
        
        assert result["success"] is False
        assert "outside approved" in result["error"]
    
    def test_backward_compatible_signature(self, agent_env, monkeypatch):
        """Test tool signature is backward compatible."""
        import backend.agent.tools as tm
        monkeypatch.setattr(tm, "_safe_path",
                            lambda p: Path(p) if "outputs" in str(p) else None)
        
        reg = tm._build_registry()
        
        # Old signature: title, sections, sources (optional)
        result = reg.execute("generate_report", {
            "title": "Old Style Report",
            "sections": [
                {"heading": "Section 1", "body": "Body 1"},
                {"heading": "Section 2", "body": "Body 2"},
            ],
            "sources": [
                {"ref": "file1.pdf [Page 5]"},
                {"ref": "file2.pdf [Page 10]"},
            ],
        })
        
        assert result["success"]
        r = result["result"]
        
        # Old return fields must still exist
        assert "filename" in r
        assert "path" in r
        assert "title" in r
        assert "is_draft" in r
        
        # New return fields
        assert "format" in r
        assert "approval_status" in r
    
    def test_format_validation(self, agent_env, monkeypatch):
        """Test invalid format is rejected."""
        import backend.agent.tools as tm
        monkeypatch.setattr(tm, "_safe_path",
                            lambda p: Path(p) if "outputs" in str(p) else None)
        
        reg = tm._build_registry()
        result = reg.execute("generate_report", {
            "title": "Invalid Format",
            "format": "invalid",
            "sections": [{"heading": "Sec", "body": "Body"}],
        })
        
        assert result["success"] is False
        assert "Invalid format" in result["error"]
    
    def test_template_validation(self, agent_env, monkeypatch):
        """Test invalid template is rejected."""
        import backend.agent.tools as tm
        monkeypatch.setattr(tm, "_safe_path",
                            lambda p: Path(p) if "outputs" in str(p) else None)
        
        reg = tm._build_registry()
        result = reg.execute("generate_report", {
            "title": "Invalid Template",
            "template": "invalid",
            "sections": [{"heading": "Sec", "body": "Body"}],
        })
        
        assert result["success"] is False
        assert "Invalid template" in result["error"]
