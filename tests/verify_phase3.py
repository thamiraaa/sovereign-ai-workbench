"""
SOVEREIGN AI - Phase 3 Real-Model Verification
Sends actual images to moondream:1.8b via local Ollama.
Run: python tests/verify_phase3.py
Requires: Ollama running, moondream:1.8b pulled.
"""

import sys
import io
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

PASS = 0
FAIL = 0
SKIP = 0


def check(label, condition, detail=""):
    global PASS, FAIL
    if condition:
        print(f"  PASS  {label}")
        PASS += 1
    else:
        print(f"  FAIL  {label}" + (f" -- {detail}" if detail else ""))
        FAIL += 1


def skip(label, reason=""):
    global SKIP
    print(f"  SKIP  {label}" + (f" -- {reason}" if reason else ""))
    SKIP += 1


def make_png(color=(30, 80, 160), width=128, height=128) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=color).save(buf, format="PNG")
    return buf.getvalue()


def make_jpg(color=(200, 100, 50), width=128, height=128) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=color).save(buf, format="JPEG")
    return buf.getvalue()


print("=" * 60)
print("SOVEREIGN Phase 3 -- Real-Model Verification")
print("=" * 60)

# ── 1. Configuration ──────────────────────────────────────────────────────────
print("\n[1] Configuration")
from backend.configuration import config

check("vision.model == moondream:1.8b", config.vision.model == "moondream:1.8b")
check("vision.vision_timeout > 0", config.vision.vision_timeout > 0)
check("vision.prompt_default set", len(config.vision.prompt_default) > 0)
check("ollama.base_url is localhost", "localhost" in config.ollama.base_url)

# ── 2. Image encoding ─────────────────────────────────────────────────────────
print("\n[2] Image Encoding")
from backend.vision_manager import _encode_image

try:
    b64 = _encode_image(make_png())
    check("PNG encodes to base64 string", isinstance(b64, str) and len(b64) > 0)
except Exception as e:
    check("PNG encodes to base64 string", False, str(e))

try:
    b64j = _encode_image(make_jpg())
    check("JPG encodes to base64 string", isinstance(b64j, str) and len(b64j) > 0)
except Exception as e:
    check("JPG encodes to base64 string", False, str(e))

try:
    _encode_image(b"")
    check("Empty bytes raises ValueError", False, "no exception raised")
except ValueError:
    check("Empty bytes raises ValueError", True)
except Exception as e:
    check("Empty bytes raises ValueError", False, str(e))

try:
    _encode_image(b"not an image")
    check("Invalid bytes raises ValueError", False, "no exception raised")
except ValueError:
    check("Invalid bytes raises ValueError", True)
except Exception as e:
    check("Invalid bytes raises ValueError", False, str(e))

# ── 3. Vision model availability ──────────────────────────────────────────────
print("\n[3] Vision Model Availability")
from backend.vision_manager import check_vision_status

vstatus = check_vision_status()
check("check_vision_status() returns VisionStatus", hasattr(vstatus, "available"))
check("available is bool", isinstance(vstatus.available, bool))
check("model field is moondream:1.8b", vstatus.model == "moondream:1.8b")

if not vstatus.available:
    skip("moondream:1.8b installed", "not installed -- pull with: ollama pull moondream:1.8b")
    print("\nSKIPPING real inference checks -- moondream not installed.")
    print(f"\nResults: {PASS} PASS, {FAIL} FAIL, {SKIP} SKIP")
    sys.exit(0 if FAIL == 0 else 1)

check("moondream:1.8b installed", True)

# ── 4. Real inference: PNG ────────────────────────────────────────────────────
print("\n[4] Real Inference -- PNG (blue image)")
from backend.vision_manager import analyze_image

png_bytes = make_png(color=(30, 80, 160))
t0 = time.time()
result_png = analyze_image(png_bytes, prompt="What colour is this image? Reply in one sentence.")
elapsed = time.time() - t0

check("analyze_image returns dict", isinstance(result_png, dict))
check("success is True", result_png.get("success") is True,
      result_png.get("text", ""))
check("verified is True", result_png.get("verified") is True)
check("text is non-empty string", isinstance(result_png.get("text"), str)
      and len(result_png["text"].strip()) > 0)
check("model field correct", result_png.get("model") == "moondream:1.8b")
check(f"inference completed in <120s (took {elapsed:.1f}s)", elapsed < 120)
print(f"  Response: {result_png.get('text', '')[:120]}")

