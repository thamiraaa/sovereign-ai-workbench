"""
SOVEREIGN AI - Phase 3 Tests: Vision Intelligence
Run: python -m pytest tests/test_phase3.py -v
All Ollama calls are mocked. No real inference required for automated tests.
"""

import sys
import io
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from PIL import Image


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_png(width=64, height=64, color=(30, 80, 160)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=color).save(buf, format="PNG")
    return buf.getvalue()


def _make_jpg(width=64, height=64, color=(200, 100, 50)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=color).save(buf, format="JPEG")
    return buf.getvalue()


def _mock_tags_response(models: list[str]) -> MagicMock:
    resp = MagicMock()
    resp.json.return_value = {"models": [{"name": m} for m in models]}
    resp.raise_for_status.return_value = None
    return resp


def _mock_chat_response(text: str) -> MagicMock:
    resp = MagicMock()
    resp.json.return_value = {"message": {"content": text}}
    resp.raise_for_status.return_value = None
    return resp


# ══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION — vision section
# ══════════════════════════════════════════════════════════════════════════════

class TestVisionConfig:
    def setup_method(self):
        from backend.configuration import config
        self.cfg = config

    def test_vision_model_is_moondream(self):
        assert self.cfg.vision.model == "moondream:1.8b"

    def test_vision_prompt_default_set(self):
        assert len(self.cfg.vision.prompt_default) > 0

    def test_vision_timeout_positive(self):
        assert self.cfg.vision.vision_timeout > 0

    def test_vision_timeout_field_exists(self):
        assert hasattr(self.cfg.vision, "vision_timeout")

    def test_vision_model_matches_vision_manager(self):
        from backend.vision_manager import VISION_MODEL
        assert VISION_MODEL == self.cfg.vision.model


# ══════════════════════════════════════════════════════════════════════════════
# IMAGE ENCODING
# ══════════════════════════════════════════════════════════════════════════════

class TestImageEncoding:
    def test_encode_valid_png(self):
        from backend.vision_manager import _encode_image
        b64 = _encode_image(_make_png())
        assert isinstance(b64, str)
        assert len(b64) > 0

    def test_encode_valid_jpg(self):
        from backend.vision_manager import _encode_image
        b64 = _encode_image(_make_jpg())
        assert isinstance(b64, str)
        assert len(b64) > 0

    def test_encode_empty_bytes_raises(self):
        from backend.vision_manager import _encode_image
        with pytest.raises(ValueError, match="empty"):
            _encode_image(b"")

    def test_encode_invalid_bytes_raises(self):
        from backend.vision_manager import _encode_image
        with pytest.raises(ValueError, match="Invalid image"):
            _encode_image(b"this is not an image at all")

    def test_encode_output_is_valid_base64(self):
        import base64
        from backend.vision_manager import _encode_image
        b64 = _encode_image(_make_png())
        # Should decode without error
        decoded = base64.b64decode(b64)
        assert len(decoded) > 0

    def test_encode_large_image(self):
        from backend.vision_manager import _encode_image
        b64 = _encode_image(_make_png(width=512, height=512))
        assert isinstance(b64, str)
        assert len(b64) > 1000


# ══════════════════════════════════════════════════════════════════════════════
# VISION MODEL AVAILABILITY
# ══════════════════════════════════════════════════════════════════════════════

class TestVisionModelAvailability:
    def test_returns_visionstatus(self):
        from backend.vision_manager import check_vision_status, VisionStatus
        with patch("requests.get", return_value=_mock_tags_response(["moondream:1.8b"])):
            s = check_vision_status()
        assert isinstance(s, VisionStatus)

    def test_available_true_when_installed(self):
        from backend.vision_manager import check_vision_status
        with patch("requests.get", return_value=_mock_tags_response(["moondream:1.8b"])):
            s = check_vision_status()
        assert s.available is True
        assert s.model == "moondream:1.8b"

    def test_available_false_when_not_installed(self):
        from backend.vision_manager import check_vision_status
        with patch("requests.get", return_value=_mock_tags_response(["llama3.2:latest"])):
            s = check_vision_status()
        assert s.available is False
        assert "ollama pull" in s.pull_cmd

    def test_available_false_when_ollama_offline(self):
        import requests as req
        from backend.vision_manager import check_vision_status
        with patch("requests.get", side_effect=req.exceptions.ConnectionError("offline")):
            s = check_vision_status()
        assert s.available is False
        assert "unreachable" in s.message.lower() or "ollama" in s.message.lower()

    def test_pull_cmd_contains_model_name(self):
        import requests as req
        from backend.vision_manager import check_vision_status
        with patch("requests.get", return_value=_mock_tags_response([])):
            s = check_vision_status()
        assert "moondream:1.8b" in s.pull_cmd

    def test_available_false_never_raises(self):
        import requests as req
        from backend.vision_manager import check_vision_status
        with patch("requests.get", side_effect=Exception("unexpected")):
            # Should not raise — returns VisionStatus with available=False
            try:
                s = check_vision_status()
                assert s.available is False
            except Exception:
                pytest.fail("check_vision_status raised an exception")


