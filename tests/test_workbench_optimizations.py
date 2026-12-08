"""
Tests for SOVEREIGN AI Workbench performance optimizations:
1. Attachment extraction & chunking cache + fast top-K BM25 retrieval
2. Model registry TTL cache, fast rule routing, and streaming Ollama inference
3. RAG query retrieval cache, cache invalidation, bounded context, and streaming
4. Frontend syntax & streaming wiring checks
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class TestAttachmentCacheAndRetriever:
    def setup_method(self):
        from backend.attachment_context import clear_attachment_cache
        clear_attachment_cache()

    def test_extracts_once_and_caches_by_hash(self, monkeypatch):
        import backend.attachment_context as ac

        calls = {"count": 0}
        real_extract = ac.extract

        def counted_extract(data: bytes, filename: str):
            calls["count"] += 1
            return real_extract(data, filename)

        monkeypatch.setattr(ac, "extract", counted_extract)

        # Build ~12,700 word multi-page text simulating PDF-in-Manufacturing.pdf
        pages = []
        for p in range(1, 26):
            body = ("manufacturing turbine compressor maintenance schedule " * 100).strip()
            if p == 24:
                body += " Special safety torque limit for valve XV-909 is 145 Nm."
            pages.append(f"[Page {p}]\n{body}")
        payload = "\n\n".join(pages).encode("utf-8")

        att1, hit1 = ac.get_or_extract_attachment(payload, "PDF-in-Manufacturing.txt")
        assert att1.success is True
        assert hit1 is False
        assert calls["count"] == 1
        assert att1.word_count > 12_000
        assert len(att1.chunks) >= 25

        # Second call with same content must hit cache without calling extract()
        att2, hit2 = ac.get_or_extract_attachment(payload, "PDF-in-Manufacturing.txt")
        assert hit2 is True
        assert calls["count"] == 1
        assert att2 is att1

    def test_top_k_retriever_finds_late_page_fact_and_bounds_size(self):
        from backend.attachment_context import (
            clear_attachment_cache,
            get_or_extract_attachment,
            retrieve_relevant_chunks,
        )

        clear_attachment_cache()
        pages = []
        for p in range(1, 26):
            body = ("general plant operations and production workflow " * 80).strip()
            if p == 23:
                body += " Critical finding: Valve XV-909 flange requires 145 Nm bolt torque."
            pages.append(f"[Page {p}]\n{body}")
        raw = "\n\n".join(pages).encode("utf-8")

        att, _ = get_or_extract_attachment(raw, "manufacturing.txt")
        selected = retrieve_relevant_chunks(
            att.chunks,
            "What is the bolt torque for valve XV-909?",
            top_k=3,
            max_chars=3600,
        )
        assert 1 <= len(selected) <= 3
        combined = "\n".join(selected)
        assert len(combined) <= 3600
        assert "145 Nm" in combined
        assert "[Page 23]" in combined

    def test_broad_summary_query_returns_representative_chunks(self):
        from backend.attachment_context import retrieve_relevant_chunks

        chunks = [f"[Page {i}]\nContent block {i} " + ("word " * 80) for i in range(1, 21)]
        selected = retrieve_relevant_chunks(chunks, "Please summarize this document", top_k=4, max_chars=3600)
        assert len(selected) >= 2
        assert "[Page 1]" in selected[0]
        assert sum(len(s) for s in selected) <= 3600

    def test_bounded_history_caps_turns_and_chars(self):
        from backend.attachment_context import build_bounded_history

        msgs = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"Turn {i} " + ("x" * 400)} for i in range(10)]
        bounded = build_bounded_history(msgs, max_messages=4, max_chars=1200)
        assert len(bounded) <= 4
        assert sum(len(m["content"]) for m in bounded) <= 1200


class TestRouterStreamingAndCaching:
    def setup_method(self):
        from backend.model_registry import clear_model_cache
        clear_model_cache()

    def test_detect_task_type_fast_and_word_boundary(self):
        from backend.model_router import detect_task_type

        assert detect_task_type("write a python function") == "coding"
        assert detect_task_type("DEBUG this CODE") == "coding"
        assert detect_task_type("analyse this inspection report") == "reasoning"
        assert detect_task_type("decode the status message") == "general"
        assert detect_task_type("hello world") == "general"

    def test_tags_cache_avoids_duplicate_http_calls(self):
        from backend.model_registry import _fetch_installed_names, clear_model_cache

        clear_model_cache()
        fake_resp = MagicMock()
        fake_resp.json.return_value = {
            "models": [{"name": "llama3.2:latest"}, {"name": "qwen3:4b"}]
        }
        fake_resp.raise_for_status.return_value = None

        with patch("requests.get", return_value=fake_resp) as mock_get:
            n1 = _fetch_installed_names(timeout=3)
            n2 = _fetch_installed_names(timeout=3)
            assert n1 == {"llama3.2:latest", "qwen3:4b"}
            assert n2 == n1
            assert mock_get.call_count == 1

    def test_stream_with_metadata_streams_and_strips_think_tags(self):
        from backend.model_registry import clear_model_cache
        from backend.model_router import stream_with_metadata

        clear_model_cache()
        tags_resp = MagicMock()
        tags_resp.json.return_value = {
            "models": [
                {"name": "qwen3:4b"},
                {"name": "llama3.2:latest"},
            ]
        }
        tags_resp.raise_for_status.return_value = None

        ndjson_lines = [
            json.dumps({"message": {"role": "assistant", "content": "<think>internal"}, "done": False}),
            json.dumps({"message": {"role": "assistant", "content": " thought</think>\nHello "}, "done": False}),
            json.dumps({"message": {"role": "assistant", "content": "world!"}, "done": True}),
        ]
        stream_resp = MagicMock()
        stream_resp.__enter__.return_value = stream_resp
        stream_resp.__exit__.return_value = None
        stream_resp.raise_for_status.return_value = None
        stream_resp.iter_lines.return_value = iter(ndjson_lines)

        captured_payload = {}

        def fake_post(url, json=None, timeout=None, stream=False):
            captured_payload.update(json or {})
            return stream_resp

        meta = {}
        with patch("requests.get", return_value=tags_resp), patch("requests.post", side_effect=fake_post):
            chunks = list(
                stream_with_metadata(
                    "analyze this",
                    task_type="reasoning",
                    allow_fallback=False,
                    meta_out=meta,
                )
            )

        full = "".join(chunks)
        assert "<think>" not in full
        assert "internal" not in full
        assert "Hello" in full and "world!" in full
        assert meta["success"] is True
        assert meta["model"] == "qwen3:4b"
        assert meta["ttft_ms"] >= 0
        assert captured_payload["stream"] is True
        assert captured_payload["think"] is False
        assert "num_ctx" in captured_payload["options"]

    def test_stream_timeout_populates_clear_error(self):
        from backend.model_registry import clear_model_cache
        from backend.model_router import stream_with_metadata

        clear_model_cache()
        tags_resp = MagicMock()
        tags_resp.json.return_value = {"models": [{"name": "llama3.2:latest"}]}
        tags_resp.raise_for_status.return_value = None

        meta = {}
        with patch("requests.get", return_value=tags_resp), patch(
            "requests.post", side_effect=requests.exceptions.Timeout("read timeout")
        ):
            chunks = list(
                stream_with_metadata("hello", model="llama3.2:latest", allow_fallback=False, timeout=10, meta_out=meta)
            )

        assert chunks == []
        assert meta["success"] is False
        assert "timed out after 10s" in meta["error"]


class TestRagCachingAndStreaming:
    def test_rag_cache_reuses_retrieval_and_invalidates_on_index(self, tmp_path, monkeypatch):
        import backend.rag.vector_store as vs
        import backend.rag.embedder as em
        import backend.rag.rag_manager as rm
        from backend.configuration import config

        monkeypatch.setattr(vs, "_client", None)
        monkeypatch.setattr(vs, "_collection", None)
        monkeypatch.setattr(rm, "log_event", lambda *a, **kw: None)

        fake_rag_cfg = type(config.rag)(
            embed_model=config.rag.embed_model,
            chroma_path=tmp_path / "chroma",
            collection_name="test_opt_rag",
            chunk_size=100,
            chunk_overlap=10,
            top_k=3,
            embed_timeout=5,
            embed_batch_size=8,
            max_context_chars=2000,
            query_cache_ttl=120,
        )
        fake_cfg = type(config)(
            paths=config.paths,
            ollama=config.ollama,
            models=config.models,
            ocr=config.ocr,
            vision=config.vision,
            documents=config.documents,
            limits=config.limits,
            rag=fake_rag_cfg,
            agent=config.agent,
            app=config.app,
        )
        monkeypatch.setattr(vs, "config", fake_cfg)
        monkeypatch.setattr(rm, "config", fake_cfg)
        monkeypatch.setattr(em, "config", fake_cfg)
        rm.clear_rag_cache()

        embed_calls = {"count": 0}

        class FakeHTTP:
            exceptions = requests.exceptions

            @staticmethod
            def post(url, json=None, timeout=None, stream=False):
                if "/api/embed" in url:
                    embed_calls["count"] += 1
                    inputs = json.get("input", [])
                    resp = MagicMock()
                    resp.status_code = 200
                    resp.json.return_value = {"embeddings": [[0.1] * 8 for _ in inputs]}
                    return resp

                if stream:
                    sresp = MagicMock()
                    sresp.__enter__.return_value = sresp
                    sresp.__exit__.return_value = None
                    sresp.raise_for_status.return_value = None
                    sresp.iter_lines.return_value = iter([
                        json_mod.dumps({"message": {"content": "Torque is 35 Nm [1]."}, "done": True})
                    ])
                    return sresp

                cresp = MagicMock()
                cresp.raise_for_status.return_value = None
                cresp.json.return_value = {"message": {"content": "Torque is 35 Nm [1]."}}
                return cresp

        import json as json_mod
        monkeypatch.setattr(em, "requests", FakeHTTP)
        monkeypatch.setattr(rm, "requests", FakeHTTP)

        rm.index_document(1, "valve.txt", "Valve XS-42 torque specification is 35 Nm. " * 15)
        calls_after_index = embed_calls["count"]

        r1 = rm.ask("What is the valve torque?")
        assert r1.has_evidence is True
        assert embed_calls["count"] == calls_after_index + 1

        # Similar punctuated/cased query hits cache — zero extra embed calls
        meta2 = {}
        streamed = "".join(rm.ask_stream("what is the valve torque", meta_out=meta2))
        assert "35 Nm" in streamed
        assert meta2["cache_hit"] is True
        assert embed_calls["count"] == calls_after_index + 1

        # Indexing another document invalidates the retrieval cache
        rm.index_document(2, "pump.txt", "Pump P-104B operating pressure is 12 bar. " * 15)
        meta3 = {}
        "".join(rm.ask_stream("what is the valve torque", meta_out=meta3))
        assert meta3["cache_hit"] is False


class TestFrontendWiring:
    def test_app_py_uses_streaming_and_cached_attachments(self):
        src = (ROOT / "frontend" / "app.py").read_text(encoding="utf-8")
        assert "st.write_stream" in src
        assert "get_or_extract_attachment" in src
        assert "retrieve_relevant_chunks" in src
        assert "stream_with_metadata" in src
        assert "ask_stream" in src
        assert "detect_task_type(prompt)" in src
        assert "Running local inference via Ollama..." not in src
        assert "run_in_sandbox" in src
        assert "get_network_monitor_snapshot" in src
        assert "pptx" in src


class TestCodeSandboxAndTool:
    def test_sandbox_executes_safe_math_script(self, tmp_path, monkeypatch):
        import backend.code_sandbox as cs
        from backend.configuration import config

        fake_paths = type(config.paths)(
            root=config.paths.root,
            backend=config.paths.backend,
            frontend=config.paths.frontend,
            logs=config.paths.logs,
            uploads=config.paths.uploads,
            outputs=tmp_path / "outputs",
            knowledge_base=config.paths.knowledge_base,
            models=config.paths.models,
            tools=config.paths.tools,
            tests=config.paths.tests,
            audit_db=config.paths.audit_db,
            app_db=config.paths.app_db,
            docs_db=config.paths.docs_db,
        )
        monkeypatch.setattr(cs, "config", type(config)(
            paths=fake_paths,
            ollama=config.ollama,
            models=config.models,
            ocr=config.ocr,
            vision=config.vision,
            documents=config.documents,
            limits=config.limits,
            rag=config.rag,
            agent=config.agent,
            app=config.app,
        ))
        res = cs.run_in_sandbox("import math\nprint(round(math.sqrt(144), 2))", save_filename="calc_test.py")
        assert res.success is True
        assert res.exit_code == 0
        assert "12.0" in res.stdout
        assert res.saved_path.endswith("calc_test.py")
        assert Path(res.saved_path).exists()

    def test_sandbox_blocks_dangerous_imports_and_builtins(self):
        from backend.code_sandbox import run_in_sandbox

        for bad in (
            "import os\nprint(os.listdir('.'))",
            "import requests\nrequests.get('https://example.com')",
            "import socket\nsocket.socket()",
            "eval('1+1')",
        ):
            res = run_in_sandbox(bad)
            assert res.success is False
            assert res.blocked_reason != ""

    def test_agent_registry_includes_python_sandbox_tool(self):
        from backend.agent.tools import registry

        tool = registry.get("run_python_sandbox")
        assert tool is not None
        out = registry.execute("run_python_sandbox", {"code": "print(6 * 7)"})
        assert out["success"] is True
        assert "42" in out["result"]["stdout"]


class TestPptxDeliverableAndNetworkMonitor:
    def test_pptx_generator_creates_valid_deck(self, tmp_path):
        from backend.report.report_manager import ReportManager
        from backend.report.schemas import ReportContent, ReportMetadata, ReportRequest, ReportSection
        import zipfile

        rm = ReportManager()
        rm.REPORTS_DIR = tmp_path / "reports"
        rm.REPORTS_DIR.mkdir(parents=True, exist_ok=True)

        content = ReportContent(
            metadata=ReportMetadata(title="Refinery CDU-4 Deck", generated_by="tester", model_used="qwen3:4b"),
            executive_summary="Zero external calls confirmed across all runs.",
            sections=[ReportSection(title="Inspection Summary", content="Flange wall thickness 5.8 mm.")],
            findings=["No leakage detected"],
            recommendations=["Schedule Q1 maintenance"],
        )
        req = ReportRequest(format="pptx", template="executive", content=content)
        ok, msg, fpath = rm.generate(req, user_id="tester")
        assert ok is True and fpath is not None, msg
        assert fpath.endswith(".pptx")
        with zipfile.ZipFile(fpath, "r") as zf:
            names = zf.namelist()
            assert "ppt/presentation.xml" in names
            assert "ppt/slides/slide1.xml" in names
            slide_xml = zf.read("ppt/slides/slide1.xml").decode("utf-8")
            assert "Refinery CDU-4 Deck" in slide_xml

    def test_network_monitor_snapshot_zero_leakage(self):
        from backend.network_monitor import (
            get_network_monitor_snapshot,
            record_blocked_external_call,
            record_local_call,
        )

        record_local_call("http://localhost:11434/api/chat", bytes_sent=512)
        record_blocked_external_call("https://api.openai.com/v1/chat")
        snap = get_network_monitor_snapshot()
        assert snap["endpoint_local"] is True
        assert snap["local_ollama_calls"] >= 1
        assert snap["blocked_attempts"] >= 1
        assert snap["cloud_api_calls"] == 0
        assert snap["data_uploaded_mb"] == 0.0
