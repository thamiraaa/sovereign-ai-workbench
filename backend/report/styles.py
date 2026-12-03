"""Shared styling and branding constants for all report formats."""

from dataclasses import dataclass
from typing import Tuple, Dict
from enum import Enum


class Color(Enum):
    """SOVEREIGN brand colors (RGB)."""
    PRIMARY_BLUE = (41, 98, 255)      # #2962FF
    DARK_BLUE = (25, 56, 149)         # #193895
    LIGHT_BLUE = (227, 237, 246)      # #E3EDF6
    ACCENT_TEAL = (0, 150, 136)       # #009688
    DARK_GRAY = (66, 66, 66)          # #424242
    MEDIUM_GRAY = (117, 117, 117)     # #757575
    LIGHT_GRAY = (242, 242, 242)      # #F2F2F2
    WHITE = (255, 255, 255)           # #FFFFFF
    SUCCESS_GREEN = (76, 175, 80)     # #4CAF50
    WARNING_ORANGE = (255, 152, 0)    # #FF9800
    ERROR_RED = (244, 67, 54)         # #F44336


class FontFamily(Enum):
    """Standard font families."""
    HEADING = "Calibri"
    BODY = "Calibri"
    MONO = "Courier New"


@dataclass
class FontSize:
    """Font size constants (in points)."""
    TITLE = 28
    HEADING_1 = 16
    HEADING_2 = 14
    HEADING_3 = 12
    BODY = 11
    SMALL = 10
    TINY = 9


@dataclass
class Spacing:
    """Spacing constants (in points/mm)."""
    MARGIN_TOP = 15      # mm
    MARGIN_BOTTOM = 15   # mm
    MARGIN_LEFT = 20     # mm
    MARGIN_RIGHT = 20    # mm
    LINE_SPACING = 1.15  # multiplier
    PARAGRAPH_SPACING = 6  # points
    SECTION_SPACING = 12  # points


@dataclass
class Branding:
    """SOVEREIGN branding elements."""
    COMPANY_NAME = "SOVEREIGN Secure On-Premise Agentic AI Workbench"
    COMPANY_SHORT = "SOVEREIGN"
    COMPANY_TAGLINE = "Secure. Local. Intelligent."
    COMPANY_URL = "https://sovereign.local"
    REPORT_WATERMARK = "SOVEREIGN"
    
    # Build metadata
    VERSION = "1.0"
    PRODUCT_NAME = "SOVEREIGN Workbench"
    
    # Legal/compliance
    CONFIDENTIALITY = "CONFIDENTIAL - Internal Use Only"


@dataclass
class StyleConfig:
    """Complete style configuration for reports."""
    
    # Colors
    primary_color = Color.PRIMARY_BLUE.value
    dark_color = Color.DARK_BLUE.value
    accent_color = Color.ACCENT_TEAL.value
    text_color = Color.DARK_GRAY.value
    light_background = Color.LIGHT_GRAY.value
    
    # Fonts
    heading_font = FontFamily.HEADING.value
    body_font = FontFamily.BODY.value
    mono_font = FontFamily.MONO.value
    
    # Sizes
    title_size = FontSize.TITLE
    heading1_size = FontSize.HEADING_1
    heading2_size = FontSize.HEADING_2
    heading3_size = FontSize.HEADING_3
    body_size = FontSize.BODY
    small_size = FontSize.SMALL
    
    # Spacing
    margin_top = Spacing.MARGIN_TOP
    margin_bottom = Spacing.MARGIN_BOTTOM
    margin_left = Spacing.MARGIN_LEFT
    margin_right = Spacing.MARGIN_RIGHT
    line_spacing = Spacing.LINE_SPACING
    paragraph_spacing = Spacing.PARAGRAPH_SPACING
    section_spacing = Spacing.SECTION_SPACING
    
    # Branding
    company_name = Branding.COMPANY_NAME
    company_short = Branding.COMPANY_SHORT
    company_tagline = Branding.COMPANY_TAGLINE
    confidentiality = Branding.CONFIDENTIALITY
    
    @classmethod
    def for_template(cls, template_name: str) -> "StyleConfig":
        """Get style config for a specific template."""
        config = cls()
        
        if template_name == "technical":
            # Technical reports: more data, smaller fonts, monospace code
            config.body_size = FontSize.SMALL
            config.heading1_size = FontSize.HEADING_2
            config.heading2_size = FontSize.HEADING_3
            config.mono_font = FontFamily.MONO.value
            
        elif template_name == "executive":
            # Executive reports: less clutter, larger fonts, emphasize key points
            config.body_size = FontSize.BODY
            config.heading1_size = FontSize.HEADING_1
            config.heading2_size = FontSize.HEADING_2
            config.paragraph_spacing = Spacing.PARAGRAPH_SPACING + 2
            
        # "standard" uses defaults
        
        return config


# Template-specific heading colors
TEMPLATE_COLORS: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "standard": {
        "heading1": Color.PRIMARY_BLUE.value,
        "heading2": Color.DARK_BLUE.value,
        "heading3": Color.ACCENT_TEAL.value,
        "accent": Color.ACCENT_TEAL.value,
    },
    "technical": {
        "heading1": Color.DARK_BLUE.value,
        "heading2": Color.MEDIUM_GRAY.value,
        "heading3": Color.MEDIUM_GRAY.value,
        "accent": Color.PRIMARY_BLUE.value,
    },
    "executive": {
        "heading1": Color.PRIMARY_BLUE.value,
        "heading2": Color.ACCENT_TEAL.value,
        "heading3": Color.PRIMARY_BLUE.value,
        "accent": Color.ACCENT_TEAL.value,
    },
}


# Table styling
TABLE_STYLES = {
    "header_background": Color.PRIMARY_BLUE.value,
    "header_text": Color.WHITE.value,
    "row_alternate": Color.LIGHT_GRAY.value,
    "border_color": Color.MEDIUM_GRAY.value,
    "border_width": 0.5,  # points
}


# Paragraph styling
PARAGRAPH_STYLES = {
    "normal": {
        "font_name": FontFamily.BODY.value,
        "font_size": FontSize.BODY,
        "color": Color.DARK_GRAY.value,
        "line_spacing": Spacing.LINE_SPACING,
    },
    "bullet": {
        "font_name": FontFamily.BODY.value,
        "font_size": FontSize.BODY,
        "color": Color.DARK_GRAY.value,
        "line_spacing": Spacing.LINE_SPACING,
        "left_indent": 0.5,  # inches
    },
    "code": {
        "font_name": FontFamily.MONO.value,
        "font_size": FontSize.SMALL,
        "color": Color.DARK_GRAY.value,
        "line_spacing": 1.0,
        "background": Color.LIGHT_GRAY.value,
    },
}
