"""Tests for report templates and styling (Step 1)."""

import pytest
from datetime import datetime
from backend.report.schemas import (
    ReportMetadata,
    ReportSection,
    ReportContent,
    SourceReference,
)
from backend.report.templates import ReportTemplate, TemplateManager
from backend.report.styles import (
    StyleConfig,
    Branding,
    Color,
    FontFamily,
    FontSize,
    Spacing,
    TEMPLATE_COLORS,
)


class TestBrandingConstants:
    """Test SOVEREIGN branding constants."""
    
    def test_company_name_set(self):
        """Company name should be properly set."""
        assert Branding.COMPANY_NAME == "SOVEREIGN Secure On-Premise Agentic AI Workbench"
    
    def test_company_short_set(self):
        """Short company name should be set."""
        assert Branding.COMPANY_SHORT == "SOVEREIGN"
    
    def test_company_tagline_set(self):
        """Company tagline should be set."""
        assert Branding.COMPANY_TAGLINE == "Secure. Local. Intelligent."
    
    def test_confidentiality_marking_set(self):
        """Confidentiality marking should be set."""
        assert "CONFIDENTIAL" in Branding.CONFIDENTIALITY


class TestColorConstants:
    """Test color constants."""
    
    def test_primary_blue_color(self):
        """Primary blue should be SOVEREIGN brand color."""
        assert Color.PRIMARY_BLUE.value == (41, 98, 255)
    
    def test_accent_teal_color(self):
        """Accent teal should be defined."""
        assert Color.ACCENT_TEAL.value == (0, 150, 136)
    
    def test_all_colors_rgb_tuples(self):
        """All colors should be RGB tuples."""
        for color in Color:
            assert isinstance(color.value, tuple)
            assert len(color.value) == 3
            for component in color.value:
                assert 0 <= component <= 255


class TestFontConstants:
    """Test font constants."""
    
    def test_heading_font_set(self):
        """Heading font should be Calibri."""
        assert FontFamily.HEADING.value == "Calibri"
    
    def test_body_font_set(self):
        """Body font should be Calibri."""
        assert FontFamily.BODY.value == "Calibri"
    
    def test_mono_font_set(self):
        """Monospace font should be Courier New."""
        assert FontFamily.MONO.value == "Courier New"


class TestFontSizeConstants:
    """Test font size constants."""
    
    def test_title_size_large(self):
        """Title size should be 28pt."""
        assert FontSize.TITLE == 28
    
    def test_heading_1_size(self):
        """Heading 1 should be 16pt."""
        assert FontSize.HEADING_1 == 16
    
    def test_body_size(self):
        """Body text should be 11pt."""
        assert FontSize.BODY == 11
    
    def test_all_sizes_positive_integers(self):
        """All sizes should be positive integers."""
        for attr_name in dir(FontSize):
            if not attr_name.startswith("_"):
                attr_value = getattr(FontSize, attr_name)
                if isinstance(attr_value, int):
                    assert attr_value > 0


class TestSpacingConstants:
    """Test spacing constants."""
    
    def test_margins_set(self):
        """Margins should be properly set."""
        assert Spacing.MARGIN_LEFT == 20  # mm
        assert Spacing.MARGIN_RIGHT == 20  # mm
        assert Spacing.MARGIN_TOP == 15  # mm
        assert Spacing.MARGIN_BOTTOM == 15  # mm
    
    def test_line_spacing_reasonable(self):
        """Line spacing should be between 1.0 and 1.5."""
        assert 1.0 <= Spacing.LINE_SPACING <= 1.5


class TestStyleConfig:
    """Test StyleConfig class."""
    
    def test_default_style_config_created(self):
        """Should be able to create default style config."""
        config = StyleConfig()
        assert config is not None
        assert config.primary_color == Color.PRIMARY_BLUE.value
        assert config.accent_color == Color.ACCENT_TEAL.value
    
    def test_style_config_heading_font(self):
        """Style config should have heading font set."""
        config = StyleConfig()
        assert config.heading_font == "Calibri"
    
    def test_style_config_body_font(self):
        """Style config should have body font set."""
        config = StyleConfig()
        assert config.body_font == "Calibri"
    
    def test_style_config_for_standard_template(self):
        """Standard template config should use defaults."""
        config = StyleConfig.for_template("standard")
        assert config.title_size == FontSize.TITLE
        assert config.body_size == FontSize.BODY
    
    def test_style_config_for_technical_template(self):
        """Technical template should have smaller fonts."""
        config = StyleConfig.for_template("technical")
        assert config.body_size < FontSize.BODY  # Should be SMALL
        assert config.body_size == FontSize.SMALL
    
    def test_style_config_for_executive_template(self):
        """Executive template should use standard sizes."""
        config = StyleConfig.for_template("executive")
        assert config.body_size == FontSize.BODY


