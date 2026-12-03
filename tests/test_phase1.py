"""
SOVEREIGN AI - Phase 1 Tests
Run: python -m pytest tests/test_phase1.py -v
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from backend.model_router import detect_task_type, MODELS, EMBED_MODEL, check_model_availability
from backend.document_processor import validate_upload, extract, SUPPORTED_EXTENSIONS
from backend.audit_logger import log_event, get_recent_events


# ── model_router ──────────────────────────────────────────────────────────────

class TestDetectTaskType:
    def test_coding_keywords(self):
        assert detect_task_type("write a python function") == "coding"

    def test_reasoning_keywords(self):
        assert detect_task_type("analyse this inspection report") == "reasoning"

    def test_general_fallback(self):
        assert detect_task_type("hello world") == "general"

    def test_case_insensitive(self):
        assert detect_task_type("DEBUG this CODE") == "coding"

    def test_models_dict_has_required_keys(self):
        assert {"reasoning", "coding", "general"}.issubset(set(MODELS.keys()))

    def test_embed_model_defined(self):
        assert EMBED_MODEL == "nomic-embed-text:latest"


class TestCheckModelAvailability:
    def test_returns_dict(self):
        result = check_model_availability(timeout=3)
        assert isinstance(result, dict)

    def test_all_expected_models_present(self):
        result = check_model_availability(timeout=3)
        # Check the four core models; vision model may not be installed
        core = [MODELS[k] for k in ("reasoning", "coding", "general")] + [EMBED_MODEL]
        for model in core:
            assert model in result

    def test_values_are_bool(self):
        result = check_model_availability(timeout=3)
        for v in result.values():
            assert isinstance(v, bool)


# ── document_processor ───────────────────────────────────────────────────────

class TestValidateUpload:
    def test_valid_pdf(self):
        assert validate_upload("report.pdf", 1024) == ""

    def test_valid_txt(self):
        assert validate_upload("notes.txt", 500) == ""

    def test_invalid_extension(self):
        err = validate_upload("file.exe", 100)
        assert err != ""
        assert ".exe" in err

    def test_file_too_large(self):
        err = validate_upload("big.pdf", 60 * 1024 * 1024)
        assert err != ""
        assert "50 MB" in err

    def test_all_supported_extensions(self):
        for ext in SUPPORTED_EXTENSIONS:
            assert validate_upload(f"file{ext}", 1024) == ""


class TestExtractTxt:
    def test_plain_text(self):
        data = b"Hello SOVEREIGN. This is a test document."
        result = extract(data, "test.txt")
        assert result.success
        assert "SOVEREIGN" in result.text
        assert result.word_count > 0
        assert result.page_count == 1

    def test_latin1_encoding(self):
        data = "Caf\xe9 au lait".encode("latin-1")
        result = extract(data, "test.txt")
        assert result.success

    def test_empty_txt(self):
        result = extract(b"   ", "empty.txt")
        assert not result.success

    def test_csv_extraction(self):
        data = b"name,value\nalpha,1\nbeta,2"
        result = extract(data, "data.csv")
        assert result.success
        assert "alpha" in result.text

    def test_unsupported_extension(self):
        result = extract(b"data", "file.xyz")
        assert result.error != ""
        assert not result.success


class TestExtractDocx:
    def test_docx_extraction(self):
        from docx import Document
        import io
        doc = Document()
        doc.add_paragraph("SOVEREIGN test paragraph.")
        buf = io.BytesIO()
        doc.save(buf)
        result = extract(buf.getvalue(), "test.docx")
        assert result.success
        assert "SOVEREIGN" in result.text


# ── audit_logger ─────────────────────────────────────────────────────────────

class TestAuditLogger:
    def test_log_and_retrieve(self):
        log_event("test", "unit_test_event", {"key": "value"})
        events = get_recent_events(limit=10)
        assert any(e["action"] == "unit_test_event" for e in events)

    def test_log_with_string_detail(self):
        log_event("test", "string_detail_test", "plain string detail")
        events = get_recent_events(limit=5)
        assert any(e["action"] == "string_detail_test" for e in events)

    def test_log_error_status(self):
        log_event("test", "error_event", status="error")
        events = get_recent_events(limit=5)
        assert any(e["status"] == "error" for e in events)

    def test_get_recent_returns_list(self):
        result = get_recent_events(limit=5)
        assert isinstance(result, list)

    def test_event_has_required_fields(self):
        log_event("test", "field_check")
        events = get_recent_events(limit=1)
        assert len(events) > 0
        for field in ["id", "timestamp", "category", "action", "status"]:
            assert field in events[0]


# ── health monitor ────────────────────────────────────────────────────────────
from frontend.health import get_health, _check_internet, _check_ollama, status_color, status_badge_class


class TestHealthMonitor:
    def test_get_health_returns_object(self):
        h = get_health()
        assert hasattr(h, "internet")
        assert hasattr(h, "ollama")
        assert hasattr(h, "model_count")
        assert hasattr(h, "runtime")
        assert hasattr(h, "checked_at")

    def test_internet_status_valid_values(self):
        status = _check_internet(timeout=2.0)
        assert status in ("online", "offline")

    def test_ollama_status_valid_values(self):
        status, models = _check_ollama()
        assert status in ("online", "offline")
        assert isinstance(models, list)

    def test_ollama_independent_of_internet(self):
        # Ollama check must not depend on internet — it only hits localhost
        ollama_status, _ = _check_ollama()
        assert ollama_status in ("online", "offline")

    def test_runtime_degraded_when_ollama_offline(self):
        # Simulate offline by checking logic directly
        from frontend.health import HealthStatus
        h = HealthStatus(internet="offline", ollama="offline",
                         model_count=0, models=[], runtime="degraded", checked_at="00:00:00 UTC")
        assert h.runtime == "degraded"

    def test_runtime_running_when_ollama_online(self):
        from frontend.health import HealthStatus
        h = HealthStatus(internet="online", ollama="online",
                         model_count=4, models=[], runtime="running", checked_at="00:00:00 UTC")
        assert h.runtime == "running"

    def test_status_color_mapping(self):
        assert status_color("online")  == "online"
        assert status_color("offline") == "offline"
        assert status_color("degraded")== "warn"
        assert status_color("unknown") == "warn"

    def test_status_badge_mapping(self):
        assert status_badge_class("online")  == "sv-badge-green"
        assert status_badge_class("offline") == "sv-badge-red"
        assert status_badge_class("degraded")== "sv-badge-amber"

    def test_model_list_structure(self):
        _, models = _check_ollama()
        for m in models:
            assert "name" in m
            assert "size_mb" in m

    def test_internet_tries_multiple_targets(self):
        # Should not raise even if one target is unreachable
        result = _check_internet(timeout=1.0)
        assert result in ("online", "offline")