# ══════════════════════════════════════════════════════════════════════════════
# VALID IMAGE ANALYSIS
# ══════════════════════════════════════════════════════════════════════════════

class TestValidImageAnalysis:
    def _patch_available(self):
        return patch("backend.vision_manager.check_vision_status",
                     return_value=MagicMock(available=True, model="moondream:1.8b",
                                            message="ready"))

    def test_analyze_returns_dict(self):
        from backend.vision_manager import analyze_image
        with self._patch_available():
            with patch("requests.post", return_value=_mock_chat_response("A blue square.")):
                result = analyze_image(_make_png())
        assert isinstance(result, dict)

    def test_analyze_success_true_on_valid_response(self):
        from backend.vision_manager import analyze_image
        with self._patch_available():
            with patch("requests.post", return_value=_mock_chat_response("A blue square.")):
                result = analyze_image(_make_png())
        assert result["success"] is True
        assert result["verified"] is True

    def test_analyze_text_contains_response(self):
        from backend.vision_manager import analyze_image
        with self._patch_available():
            with patch("requests.post", return_value=_mock_chat_response("A blue square.")):
                result = analyze_image(_make_png())
        assert result["text"] == "A blue square."

    def test_analyze_model_name_in_result(self):
        from backend.vision_manager import analyze_image
        with self._patch_available():
            with patch("requests.post", return_value=_mock_chat_response("Something.")):
                result = analyze_image(_make_png())
        assert result["model"] == "moondream:1.8b"

    def test_analyze_custom_prompt_sent(self):
        from backend.vision_manager import analyze_image
        captured = {}

        def fake_post(url, json=None, timeout=None):
            captured["payload"] = json
            return _mock_chat_response("Red objects visible.")

        with self._patch_available():
            with patch("requests.post", side_effect=fake_post):
                analyze_image(_make_png(), prompt="What colour is this?")

        msg = captured["payload"]["messages"][0]
        assert msg["content"] == "What colour is this?"
        assert len(msg["images"]) == 1

    def test_analyze_default_prompt_used_when_none(self):
        from backend.vision_manager import analyze_image
        from backend.configuration import config
        captured = {}

        def fake_post(url, json=None, timeout=None):
            captured["payload"] = json
            return _mock_chat_response("Described.")

        with self._patch_available():
            with patch("requests.post", side_effect=fake_post):
                analyze_image(_make_png(), prompt=None)

        msg = captured["payload"]["messages"][0]
        assert msg["content"] == config.vision.prompt_default

    def test_analyze_jpg_image(self):
        from backend.vision_manager import analyze_image
        with self._patch_available():
            with patch("requests.post", return_value=_mock_chat_response("A warm image.")):
                result = analyze_image(_make_jpg())
        assert result["success"] is True

    def test_analyze_stream_false_in_payload(self):
        from backend.vision_manager import analyze_image
        captured = {}

        def fake_post(url, json=None, timeout=None):
            captured["payload"] = json
            return _mock_chat_response("ok")

        with self._patch_available():
            with patch("requests.post", side_effect=fake_post):
                analyze_image(_make_png())

        assert captured["payload"]["stream"] is False


# ══════════════════════════════════════════════════════════════════════════════
# INVALID IMAGE HANDLING
# ══════════════════════════════════════════════════════════════════════════════

class TestInvalidImageHandling:
    def _patch_available(self):
        return patch("backend.vision_manager.check_vision_status",
                     return_value=MagicMock(available=True, model="moondream:1.8b",
                                            message="ready"))

    def test_empty_bytes_returns_failure(self):
        from backend.vision_manager import analyze_image
        with self._patch_available():
            result = analyze_image(b"")
        assert result["success"] is False
        assert result["verified"] is False

    def test_invalid_bytes_returns_failure(self):
        from backend.vision_manager import analyze_image
        with self._patch_available():
            result = analyze_image(b"not an image")
        assert result["success"] is False
        assert result["verified"] is False

    def test_invalid_bytes_error_message_informative(self):
        from backend.vision_manager import analyze_image
        with self._patch_available():
            result = analyze_image(b"garbage data xyz")
        assert isinstance(result["text"], str)
        assert len(result["text"]) > 0

    def test_invalid_image_never_raises(self):
        from backend.vision_manager import analyze_image
        with self._patch_available():
            try:
                result = analyze_image(b"\x00\x01\x02\x03")
                assert isinstance(result, dict)
            except Exception:
                pytest.fail("analyze_image raised on invalid bytes")


