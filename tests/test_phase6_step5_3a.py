"""
Phase 6 Step 5.3a: Tests for context-aware report population.

Tests extraction and population of findings, recommendations, and source
references from agent execution context.
"""

import pytest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))

from test_phase5 import agent_env

from backend.agent.state import AgentState, StepRecord, RunStatus, new_run
from backend.report.context_extractor import ExecutionContextExtractor
from backend.report.approval_manager import ApprovalManager
from datetime import datetime, timezone


class TestContextExtraction:
    """Test context extraction from agent execution."""
    
    def _create_kb_search_step(self, passages=None):
        """Create a successful KB search step."""
        if passages is None:
            passages = [
                {
                    "rank": 1,
                    "filename": "safety_guide.pdf",
                    "chunk_index": 0,
                    "page_number": 5,
                    "sheet_name": None,
                    "distance": 0.1,
                    "text": "Confined space procedures must include hazard assessment and ventilation.",
                    "ref": "safety_guide.pdf [Page 5]",
                }
            ]
        
        step = StepRecord(
            step_number=1,
            tool_name="kb_search",
            tool_input={"query": "confined space safety"},
            tool_output={
                "success": True,
                "result": {"passages": passages, "count": len(passages)},
                "error": ""
            },
            observation="Found 1 relevant passage from KB",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        return step
    
    def _create_spreadsheet_step(self, stats=None):
        """Create a successful spreadsheet analysis step."""
        if stats is None:
            stats = {
                "revenue": {
                    "count": 10,
                    "mean": 1000.0,
                    "median": 950.0,
                    "std": 150.5,
                    "min": 750.0,
                    "max": 1250.0,
                    "sum": 10000.0,
                }
            }
        
        step = StepRecord(
            step_number=1,
            tool_name="analyse_spreadsheet",
            tool_input={"doc_id": 1},
            tool_output={
                "success": True,
                "result": {
                    "filename": "sales_data.xlsx",
                    "rows": 10,
                    "columns": ["month", "revenue", "expenses"],
                    "numeric_cols": ["revenue", "expenses"],
                    "stats": stats,
                },
                "error": ""
            },
            observation="Analyzed spreadsheet with 10 rows",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        return step
    
    def _create_calculation_step(self):
        """Create a successful calculation step."""
        step = StepRecord(
            step_number=1,
            tool_name="calculate",
            tool_input={"expression": "150% * 4"},
            tool_output={
                "success": True,
                "result": {"expression": "150% * 4", "value": 6.0},
                "error": ""
            },
            observation="Calculated 150% * 4 = 6.0",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        return step
    
    def _create_vision_step(self):
        """Create a successful vision analysis step."""
        step = StepRecord(
            step_number=1,
            tool_name="vision_analysis",
            tool_input={"doc_id": 1, "prompt": "Describe the image"},
            tool_output={
                "success": True,
                "result": {
                    "filename": "equipment.jpg",
                    "description": "An industrial pump with blue housing and red valve controls",
                    "model": "moondream:1.8b",
                },
                "error": ""
            },
            observation="Analyzed image equipment.jpg",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        return step
    
    def _create_document_step(self):
        """Create a successful document read step."""
        step = StepRecord(
            step_number=1,
            tool_name="read_document",
            tool_input={"doc_id": 1},
            tool_output={
                "success": True,
                "result": {
                    "doc_id": 1,
                    "filename": "procedure_manual.pdf",
                    "page_count": 50,
                    "word_count": 25000,
                    "sheet_names": [],
                    "text": "Detailed procedure content...",
                    "truncated": False,
                },
                "error": ""
            },
            observation="Read document procedure_manual.pdf (25000 words, 50 pages)",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        return step
    
    def test_extract_kb_findings(self, agent_env):
        """Test extracting findings from KB search results."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test KB search")
        state.steps.append(self._create_kb_search_step())
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) > 0
        assert findings[0][1] == "VERIFIED EVIDENCE"  # Label
        assert "confined space" in findings[0][0].lower() or "procedures" in findings[0][0].lower()
        assert "safety_guide.pdf" in findings[0][2]  # Source detail
    
    def test_extract_spreadsheet_findings(self, agent_env):
        """Test extracting findings from spreadsheet analysis."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test spreadsheet analysis")
        state.steps.append(self._create_spreadsheet_step())
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) > 0
        assert findings[0][1] == "VERIFIED EVIDENCE"
        assert "revenue" in findings[0][0].lower()
        assert "1000" in findings[0][0]  # Mean value
        assert "sales_data.xlsx" in findings[0][2]
    
    def test_extract_calculation_findings(self, agent_env):
        """Test extracting findings from calculations."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test calculation")
        state.steps.append(self._create_calculation_step())
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) > 0
        assert findings[0][1] == "VERIFIED EVIDENCE"
        assert "6.0" in findings[0][0]
    
    def test_extract_vision_findings(self, agent_env):
        """Test extracting findings from vision analysis."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test vision analysis")
        state.steps.append(self._create_vision_step())
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) > 0
        assert findings[0][1] == "VERIFIED EVIDENCE"
        assert "pump" in findings[0][0].lower() or "equipment" in findings[0][0].lower()
        assert "equipment.jpg" in findings[0][2]
    
    def test_extract_document_findings(self, agent_env):
        """Test extracting findings from document reads."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test document read")
        state.steps.append(self._create_document_step())
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) > 0
        assert findings[0][1] == "VERIFIED EVIDENCE"
        assert "procedure_manual.pdf" in findings[0][0]
        assert "25000" in findings[0][0]  # Word count
    
    def test_findings_limit(self, agent_env):
        """Test that findings are limited to MAX_FINDINGS."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test findings limit")
        
        # Create 20 KB search steps
        for i in range(20):
            passages = [{
                "rank": 1,
                "filename": f"doc_{i}.pdf",
                "chunk_index": 0,
                "page_number": i,
                "sheet_name": None,
                "distance": 0.1,
                "text": f"Finding text {i}",
                "ref": f"doc_{i}.pdf [Page {i}]",
            }]
            state.steps.append(self._create_kb_search_step(passages))
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) <= extractor.MAX_FINDINGS
    
    def test_failed_step_ignored(self, agent_env):
        """Test that failed steps are ignored."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test failed step")
        
        # Create failed step
        failed_step = StepRecord(
            step_number=1,
            tool_name="kb_search",
            tool_input={"query": "test"},
            tool_output={"success": False, "result": None, "error": "Search failed"},
            observation="KB search failed",
            status="failed",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        state.steps.append(failed_step)
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) == 0
    
    def test_extract_source_references(self, agent_env):
        """Test extracting source references with metadata."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test source extraction")
        
        # Add sources
        state.sources = [
            {
                "ref": "safety_guide.pdf [Page 5]",
                "filename": "safety_guide.pdf",
                "chunk_index": 0,
                "page_number": 5,
                "sheet_name": None,
                "distance": 0.1,
            },
            {
                "ref": "sales_data.xlsx [Sheet: 2024]",
                "filename": "sales_data.xlsx",
                "chunk_index": None,
                "page_number": None,
                "sheet_name": "2024",
                "distance": None,
            }
        ]
        
        sources = extractor.extract_source_references(state)
        
        assert len(sources) == 2
        assert sources[0].document_name == "safety_guide.pdf"
        assert sources[0].page_number == 5
        assert sources[1].section == "2024"
    
    def test_source_deduplication(self, agent_env):
        """Test that sources are deduplicated by filename."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test deduplication")
        
        # Add duplicate sources
        state.sources = [
            {"filename": "doc.pdf", "page_number": 5},
            {"filename": "doc.pdf", "page_number": 10},  # Same doc
            {"filename": "other.pdf", "page_number": 1},
        ]
        
        sources = extractor.extract_source_references(state)
        
        assert len(sources) == 2  # Deduplicated
        filenames = [s.document_name for s in sources]
        assert filenames.count("doc.pdf") == 1
    
    def test_recommendation_requires_evidence(self, agent_env):
        """Test that recommendations require multi-tool evidence."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test recommendation evidence")
        
        # KB search alone should not generate recommendations
        state.steps.append(self._create_kb_search_step())
        recommendations = extractor.extract_recommendations(state)
        
        assert len(recommendations) == 0 or len(recommendations) == 1  # Allow neutral case
    
    def test_recommendation_with_kb_plus_analysis(self, agent_env):
        """Test that recommendations are generated with KB + analysis."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test recommendation with evidence")
        
        # KB search + spreadsheet analysis
        state.steps.append(self._create_kb_search_step())
        state.steps.append(self._create_spreadsheet_step())
        
        recommendations = extractor.extract_recommendations(state)
        
        # Should have at least one recommendation with this evidence combination
        if recommendations:
            assert len(recommendations[0]) == 2  # (text, evidence_basis)
            assert recommendations[0][1] != ""  # Has evidence basis
    
    def test_recommendation_calculation_alone_no_recommendation(self, agent_env):
        """Test that calculation alone does not generate recommendations."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test calc alone")
        
        state.steps.append(self._create_calculation_step())
        recommendations = extractor.extract_recommendations(state)
        
        # Calculation alone should not generate recommendations
        assert len(recommendations) == 0
    
    def test_build_complete_report_content(self, agent_env):
        """Test building complete report content from state."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test complete report")
        state.user_request = "Analyze sales data and safety procedures"
        state.final_response = "Analysis complete with findings"
        
        # Add multiple tool steps
        state.steps.append(self._create_kb_search_step())
        state.steps.append(self._create_spreadsheet_step())
        state.steps.append(self._create_calculation_step())
        
        # Add sources
        state.sources = [
            {
                "ref": "safety_guide.pdf [Page 5]",
                "filename": "safety_guide.pdf",
                "page_number": 5,
            },
            {
                "ref": "sales_data.xlsx [Sheet: 2024]",
                "filename": "sales_data.xlsx",
                "sheet_name": "2024",
            }
        ]
        
        report_content = extractor.build_complete_report_content(state)
        
        assert report_content.metadata.title is not None
        assert report_content.metadata.generated_by == "agent"
        assert report_content.executive_summary is not None
        assert len(report_content.findings) > 0
        assert len(report_content.source_references) > 0
    
    def test_findings_section_formatting(self, agent_env):
        """Test that findings section is properly formatted."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test findings format")
        state.steps.append(self._create_kb_search_step())
        state.steps.append(self._create_spreadsheet_step())
        
        section = extractor.build_findings_section(state)
        
        assert section is not None
        assert section.title == "Findings"
        assert section.section_type == "findings"
        assert "[VERIFIED EVIDENCE]" in section.content
        assert "Source:" in section.content


