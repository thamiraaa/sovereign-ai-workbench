"""DOCX report generator using python-docx."""

import os
from typing import Optional
from pathlib import Path
from datetime import datetime
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from backend.report.schemas import ReportContent, ReportMetadata, ReportSection
from backend.report.templates import TemplateManager
from backend.report.styles import Branding, TEMPLATE_COLORS, PARAGRAPH_STYLES


class DocxGenerator:
    """Generate professional DOCX reports."""
    
    def __init__(self, template_name: str = "standard"):
        """Initialize DOCX generator.
        
        Args:
            template_name: "standard", "technical", or "executive"
        """
        self.template = TemplateManager.get_template(template_name)
        self.colors = TEMPLATE_COLORS[template_name]
        self.doc = None
    
    def generate(self, content: ReportContent, output_path: str) -> bool:
        """Generate a DOCX report.
        
        Args:
            content: ReportContent with report data
            output_path: Path to save DOCX file
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Validate content
            errors = TemplateManager.validate_content_structure(content, self.template)
            if errors:
                raise ValueError(f"Content validation failed: {errors}")
            
            # Create document
            self.doc = Document()
            self._set_document_margins()
            
            # Build report sections
            if self.template.include_metadata_page:
                self._add_metadata_page(content)
            
            if self.template.include_toc:
                self._add_table_of_contents()
            
            if content.executive_summary:
                self._add_section(
                    "Executive Summary",
                    content.executive_summary,
                    "executive_summary"
                )
            
            for section in content.sections:
                self._add_section(section.title, section.content, section.section_type)
            
            if content.findings:
                self._add_findings(content.findings)
            
            if content.recommendations:
                self._add_recommendations(content.recommendations)
            
            if content.source_references:
                self._add_source_references(content.source_references)

            self._add_limitations_and_governance(content)

            # Save document
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            self.doc.save(output_path)
            
            return True
            
        except Exception as e:
            raise RuntimeError(f"DOCX generation failed: {str(e)}")
    
    def _set_document_margins(self):
        """Set standard document margins."""
        from docx.oxml.ns import qn
        
        sections = self.doc.sections
        for section in sections:
            section.top_margin = Inches(0.59)      # 15mm
            section.bottom_margin = Inches(0.59)   # 15mm
            section.left_margin = Inches(0.79)     # 20mm
            section.right_margin = Inches(0.79)    # 20mm
    
    def _add_metadata_page(self, content: ReportContent):
        """Add title/metadata page."""
        metadata = TemplateManager.build_metadata_page(self.template, content.metadata)
        
        # Company name and branding
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(metadata["company_name"])
        run.font.size = Pt(28)
        run.font.bold = True
        run.font.color.rgb = RGBColor(*self.colors["heading1"])
        
        # Tagline
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(metadata["company_tagline"])
        run.font.size = Pt(12)
        run.font.italic = True
        run.font.color.rgb = RGBColor(*self.colors.get("accent", (117, 117, 117)))
        
        self.doc.add_paragraph()  # Spacer
        
        # Report title
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(metadata["title"])
        run.font.size = Pt(24)
        run.font.bold = True
        run.font.color.rgb = RGBColor(*self.colors["heading1"])
        
        # Description
        if metadata.get("description"):
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(metadata["description"])
            run.font.size = Pt(11)
            run.font.color.rgb = RGBColor(66, 66, 66)
        
        # Metadata table
        self.doc.add_paragraph()
        
        table = self.doc.add_table(rows=7, cols=2)
        table.style = "Light Grid Accent 1"
        
        # Set column widths
        for row in table.rows:
            row.cells[0].width = Inches(1.5)
            row.cells[1].width = Inches(3.5)
        
        # Header row
        header_cells = table.rows[0].cells
        header_cells[0].text = "Metadata"
        header_cells[1].text = "Value"
        for cell in header_cells:
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.bold = True
                    run.font.color.rgb = RGBColor(255, 255, 255)
        
        # Populate metadata rows
        metadata_items = [
            ("Generated By", metadata["generated_by"]),
            ("Generated At", metadata["generated_at"]),
            ("Model Used", metadata["model_used"]),
            ("Sources", metadata["document_sources"]),
            ("Version", metadata["version"]),
            ("Confidentiality", metadata["confidentiality"]),
        ]
        
        for i, (label, value) in enumerate(metadata_items, 1):
            # Label cell
            cell = table.rows[i].cells[0]
            cell.text = label
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.bold = True
                    run.font.color.rgb = RGBColor(*self.colors["heading1"])
            
            # Value cell
            cell = table.rows[i].cells[1]
            cell.text = str(value)
        
        # Page break
        self.doc.add_page_break()
    
    def _add_table_of_contents(self):
        """Add table of contents."""
        p = self.doc.add_paragraph()
        run = p.add_run("Table of Contents")
        run.font.size = Pt(16)
        run.font.bold = True
        run.font.color.rgb = RGBColor(*self.colors["heading1"])
        
        # Placeholder for TOC (python-docx doesn't auto-generate TOC)
        p = self.doc.add_paragraph()
        p.add_run("(Contents will be auto-generated in MS Word or compatible viewers)")
        
        self.doc.add_paragraph()
        self.doc.add_page_break()
    
    def _add_section(self, title: str, content: str, section_type: str = "standard"):
        """Add a report section."""
        # Heading
        p = self.doc.add_paragraph()
        run = p.add_run(title)
        run.font.size = Pt(16)
        run.font.bold = True
        
        # Color based on section type
        heading_color = TemplateManager.get_section_color(
            ReportSection(title=title, content=content, section_type=section_type),
            self.template
        )
        run.font.color.rgb = RGBColor(*heading_color)
        
        # Content
        lines = content.split("\n")
        for line in lines:
            if line.strip():
                p = self.doc.add_paragraph(line.strip(), style="Normal")
                p.paragraph_format.line_spacing = 1.15
                p.paragraph_format.space_after = Pt(6)
        
        self.doc.add_paragraph()  # Spacer
    
    def _add_findings(self, findings: list):
        """Add findings section with bullet points."""
        p = self.doc.add_paragraph()
        run = p.add_run("Key Findings")
        run.font.size = Pt(16)
        run.font.bold = True
        run.font.color.rgb = RGBColor(*self.colors["heading1"])
        
        for finding in findings:
            p = self.doc.add_paragraph(finding, style="List Bullet")
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.space_after = Pt(6)
        
        self.doc.add_paragraph()
    
    def _add_recommendations(self, recommendations: list):
        """Add recommendations section with bullet points."""
        p = self.doc.add_paragraph()
        run = p.add_run("Recommendations")
        run.font.size = Pt(16)
        run.font.bold = True
        run.font.color.rgb = RGBColor(*self.colors["heading1"])
        
        for rec in recommendations:
            p = self.doc.add_paragraph(rec, style="List Bullet")
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.space_after = Pt(6)
        
        self.doc.add_paragraph()
    
    def _add_source_references(self, references):
        """Add source references section."""
        p = self.doc.add_paragraph()
        run = p.add_run("Source References")
        run.font.size = Pt(16)
        run.font.bold = True
        run.font.color.rgb = RGBColor(*self.colors["heading1"])
        
        # Create table for references
        if references:
            table = self.doc.add_table(rows=1, cols=5)
            table.style = "Light Grid Accent 1"
            
            # Header
            header_cells = table.rows[0].cells
            headers = ["Document", "Page", "Section", "Quote", "Relevance"]
            for i, header_text in enumerate(headers):
                p = header_cells[i].paragraphs[0]
                run = p.add_run(header_text)
                run.font.bold = True
                run.font.color.rgb = RGBColor(255, 255, 255)
                # Set background color
                shading_elm = OxmlElement("w:shd")
                shading_elm.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}fill",
                               "2962FF")  # Primary blue
                header_cells[i]._element.get_or_add_tcPr().append(shading_elm)
            
            # Data rows
            for ref in references:
                row_cells = table.add_row().cells
                row_cells[0].text = ref.document_name
                row_cells[1].text = str(ref.page_number) if ref.page_number else "—"
                row_cells[2].text = ref.section or "—"
                row_cells[3].text = ref.quote[:50] + "..." if ref.quote and len(ref.quote) > 50 else (ref.quote or "—")
                row_cells[4].text = ref.relevance or "—"
        
        self.doc.add_paragraph()

    def _add_limitations_and_governance(self, content: ReportContent):
        """Add limitations and governance block to DOCX report."""
        p = self.doc.add_paragraph()
        run = p.add_run("Limitations & Governance")
        run.font.size = Pt(16)
        run.font.bold = True
        run.font.color.rgb = RGBColor(*self.colors["heading1"])

        self.doc.add_paragraph(
            "This report was generated locally via SOVEREIGN AI using retrieved organizational documents "
            "and local Ollama inference. It does not replace certified engineers, safety professionals, "
            "or authorized decision-makers. Approval Status: Registered as PENDING REVIEW until approved "
            "by an authorized Reviewer or Administrator."
        )
        if content.footer_text:
            self.doc.add_paragraph(content.footer_text)
        self.doc.add_paragraph()
