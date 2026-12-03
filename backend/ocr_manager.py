"""
SOVEREIGN AI - OCR Manager
Tesseract detection, path configuration, and safe OCR execution.
All processing is local. No cloud OCR APIs.
"""

from __future__ import annotations
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from backend.configuration import config
from backend.utils import get_logger

_log = get_logger(__name__)


@dataclass
class OCRStatus:
    available:       bool
    version:         str        # e.g. "5.3.4" or ""
    executable_path: str        # resolved path or ""
    message:         str        # human-readable status
    install_cmd:     str = "winget install UB-Mannheim.TesseractOCR"


def _resolve_tesseract_path() -> str | None:
    """
    Try to find the Tesseract executable in order:
    1. config.ocr.tesseract_cmd (may be full path or just 'tesseract')
    2. Windows default install location
    3. PATH via shutil.which
    """
    candidates = [
        config.ocr.tesseract_cmd,
        config.ocr.windows_default,
    ]
    for candidate in candidates:
        p = Path(candidate)
        if p.is_absolute() and p.exists():
            return str(p)
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _get_tesseract_version(exe: str) -> str:
    """Run tesseract --version and return the version string."""
    try:
        result = subprocess.run(
            [exe, "--version"],
            capture_output=True, text=True, timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0,
        )
        # Output goes to stderr on some builds, stdout on others
        output = (result.stdout or "") + (result.stderr or "")
        for line in output.splitlines():
            line = line.strip()
            if line.lower().startswith("tesseract"):
                parts = line.split()
                if len(parts) >= 2:
                    return parts[1].lstrip("v")
        # Binary exists and ran — return first non-empty line or fallback
        for line in output.splitlines():
            if line.strip():
                return line.strip()
        return "installed"
    except Exception:
        return "installed" if Path(exe).exists() else ""


def check_ocr_status() -> OCRStatus:
    """
    Detect Tesseract installation and return a full status report.
    Does NOT raise — always returns an OCRStatus.
    """
    exe = _resolve_tesseract_path()

    if exe is None:
        return OCRStatus(
            available=False,
            version="",
            executable_path="",
            message=(
                "Tesseract OCR binary not found. "
                "Install with: winget install UB-Mannheim.TesseractOCR"
            ),
        )

    version = _get_tesseract_version(exe)
    display_version = version if version not in ("", "installed") else "(version unknown)"
    _log.info("Tesseract found at %s (version %s)", exe, version)
    return OCRStatus(
        available=True,
        version=version if version else "installed",
        executable_path=exe,
        message=f"Tesseract {display_version} available at {exe}",
    )


def configure_pytesseract() -> bool:
    """
    Point pytesseract at the correct Tesseract executable.
    Returns True if Tesseract is available and configured, False otherwise.
    """
    try:
        import pytesseract
    except ImportError:
        _log.warning("pytesseract Python package not installed.")
        return False

    status = check_ocr_status()
    if not status.available:
        _log.warning("Tesseract binary not found — OCR disabled.")
        return False

    pytesseract.pytesseract.tesseract_cmd = status.executable_path
    _log.debug("pytesseract configured: %s", status.executable_path)
    return True


def ocr_image_bytes(image_bytes: bytes) -> str:
    """
    Run OCR on raw image bytes. Returns extracted text or empty string.
    Configures pytesseract path automatically.
    Never raises — errors are logged and empty string returned.
    """
    if not configure_pytesseract():
        return ""
    try:
        from PIL import Image
        import pytesseract
        import io
        img = Image.open(io.BytesIO(image_bytes))
        return pytesseract.image_to_string(img).strip()
    except Exception as exc:
        _log.warning("OCR failed: %s", exc)
        return ""


def ocr_pil_image(img) -> str:
    """
    Run OCR on a PIL Image object. Returns extracted text or empty string.
    Never raises.
    """
    if not configure_pytesseract():
        return ""
    try:
        import pytesseract
        return pytesseract.image_to_string(img).strip()
    except Exception as exc:
        _log.warning("OCR failed: %s", exc)
        return ""