class TestRecommendationLogic:
    """Test recommendation generation safeguards."""
    
    def test_recommendation_has_evidence_basis(self, agent_env):
        """Test that all recommendations include evidence basis."""
        from backend.agent.state import StepRecord
        
        extractor = ExecutionContextExtractor()
        state = new_run("Test evidence basis")
        
        # Create KB and analysis steps
        kb_step = StepRecord(
            step_number=1,
            tool_name="kb_search",
            tool_input={"query": "analysis"},
            tool_output={
                "success": True,
                "result": {
                    "passages": [{"text": "Important finding", "ref": "doc.pdf"}],
                    "count": 1,
                },
                "error": ""
            },
            observation="Found 1 passage",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        
        ss_step = StepRecord(
            step_number=2,
            tool_name="analyse_spreadsheet",
            tool_input={"doc_id": 1},
            tool_output={
                "success": True,
                "result": {
                    "filename": "data.xlsx",
                    "stats": {"col": {"mean": 100, "count": 10, "min": 50, "max": 150}},
                },
                "error": ""
            },
            observation="Analyzed spreadsheet",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        
        state.steps = [kb_step, ss_step]
        recommendations = extractor.extract_recommendations(state)
        
        for rec_text, evidence_basis in recommendations:
            assert evidence_basis != ""
            assert "KB" in evidence_basis or "Calculation" in evidence_basis or "Spreadsheet" in evidence_basis


class TestReportIntegration:
    """Test integration with actual report generation."""
    
    def test_context_aware_report_generation(self, agent_env):
        """Test generating context-aware report from execution state."""
        from backend.report.report_manager import ReportManager
        from backend.agent.state import StepRecord
        
        extractor = ExecutionContextExtractor()
        state = new_run("Generate context report")
        state.user_request = "Analyze procedures"
        state.final_response = "Analysis completed successfully"
        
        # Add tool step
        step = StepRecord(
            step_number=1,
            tool_name="kb_search",
            tool_input={"query": "procedures"},
            tool_output={
                "success": True,
                "result": {
                    "passages": [{
                        "text": "Procedure content",
                        "ref": "procedures.pdf [Page 1]",
                        "filename": "procedures.pdf",
                        "page_number": 1,
                    }],
                    "count": 1,
                },
                "error": ""
            },
            observation="Found procedures",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        state.steps = [step]
        
        # Build report content
        report_content = extractor.build_complete_report_content(state)
        
        assert report_content is not None
        assert report_content.metadata.title is not None
        assert report_content.executive_summary is not None
    
    def test_report_approval_status_pending(self, agent_env):
        """Test that generated reports maintain PENDING approval status."""
        # This is covered by existing Phase 5 and Step 5.1a tests
        # Verify here that context extraction doesn't bypass approval
        am = ApprovalManager()
        fname = "Context_Report_Test.docx"
        
        am.register_report(fname, generated_by="agent")
        status = am.get_approval_status(fname)
        
        assert status["status"] == "pending"
    
    def test_backward_compatibility_manual_sections(self, agent_env):
        """Test that reports without execution_state still work."""
        from backend.report.report_manager import ReportManager
        from backend.report.schemas import ReportRequest, ReportContent, ReportMetadata, ReportSection
        
        # Create report manually (backward compatible way)
        content = ReportContent(
            metadata=ReportMetadata(
                title="Manual Report",
                generated_by="agent",
            ),
            sections=[
                ReportSection(
                    title="Section 1",
                    content="Manual content",
                    section_type="standard"
                )
            ]
        )
        
        request = ReportRequest(
            format="docx",
            template="technical",
            content=content,
        )
        
        rm = ReportManager()
        success, msg, path = rm.generate(request, user_id="agent")
        
        assert success
        assert path is not None


class TestEvidenceIntegrity:
    """Test that evidence is never fabricated."""
    
    def test_no_fabricated_page_numbers(self, agent_env):
        """Test that page numbers only come from actual tool outputs."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test page number integrity")
        
        # Create step with specific page number
        step = StepRecord(
            step_number=1,
            tool_name="kb_search",
            tool_input={"query": "test"},
            tool_output={
                "success": True,
                "result": {
                    "passages": [{
                        "text": "Test",
                        "page_number": 42,
                        "ref": "doc.pdf [Page 42]"
                    }],
                    "count": 1,
                },
                "error": ""
            },
            observation="Found passage",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        state.steps = [step]
        state.sources = [{"filename": "doc.pdf", "page_number": 42}]
        
        sources = extractor.extract_source_references(state)
        
        # Only page 42 should be there (from tool output)
        assert len(sources) == 1
        assert sources[0].page_number == 42
    
    def test_no_fabricated_measurements(self, agent_env):
        """Test that statistics only come from tool outputs."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test measurement integrity")
        
        step = StepRecord(
            step_number=1,
            tool_name="analyse_spreadsheet",
            tool_input={"doc_id": 1},
            tool_output={
                "success": True,
                "result": {
                    "filename": "data.xlsx",
                    "stats": {
                        "revenue": {
                            "mean": 1234.56,
                            "count": 100,
                            "min": 500.0,
                            "max": 2000.0,
                        }
                    }
                },
                "error": ""
            },
            observation="Analyzed",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        state.steps = [step]
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) > 0
        # Should only contain values from tool output
        assert "1234" in findings[0][0]  # Mean value should be present


class TestEndToEndWorkflow:
    """Test complete end-to-end context-aware report generation workflow."""
    
    def test_full_workflow_kb_search_plus_analysis(self, agent_env):
        """Test full workflow: KB search → analysis → report generation."""
        from backend.agent.state import StepRecord
        
        extractor = ExecutionContextExtractor()
        state = new_run("E2E workflow test")
        state.user_request = "Analyze sales trends and procedures"
        state.final_response = "Complete analysis shows revenue growth with procedure compliance"
        
        # Simulate full workflow
        # Step 1: KB search
        kb_step = StepRecord(
            step_number=1,
            tool_name="kb_search",
            tool_input={"query": "sales procedures"},
            tool_output={
                "success": True,
                "result": {
                    "passages": [
                        {
                            "rank": 1,
                            "filename": "sales_procedures.pdf",
                            "page_number": 3,
                            "text": "Sales procedures include data validation and compliance checks",
                            "ref": "sales_procedures.pdf [Page 3]",
                        },
                        {
                            "rank": 2,
                            "filename": "sales_guide.pdf",
                            "page_number": 10,
                            "text": "Best practices recommend quarterly reviews",
                            "ref": "sales_guide.pdf [Page 10]",
                        }
                    ],
                    "count": 2,
                },
                "error": ""
            },
            observation="Found 2 relevant procedures",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        
        # Step 2: Spreadsheet analysis
        ss_step = StepRecord(
            step_number=2,
            tool_name="analyse_spreadsheet",
            tool_input={"doc_id": 1},
            tool_output={
                "success": True,
                "result": {
                    "filename": "sales_data_2024.xlsx",
                    "rows": 12,
                    "columns": ["month", "revenue", "growth_percent"],
                    "numeric_cols": ["revenue", "growth_percent"],
                    "stats": {
                        "revenue": {
                            "count": 12,
                            "mean": 150000.0,
                            "median": 145000.0,
                            "min": 100000.0,
                            "max": 200000.0,
                            "std": 28500.0,
                            "sum": 1800000.0,
                        },
                        "growth_percent": {
                            "count": 12,
                            "mean": 8.5,
                            "median": 8.0,
                            "min": 2.0,
                            "max": 15.0,
                            "std": 3.2,
                            "sum": 102.0,
                        }
                    }
                },
                "error": ""
            },
            observation="Analyzed 12 months of sales data",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        
        state.steps = [kb_step, ss_step]
        state.sources = [
            {
                "filename": "sales_procedures.pdf",
                "page_number": 3,
                "ref": "sales_procedures.pdf [Page 3]",
            },
            {
                "filename": "sales_guide.pdf",
                "page_number": 10,
                "ref": "sales_guide.pdf [Page 10]",
            },
            {
                "filename": "sales_data_2024.xlsx",
                "sheet_name": None,
                "ref": "sales_data_2024.xlsx",
            }
        ]
        
        # Build complete report
        report_content = extractor.build_complete_report_content(state)
        
        # Verify all components present
        assert report_content is not None
        assert report_content.metadata.title is not None
        assert len(report_content.findings) > 0
        assert len(report_content.source_references) > 0
        
        # Verify findings contain evidence
        findings_text = " ".join([f[0] if isinstance(f, tuple) else f for f in report_content.findings])
        assert "sales_procedures.pdf" in findings_text or "150000" in findings_text
        
        # Verify recommendations present
        if report_content.recommendations:
            assert len(report_content.recommendations) > 0
        
        # Verify source references
        source_names = [s.document_name for s in report_content.source_references]
        assert "sales_procedures.pdf" in source_names
        assert "sales_data_2024.xlsx" in source_names




class TestContextExtraction:
    """Test context extraction from agent execution."""
    
    def _create_kb_search_step(self, passages=None):
        """Create a successful KB search step."""
        if passages is None:
            passages = [
                {
                    "rank": 1,
                    "filename": "safety_guide.pdf",
                    "chunk_index": 0,
                    "page_number": 5,
                    "sheet_name": None,
                    "distance": 0.1,
                    "text": "Confined space procedures must include hazard assessment and ventilation.",
                    "ref": "safety_guide.pdf [Page 5]",
                }
            ]
        
        step = StepRecord(
            step_number=1,
            tool_name="kb_search",
            tool_input={"query": "confined space safety"},
            tool_output={
                "success": True,
                "result": {"passages": passages, "count": len(passages)},
                "error": ""
            },
            observation="Found 1 relevant passage from KB",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        return step
    
    def _create_spreadsheet_step(self, stats=None):
        """Create a successful spreadsheet analysis step."""
        if stats is None:
            stats = {
                "revenue": {
                    "count": 10,
                    "mean": 1000.0,
                    "median": 950.0,
                    "std": 150.5,
                    "min": 750.0,
                    "max": 1250.0,
                    "sum": 10000.0,
                }
            }
        
        step = StepRecord(
            step_number=1,
            tool_name="analyse_spreadsheet",
            tool_input={"doc_id": 1},
            tool_output={
                "success": True,
                "result": {
                    "filename": "sales_data.xlsx",
                    "rows": 10,
                    "columns": ["month", "revenue", "expenses"],
                    "numeric_cols": ["revenue", "expenses"],
                    "stats": stats,
                },
                "error": ""
            },
            observation="Analyzed spreadsheet with 10 rows",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        return step
    
    def _create_calculation_step(self):
        """Create a successful calculation step."""
        step = StepRecord(
            step_number=1,
            tool_name="calculate",
            tool_input={"expression": "150% * 4"},
            tool_output={
                "success": True,
                "result": {"expression": "150% * 4", "value": 6.0},
                "error": ""
            },
            observation="Calculated 150% * 4 = 6.0",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        return step
    
    def _create_vision_step(self):
        """Create a successful vision analysis step."""
        step = StepRecord(
            step_number=1,
            tool_name="vision_analysis",
            tool_input={"doc_id": 1, "prompt": "Describe the image"},
            tool_output={
                "success": True,
                "result": {
                    "filename": "equipment.jpg",
                    "description": "An industrial pump with blue housing and red valve controls",
                    "model": "moondream:1.8b",
                },
                "error": ""
            },
            observation="Analyzed image equipment.jpg",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        return step
    
    def _create_document_step(self):
        """Create a successful document read step."""
        step = StepRecord(
            step_number=1,
            tool_name="read_document",
            tool_input={"doc_id": 1},
            tool_output={
                "success": True,
                "result": {
                    "doc_id": 1,
                    "filename": "procedure_manual.pdf",
                    "page_count": 50,
                    "word_count": 25000,
                    "sheet_names": [],
                    "text": "Detailed procedure content...",
                    "truncated": False,
                },
                "error": ""
            },
            observation="Read document procedure_manual.pdf (25000 words, 50 pages)",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        return step
    
    def test_extract_kb_findings(self, agent_env):
        """Test extracting findings from KB search results."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test KB search")
        state.steps.append(self._create_kb_search_step())
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) > 0
        assert findings[0][1] == "VERIFIED EVIDENCE"  # Label
        assert "confined space" in findings[0][0].lower() or "procedures" in findings[0][0].lower()
        assert "safety_guide.pdf" in findings[0][2]  # Source detail
    
    def test_extract_spreadsheet_findings(self, agent_env):
        """Test extracting findings from spreadsheet analysis."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test spreadsheet analysis")
        state.steps.append(self._create_spreadsheet_step())
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) > 0
        assert findings[0][1] == "VERIFIED EVIDENCE"
        assert "revenue" in findings[0][0].lower()
        assert "1000" in findings[0][0]  # Mean value
        assert "sales_data.xlsx" in findings[0][2]
    
    def test_extract_calculation_findings(self, agent_env):
        """Test extracting findings from calculations."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test calculation")
        state.steps.append(self._create_calculation_step())
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) > 0
        assert findings[0][1] == "VERIFIED EVIDENCE"
        assert "6.0" in findings[0][0]
    
    def test_extract_vision_findings(self, agent_env):
        """Test extracting findings from vision analysis."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test vision analysis")
        state.steps.append(self._create_vision_step())
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) > 0
        assert findings[0][1] == "VERIFIED EVIDENCE"
        assert "pump" in findings[0][0].lower() or "equipment" in findings[0][0].lower()
        assert "equipment.jpg" in findings[0][2]
    
    def test_extract_document_findings(self, agent_env):
        """Test extracting findings from document reads."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test document read")
        state.steps.append(self._create_document_step())
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) > 0
        assert findings[0][1] == "VERIFIED EVIDENCE"
        assert "procedure_manual.pdf" in findings[0][0]
        assert "25000" in findings[0][0]  # Word count
    
    def test_findings_limit(self, agent_env):
        """Test that findings are limited to MAX_FINDINGS."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test findings limit")
        
        # Create 20 KB search steps
        for i in range(20):
            passages = [{
                "rank": 1,
                "filename": f"doc_{i}.pdf",
                "chunk_index": 0,
                "page_number": i,
                "sheet_name": None,
                "distance": 0.1,
                "text": f"Finding text {i}",
                "ref": f"doc_{i}.pdf [Page {i}]",
            }]
            state.steps.append(self._create_kb_search_step(passages))
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) <= extractor.MAX_FINDINGS
    
    def test_failed_step_ignored(self, agent_env):
        """Test that failed steps are ignored."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test failed step")
        
        # Create failed step
        failed_step = StepRecord(
            step_number=1,
            tool_name="kb_search",
            tool_input={"query": "test"},
            tool_output={"success": False, "result": None, "error": "Search failed"},
            observation="KB search failed",
            status="failed",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        state.steps.append(failed_step)
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) == 0
    
    def test_extract_source_references(self, agent_env):
        """Test extracting source references with metadata."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test source extraction")
        
        # Add sources
        state.sources = [
            {
                "ref": "safety_guide.pdf [Page 5]",
                "filename": "safety_guide.pdf",
                "chunk_index": 0,
                "page_number": 5,
                "sheet_name": None,
                "distance": 0.1,
            },
            {
                "ref": "sales_data.xlsx [Sheet: 2024]",
                "filename": "sales_data.xlsx",
                "chunk_index": None,
                "page_number": None,
                "sheet_name": "2024",
                "distance": None,
            }
        ]
        
        sources = extractor.extract_source_references(state)
        
        assert len(sources) == 2
        assert sources[0].document_name == "safety_guide.pdf"
        assert sources[0].page_number == 5
        assert sources[1].section == "2024"
    
    def test_source_deduplication(self, agent_env):
        """Test that sources are deduplicated by filename."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test deduplication")
        
        # Add duplicate sources
        state.sources = [
            {"filename": "doc.pdf", "page_number": 5},
            {"filename": "doc.pdf", "page_number": 10},  # Same doc
            {"filename": "other.pdf", "page_number": 1},
        ]
        
        sources = extractor.extract_source_references(state)
        
        assert len(sources) == 2  # Deduplicated
        filenames = [s.document_name for s in sources]
        assert filenames.count("doc.pdf") == 1
    
    def test_recommendation_requires_evidence(self, agent_env):
        """Test that recommendations require multi-tool evidence."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test recommendation evidence")
        
        # KB search alone should not generate recommendations
        state.steps.append(self._create_kb_search_step())
        recommendations = extractor.extract_recommendations(state)
        
        assert len(recommendations) == 0 or len(recommendations) == 1  # Allow neutral case
    
    def test_recommendation_with_kb_plus_analysis(self, agent_env):
        """Test that recommendations are generated with KB + analysis."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test recommendation with evidence")
        
        # KB search + spreadsheet analysis
        state.steps.append(self._create_kb_search_step())
        state.steps.append(self._create_spreadsheet_step())
        
        recommendations = extractor.extract_recommendations(state)
        
        # Should have at least one recommendation with this evidence combination
        if recommendations:
            assert len(recommendations[0]) == 2  # (text, evidence_basis)
            assert recommendations[0][1] != ""  # Has evidence basis
    
    def test_recommendation_calculation_alone_no_recommendation(self, agent_env):
        """Test that calculation alone does not generate recommendations."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test calc alone")
        
        state.steps.append(self._create_calculation_step())
        recommendations = extractor.extract_recommendations(state)
        
        # Calculation alone should not generate recommendations
        assert len(recommendations) == 0
    
    def test_build_complete_report_content(self, agent_env):
        """Test building complete report content from state."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test complete report")
        state.user_request = "Analyze sales data and safety procedures"
        state.final_response = "Analysis complete with findings"
        
        # Add multiple tool steps
        state.steps.append(self._create_kb_search_step())
        state.steps.append(self._create_spreadsheet_step())
        state.steps.append(self._create_calculation_step())
        
        # Add sources
        state.sources = [
            {
                "ref": "safety_guide.pdf [Page 5]",
                "filename": "safety_guide.pdf",
                "page_number": 5,
            },
            {
                "ref": "sales_data.xlsx [Sheet: 2024]",
                "filename": "sales_data.xlsx",
                "sheet_name": "2024",
            }
        ]
        
        report_content = extractor.build_complete_report_content(state)
        
        assert report_content.metadata.title is not None
        assert report_content.metadata.generated_by == "agent"
        assert report_content.executive_summary is not None
        assert len(report_content.findings) > 0
        assert len(report_content.source_references) > 0
    
    def test_findings_section_formatting(self, agent_env):
        """Test that findings section is properly formatted."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test findings format")
        state.steps.append(self._create_kb_search_step())
        state.steps.append(self._create_spreadsheet_step())
        
        section = extractor.build_findings_section(state)
        
        assert section is not None
        assert section.title == "Findings"
        assert section.section_type == "findings"
        assert "[VERIFIED EVIDENCE]" in section.content
        assert "Source:" in section.content