# ── 5. Real inference: JPG ────────────────────────────────────────────────────
print("\n[5] Real Inference -- JPG (red/orange image)")
jpg_bytes = make_jpg(color=(200, 80, 30))
result_jpg = analyze_image(jpg_bytes, prompt="Describe the colour of this image briefly.")

check("JPG analyze_image success", result_jpg.get("success") is True,
      result_jpg.get("text", ""))
check("JPG verified is True", result_jpg.get("verified") is True)
check("JPG response non-empty", len(result_jpg.get("text", "").strip()) > 0)
print(f"  Response: {result_jpg.get('text', '')[:120]}")

# ── 6. Real inference: object identification ──────────────────────────────────
print("\n[6] Real Inference -- Object Identification Prompt")
result_obj = analyze_image(make_png(color=(255, 255, 255)),
                           prompt="Identify visible objects in this image.")
check("Object prompt returns response", result_obj.get("success") is True,
      result_obj.get("text", ""))
check("Object response non-empty", len(result_obj.get("text", "").strip()) > 0)
print(f"  Response: {result_obj.get('text', '')[:120]}")

# ── 7. Real inference: text extraction prompt ─────────────────────────────────
print("\n[7] Real Inference -- Text Extraction Prompt")
result_txt = analyze_image(make_png(), prompt="Extract any visible text from this image.")
check("Text extraction prompt returns response", result_txt.get("success") is True,
      result_txt.get("text", ""))
print(f"  Response: {result_txt.get('text', '')[:120]}")

# ── 8. Real inference: summary prompt ────────────────────────────────────────
print("\n[8] Real Inference -- Summary Prompt")
result_sum = analyze_image(make_png(color=(100, 200, 100)),
                           prompt="Summarise the visual information in this image.")
check("Summary prompt returns response", result_sum.get("success") is True,
      result_sum.get("text", ""))
print(f"  Response: {result_sum.get('text', '')[:120]}")

# ── 9. verify_vision_live() ───────────────────────────────────────────────────
print("\n[9] verify_vision_live()")
from backend.vision_manager import verify_vision_live

live_result = verify_vision_live()
check("verify_vision_live returns dict", isinstance(live_result, dict))
check("live key present", "live" in live_result)
check("live is True after real inference", live_result.get("live") is True,
      live_result.get("text", ""))
check("text non-empty", len(live_result.get("text", "").strip()) > 0)
print(f"  Response: {live_result.get('text', '')[:120]}")

# ── 10. Error handling (no real Ollama call) ──────────────────────────────────
print("\n[10] Error Handling (mocked)")
from unittest.mock import patch
import requests as req

with patch("requests.post", side_effect=req.exceptions.Timeout("slow")):
    with patch("backend.vision_manager.check_vision_status",
               return_value=type("S", (), {"available": True, "model": "moondream:1.8b",
                                           "message": "ready"})() ):
        r = analyze_image(make_png())
check("Timeout returns failure dict", r.get("success") is False)
check("Timeout message mentions timeout", "timeout" in r.get("text", "").lower()
      or "timed out" in r.get("text", "").lower())

with patch("requests.post", side_effect=MemoryError("OOM")):
    with patch("backend.vision_manager.check_vision_status",
               return_value=type("S", (), {"available": True, "model": "moondream:1.8b",
                                           "message": "ready"})() ):
        r2 = analyze_image(make_png())
check("MemoryError returns failure dict", r2.get("success") is False)
check("MemoryError message mentions memory", "memory" in r2.get("text", "").lower())

# ── 11. Frontend source checks ────────────────────────────────────────────────
print("\n[11] Frontend Source Checks")
from backend.configuration import _ROOT
src = (_ROOT / "frontend" / "app.py").read_text(encoding="utf-8")

check("analyze_image imported in app.py", "analyze_image" in src)
check("verify_vision_live imported in app.py", "verify_vision_live" in src)
check("st.image present (image preview)", "st.image" in src)
check("Analyse Image button present", "Analyse Image" in src)
check("LIVE badge gated on verified", "verified" in src and "LIVE" in src)
check("No hardcoded moondream string in non-comment lines",
      all("moondream:1.8b" not in l
          for l in src.splitlines() if not l.strip().startswith("#")))
check("No cloud API imports", not any(
    x in src for x in ("openai", "anthropic", "google.generativeai")))

# ── Summary ───────────────────────────────────────────────────────────────────
print("\n" + "=" * 60)
print(f"Phase 3 Verification: {PASS} PASS  {FAIL} FAIL  {SKIP} SKIP")
print("=" * 60)
sys.exit(0 if FAIL == 0 else 1)
