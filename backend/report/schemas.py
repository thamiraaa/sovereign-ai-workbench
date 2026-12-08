"""Pydantic schemas for report generation and validation."""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field, validator


class ReportMetadata(BaseModel):
    """Metadata for a generated report."""
    
    title: str = Field(..., description="Report title")
    generated_at: datetime = Field(default_factory=datetime.utcnow, description="Generation timestamp")
    generated_by: str = Field(..., description="User or agent who generated the report")
    model_used: Optional[str] = Field(None, description="AI model used for analysis")
    document_sources: List[str] = Field(default_factory=list, description="List of source document IDs/names")
    version: str = Field(default="1.0", description="Report version")
    description: Optional[str] = Field(None, description="Report description")
    tags: List[str] = Field(default_factory=list, description="Classification tags")
    
    class Config:
        json_schema_extra = {
            "example": {
                "title": "Q4 Analysis Report",
                "generated_by": "agent-analyzer",
                "model_used": "llama3.2:latest",
                "document_sources": ["doc_001", "doc_002"],
                "description": "Analysis of quarterly financial data"
            }
        }


class ReportSection(BaseModel):
    """A section within a report."""
    
    title: str = Field(..., description="Section title")
    content: str = Field(..., description="Section content (markdown-compatible)")
    section_type: str = Field(
        default="standard",
        description="Section type: standard, executive_summary, findings, recommendations, source_references"
    )
    page_break_before: bool = Field(default=False, description="Force page break before this section")
    include_toc: bool = Field(default=True, description="Include section in table of contents")
    
    class Config:
        json_schema_extra = {
            "example": {
                "title": "Key Findings",
                "content": "The analysis reveals three major trends...",
                "section_type": "findings"
            }
        }


class SourceReference(BaseModel):
    """Reference to a source document with page/location info."""
    
    document_id: str = Field(..., description="Document identifier")
    document_name: str = Field(..., description="Document name")
    page_number: Optional[int] = Field(None, description="Page number in source")
    section: Optional[str] = Field(None, description="Section/heading in source")
    quote: Optional[str] = Field(None, description="Direct quote from source (if applicable)")
    relevance: Optional[str] = Field(None, description="Why this reference is relevant")
    
    class Config:
        json_schema_extra = {
            "example": {
                "document_id": "doc_001",
                "document_name": "Financial_Report_2024.pdf",
                "page_number": 5,
                "section": "Executive Summary",
                "quote": "Revenue increased by 15% year-over-year",
                "relevance": "Supports trend analysis conclusion"
            }
        }


class ReportContent(BaseModel):
    """Complete report content structure."""
    
    metadata: ReportMetadata = Field(..., description="Report metadata")
    executive_summary: Optional[str] = Field(None, description="Executive summary section")
    sections: List[ReportSection] = Field(default_factory=list, description="Report sections")
    findings: Optional[List[str]] = Field(None, description="Key findings (bullet points)")
    recommendations: Optional[List[str]] = Field(None, description="Recommendations (bullet points)")
    source_references: List[SourceReference] = Field(default_factory=list, description="Source document references")
    footer_text: Optional[str] = Field(None, description="Custom footer text")
    
    @validator("sections")
    def validate_sections_not_empty_if_provided(cls, v):
        """Ensure sections list has content if provided."""
        if v and len(v) == 0:
            raise ValueError("If sections provided, must have at least one section")
        return v
    
    class Config:
        json_schema_extra = {
            "example": {
                "metadata": {
                    "title": "Analysis Report",
                    "generated_by": "user"
                },
                "executive_summary": "This report summarizes findings from the analysis...",
                "sections": [
                    {
                        "title": "Overview",
                        "content": "The analysis covered..."
                    }
                ],
                "findings": ["Finding 1", "Finding 2"],
                "recommendations": ["Recommendation 1"]
            }
        }


class ReportRequest(BaseModel):
    """Request to generate a report."""
    
    format: str = Field(
        ...,
        description="Output format: docx, pdf, xlsx, pptx"
    )
    template: str = Field(
        default="standard",
        description="Template style: standard, technical, executive"
    )
    content: ReportContent = Field(..., description="Report content")
    include_toc: bool = Field(default=True, description="Include table of contents")
    include_metadata: bool = Field(default=True, description="Include metadata page")
    orientation: str = Field(
        default="portrait",
        description="Page orientation: portrait, landscape (XLSX: ignored)"
    )
    
    @validator("format")
    def validate_format(cls, v):
        """Ensure format is valid."""
        valid_formats = {"docx", "pdf", "xlsx", "pptx"}
        if v.lower() not in valid_formats:
            raise ValueError(f"Format must be one of {valid_formats}, got {v}")
        return v.lower()
    
    @validator("template")
    def validate_template(cls, v):
        """Ensure template is valid."""
        valid_templates = {"standard", "technical", "executive"}
        if v.lower() not in valid_templates:
            raise ValueError(f"Template must be one of {valid_templates}, got {v}")
        return v.lower()
    
    @validator("orientation")
    def validate_orientation(cls, v):
        """Ensure orientation is valid."""
        valid_orientations = {"portrait", "landscape"}
        if v.lower() not in valid_orientations:
            raise ValueError(f"Orientation must be one of {valid_orientations}, got {v}")
        return v.lower()
    
    class Config:
        json_schema_extra = {
            "example": {
                "format": "pdf",
                "template": "standard",
                "content": {
                    "metadata": {
                        "title": "Analysis Report",
                        "generated_by": "user"
                    },
                    "executive_summary": "Summary text"
                },
                "include_toc": True
            }
        }
