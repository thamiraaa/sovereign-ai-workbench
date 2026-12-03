"""
SOVEREIGN AI - Phase 1 Backend Architecture Tests
Tests for: configuration, model_registry, utils, updated model_router.
Run: python -m pytest tests/test_phase1_backend.py -v
"""

import sys
import sqlite3
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest


# ══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ══════════════════════════════════════════════════════════════════════════════

class TestConfiguration:
    def setup_method(self):
        from backend.configuration import config
        self.cfg = config

    def test_singleton_is_importable(self):
        from backend.configuration import config, SovereignConfig
        assert isinstance(config, SovereignConfig)

    def test_paths_root_exists(self):
        assert self.cfg.paths.root.exists()

    def test_paths_are_path_objects(self):
        for attr in ("root", "backend", "frontend", "logs", "uploads",
                     "outputs", "knowledge_base", "models", "tools"):
            assert isinstance(getattr(self.cfg.paths, attr), Path)

    def test_audit_db_path_is_under_logs(self):
        assert self.cfg.paths.audit_db.parent == self.cfg.paths.logs

    def test_app_db_path_is_under_logs(self):
        assert self.cfg.paths.app_db.parent == self.cfg.paths.logs

    def test_ollama_base_url(self):
        assert self.cfg.ollama.base_url == "http://localhost:11434"

    def test_ollama_chat_url(self):
        assert self.cfg.ollama.chat_url == "http://localhost:11434/api/chat"

    def test_ollama_tags_url(self):
        assert self.cfg.ollama.tags_url == "http://localhost:11434/api/tags"

    def test_ollama_embed_url(self):
        assert self.cfg.ollama.embed_url == "http://localhost:11434/api/embeddings"

    def test_ollama_timeouts_are_positive(self):
        assert self.cfg.ollama.request_timeout > 0
        assert self.cfg.ollama.health_timeout > 0
        assert self.cfg.ollama.embed_timeout > 0

    def test_models_all_defined(self):
        assert self.cfg.models.reasoning  == "qwen3:4b"
        assert self.cfg.models.coding     == "qwen2.5-coder:3b"
        assert self.cfg.models.general    == "llama3.2:latest"
        assert self.cfg.models.embeddings == "nomic-embed-text:latest"

    def test_models_as_dict(self):
        d = self.cfg.models.as_dict()
        # Core four always present; vision added in Phase 2
        assert {"reasoning", "coding", "general", "embeddings"}.issubset(set(d.keys()))

    def test_models_all_inference(self):
        models = self.cfg.models.all_inference_models()
        assert len(models) == 3
        assert self.cfg.models.embeddings not in models

    def test_models_all_models(self):
        models = self.cfg.models.all_models()
        assert len(models) >= 4
        assert self.cfg.models.embeddings in models

    def test_limits_max_upload(self):
        assert self.cfg.limits.max_upload_bytes == 50 * 1024 * 1024

    def test_limits_chunk_size_positive(self):
        assert self.cfg.limits.chunk_size > 0
        assert self.cfg.limits.chunk_overlap >= 0
        assert self.cfg.limits.chunk_overlap < self.cfg.limits.chunk_size

    def test_app_name_and_version(self):
        assert self.cfg.app.name == "SOVEREIGN"
        assert self.cfg.app.version == "1.0.0"

    def test_ensure_all_creates_dirs(self):
        self.cfg.paths.ensure_all()
        for attr in ("logs", "uploads", "outputs", "knowledge_base", "models", "tools"):
            assert getattr(self.cfg.paths, attr).exists()

    def test_config_is_frozen(self):
        with pytest.raises((AttributeError, TypeError)):
            self.cfg.app = None  # type: ignore[misc]


# ══════════════════════════════════════════════════════════════════════════════
# MODEL REGISTRY
# ══════════════════════════════════════════════════════════════════════════════

