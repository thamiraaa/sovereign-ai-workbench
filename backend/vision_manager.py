"""
SOVEREIGN AI - Vision Manager
Moondream availability check and image analysis via local Ollama.
Vision is NOT marked live until an actual image-analysis inference succeeds.
No cloud APIs. All inference on localhost:11434.
"""

from __future__ import annotations
import base64
import io
from dataclasses import dataclass

import requests

from backend.configuration import config
from backend.utils import get_logger

_log = get_logger(__name__)

VISION_MODEL = config.vision.model   # "moondream:1.8b"

# Vision timeout: use dedicated vision_timeout if set, else fall back to request_timeout
_VISION_TIMEOUT = getattr(config.vision, "vision_timeout", config.ollama.request_timeout)


@dataclass
class VisionStatus:
    available:    bool
    model:        str
    message:      str
    pull_cmd:     str = ""
    size_note:    str = "~1.5 GB download required"
    disk_warning: str = ""


def check_vision_status() -> VisionStatus:
    """
    Check whether the vision model is installed in Ollama.
    Returns VisionStatus — never raises.
    """
    try:
        resp = requests.get(config.ollama.tags_url, timeout=config.ollama.health_timeout)
        resp.raise_for_status()
        installed = {m["name"] for m in resp.json().get("models", [])}
    except Exception as exc:
        return VisionStatus(
            available=False,
            model=VISION_MODEL,
            message=f"Ollama unreachable: {exc}",
            pull_cmd=f"ollama pull {VISION_MODEL}",
        )

    if VISION_MODEL in installed:
        _log.info("Vision model %s is available.", VISION_MODEL)
        return VisionStatus(
            available=True,
            model=VISION_MODEL,
            message=f"{VISION_MODEL} is installed and ready.",
        )

    return VisionStatus(
        available=False,
        model=VISION_MODEL,
        message=(
            f"{VISION_MODEL} is not installed. "
            f"Pull with: ollama pull {VISION_MODEL}"
        ),
        pull_cmd=f"ollama pull {VISION_MODEL}",
        size_note="~1.5 GB download required",
        disk_warning=(
            "Ensure you have at least 3 GB free disk space before pulling. "
            "Check with: Get-PSDrive C"
        ),
    )


def _encode_image(image_bytes: bytes) -> str:
    """
    Encode raw image bytes to a base64 string for the Ollama API.
    Raises ValueError if image_bytes is empty or not valid image data.
    """
    if not image_bytes:
        raise ValueError("image_bytes is empty")
    try:
        from PIL import Image
        Image.open(io.BytesIO(image_bytes)).verify()
    except Exception as exc:
        raise ValueError(f"Invalid image data: {exc}") from exc
    return base64.b64encode(image_bytes).decode("utf-8")


def analyze_image(image_bytes: bytes, prompt: str | None = None) -> dict:
    """
    Send an image to moondream:1.8b via Ollama and return the analysis.

    Returns:
        {
            "success": bool,
            "text": str,       # model response or error message
            "model": str,
            "verified": bool,  # True only if a real inference response was received
        }
    Never raises.
    """
    status = check_vision_status()
    if not status.available:
        return {
            "success": False,
            "text": status.message,
            "model": VISION_MODEL,
            "verified": False,
        }

    try:
        image_b64 = _encode_image(image_bytes)
    except ValueError as exc:
        return {"success": False, "text": str(exc), "model": VISION_MODEL, "verified": False}

    prompt = prompt or config.vision.prompt_default

    # Free memory from previously loaded text/embedding models on RAM-constrained hosts
    try:
        from backend.model_registry import unload_other_models
        unload_other_models(keep_model=VISION_MODEL)
    except Exception:
        pass

    payload = {
        "model": VISION_MODEL,
        "messages": [
            {
                "role": "user",
                "content": prompt,
                "images": [image_b64],
            }
        ],
        "stream": False,
    }

    try:
        resp = requests.post(
            config.ollama.chat_url,
            json=payload,
            timeout=_VISION_TIMEOUT,
        )
        resp.raise_for_status()
        text = resp.json()["message"]["content"]
        _log.info("Vision analysis complete (%d chars)", len(text))
        return {
            "success": True,
            "text": text,
            "model": VISION_MODEL,
            "verified": True,
        }
    except requests.exceptions.ConnectionError:
        msg = "Ollama is not running. Start with: ollama serve"
    except requests.exceptions.Timeout:
        msg = f"Vision model timed out after {_VISION_TIMEOUT}s. Try a simpler prompt or restart Ollama."
    except requests.exceptions.HTTPError as exc:
        status_code = exc.response.status_code if exc.response is not None else "unknown"
        if status_code == 500:
            msg = f"Ollama internal error (HTTP 500) — model may be out of memory. Restart Ollama."
        else:
            msg = f"Ollama HTTP error {status_code}: {exc}"
    except (KeyError, ValueError) as exc:
        msg = f"Unexpected response format: {exc}"
    except MemoryError:
        msg = "Insufficient memory to run vision model. Close other applications and retry."

    _log.error("Vision analysis failed: %s", msg)
    return {"success": False, "text": msg, "model": VISION_MODEL, "verified": False}


def verify_vision_live() -> dict:
    """
    Send a minimal synthetic image to moondream to confirm real inference works.
    Used at startup to gate the LIVE badge.

    Returns:
        {"live": bool, "text": str, "model": str}
    Never raises.
    """
    try:
        from PIL import Image
        buf = io.BytesIO()
        img = Image.new("RGB", (64, 64), color=(30, 80, 160))
        img.save(buf, format="PNG")
        test_bytes = buf.getvalue()
        result = analyze_image(test_bytes, prompt="What colour is this image? Reply in one sentence.")
        live = result["verified"] and result["success"] and len(result["text"].strip()) > 0
        _log.info("Vision live verification: %s", "PASS" if live else "FAIL")
        return {"live": live, "text": result["text"], "model": VISION_MODEL}
    except Exception as exc:
        _log.error("verify_vision_live failed: %s", exc)
        return {"live": False, "text": f"Verification error: {exc}", "model": VISION_MODEL}