class TestTemplateManager:
    """Test TemplateManager."""
    
    def test_get_standard_template(self):
        """Should retrieve standard template."""
        template = TemplateManager.get_template("standard")
        assert template.name == "standard"
        assert template.include_toc is True
        assert template.include_metadata_page is True
    
    def test_get_technical_template(self):
        """Should retrieve technical template."""
        template = TemplateManager.get_template("technical")
        assert template.name == "technical"
        assert template.include_toc is True
        # Technical reports skip executive summary
        assert template.include_executive_summary is False
    
    def test_get_executive_template(self):
        """Should retrieve executive template."""
        template = TemplateManager.get_template("executive")
        assert template.name == "executive"
        # Executive reports skip TOC
        assert template.include_toc is False
        assert template.include_executive_summary is True
    
    def test_get_invalid_template_raises_error(self):
        """Should raise error for invalid template name."""
        with pytest.raises(ValueError, match="Unknown template"):
            TemplateManager.get_template("invalid_template")
    
    def test_list_templates(self):
        """Should list all available templates."""
        templates = TemplateManager.list_templates()
        assert len(templates) == 3
        
        template_names = [t["name"] for t in templates]
        assert "standard" in template_names
        assert "technical" in template_names
        assert "executive" in template_names
        
        for template in templates:
            assert "name" in template
            assert "description" in template
            assert isinstance(template["description"], str)
    
    def test_template_has_description(self):
        """Each template should have a description."""
        templates = TemplateManager.list_templates()
        for template in templates:
            assert len(template["description"]) > 0


class TestBuildHeader:
    """Test header building."""
    
    def test_build_header_contains_company_name(self):
        """Header should contain company name."""
        template = TemplateManager.get_template("standard")
        metadata = ReportMetadata(
            title="Test Report",
            generated_by="test_user"
        )
        header = TemplateManager.build_header(template, metadata)
        
        assert header["company_name"] == Branding.COMPANY_NAME
        assert header["company_short"] == Branding.COMPANY_SHORT
    
    def test_build_header_contains_title(self):
        """Header should contain report title."""
        template = TemplateManager.get_template("standard")
        metadata = ReportMetadata(
            title="Test Report",
            generated_by="test_user"
        )
        header = TemplateManager.build_header(template, metadata)
        
        assert header["title"] == "Test Report"
    
    def test_build_header_contains_date(self):
        """Header should contain formatted date."""
        template = TemplateManager.get_template("standard")
        now = datetime.utcnow()
        metadata = ReportMetadata(
            title="Test Report",
            generated_by="test_user",
            generated_at=now
        )
        header = TemplateManager.build_header(template, metadata)
        
        assert "date" in header
        assert len(header["date"]) > 0  # Should be formatted date
    
    def test_build_header_includes_colors(self):
        """Header should include template colors."""
        template = TemplateManager.get_template("standard")
        metadata = ReportMetadata(
            title="Test Report",
            generated_by="test_user"
        )
        header = TemplateManager.build_header(template, metadata)
        
        assert "colors" in header
        assert isinstance(header["colors"], dict)


class TestBuildFooter:
    """Test footer building."""
    
    def test_build_footer_basic(self):
        """Should build basic footer."""
        template = TemplateManager.get_template("standard")
        metadata = ReportMetadata(
            title="Test Report",
            generated_by="test_user"
        )
        footer = TemplateManager.build_footer(template, metadata)
        
        assert "left_text" in footer
        assert "center_text" in footer
        assert "right_text" in footer
        assert footer["left_text"] == Branding.COMPANY_SHORT
    
    def test_build_footer_with_page_number(self):
        """Should include page number in footer when provided."""
        template = TemplateManager.get_template("standard")
        metadata = ReportMetadata(
            title="Test Report",
            generated_by="test_user"
        )
        footer = TemplateManager.build_footer(template, metadata, page_number=5)
        
        assert "Page 5" in footer["right_text"]
    
    def test_build_footer_includes_colors(self):
        """Footer should include template colors."""
        template = TemplateManager.get_template("standard")
        metadata = ReportMetadata(
            title="Test Report",
            generated_by="test_user"
        )
        footer = TemplateManager.build_footer(template, metadata)
        
        assert "colors" in footer


class TestBuildMetadataPage:
    """Test metadata page building."""
    
    def test_build_metadata_page_contains_company_info(self):
        """Metadata page should contain company information."""
        template = TemplateManager.get_template("standard")
        metadata = ReportMetadata(
            title="Test Report",
            generated_by="test_user",
            model_used="test_model"
        )
        page = TemplateManager.build_metadata_page(template, metadata)
        
        assert page["company_name"] == Branding.COMPANY_NAME
        assert page["company_short"] == Branding.COMPANY_SHORT
    
    def test_build_metadata_page_contains_report_info(self):
        """Metadata page should contain report information."""
        template = TemplateManager.get_template("standard")
        metadata = ReportMetadata(
            title="Test Report",
            generated_by="test_user",
            model_used="test_model"
        )
        page = TemplateManager.build_metadata_page(template, metadata)
        
        assert page["title"] == "Test Report"
        assert page["generated_by"] == "test_user"
        assert page["model_used"] == "test_model"
    
    def test_build_metadata_page_with_sources(self):
        """Metadata page should list document sources."""
        template = TemplateManager.get_template("standard")
        metadata = ReportMetadata(
            title="Test Report",
            generated_by="test_user",
            document_sources=["doc_001", "doc_002"]
        )
        page = TemplateManager.build_metadata_page(template, metadata)
        
        assert "doc_001" in page["document_sources"]
        assert "doc_002" in page["document_sources"]


