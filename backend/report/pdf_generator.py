"""PDF report generator using reportlab."""

import os
from typing import Optional
from pathlib import Path
from datetime import datetime
from io import BytesIO
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm, inch
from reportlab.lib.colors import HexColor, black, white
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer,
    PageBreak, Image, KeepTogether
)
from reportlab.pdfgen import canvas
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
from xml.sax.saxutils import escape as _xml_escape
from backend.report.schemas import ReportContent, ReportMetadata, ReportSection
from backend.report.templates import TemplateManager
from backend.report.styles import Branding, TEMPLATE_COLORS, FontSize


class PdfGenerator:
    """Generate professional PDF reports."""
    
    def __init__(self, template_name: str = "standard", orientation: str = "portrait"):
        """Initialize PDF generator.
        
        Args:
            template_name: "standard", "technical", or "executive"
            orientation: "portrait" or "landscape"
        """
        self.template = TemplateManager.get_template(template_name)
        self.colors = TEMPLATE_COLORS[template_name]
        self.orientation = orientation
        self.page_size = letter  # 8.5x11 inches
        self.styles = self._create_styles()
        self.elements = []
    
    def generate(self, content: ReportContent, output_path: str) -> bool:
        """Generate a PDF report.
        
        Args:
            content: ReportContent with report data
            output_path: Path to save PDF file
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Validate content
            errors = TemplateManager.validate_content_structure(content, self.template)
            if errors:
                raise ValueError(f"Content validation failed: {errors}")
            
            # Create document
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            self.doc = SimpleDocTemplate(
                output_path,
                pagesize=self.page_size,
                topMargin=15*mm,
                bottomMargin=15*mm,
                leftMargin=20*mm,
                rightMargin=20*mm,
                title=content.metadata.title
            )
            
            # Build elements
            if self.template.include_metadata_page:
                self._add_metadata_page(content)
            
            if self.template.include_toc:
                self._add_table_of_contents()
            
            if content.executive_summary:
                self._add_executive_summary(content.executive_summary)
            
            for section in content.sections:
                self._add_section(section.title, section.content, section.section_type)
            
            if content.findings:
                self._add_findings(content.findings)
            
            if content.recommendations:
                self._add_recommendations(content.recommendations)
            
            if content.source_references:
                self._add_source_references(content.source_references)

            self._add_limitations_and_governance(content)

            # Build PDF
            self.doc.build(self.elements)
            return True
            
        except Exception as e:
            raise RuntimeError(f"PDF generation failed: {str(e)}")
    
    def _create_styles(self):
        """Create ReportLab styles for report."""
        styles = getSampleStyleSheet()
        
        # Color RGB values
        primary_color = self.colors["heading1"]
        
        # Custom styles - check if they already exist first
        custom_styles = [
            ("ReportTitle", 28, primary_color, TA_CENTER, True),
            ("ReportTagline", 12, (117, 117, 117), TA_CENTER, False),
            ("SectionHeading", 16, primary_color, TA_LEFT, True),
            ("BodyText", 11, (66, 66, 66), TA_JUSTIFY, False),
            ("BulletPoint", 11, (66, 66, 66), TA_LEFT, False),
        ]
        
        for style_name, font_size, color, alignment, bold in custom_styles:
            if style_name not in styles:
                styles.add(ParagraphStyle(
                    name=style_name,
                    parent=styles["Normal"],
                    fontSize=font_size,
                    textColor=HexColor("0x%02x%02x%02x" % color),
                    spaceAfter=12,
                    alignment=alignment,
                    bold=bold,
                    leading=14 if style_name == "BodyText" else 12
                ))
        
        return styles
    
    def _add_metadata_page(self, content: ReportContent):
        """Add title and metadata page."""
        metadata = TemplateManager.build_metadata_page(self.template, content.metadata)
        
        # Company name
        self.elements.append(Paragraph(
            metadata["company_name"],
            self.styles["ReportTitle"]
        ))
        
        # Tagline
        self.elements.append(Paragraph(
            metadata["company_tagline"],
            self.styles["ReportTagline"]
        ))
        
        self.elements.append(Spacer(1, 0.3*inch))
        
        # Report title
        self.elements.append(Paragraph(
            metadata["title"],
            self.styles["ReportTitle"]
        ))
        
        # Description
        if metadata.get("description"):
            self.elements.append(Paragraph(
                metadata["description"],
                self.styles["BodyText"]
            ))
        
        self.elements.append(Spacer(1, 0.3*inch))
        
        # Metadata table
        metadata_data = [
            ["Generated By:", metadata["generated_by"]],
            ["Generated At:", metadata["generated_at"]],
            ["Model Used:", metadata["model_used"]],
            ["Sources:", metadata["document_sources"]],
            ["Version:", metadata["version"]],
            ["Confidentiality:", metadata["confidentiality"]],
        ]
        
        table = Table(metadata_data, colWidths=[1.5*inch, 3.5*inch])
        header_hex = "0x%02x%02x%02x" % self.colors["heading1"]
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), HexColor(header_hex)),
            ("TEXTCOLOR", (0, 0), (0, -1), HexColor("0xFFFFFF")),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
            ("GRID", (0, 0), (-1, -1), 1, HexColor("0xCCCCCC")),
        ]))
        self.elements.append(table)
        self.elements.append(PageBreak())
    
    def _add_table_of_contents(self):
        """Add table of contents placeholder."""
        self.elements.append(Paragraph("Table of Contents", self.styles["SectionHeading"]))
        self.elements.append(Spacer(1, 0.2*inch))
        self.elements.append(Paragraph(
            "(Section references can be auto-generated by PDF viewer)",
            self.styles["BodyText"]
        ))
        self.elements.append(Spacer(1, 0.3*inch))
        self.elements.append(PageBreak())
    
    def _add_executive_summary(self, summary: str):
        """Add executive summary section."""
        self.elements.append(Paragraph("Executive Summary", self.styles["SectionHeading"]))
        self.elements.append(Spacer(1, 0.1*inch))
        
        for line in summary.split("\n"):
            if line.strip():
                self.elements.append(Paragraph(_xml_escape(line.strip()), self.styles["BodyText"]))
        
        self.elements.append(Spacer(1, 0.2*inch))
    
    def _add_section(self, title: str, content: str, section_type: str = "standard"):
        """Add a report section."""
        self.elements.append(Paragraph(_xml_escape(title), self.styles["SectionHeading"]))
        self.elements.append(Spacer(1, 0.1*inch))
        
        for line in content.split("\n"):
            if line.strip():
                self.elements.append(Paragraph(_xml_escape(line.strip()), self.styles["BodyText"]))
        
        self.elements.append(Spacer(1, 0.2*inch))
    
    def _add_findings(self, findings: list):
        """Add findings section with bullet points."""
        self.elements.append(Paragraph("Key Findings", self.styles["SectionHeading"]))
        self.elements.append(Spacer(1, 0.1*inch))
        
        for finding in findings:
            self.elements.append(Paragraph(f"&bull; {_xml_escape(str(finding))}", self.styles["BulletPoint"]))
        
        self.elements.append(Spacer(1, 0.2*inch))
    
    def _add_recommendations(self, recommendations: list):
        """Add recommendations section with bullet points."""
        self.elements.append(Paragraph("Recommendations", self.styles["SectionHeading"]))
        self.elements.append(Spacer(1, 0.1*inch))
        
        for rec in recommendations:
            self.elements.append(Paragraph(f"&bull; {_xml_escape(str(rec))}", self.styles["BulletPoint"]))
        
        self.elements.append(Spacer(1, 0.2*inch))

    def _add_limitations_and_governance(self, content: ReportContent):
        """Add limitations, reviewer governance, and approval status block."""
        self.elements.append(Paragraph("Limitations &amp; Governance", self.styles["SectionHeading"]))
        self.elements.append(Spacer(1, 0.08*inch))
        notice = (
            "This report was generated locally via SOVEREIGN AI using retrieved organizational documents "
            "and local Ollama inference. It does not replace certified engineers, safety professionals, "
            "or authorized decision-makers. Approval Status: Registered as PENDING REVIEW until approved "
            "by an authorized Reviewer or Administrator."
        )
        self.elements.append(Paragraph(_xml_escape(notice), self.styles["BodyText"]))
        if content.footer_text:
            self.elements.append(Paragraph(_xml_escape(content.footer_text), self.styles["BodyText"]))
        self.elements.append(Spacer(1, 0.15*inch))
    
    def _add_source_references(self, references):
        """Add source references section."""
        self.elements.append(Paragraph("Source References", self.styles["SectionHeading"]))
        self.elements.append(Spacer(1, 0.1*inch))
        
        if references:
            # Build table data
            data = [["Document", "Page", "Section", "Quote", "Relevance"]]
            
            for ref in references:
                row = [
                    ref.document_name,
                    str(ref.page_number) if ref.page_number else "—",
                    ref.section or "—",
                    (ref.quote[:40] + "...") if ref.quote and len(ref.quote) > 40 else (ref.quote or "—"),
                    ref.relevance or "—"
                ]
                data.append(row)
            
            table = Table(data, colWidths=[1.2*inch, 0.6*inch, 0.9*inch, 1.3*inch, 0.9*inch])
            header_hex = "0x%02x%02x%02x" % self.colors["heading1"]
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), HexColor(header_hex)),
                ("TEXTCOLOR", (0, 0), (-1, 0), HexColor("0xFFFFFF")),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("FONTSIZE", (0, 1), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, HexColor("0xCCCCCC")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            self.elements.append(table)
