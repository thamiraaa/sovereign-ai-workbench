"""Report file viewer for displaying previews in Streamlit."""

import streamlit as st
from pathlib import Path
from typing import Optional, Tuple, List
import base64
import io


def read_docx_text(file_path: str) -> Optional[str]:
    """Extract text from DOCX file for preview.
    
    Args:
        file_path: Path to DOCX file
        
    Returns:
        Extracted text or None if error
    """
    try:
        from docx import Document
        doc = Document(file_path)
        
        paragraphs = []
        for para in doc.paragraphs:
            if para.text.strip():
                paragraphs.append(para.text)
        
        # Try to extract from tables too
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells)
                if row_text.strip():
                    paragraphs.append(row_text)
        
        return "\n\n".join(paragraphs) if paragraphs else None
        
    except Exception as e:
        return None


def read_pdf_preview(file_path: str) -> Optional[bytes]:
    """Read PDF file for preview (as bytes).
    
    Args:
        file_path: Path to PDF file
        
    Returns:
        PDF bytes or None if error
    """
    try:
        with open(file_path, "rb") as f:
            return f.read()
    except Exception as e:
        return None


def read_xlsx_sheets(file_path: str) -> Optional[dict]:
    """Extract sheet names and preview data from XLSX file.
    
    Args:
        file_path: Path to XLSX file
        
    Returns:
        Dict with sheet names and preview data, or None if error
    """
    try:
        import pandas as pd
        
        sheets = {}
        excel_file = pd.ExcelFile(file_path)
        
        for sheet_name in excel_file.sheet_names:
            try:
                df = pd.read_excel(file_path, sheet_name=sheet_name)
                # Keep first 20 rows for preview
                sheets[sheet_name] = df.head(20)
            except Exception:
                sheets[sheet_name] = None
        
        return sheets if sheets else None
        
    except Exception as e:
        return None


def display_docx_preview(file_path: str, max_height: int = 400) -> bool:
    """Display DOCX preview in Streamlit.
    
    Args:
        file_path: Path to DOCX file
        max_height: Max height in pixels
        
    Returns:
        True if displayed, False if error
    """
    try:
        text = read_docx_text(file_path)
        if text:
            st.markdown(
                f"<div style='height: {max_height}px; overflow-y: auto; "
                f"border: 1px solid #ddd; padding: 12px; border-radius: 4px;'>"
                f"<pre style='white-space: pre-wrap; word-wrap: break-word;'>"
                f"{text[:5000]}{'...' if len(text) > 5000 else ''}</pre>"
                f"</div>",
                unsafe_allow_html=True
            )
            return True
        else:
            st.warning("Unable to extract text from DOCX file")
            return False
    except Exception as e:
        st.error(f"Error displaying DOCX: {str(e)}")
        return False


def display_pdf_preview(file_path: str) -> bool:
    """Display PDF preview in Streamlit using native PDF viewer.
    
    Args:
        file_path: Path to PDF file
        
    Returns:
        True if displayed, False if error
    """
    try:
        pdf_bytes = read_pdf_preview(file_path)
        if pdf_bytes:
            # Use Streamlit's built-in PDF viewer
            st.markdown("**PDF Preview** (pages displayed in-app):")
            
            # Encode PDF as base64 for embedding in iframe
            import base64
            pdf_b64 = base64.b64encode(pdf_bytes).decode('utf-8')
            
            # Embed PDF.js viewer using iframe with data URL
            # This renders the PDF directly in Streamlit without external service
            html_code = f"""
            <iframe 
                src="data:application/pdf;base64,{pdf_b64}#toolbar=1&navpanes=1&scrollbar=1" 
                type="application/pdf" 
                width="100%" 
                height="600px" 
                style="border: 1px solid #ddd; border-radius: 4px;">
            </iframe>
            """
            st.markdown(html_code, unsafe_allow_html=True)
            return True
        else:
            st.warning("Unable to read PDF file")
            return False
    except Exception as e:
        st.error(f"Error displaying PDF: {str(e)}")
        return False


def display_xlsx_preview(file_path: str) -> bool:
    """Display XLSX preview in Streamlit.
    
    Args:
        file_path: Path to XLSX file
        
    Returns:
        True if displayed, False if error
    """
    try:
        sheets = read_xlsx_sheets(file_path)
        if sheets:
            for sheet_name, df in sheets.items():
                st.markdown(f"**Sheet: {sheet_name}**")
                if df is not None:
                    st.dataframe(df, use_container_width=True)
                else:
                    st.warning(f"Unable to read sheet '{sheet_name}'")
            return True
        else:
            st.warning("Unable to extract sheets from XLSX file")
            return False
    except Exception as e:
        st.error(f"Error displaying XLSX: {str(e)}")
        return False