# ══════════════════════════════════════════════════════════════════════════════
# MODEL UNAVAILABLE
# ══════════════════════════════════════════════════════════════════════════════

class TestModelUnavailable:
    def test_analyze_returns_failure_when_not_installed(self):
        from backend.vision_manager import analyze_image
        with patch("requests.get", return_value=_mock_tags_response([])):
            result = analyze_image(_make_png())
        assert result["success"] is False
        assert result["verified"] is False

    def test_analyze_message_mentions_model(self):
        from backend.vision_manager import analyze_image
        with patch("requests.get", return_value=_mock_tags_response([])):
            result = analyze_image(_make_png())
        assert "moondream" in result["text"].lower() or "not installed" in result["text"].lower()

    def test_analyze_never_raises_when_unavailable(self):
        from backend.vision_manager import analyze_image
        import requests as req
        with patch("requests.get", side_effect=req.exceptions.ConnectionError("down")):
            try:
                result = analyze_image(_make_png())
                assert result["success"] is False
            except Exception:
                pytest.fail("analyze_image raised when model unavailable")


# ══════════════════════════════════════════════════════════════════════════════
# TIMEOUT HANDLING
# ══════════════════════════════════════════════════════════════════════════════

class TestTimeoutHandling:
    def _patch_available(self):
        return patch("backend.vision_manager.check_vision_status",
                     return_value=MagicMock(available=True, model="moondream:1.8b",
                                            message="ready"))

    def test_timeout_returns_failure_dict(self):
        import requests as req
        from backend.vision_manager import analyze_image
        with self._patch_available():
            with patch("requests.post", side_effect=req.exceptions.Timeout("timed out")):
                result = analyze_image(_make_png())
        assert result["success"] is False
        assert result["verified"] is False

    def test_timeout_message_mentions_timeout(self):
        import requests as req
        from backend.vision_manager import analyze_image
        with self._patch_available():
            with patch("requests.post", side_effect=req.exceptions.Timeout("timed out")):
                result = analyze_image(_make_png())
        assert "timeout" in result["text"].lower() or "timed out" in result["text"].lower()

    def test_timeout_never_raises(self):
        import requests as req
        from backend.vision_manager import analyze_image
        with self._patch_available():
            with patch("requests.post", side_effect=req.exceptions.Timeout("timed out")):
                try:
                    result = analyze_image(_make_png())
                    assert isinstance(result, dict)
                except Exception:
                    pytest.fail("analyze_image raised on timeout")


# ══════════════════════════════════════════════════════════════════════════════
# API ERROR HANDLING
# ══════════════════════════════════════════════════════════════════════════════

class TestAPIErrorHandling:
    def _patch_available(self):
        return patch("backend.vision_manager.check_vision_status",
                     return_value=MagicMock(available=True, model="moondream:1.8b",
                                            message="ready"))

    def test_connection_error_returns_failure(self):
        import requests as req
        from backend.vision_manager import analyze_image
        with self._patch_available():
            with patch("requests.post", side_effect=req.exceptions.ConnectionError("refused")):
                result = analyze_image(_make_png())
        assert result["success"] is False
        assert "ollama" in result["text"].lower()

    def test_http_500_returns_failure(self):
        import requests as req
        from backend.vision_manager import analyze_image
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        http_err = req.exceptions.HTTPError(response=mock_resp)
        with self._patch_available():
            with patch("requests.post", side_effect=http_err):
                result = analyze_image(_make_png())
        assert result["success"] is False
        assert result["verified"] is False

    def test_http_500_message_mentions_memory_or_error(self):
        import requests as req
        from backend.vision_manager import analyze_image
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        http_err = req.exceptions.HTTPError(response=mock_resp)
        with self._patch_available():
            with patch("requests.post", side_effect=http_err):
                result = analyze_image(_make_png())
        text_lower = result["text"].lower()
        assert "500" in text_lower or "memory" in text_lower or "error" in text_lower

    def test_malformed_response_returns_failure(self):
        from backend.vision_manager import analyze_image
        bad_resp = MagicMock()
        bad_resp.json.return_value = {"unexpected": "format"}
        bad_resp.raise_for_status.return_value = None
        with self._patch_available():
            with patch("requests.post", return_value=bad_resp):
                result = analyze_image(_make_png())
        assert result["success"] is False
        assert result["verified"] is False

    def test_memory_error_returns_failure(self):
        from backend.vision_manager import analyze_image
        with self._patch_available():
            with patch("requests.post", side_effect=MemoryError("OOM")):
                result = analyze_image(_make_png())
        assert result["success"] is False
        assert "memory" in result["text"].lower()

    def test_api_errors_never_raise(self):
        import requests as req
        from backend.vision_manager import analyze_image
        errors = [
            req.exceptions.ConnectionError("down"),
            req.exceptions.Timeout("slow"),
            MemoryError("OOM"),
        ]
        with self._patch_available():
            for err in errors:
                with patch("requests.post", side_effect=err):
                    try:
                        result = analyze_image(_make_png())
                        assert isinstance(result, dict)
                    except Exception:
                        pytest.fail(f"analyze_image raised on {type(err).__name__}")


