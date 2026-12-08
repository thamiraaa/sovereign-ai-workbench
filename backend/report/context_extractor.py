"""
Context extraction from agent execution state for report population.

Extracts findings, recommendations, and source references from AgentState,
with strict evidence integrity: no fabricated data, only verified tool outputs.
"""

import logging
from typing import List, Dict, Optional, Tuple, Set
from datetime import datetime, timezone

from backend.agent.state import AgentState, StepRecord
from backend.report.schemas import ReportMetadata, ReportSection, SourceReference, ReportContent
from backend.configuration import config

_log = logging.getLogger(__name__)


class ExecutionContextExtractor:
    """Extract and validate context from AgentState for report population."""
    
    # Maximum findings to include in report
    MAX_FINDINGS = 10
    
    # Tool extraction priorities (higher = more important)
    TOOL_PRIORITY = {
        "kb_search": 3,              # KB search is high-quality evidence
        "analyse_spreadsheet": 2,    # Statistical analysis
        "read_document": 2,          # Document content
        "calculate": 2,              # Computation results
        "vision_analysis": 1,        # Vision analysis
    }
    
    def __init__(self):
        """Initialize extractor."""
        self.extracted_sources: Set[str] = set()  # Track deduplicated sources
    
    # ── Extraction Methods ────────────────────────────────────────────────────
    
    def extract_findings(self, state: AgentState) -> List[Tuple[str, str, str]]:
        """Extract verified findings from tool outputs.
        
        Returns:
            List of (finding_text, label, source_detail) tuples
            - finding_text: The finding itself
            - label: "VERIFIED EVIDENCE" or "AGENT INTERPRETATION"
            - source_detail: Where it came from (tool name, etc.)
        """
        findings = []
        
        if not state or not state.steps:
            return findings
        
        # Extract from each tool type, prioritized
        for step in sorted(state.steps, 
                          key=lambda s: self.TOOL_PRIORITY.get(s.tool_name, 0), 
                          reverse=True):
            if step.status != "success":
                continue
            
            if step.tool_name == "kb_search":
                findings.extend(self._extract_kb_findings(step))
            elif step.tool_name == "read_document":
                findings.extend(self._extract_document_findings(step))
            elif step.tool_name == "analyse_spreadsheet":
                findings.extend(self._extract_spreadsheet_findings(step))
            elif step.tool_name == "calculate":
                findings.extend(self._extract_calculation_findings(step))
            elif step.tool_name == "vision_analysis":
                findings.extend(self._extract_vision_findings(step))
        
        # Return top N findings
        if len(findings) > self.MAX_FINDINGS:
            _log.info(f"Limiting findings from {len(findings)} to {self.MAX_FINDINGS}")
            findings = findings[:self.MAX_FINDINGS]
        
        return findings
    
    def _extract_kb_findings(self, step: StepRecord) -> List[Tuple[str, str, str]]:
        """Extract findings from KB search step."""
        findings = []
        
        try:
            result = step.tool_output.get("result", {})
            passages = result.get("passages", [])
            
            for passage in passages[:3]:  # Top 3 passages
                text = passage.get("text", "")
                ref = passage.get("ref", "")
                filename = passage.get("filename", "unknown")
                page_number = passage.get("page_number")
                
                if not text:
                    continue
                
                # Truncate to reasonable length
                text_summary = text[:150] + "..." if len(text) > 150 else text
                
                # Build source detail
                source_parts = [filename]
                if page_number:
                    source_parts.append(f"Page {page_number}")
                source_detail = f"KB Search: {', '.join(source_parts)}"
                
                findings.append((
                    text_summary,
                    "VERIFIED EVIDENCE",
                    source_detail
                ))
        
        except Exception as e:
            _log.warning(f"Failed to extract KB findings: {e}")
        
        return findings
    
    def _extract_document_findings(self, step: StepRecord) -> List[Tuple[str, str, str]]:
        """Extract findings from document read step."""
        findings = []
        
        try:
            result = step.tool_output.get("result", {})
            filename = result.get("filename", "unknown")
            page_count = result.get("page_count", "unknown")
            word_count = result.get("word_count", "unknown")
            
            if not filename:
                return findings
            
            finding_text = f"Document '{filename}' was reviewed ({word_count} words, {page_count} pages)"
            source_detail = f"Read Document: {filename}"
            
            findings.append((
                finding_text,
                "VERIFIED EVIDENCE",
                source_detail
            ))
        
        except Exception as e:
            _log.warning(f"Failed to extract document findings: {e}")
        
        return findings
    
    def _extract_spreadsheet_findings(self, step: StepRecord) -> List[Tuple[str, str, str]]:
        """Extract findings from spreadsheet analysis step."""
        findings = []
        
        try:
            result = step.tool_output.get("result", {})
            filename = result.get("filename", "unknown")
            stats = result.get("stats", {})
            rows = result.get("rows", "unknown")
            
            if not filename or not stats:
                return findings
            
            # Extract top statistics as findings
            for col_name, col_stats in list(stats.items())[:3]:  # Top 3 columns
                mean = col_stats.get("mean")
                count = col_stats.get("count")
                min_val = col_stats.get("min")
                max_val = col_stats.get("max")
                
                if mean is not None and count is not None and min_val is not None and max_val is not None:
                    finding_text = (
                        f"Column '{col_name}' in '{filename}': "
                        f"n={int(count)}, mean={float(mean):.2f}, range [{float(min_val):.2f}, {float(max_val):.2f}]"
                    )
                    source_detail = f"Spreadsheet Analysis: {filename}"
                    
                    findings.append((
                        finding_text,
                        "VERIFIED EVIDENCE",
                        source_detail
                    ))
        
        except Exception as e:
            _log.warning(f"Failed to extract spreadsheet findings: {e}")
        
        return findings
    
    def _extract_calculation_findings(self, step: StepRecord) -> List[Tuple[str, str, str]]:
        """Extract findings from calculation step."""
        findings = []
        
        try:
            result = step.tool_output.get("result", {})
            expr = result.get("expression", "")
            value = result.get("value")
            
            if expr and value is not None:
                finding_text = f"Calculation result: {expr} = {value}"
                source_detail = "Calculation"
                
                findings.append((
                    finding_text,
                    "VERIFIED EVIDENCE",
                    source_detail
                ))
        
        except Exception as e:
            _log.warning(f"Failed to extract calculation findings: {e}")
        
        return findings
    
    def _extract_vision_findings(self, step: StepRecord) -> List[Tuple[str, str, str]]:
        """Extract findings from vision analysis step."""
        findings = []
        
        try:
            result = step.tool_output.get("result", {})
            filename = result.get("filename", "unknown")
            description = result.get("description", "")
            
            if description and filename:
                # Truncate description
                desc_summary = description[:150] + "..." if len(description) > 150 else description
                
                finding_text = f"Image '{filename}': {desc_summary}"
                source_detail = f"Vision Analysis: {filename}"
                
                findings.append((
                    finding_text,
                    "VERIFIED EVIDENCE",
                    source_detail
                ))
        
        except Exception as e:
            _log.warning(f"Failed to extract vision findings: {e}")
        
        return findings
    
    def extract_recommendations(self, state: AgentState) -> List[Tuple[str, str]]:
        """Extract evidence-based recommendations.
        
        Only generates recommendations when sufficient evidence exists
        from multi-tool analysis. Single-tool recommendations are skipped.
        
        Returns:
            List of (recommendation_text, evidence_basis) tuples
        """
        recommendations = []
        
        if not state or not state.steps:
            return recommendations
        
        # Get successful steps by tool
        kb_steps = self._get_steps_by_tool(state, "kb_search")
        doc_steps = self._get_steps_by_tool(state, "read_document")
        ss_steps = self._get_steps_by_tool(state, "analyse_spreadsheet")
        calc_steps = self._get_steps_by_tool(state, "calculate")
        
        # Recommendation logic: KB + Analysis
        if kb_steps and (ss_steps or doc_steps or calc_steps):
            recommendation = self._build_recommendation_from_analysis(
                kb_steps, ss_steps, doc_steps, calc_steps
            )
            if recommendation:
                recommendations.append(recommendation)
        
        # Additional recommendations based on evidence combinations
        if ss_steps and calc_steps:
            recommendation = self._build_recommendation_from_calculations(ss_steps, calc_steps)
            if recommendation:
                recommendations.append(recommendation)
        
        return recommendations
    
    def _build_recommendation_from_analysis(
        self,
        kb_steps: List[StepRecord],
        ss_steps: List[StepRecord],
        doc_steps: List[StepRecord],
        calc_steps: List[StepRecord]
    ) -> Optional[Tuple[str, str]]:
        """Build recommendation from KB search + document/spreadsheet analysis."""
        try:
            # Extract key evidence
            kb_evidence = []
            for step in kb_steps:
                result = step.tool_output.get("result", {})
                passages = result.get("passages", [])
                if passages:
                    kb_evidence.append(passages[0].get("text", "")[:100])
            
            ss_evidence = []
            for step in ss_steps:
                result = step.tool_output.get("result", {})
                filename = result.get("filename", "")
                if filename:
                    ss_evidence.append(filename)
            
            # Only recommend if we have both KB and analysis evidence
            if kb_evidence and (ss_evidence or doc_steps):
                recommendation_text = (
                    "Based on the analyzed sources and data, consider reviewing "
                    "the extracted findings for actionable insights."
                )
                evidence_basis = f"KB Search + {len(ss_evidence) + len(doc_steps)} source(s) analyzed"
                
                return (recommendation_text, evidence_basis)
        
        except Exception as e:
            _log.warning(f"Failed to build recommendation from analysis: {e}")
        
        return None
    
    def _build_recommendation_from_calculations(
        self,
        ss_steps: List[StepRecord],
        calc_steps: List[StepRecord]
    ) -> Optional[Tuple[str, str]]:
        """Build recommendation from spreadsheet analysis + calculations."""
        try:
            if not calc_steps:
                return None
            
            # Get calculation result
            calc_result = calc_steps[0].tool_output.get("result", {})
            calc_value = calc_result.get("value")
            
            if calc_value is None:
                return None
            
            # Get spreadsheet context
            ss_filename = ""
            if ss_steps:
                ss_result = ss_steps[0].tool_output.get("result", {})
                ss_filename = ss_result.get("filename", "")
            
            recommendation_text = (
                f"The calculated value of {calc_value} should be evaluated "
                f"against the analyzed data for alignment and opportunities."
            )
            evidence_basis = f"Calculation + Spreadsheet Analysis"
            
            return (recommendation_text, evidence_basis)
        
        except Exception as e:
            _log.warning(f"Failed to build recommendation from calculations: {e}")
        
        return None
    
    def extract_source_references(self, state: AgentState) -> List[SourceReference]:
        """Extract and structure source document references with metadata.
        
        Deduplicates by document name, preserves page numbers and sheet names.
        
        Returns:
            List of SourceReference objects
        """
        references = []
        seen_sources: Dict[str, SourceReference] = {}
        
        if not state or not state.sources:
            return references
        
        for source in state.sources:
            filename = source.get("filename", "")
            if not filename:
                continue
            
            # Deduplicate by filename
            if filename in seen_sources:
                continue
            
            page_number = source.get("page_number")
            sheet_name = source.get("sheet_name")
            chunk_index = source.get("chunk_index")
            
            # Build relevance string
            relevance_parts = []
            if page_number:
                relevance_parts.append(f"Page {page_number}")
            if sheet_name:
                relevance_parts.append(f"Sheet {sheet_name}")
            relevance = ", ".join(relevance_parts) if relevance_parts else "Referenced in analysis"
            
            ref = SourceReference(
                document_id=filename,
                document_name=filename,
                page_number=page_number,
                section=sheet_name or None,
                quote=None,  # We don't extract verbatim quotes
                relevance=relevance
            )
            
            seen_sources[filename] = ref
            references.append(ref)
        
        return references
    
    def build_executive_summary(self, state: AgentState) -> str:
        """Build executive summary from agent execution.
        
        Uses final_response if available, otherwise concatenates observations.
        
        Returns:
            Executive summary text (max 500 words)
        """
        if not state:
            return "No execution context available."
        
        if state.final_response:
            summary = state.final_response
        else:
            # Fallback: use observations
            observations = [
                s.observation for s in state.steps 
                if s.observation and s.status == "success"
            ]
            summary = " ".join(observations) if observations else "No execution summary available."
        
        # Truncate to 500 words
        words = summary.split()
        if len(words) > 500:
            summary = " ".join(words[:500]) + "..."
        
        return summary
    
    def build_findings_section(self, state: AgentState) -> Optional[ReportSection]:
        """Build findings section from extracted findings.
        
        Returns:
            ReportSection or None if no findings
        """
        findings_tuples = self.extract_findings(state)
        
        if not findings_tuples:
            return None
        
        # Build markdown content
        content_lines = []
        omitted_count = len(self.extract_findings(state)) - len(findings_tuples)
        
        for i, (finding_text, label, source_detail) in enumerate(findings_tuples, 1):
            content_lines.append(
                f"**{i}. [{label}]** {finding_text}\n"
                f"   *Source: {source_detail}*"
            )
        
        if omitted_count > 0:
            content_lines.append(
                f"\n*Note: {omitted_count} additional findings were omitted "
                f"to maintain report conciseness.*"
            )
        
        content = "\n\n".join(content_lines)
        
        return ReportSection(
            title="Findings",
            content=content,
            section_type="findings"
        )
    
    def build_recommendations_section(self, state: AgentState) -> Optional[ReportSection]:
        """Build recommendations section from evidence-based recommendations.
        
        Returns:
            ReportSection or None if no sufficient evidence
        """
        recommendations = self.extract_recommendations(state)
        
        if not recommendations:
            return None
        
        # Build markdown content
        content_lines = []
        
        for i, (rec_text, evidence_basis) in enumerate(recommendations, 1):
            content_lines.append(
                f"**{i}. [RECOMMENDATION]** {rec_text}\n"
                f"   *Evidence: {evidence_basis}*"
            )
        
        content = "\n\n".join(content_lines)
        
        return ReportSection(
            title="Recommendations",
            content=content,
            section_type="recommendations"
        )
    
    def build_source_references_section(self, state: AgentState) -> Optional[ReportSection]:
        """Build source references section.
        
        Returns:
            ReportSection or None if no sources
        """
        sources = self.extract_source_references(state)
        
        if not sources:
            return None
        
        # Build markdown content
        content_lines = ["| Document | Details |", "|----------|---------|"]
        
        for src in sources:
            details_parts = []
            if src.page_number:
                details_parts.append(f"Page {src.page_number}")
            if src.section:
                details_parts.append(f"Sheet: {src.section}")
            details = ", ".join(details_parts) if details_parts else src.relevance or "Referenced"
            
            content_lines.append(
                f"| {src.document_name} | {details} |"
            )
        
        content = "\n".join(content_lines)
        
        return ReportSection(
            title="Source References",
            content=content,
            section_type="source_references"
        )
    
    def build_complete_report_content(self, state: AgentState, 
                                      title: Optional[str] = None) -> ReportContent:
        """Build complete ReportContent from execution state.
        
        Args:
            state: AgentState with execution context
            title: Optional report title (uses user_request if not provided)
            
        Returns:
            ReportContent populated with extracted context
        """
        if not title:
            title = state.user_request[:100] if state and state.user_request else "Agent Analysis Report"
        
        # Build metadata
        metadata = ReportMetadata(
            title=title,
            generated_by="agent",
            generated_at=datetime.now(timezone.utc),
            model_used=config.agent.model,
            document_sources=[
                s.get("filename", "") for s in (state.sources or [])
                if s.get("filename")
            ]
        )
        
        # Build executive summary
        executive_summary = self.build_executive_summary(state)
        
        # Build sections
        sections = []
        
        # Findings section
        findings_section = self.build_findings_section(state)
        if findings_section:
            sections.append(findings_section)
        
        # Recommendations section
        recommendations_section = self.build_recommendations_section(state)
        if recommendations_section:
            sections.append(recommendations_section)
        
        # Source references section
        sources_section = self.build_source_references_section(state)
        if sources_section:
            sections.append(sources_section)
        
        # Extract findings and recommendations for top-level fields
        findings_tuples = self.extract_findings(state)
        findings_list = [f[0] for f in findings_tuples]  # Just the text
        
        recommendations_tuples = self.extract_recommendations(state)
        recommendations_list = [r[0] for r in recommendations_tuples]  # Just the text
        
        # Build complete content
        return ReportContent(
            metadata=metadata,
            executive_summary=executive_summary,
            sections=sections,
            findings=findings_list,
            recommendations=recommendations_list,
            source_references=self.extract_source_references(state),
            footer_text="Generated by SOVEREIGN AI Agent — For review only. "
                       "All findings are based on analyzed source documents."
        )
    
    # ── Helper Methods ────────────────────────────────────────────────────────
    
    def _get_steps_by_tool(self, state: AgentState, tool_name: str) -> List[StepRecord]:
        """Get all successful steps of a given tool type."""
        if not state or not state.steps:
            return []
        
        return [
            s for s in state.steps 
            if s.tool_name == tool_name and s.status == "success"
        ]