def display_pptx_preview(file_path: str) -> bool:
    """Display PPTX slide text preview in Streamlit."""
    try:
        import zipfile
        import xml.etree.ElementTree as ET

        with zipfile.ZipFile(file_path, "r") as zf:
            slide_names = sorted(
                [n for n in zf.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")],
                key=lambda s: int("".join(ch for ch in Path(s).stem if ch.isdigit()) or "0"),
            )
            if not slide_names:
                st.warning("Presentation contains no slides.")
                return False
            for idx, sname in enumerate(slide_names, start=1):
                root = ET.fromstring(zf.read(sname))
                texts = [el.text.strip() for el in root.iter() if el.tag.endswith("}t") and el.text and el.text.strip()]
                st.markdown(f"**Slide {idx}**")
                st.info("\n".join(f"- {t}" for t in texts) if texts else "(Empty slide)")
            return True
    except Exception as e:
        st.error(f"Error displaying PPTX: {e}")
        return False


def display_preview(file_path: str, file_format: str) -> bool:
    """Display file preview based on format.
    
    Args:
        file_path: Path to file
        file_format: File format (docx, pdf, xlsx, pptx)
        
    Returns:
        True if displayed successfully, False otherwise
    """
    if not Path(file_path).exists():
        st.error(f"File not found: {file_path}")
        return False
    
    try:
        if file_format.lower() == "docx":
            return display_docx_preview(file_path)
        elif file_format.lower() == "pdf":
            return display_pdf_preview(file_path)
        elif file_format.lower() == "xlsx":
            return display_xlsx_preview(file_path)
        elif file_format.lower() == "pptx":
            return display_pptx_preview(file_path)
        else:
            st.error(f"Unsupported format: {file_format}")
            return False
    except Exception as e:
        st.error(f"Error displaying preview: {str(e)}")
        return False


def get_file_size_readable(file_path: str) -> str:
    """Get human-readable file size.
    
    Args:
        file_path: Path to file
        
    Returns:
        Formatted file size (e.g., "1.5 MB")
    """
    try:
        size_bytes = Path(file_path).stat().st_size
        for unit in ["B", "KB", "MB", "GB"]:
            if size_bytes < 1024:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.1f} TB"
    except Exception:
        return "Unknown"


def display_report_card_in_timeline(filename: str, format_: str, approval_status: str = "pending") -> None:
    """Display a report card in the agent execution timeline.
    
    Shows report details with approval status badge and navigation link.
    For use in Agentic Workspace execution timeline.
    
    Args:
        filename: Report filename
        format_: File format (docx, pdf, xlsx)
        approval_status: Approval status (pending, approved, rejected)
    """
    # Status colors
    status_colors = {
        "pending": ("#B87D14", "#FDF3DC"),
        "approved": ("#1F7A4D", "#E9F7EF"),
        "rejected": ("#B91C1C", "#FDEDEC"),
    }
    
    color, bg_color = status_colors.get(approval_status, ("#7D705C", "#FBF7EE"))
    
    # Format icon
    format_icons = {
        "docx": "📄",
        "pdf": "📕",
        "xlsx": "📊",
        "pptx": "📽️",
    }
    icon = format_icons.get(format_.lower(), "📄")
    
    # Try to get file size
    from pathlib import Path
    from backend.configuration import config
    
    file_path = None
    reports_dir = config.paths.outputs / "reports"
    if reports_dir.exists():
        matches = list(reports_dir.glob(f"*{filename}"))
        if matches:
            file_path = matches[0]
    
    file_size = ""
    if file_path and file_path.exists():
        try:
            file_size = get_file_size_readable(str(file_path))
            file_size = f" · {file_size}"
        except Exception:
            pass
    
    # Display report card
    st.markdown(
        f'''<div style="
            margin: 12px 0;
            padding: 12px;
            background: {bg_color};
            border: 1px solid {color};
            border-radius: 6px;
            font-size: 13px;
        ">
            <div style="display: flex; justify-content: space-between; align-items: center;">
                <div>
                    <div style="font-weight: 700; color: #1F1A14; margin-bottom: 4px;">
                        {icon} Report: <code style="background: rgba(184,125,20,0.12); padding: 2px 6px; border-radius: 3px; color: #9E680B;">
                        {filename}</code>
                    </div>
                    <div style="color: #7D705C; font-size: 11px;">
                        Format: <strong>{format_.upper()}</strong>{file_size}
                    </div>
                </div>
                <div style="
                    background: {bg_color};
                    color: {color};
                    border: 1px solid {color};
                    border-radius: 4px;
                    padding: 4px 8px;
                    font-weight: 600;
                    font-size: 11px;
                    white-space: nowrap;
                ">
                    {approval_status.upper()}
                </div>
            </div>
            <div style="margin-top: 8px; padding-top: 8px; border-top: 1px solid {color}; opacity: 0.8;">
                <a href="#report-generation-tab" style="color: {color}; text-decoration: none; font-weight: 500;">
                    → View & Approve in Report Generation
                </a>
            </div>
        </div>''',
        unsafe_allow_html=True
    )


def get_report_approval_status(filename: str) -> str:
    """Get report approval status from ApprovalManager.
    
    Args:
        filename: Report filename
        
    Returns:
        Approval status: "pending", "approved", "rejected", or "unknown"
    """
    try:
        from backend.report.approval_manager import ApprovalManager
        am = ApprovalManager()
        status_info = am.get_approval_status(filename)
        
        if status_info is None:
            return "unknown"
        
        return status_info.get("status", "unknown")
    
    except Exception as e:
        return "unknown"
