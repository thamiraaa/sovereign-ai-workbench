"""Report template definitions with SOVEREIGN branding."""

from typing import List, Dict, Optional
from datetime import datetime
from dataclasses import dataclass, field
from backend.report.schemas import ReportContent, ReportMetadata, ReportSection
from backend.report.styles import StyleConfig, Branding, TEMPLATE_COLORS


@dataclass
class ReportTemplate:
    """A report template with structure and formatting rules."""
    
    name: str
    description: str
    style_config: StyleConfig
    colors: Dict[str, tuple]
    include_toc: bool = True
    include_metadata_page: bool = True
    include_executive_summary: bool = True
    page_numbers: bool = True
    
    def __post_init__(self):
        """Validate template after initialization."""
        if self.name not in {"standard", "technical", "executive"}:
            raise ValueError(f"Unknown template: {self.name}")


class TemplateManager:
    """Manager for creating and retrieving report templates."""
    
    @staticmethod
    def get_template(template_name: str) -> ReportTemplate:
        """Get a template by name.
        
        Args:
            template_name: "standard", "technical", or "executive"
            
        Returns:
            ReportTemplate instance
            
        Raises:
            ValueError: If template_name is invalid
        """
        templates = TemplateManager._build_templates()
        
        if template_name not in templates:
            raise ValueError(
                f"Unknown template: {template_name}. "
                f"Valid templates: {list(templates.keys())}"
            )
        
        return templates[template_name]
    
    @staticmethod
    def _build_templates() -> Dict[str, ReportTemplate]:
        """Build all available templates."""
        templates = {}
        
        # STANDARD TEMPLATE
        templates["standard"] = ReportTemplate(
            name="standard",
            description="Standard professional report template for general use",
            style_config=StyleConfig.for_template("standard"),
            colors=TEMPLATE_COLORS["standard"],
            include_toc=True,
            include_metadata_page=True,
            include_executive_summary=True,
            page_numbers=True,
        )
        
        # TECHNICAL TEMPLATE
        templates["technical"] = ReportTemplate(
            name="technical",
            description="Technical report template with detailed data and code formatting",
            style_config=StyleConfig.for_template("technical"),
            colors=TEMPLATE_COLORS["technical"],
            include_toc=True,
            include_metadata_page=True,
            include_executive_summary=False,  # Technical reports skip exec summary
            page_numbers=True,
        )
        
        # EXECUTIVE TEMPLATE
        templates["executive"] = ReportTemplate(
            name="executive",
            description="Executive summary template emphasizing key findings and recommendations",
            style_config=StyleConfig.for_template("executive"),
            colors=TEMPLATE_COLORS["executive"],
            include_toc=False,  # Executive reports skip TOC
            include_metadata_page=True,
            include_executive_summary=True,
            page_numbers=True,
        )
        
        return templates
    
    @staticmethod
    def list_templates() -> List[Dict[str, str]]:
        """List all available templates.
        
        Returns:
            List of dicts with template name and description
        """
        templates = TemplateManager._build_templates()
        return [
            {
                "name": name,
                "description": template.description,
            }
            for name, template in templates.items()
        ]
    
    @staticmethod
    def build_header(template: ReportTemplate, metadata: ReportMetadata) -> Dict:
        """Build header content for a report.
        
        Args:
            template: ReportTemplate instance
            metadata: Report metadata
            
        Returns:
            Dict with header content and styling
        """
        return {
            "company_name": Branding.COMPANY_NAME,
            "company_short": Branding.COMPANY_SHORT,
            "company_tagline": Branding.COMPANY_TAGLINE,
            "title": metadata.title,
            "date": metadata.generated_at.strftime("%B %d, %Y"),
            "time": metadata.generated_at.strftime("%H:%M:%S"),
            "version": metadata.version,
            "confidentiality": Branding.CONFIDENTIALITY,
            "colors": template.colors,
        }
    
    @staticmethod
    def build_footer(template: ReportTemplate, metadata: ReportMetadata, page_number: Optional[int] = None) -> Dict:
        """Build footer content for a report.
        
        Args:
            template: ReportTemplate instance
            metadata: Report metadata
            page_number: Optional page number for multi-page docs
            
        Returns:
            Dict with footer content and styling
        """
        footer_lines = [
            Branding.COMPANY_SHORT,
            f"Generated: {metadata.generated_at.strftime('%Y-%m-%d %H:%M:%S')}",
            metadata.version,
        ]
        
        if page_number is not None:
            footer_lines.append(f"Page {page_number}")
        
        return {
            "left_text": Branding.COMPANY_SHORT,
            "center_text": f"Report: {metadata.title}",
            "right_text": f"v{metadata.version}" if page_number is None else f"Page {page_number}",
            "font_size": 9,
            "colors": template.colors,
        }
    
    @staticmethod
    def build_metadata_page(template: ReportTemplate, metadata: ReportMetadata) -> Dict:
        """Build metadata/title page for a report.
        
        Args:
            template: ReportTemplate instance
            metadata: Report metadata
            
        Returns:
            Dict with metadata page content and styling
        """
        return {
            "company_name": Branding.COMPANY_NAME,
            "company_short": Branding.COMPANY_SHORT,
            "company_tagline": Branding.COMPANY_TAGLINE,
            "title": metadata.title,
            "description": metadata.description or "Report Analysis",
            "generated_by": metadata.generated_by,
            "generated_at": metadata.generated_at.strftime("%B %d, %Y at %H:%M:%S"),
            "model_used": metadata.model_used or "Local Analysis",
            "document_sources": ", ".join(metadata.document_sources) if metadata.document_sources else "Internal",
            "confidentiality": Branding.CONFIDENTIALITY,
            "version": metadata.version,
            "template_name": template.name,
            "colors": template.colors,
        }
    
    @staticmethod
    def build_toc_entry(section_title: str, page_number: int, level: int = 1) -> Dict:
        """Build a table of contents entry.
        
        Args:
            section_title: Title of the section
            page_number: Page number where section starts
            level: Indentation level (1=main, 2=sub, etc)
            
        Returns:
            Dict with TOC entry content
        """
        return {
            "title": section_title,
            "page": page_number,
            "level": level,
        }
    
    @staticmethod
    def validate_content_structure(content: ReportContent, template: ReportTemplate) -> List[str]:
        """Validate that content matches template requirements.
        
        Args:
            content: ReportContent to validate
            template: ReportTemplate to validate against
            
        Returns:
            List of validation errors (empty if valid)
        """
        errors = []
        
        # Metadata validation
        if not content.metadata.title or len(content.metadata.title.strip()) == 0:
            errors.append("Report title is required")
        
        if not content.metadata.generated_by or len(content.metadata.generated_by.strip()) == 0:
            errors.append("generated_by is required in metadata")
        
        # Template-specific validation
        if template.include_executive_summary:
            if not content.executive_summary or len(content.executive_summary.strip()) == 0:
                errors.append(f"Template '{template.name}' requires executive_summary")
        
        # Sections validation
        if len(content.sections) == 0 and not content.findings:
            errors.append("Report must have either sections or findings")
        
        # Source references validation - ensure they reference valid sources
        if content.source_references:
            for ref in content.source_references:
                if not ref.document_id or not ref.document_name:
                    errors.append(f"Source reference missing document_id or document_name")
                # Note: We don't validate that documents actually exist here;
                # that's done at the manager level
        
        return errors
    
    @staticmethod
    def get_section_color(section: ReportSection, template: ReportTemplate) -> tuple:
        """Get heading color for a section based on its type.
        
        Args:
            section: ReportSection instance
            template: ReportTemplate instance
            
        Returns:
            RGB tuple for the color
        """
        section_color_map = {
            "executive_summary": "heading1",
            "findings": "heading1",
            "recommendations": "heading1",
            "source_references": "heading1",
            "standard": "heading2",
        }
        
        color_key = section_color_map.get(section.section_type, "heading2")
        return template.colors.get(color_key, template.colors.get("heading2"))