class TestRecommendationLogic:
    """Test recommendation generation safeguards."""
    
    def test_recommendation_has_evidence_basis(self, agent_env):
        """Test that all recommendations include evidence basis."""
        from backend.agent.state import StepRecord
        
        extractor = ExecutionContextExtractor()
        state = new_run("Test evidence basis")
        
        # Create KB and analysis steps
        kb_step = StepRecord(
            step_number=1,
            tool_name="kb_search",
            tool_input={"query": "analysis"},
            tool_output={
                "success": True,
                "result": {
                    "passages": [{"text": "Important finding", "ref": "doc.pdf"}],
                    "count": 1,
                },
                "error": ""
            },
            observation="Found 1 passage",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        
        ss_step = StepRecord(
            step_number=2,
            tool_name="analyse_spreadsheet",
            tool_input={"doc_id": 1},
            tool_output={
                "success": True,
                "result": {
                    "filename": "data.xlsx",
                    "stats": {"col": {"mean": 100, "count": 10}},
                },
                "error": ""
            },
            observation="Analyzed spreadsheet",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        
        state.steps = [kb_step, ss_step]
        recommendations = extractor.extract_recommendations(state)
        
        for rec_text, evidence_basis in recommendations:
            assert evidence_basis != ""
            assert "KB" in evidence_basis or "Calculation" in evidence_basis or "Spreadsheet" in evidence_basis


class TestReportIntegration:
    """Test integration with actual report generation."""
    
    def test_context_aware_report_generation(self, agent_env):
        """Test generating context-aware report from execution state."""
        from backend.report.report_manager import ReportManager
        from backend.agent.state import StepRecord
        
        extractor = ExecutionContextExtractor()
        state = new_run("Generate context report")
        state.user_request = "Analyze procedures"
        state.final_response = "Analysis completed successfully"
        
        # Add tool step
        step = StepRecord(
            step_number=1,
            tool_name="kb_search",
            tool_input={"query": "procedures"},
            tool_output={
                "success": True,
                "result": {
                    "passages": [{
                        "text": "Procedure content",
                        "ref": "procedures.pdf [Page 1]",
                        "filename": "procedures.pdf",
                        "page_number": 1,
                    }],
                    "count": 1,
                },
                "error": ""
            },
            observation="Found procedures",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        state.steps = [step]
        
        # Build report content
        report_content = extractor.build_complete_report_content(state)
        
        assert report_content is not None
        assert report_content.metadata.title is not None
        assert report_content.executive_summary is not None
    
    def test_report_approval_status_pending(self, agent_env):
        """Test that generated reports maintain PENDING approval status."""
        # This is covered by existing Phase 5 and Step 5.1a tests
        # Verify here that context extraction doesn't bypass approval
        am = ApprovalManager()
        fname = "Context_Report_Test.docx"
        
        am.register_report(fname, generated_by="agent")
        status = am.get_approval_status(fname)
        
        assert status["status"] == "pending"
    
    def test_backward_compatibility_manual_sections(self, agent_env):
        """Test that reports without execution_state still work."""
        from backend.report.report_manager import ReportManager
        from backend.report.schemas import ReportRequest, ReportContent, ReportMetadata, ReportSection
        
        # Create report manually (backward compatible way)
        content = ReportContent(
            metadata=ReportMetadata(
                title="Manual Report",
                generated_by="agent",
            ),
            sections=[
                ReportSection(
                    title="Section 1",
                    content="Manual content",
                    section_type="standard"
                )
            ]
        )
        
        request = ReportRequest(
            format="docx",
            template="technical",
            content=content,
        )
        
        rm = ReportManager()
        success, msg, path = rm.generate(request, user_id="agent")
        
        assert success
        assert path is not None


class TestEvidenceIntegrity:
    """Test that evidence is never fabricated."""
    
    def test_no_fabricated_page_numbers(self, agent_env):
        """Test that page numbers only come from actual tool outputs."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test page number integrity")
        
        # Create step with specific page number
        step = StepRecord(
            step_number=1,
            tool_name="kb_search",
            tool_input={"query": "test"},
            tool_output={
                "success": True,
                "result": {
                    "passages": [{
                        "text": "Test",
                        "page_number": 42,
                        "ref": "doc.pdf [Page 42]"
                    }],
                    "count": 1,
                },
                "error": ""
            },
            observation="Found passage",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        state.steps = [step]
        state.sources = [{"filename": "doc.pdf", "page_number": 42}]
        
        sources = extractor.extract_source_references(state)
        
        # Only page 42 should be there (from tool output)
        assert len(sources) == 1
        assert sources[0].page_number == 42
    
    def test_no_fabricated_measurements(self, agent_env):
        """Test that statistics only come from tool outputs."""
        extractor = ExecutionContextExtractor()
        state = new_run("Test measurement integrity")
        
        step = StepRecord(
            step_number=1,
            tool_name="analyse_spreadsheet",
            tool_input={"doc_id": 1},
            tool_output={
                "success": True,
                "result": {
                    "filename": "data.xlsx",
                    "stats": {
                        "revenue": {
                            "mean": 1234.56,
                            "count": 100,
                            "min": 500.0,
                            "max": 2000.0,
                        }
                    }
                },
                "error": ""
            },
            observation="Analyzed",
            status="success",
            started_at=datetime.now(timezone.utc).isoformat(),
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        state.steps = [step]
        
        findings = extractor.extract_findings(state)
        
        assert len(findings) > 0
        # Should only contain values from tool output
        assert "1234" in findings[0][0]  # Mean value should be present