class TestModelRegistry:
    def setup_method(self):
        from backend.model_registry import ModelRegistry, _STATIC_REGISTRY
        self.registry = ModelRegistry()
        self.static   = _STATIC_REGISTRY

    def test_registry_has_four_models(self):
        assert len(self.registry.all_models()) == 4

    def test_registry_has_three_inference_models(self):
        assert len(self.registry.all_inference()) == 3

    def test_get_by_name(self):
        r = self.registry.get("qwen3:4b")
        assert r is not None
        assert r.name == "qwen3:4b"
        assert r.task == "reasoning"

    def test_get_missing_returns_none(self):
        assert self.registry.get("nonexistent:model") is None

    def test_for_task_reasoning(self):
        r = self.registry.for_task("reasoning")
        assert r is not None
        assert r.name == "qwen3:4b"

    def test_for_task_coding(self):
        r = self.registry.for_task("coding")
        assert r is not None
        assert r.name == "qwen2.5-coder:3b"

    def test_for_task_general(self):
        r = self.registry.for_task("general")
        assert r is not None
        assert r.name == "llama3.2:latest"

    def test_for_task_embeddings(self):
        r = self.registry.for_task("embeddings")
        assert r is not None
        assert r.is_embedding is True

    def test_for_task_invalid_returns_none(self):
        assert self.registry.for_task("nonexistent") is None  # type: ignore[arg-type]

    def test_check_availability_returns_dict(self):
        result = self.registry.check_availability(timeout=3)
        assert isinstance(result, dict)
        assert len(result) == 4

    def test_check_availability_values_are_bool(self):
        result = self.registry.check_availability(timeout=3)
        for v in result.values():
            assert isinstance(v, bool)

    def test_check_availability_all_models_present(self):
        from backend.configuration import config
        result = self.registry.check_availability(timeout=3)
        # Registry only tracks the 4 static models; vision is not in registry
        for name in [config.models.reasoning, config.models.coding,
                     config.models.general, config.models.embeddings]:
            assert name in result

    def test_select_model_returns_string(self):
        name = self.registry.select_model("general", fallback=False)
        assert isinstance(name, str)
        assert len(name) > 0

    def test_select_model_coding(self):
        name = self.registry.select_model("coding", fallback=False)
        assert name == "qwen2.5-coder:3b"

    def test_summary_is_list_of_dicts(self):
        s = self.registry.summary()
        assert isinstance(s, list)
        assert len(s) == 4
        for item in s:
            assert "name" in item
            assert "task" in item
            assert "size_mb" in item

    def test_qwen3_supports_think(self):
        r = self.registry.get("qwen3:4b")
        assert r.supports_think is True

    def test_embed_model_is_embedding(self):
        r = self.registry.get("nomic-embed-text:latest")
        assert r.is_embedding is True
        assert r.supports_tools is False

    def test_inference_models_support_tools(self):
        for r in self.registry.all_inference():
            assert r.supports_tools is True

    def test_static_registry_no_duplicates(self):
        names = [r.name for r in self.static]
        assert len(names) == len(set(names))


# ══════════════════════════════════════════════════════════════════════════════
# UTILS
# ══════════════════════════════════════════════════════════════════════════════

class TestUtils:
    def test_get_logger_returns_logger(self):
        import logging
        from backend.utils import get_logger
        logger = get_logger("test.sovereign")
        assert isinstance(logger, logging.Logger)

    def test_get_logger_idempotent(self):
        from backend.utils import get_logger
        l1 = get_logger("test.idempotent")
        l2 = get_logger("test.idempotent")
        assert l1 is l2

    def test_get_logger_creates_log_file(self):
        from backend.utils import get_logger
        from backend.configuration import config
        get_logger("test.file_creation")
        assert (config.paths.logs / "sovereign.log").exists()

    def test_safe_json_loads_valid(self):
        from backend.utils import safe_json_loads
        assert safe_json_loads('{"a": 1}') == {"a": 1}

    def test_safe_json_loads_invalid(self):
        from backend.utils import safe_json_loads
        assert safe_json_loads("not json", default=None) is None

    def test_safe_json_loads_default(self):
        from backend.utils import safe_json_loads
        assert safe_json_loads("bad", default=42) == 42

    def test_safe_json_dumps_valid(self):
        from backend.utils import safe_json_dumps
        result = safe_json_dumps({"key": "value"})
        assert '"key"' in result

    def test_safe_json_dumps_invalid(self):
        from backend.utils import safe_json_dumps
        result = safe_json_dumps(object(), default="fallback")
        assert result == "fallback"

    def test_chunk_text_basic(self):
        from backend.utils import chunk_text
        text = " ".join(["word"] * 1200)
        chunks = chunk_text(text, chunk_size=500, overlap=50)
        assert len(chunks) > 1
        for c in chunks:
            assert len(c.split()) <= 500

    def test_chunk_text_empty(self):
        from backend.utils import chunk_text
        assert chunk_text("") == []
        assert chunk_text("   ") == []

    def test_chunk_text_short(self):
        from backend.utils import chunk_text
        chunks = chunk_text("hello world", chunk_size=500, overlap=50)
        assert len(chunks) == 1
        assert chunks[0] == "hello world"

    def test_chunk_text_uses_config_defaults(self):
        from backend.utils import chunk_text
        from backend.configuration import config
        text = " ".join(["word"] * (config.limits.chunk_size * 3))
        chunks = chunk_text(text)
        assert len(chunks) > 1

    def test_safe_write_and_read(self, tmp_path):
        from backend.utils import safe_write, safe_read
        p = tmp_path / "test.txt"
        assert safe_write(p, "SOVEREIGN test") is True
        assert safe_read(p) == "SOVEREIGN test"

    def test_safe_read_missing_file(self, tmp_path):
        from backend.utils import safe_read
        assert safe_read(tmp_path / "missing.txt") is None

    def test_ensure_dirs(self):
        from backend.utils import ensure_dirs
        from backend.configuration import config
        ensure_dirs()
        assert config.paths.logs.exists()
        assert config.paths.uploads.exists()

    def test_with_retry_succeeds_first_try(self):
        from backend.utils import with_retry
        calls = []

        @with_retry(max_attempts=3, delay=0)
        def fn():
            calls.append(1)
            return "ok"

        assert fn() == "ok"
        assert len(calls) == 1

    def test_with_retry_retries_on_failure(self):
        from backend.utils import with_retry
        calls = []

        @with_retry(max_attempts=3, delay=0, exceptions=(ValueError,))
        def fn():
            calls.append(1)
            if len(calls) < 3:
                raise ValueError("fail")
            return "ok"

        assert fn() == "ok"
        assert len(calls) == 3

    def test_with_retry_raises_after_max(self):
        from backend.utils import with_retry

        @with_retry(max_attempts=2, delay=0, exceptions=(RuntimeError,))
        def fn():
            raise RuntimeError("always fails")

        with pytest.raises(RuntimeError):
            fn()