class TestValidateContentStructure:
    """Test content validation."""
    
    def test_validate_valid_content(self):
        """Valid content should pass validation."""
        template = TemplateManager.get_template("standard")
        content = ReportContent(
            metadata=ReportMetadata(
                title="Test Report",
                generated_by="test_user"
            ),
            executive_summary="This is a summary",
            sections=[
                ReportSection(
                    title="Section 1",
                    content="Content here"
                )
            ]
        )
        
        errors = TemplateManager.validate_content_structure(content, template)
        assert len(errors) == 0
    
    def test_validate_missing_title_fails(self):
        """Content without title should fail validation."""
        template = TemplateManager.get_template("standard")
        content = ReportContent(
            metadata=ReportMetadata(
                title="",  # Empty title
                generated_by="test_user"
            ),
            sections=[
                ReportSection(
                    title="Section 1",
                    content="Content here"
                )
            ]
        )
        
        errors = TemplateManager.validate_content_structure(content, template)
        assert any("title" in error.lower() for error in errors)
    
    def test_validate_missing_generated_by_fails(self):
        """Content without generated_by should fail validation."""
        template = TemplateManager.get_template("standard")
        content = ReportContent(
            metadata=ReportMetadata(
                title="Test Report",
                generated_by=""  # Empty generated_by
            ),
            sections=[
                ReportSection(
                    title="Section 1",
                    content="Content here"
                )
            ]
        )
        
        errors = TemplateManager.validate_content_structure(content, template)
        assert any("generated_by" in error.lower() for error in errors)
    
    def test_validate_executive_summary_required_for_standard(self):
        """Standard template should require executive summary."""
        template = TemplateManager.get_template("standard")
        content = ReportContent(
            metadata=ReportMetadata(
                title="Test Report",
                generated_by="test_user"
            ),
            executive_summary=None,  # Missing
            sections=[
                ReportSection(
                    title="Section 1",
                    content="Content here"
                )
            ]
        )
        
        errors = TemplateManager.validate_content_structure(content, template)
        assert any("executive_summary" in error.lower() for error in errors)
    
    def test_validate_no_content_fails(self):
        """Content with no sections or findings should fail."""
        template = TemplateManager.get_template("standard")
        content = ReportContent(
            metadata=ReportMetadata(
                title="Test Report",
                generated_by="test_user"
            ),
            sections=[],  # No sections
            findings=None  # No findings
        )
        
        errors = TemplateManager.validate_content_structure(content, template)
        assert any("sections or findings" in error.lower() for error in errors)


class TestGetSectionColor:
    """Test section color assignment."""
    
    def test_get_findings_color(self):
        """Findings section should have heading1 color."""
        template = TemplateManager.get_template("standard")
        section = ReportSection(
            title="Findings",
            content="Content",
            section_type="findings"
        )
        
        color = TemplateManager.get_section_color(section, template)
        assert color == TEMPLATE_COLORS["standard"]["heading1"]
    
    def test_get_recommendations_color(self):
        """Recommendations section should have heading1 color."""
        template = TemplateManager.get_template("standard")
        section = ReportSection(
            title="Recommendations",
            content="Content",
            section_type="recommendations"
        )
        
        color = TemplateManager.get_section_color(section, template)
        assert color == TEMPLATE_COLORS["standard"]["heading1"]
    
    def test_get_standard_section_color(self):
        """Standard sections should have heading2 color."""
        template = TemplateManager.get_template("standard")
        section = ReportSection(
            title="Section",
            content="Content",
            section_type="standard"
        )
        
        color = TemplateManager.get_section_color(section, template)
        assert color == TEMPLATE_COLORS["standard"]["heading2"]


class TestTemplateColors:
    """Test template color definitions."""
    
    def test_standard_template_colors(self):
        """Standard template should have all color keys."""
        colors = TEMPLATE_COLORS["standard"]
        assert "heading1" in colors
        assert "heading2" in colors
        assert "heading3" in colors
        assert "accent" in colors
    
    def test_technical_template_colors(self):
        """Technical template should have all color keys."""
        colors = TEMPLATE_COLORS["technical"]
        assert "heading1" in colors
        assert "heading2" in colors
        assert "heading3" in colors
        assert "accent" in colors
    
    def test_executive_template_colors(self):
        """Executive template should have all color keys."""
        colors = TEMPLATE_COLORS["executive"]
        assert "heading1" in colors
        assert "heading2" in colors
        assert "heading3" in colors
        assert "accent" in colors
    
    def test_all_colors_are_rgb_tuples(self):
        """All colors should be RGB tuples."""
        for template_name, colors in TEMPLATE_COLORS.items():
            for color_key, color_value in colors.items():
                assert isinstance(color_value, tuple)
                assert len(color_value) == 3
                for component in color_value:
                    assert 0 <= component <= 255