# ══════════════════════════════════════════════════════════════════════════════
# VERIFY_VISION_LIVE
# ══════════════════════════════════════════════════════════════════════════════

class TestVerifyVisionLive:
    def test_returns_dict_with_live_key(self):
        from backend.vision_manager import verify_vision_live
        with patch("backend.vision_manager.analyze_image",
                   return_value={"success": True, "verified": True,
                                 "text": "A blue image.", "model": "moondream:1.8b"}):
            result = verify_vision_live()
        assert "live" in result
        assert "text" in result
        assert "model" in result

    def test_live_true_on_successful_inference(self):
        from backend.vision_manager import verify_vision_live
        with patch("backend.vision_manager.analyze_image",
                   return_value={"success": True, "verified": True,
                                 "text": "A blue image.", "model": "moondream:1.8b"}):
            result = verify_vision_live()
        assert result["live"] is True

    def test_live_false_when_inference_fails(self):
        from backend.vision_manager import verify_vision_live
        with patch("backend.vision_manager.analyze_image",
                   return_value={"success": False, "verified": False,
                                 "text": "Ollama offline.", "model": "moondream:1.8b"}):
            result = verify_vision_live()
        assert result["live"] is False

    def test_live_false_when_empty_response(self):
        from backend.vision_manager import verify_vision_live
        with patch("backend.vision_manager.analyze_image",
                   return_value={"success": True, "verified": True,
                                 "text": "   ", "model": "moondream:1.8b"}):
            result = verify_vision_live()
        assert result["live"] is False

    def test_never_raises(self):
        from backend.vision_manager import verify_vision_live
        with patch("backend.vision_manager.analyze_image", side_effect=Exception("boom")):
            try:
                result = verify_vision_live()
                assert result["live"] is False
            except Exception:
                pytest.fail("verify_vision_live raised an exception")


# ══════════════════════════════════════════════════════════════════════════════
# FRONTEND INTEGRATION
# ══════════════════════════════════════════════════════════════════════════════

class TestFrontendVisionIntegration:
    def _src(self):
        from backend.configuration import _ROOT
        return (_ROOT / "frontend" / "app.py").read_text(encoding="utf-8")

    def test_imports_analyze_image(self):
        assert "analyze_image" in self._src()

    def test_imports_verify_vision_live(self):
        assert "verify_vision_live" in self._src()

    def test_no_hardcoded_vision_model_name(self):
        src = self._src()
        # Model name must come from config/vision_status, not hardcoded string literals
        # The only acceptable occurrence is inside a comment or the import line
        lines = [l for l in src.splitlines()
                 if "moondream:1.8b" in l and not l.strip().startswith("#")]
        assert len(lines) == 0, f"Hardcoded model name found: {lines}"

    def test_vision_status_banner_present(self):
        assert "vision_status" in self._src()

    def test_image_preview_present(self):
        assert "st.image" in self._src()

    def test_analyse_button_present(self):
        assert "Analyse Image" in self._src()

    def test_live_badge_gated_on_verified(self):
        src = self._src()
        assert "verified" in src
        assert "LIVE" in src

    def test_vision_prompt_presets_present(self):
        src = self._src()
        assert "Describe this image" in src
        assert "visible objects" in src.lower() or "Identify" in src

    def test_no_cloud_api_imports(self):
        src = self._src()
        for forbidden in ("openai", "anthropic", "google.generativeai", "boto3.client(\"bedrock"):
            assert forbidden not in src

    def test_uses_config_for_urls(self):
        src = self._src()
        assert "config.ollama.chat_url" in src
        assert 'http://localhost:11434"' not in src

    def test_vision_analysis_logs_event(self):
        src = self._src()
        assert "vision_analysis" in src

    def test_error_message_shown_on_failure(self):
        src = self._src()
        assert "st.error" in src