# ══════════════════════════════════════════════════════════════════════════════
# APP DB (SQLite metadata)
# ══════════════════════════════════════════════════════════════════════════════

class TestAppDatabase:
    def test_init_app_db_creates_tables(self):
        from backend.utils import init_app_db, get_app_db_conn
        init_app_db()
        with get_app_db_conn() as conn:
            tables = {
                row[0] for row in
                conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
        assert "sessions" in tables
        assert "settings" in tables

    def test_settings_table_insert_and_read(self):
        from backend.utils import init_app_db, get_app_db_conn
        from datetime import datetime, timezone
        init_app_db()
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with get_app_db_conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES (?,?,?)",
                ("test_key", "test_value", ts),
            )
            conn.commit()
            row = conn.execute(
                "SELECT value FROM settings WHERE key=?", ("test_key",)
            ).fetchone()
        assert row is not None
        assert row[0] == "test_value"

    def test_sessions_table_insert(self):
        from backend.utils import init_app_db, get_app_db_conn
        from datetime import datetime, timezone
        init_app_db()
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with get_app_db_conn() as conn:
            conn.execute(
                "INSERT INTO sessions (started_at) VALUES (?)", (ts,)
            )
            conn.commit()
            count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        assert count >= 1


# ══════════════════════════════════════════════════════════════════════════════
# UPDATED MODEL ROUTER (backward compatibility)
# ══════════════════════════════════════════════════════════════════════════════

class TestUpdatedModelRouter:
    def test_models_dict_backward_compat(self):
        from backend.model_router import MODELS
        assert {"reasoning", "coding", "general", "embeddings"}.issubset(set(MODELS.keys()))

    def test_embed_model_backward_compat(self):
        from backend.model_router import EMBED_MODEL
        assert EMBED_MODEL == "nomic-embed-text:latest"

    def test_ollama_base_backward_compat(self):
        from backend.model_router import OLLAMA_BASE
        assert OLLAMA_BASE == "http://localhost:11434"

    def test_detect_task_type_coding(self):
        from backend.model_router import detect_task_type
        assert detect_task_type("write a python function") == "coding"

    def test_detect_task_type_reasoning(self):
        from backend.model_router import detect_task_type
        assert detect_task_type("analyse this report") == "reasoning"

    def test_detect_task_type_general(self):
        from backend.model_router import detect_task_type
        assert detect_task_type("hello world") == "general"

    def test_detect_task_type_case_insensitive(self):
        from backend.model_router import detect_task_type
        assert detect_task_type("DEBUG this CODE") == "coding"

    def test_check_model_availability_returns_dict(self):
        from backend.model_router import check_model_availability
        result = check_model_availability(timeout=3)
        assert isinstance(result, dict)

    def test_check_model_availability_all_models(self):
        from backend.model_router import check_model_availability, MODELS, EMBED_MODEL
        result = check_model_availability(timeout=3)
        core = [MODELS[k] for k in ("reasoning", "coding", "general")] + [EMBED_MODEL]
        for name in core:
            assert name in result

    def test_generate_response_offline_returns_error_string(self):
        """When Ollama is unreachable, generate_response must return a string, not raise."""
        from backend.model_router import generate_response
        from unittest.mock import patch
        import requests as req
        with patch("requests.post", side_effect=req.exceptions.ConnectionError("offline")):
            result = generate_response("test prompt")
        assert isinstance(result, str)
        assert "SOVEREIGN ERROR" in result or "Ollama" in result

    def test_generate_response_timeout_returns_error_string(self):
        from backend.model_router import generate_response
        from unittest.mock import patch
        import requests as req
        with patch("requests.post", side_effect=req.exceptions.Timeout("timed out")):
            result = generate_response("test prompt")
        assert isinstance(result, str)
        assert "SOVEREIGN ERROR" in result or "timed out" in result.lower()


# ══════════════════════════════════════════════════════════════════════════════
# AUDIT LOGGER (uses config path now)
# ══════════════════════════════════════════════════════════════════════════════

class TestAuditLoggerWithConfig:
    def test_db_path_matches_config(self):
        from backend.audit_logger import DB_PATH
        from backend.configuration import config
        assert DB_PATH == config.paths.audit_db

    def test_log_and_retrieve_still_works(self):
        from backend.audit_logger import log_event, get_recent_events
        log_event("test", "phase1_backend_test", {"phase": 1})
        events = get_recent_events(limit=10)
        assert any(e["action"] == "phase1_backend_test" for e in events)
