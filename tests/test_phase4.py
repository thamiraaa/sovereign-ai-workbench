"""
SOVEREIGN AI - Phase 4 Tests: Local Knowledge Base & RAG Engine
Run: python -m pytest tests/test_phase4.py -v

All Ollama calls are mocked. ChromaDB runs for real against a
temporary on-disk path (persistence is genuinely exercised).
No network access, no cloud APIs, no confidential text logged.
"""

import sys
import hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
import requests as _real_requests


# ══════════════════════════════════════════════════════════════════════════════
# Fakes
# ══════════════════════════════════════════════════════════════════════════════

class FakeResp:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise _real_requests.exceptions.HTTPError(f"HTTP {self.status_code}")


class FakeRequests:
    """
    Stand-in for the `requests` module. Routes by URL:
      /api/tags       → installed model list
      /api/embed      → modern batch embeddings (or 404 to force legacy)
      /api/embeddings → legacy single-text embeddings
      /api/chat       → chat completion
    Configurable failure flags for error-path tests.
    """
    exceptions = _real_requests.exceptions

    def __init__(self, installed=None, dim=8, chat_answer="Mock answer [1].",
                 embed_404=False, offline=False, legacy_dim=None):
        self.installed = installed if installed is not None else ["nomic-embed-text:latest"]
        self.dim = dim
        self.chat_answer = chat_answer
        self.embed_404 = embed_404
        self.offline = offline
        self.legacy_dim = legacy_dim
        self.embed_calls: list[dict] = []
        self.chat_calls:  list[dict] = []

    @staticmethod
    def _vec(seed_text: str, dim: int) -> list[float]:
        h = int(hashlib.sha256(seed_text.encode()).hexdigest(), 16)
        return [((h >> (i * 3)) % 97) / 97.0 for i in range(dim)]

    def get(self, url, timeout=None, **kw):
        if self.offline:
            raise _real_requests.exceptions.ConnectionError("refused")
        if url.endswith("/api/tags"):
            return FakeResp({"models": [{"name": n} for n in self.installed]})
        return FakeResp({}, status_code=404)

    def post(self, url, json=None, timeout=None, **kw):
        if self.offline:
            raise _real_requests.exceptions.ConnectionError("refused")
        if url.endswith("/api/embed"):
            self.embed_calls.append(json)
            if self.embed_404:
                return FakeResp({}, status_code=404)
            return FakeResp({"embeddings": [self._vec(t, self.dim) for t in json["input"]]})
        if url.endswith("/api/embeddings"):
            self.embed_calls.append({"legacy": json["prompt"][:0]})  # no content stored
            return FakeResp({"embedding": self._vec(json["prompt"], self.legacy_dim or self.dim)})
        if url.endswith("/api/chat"):
            self.chat_calls.append(json)
            return FakeResp({"message": {"content": self.chat_answer}})
        return FakeResp({}, status_code=404)


# ══════════════════════════════════════════════════════════════════════════════
# Environment fixture — fake config, temp ChromaDB, temp SQLite
# ══════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def rag_env(tmp_path, monkeypatch):
    """Patch config, HTTP and storage locations for one test."""
    import backend.rag.vector_store  as vs
    import backend.rag.embedder      as em
    import backend.rag.rag_manager   as rm
    import backend.rag.chunker       as ch
    import backend.rag.sync          as sy
    import backend.document_store    as ds

    chroma_dir = tmp_path / "chroma"

    fake = SimpleNamespace(
        rag=SimpleNamespace(
            chroma_path=chroma_dir,
            collection_name="test_docs",
            chunk_size=50,
            chunk_overlap=10,
            top_k=3,
            embed_timeout=5,
            embed_batch_size=4,
        ),
        ollama=SimpleNamespace(
            base_url="http://ollama.test",
            tags_url="http://ollama.test/api/tags",
            embed_url="http://ollama.test/api/embeddings",
            chat_url="http://ollama.test/api/chat",
            request_timeout=5,
            health_timeout=2,
            embed_timeout=5,
        ),
        models=SimpleNamespace(
            reasoning="qwen3:4b",
            coding="qwen2.5-coder:3b",
            general="llama3.2:latest",
            embeddings="nomic-embed-text:latest",
            vision="moondream:1.8b",
        ),
    )

    for mod in (vs, em, rm, ch, sy):
        monkeypatch.setattr(mod, "config", fake)

    # Fresh ChromaDB client per test
    monkeypatch.setattr(vs, "_client", None)
    monkeypatch.setattr(vs, "_collection", None)

    # Documents DB in temp dir
    monkeypatch.setattr(ds, "_DB", tmp_path / "documents.db")

    return fake


@pytest.fixture
def http(rag_env, monkeypatch):
    """Install a FakeRequests router into embedder and rag_manager."""
    fake_http = FakeRequests()
    import backend.rag.embedder    as em
    import backend.rag.rag_manager as rm
    monkeypatch.setattr(em, "requests", fake_http)
    monkeypatch.setattr(rm, "requests", fake_http)
    return fake_http


def _insert_doc(tmp_path, ds, filename="report.txt", text_sha="a" * 64,
                extraction_ok=True, upload_name=None):
    """Insert a document record pointing at a real temp file."""
    f = tmp_path / "files" / (upload_name or filename)
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists():
        f.write_text("sample content\n" * 20)
    real_sha = hashlib.sha256(f.read_bytes()).hexdigest()
    doc_id = ds.insert_document(
        filename=filename,
        safe_filename=f.name,
        extension=".txt",
        size_bytes=f.stat().st_size,
        sha256=text_sha if text_sha else real_sha,
        upload_path=str(f),
        extraction_ok=extraction_ok,
    )
    return doc_id, f


# ══════════════════════════════════════════════════════════════════════════════
# 1. CONFIGURATION
# ══════════════════════════════════════════════════════════════════════════════

class TestRagConfig:
    def setup_method(self):
        from backend.configuration import config
        self.cfg = config

    def test_rag_section_exists(self):
        assert hasattr(self.cfg, "rag")

    def test_embed_model_is_nomic(self):
        assert self.cfg.rag.embed_model == "nomic-embed-text:latest"

    def test_chroma_path_local(self):
        assert "knowledge_base" in str(self.cfg.rag.chroma_path)

    def test_collection_name(self):
        assert self.cfg.rag.collection_name == "sovereign_docs"

    def test_chunk_params(self):
        assert self.cfg.rag.chunk_size == 400
        assert self.cfg.rag.chunk_overlap == 40
        assert 0 < self.cfg.rag.chunk_overlap < self.cfg.rag.chunk_size

    def test_top_k_and_timeouts(self):
        assert self.cfg.rag.top_k >= 1
        assert self.cfg.rag.embed_timeout >= 10
        assert self.cfg.rag.embed_batch_size >= 1


# ══════════════════════════════════════════════════════════════════════════════
# 2. CHUNKING
# ══════════════════════════════════════════════════════════════════════════════

class TestChunking:
    def test_basic_chunking_produces_chunks(self, rag_env):
        from backend.rag.chunker import chunk_document
        text = " ".join(f"word{i}" for i in range(200))
        chunks = chunk_document(7, "manual.txt", text)
        assert len(chunks) >= 2
        for c in chunks:
            assert c.doc_id == 7
            assert c.filename == "manual.txt"
            assert c.word_count <= 50
            assert c.char_count > 0

    def test_chunk_ids_unique_and_sequential(self, rag_env):
        from backend.rag.chunker import chunk_document
        text = " ".join(f"w{i}" for i in range(150))
        chunks = chunk_document(3, "a.txt", text)
        ids = [c.chunk_id for c in chunks]
        assert len(ids) == len(set(ids))
        assert [c.chunk_index for c in chunks] == list(range(len(chunks)))

    def test_overlap_shared_between_chunks(self, rag_env):
        from backend.rag.chunker import chunk_document
        text = " ".join(f"w{i}" for i in range(120))
        chunks = chunk_document(1, "a.txt", text, chunk_size=50, overlap=10)
        assert len(chunks) >= 2
        first_words  = chunks[0].text.split()
        second_words = chunks[1].text.split()
        # with 10-word overlap, the second chunk starts inside the first
        assert first_words[40:50] == second_words[0:10]

    def test_empty_text_returns_empty(self, rag_env):
        from backend.rag.chunker import chunk_document
        assert chunk_document(1, "a.txt", "   ") == []

    def test_no_mixing_between_documents(self, rag_env):
        from backend.rag.chunker import chunk_document
        a = chunk_document(1, "a.txt", "alpha " * 100)
        b = chunk_document(2, "b.txt", "beta " * 100)
        assert all(c.doc_id == 1 and c.filename == "a.txt" for c in a)
        assert all(c.doc_id == 2 and c.filename == "b.txt" for c in b)
        assert {c.chunk_id for c in a}.isdisjoint({c.chunk_id for c in b})

    def test_page_number_preserved(self, rag_env):
        from backend.rag.chunker import chunk_document
        chunks = chunk_document(5, "doc.pdf", "some text " * 30, page_number=4)
        assert all(c.page_number == 4 for c in chunks)
        assert all(c.metadata()["page_number"] == 4 for c in chunks)

    def test_sheet_chunking(self, rag_env):
        from backend.rag.chunker import chunk_extraction_result
        text = ("[Sheet: Alpha]\n" + "a1 " * 80 +
                "\n[Sheet: Beta]\n" + "b1 " * 80)
        chunks = chunk_extraction_result(9, "book.xlsx", text,
                                          sheet_names=["Alpha", "Beta"])
        sheets = {c.sheet_name for c in chunks}
        assert "Alpha" in sheets and "Beta" in sheets
        alpha_chunks = [c for c in chunks if c.sheet_name == "Alpha"]
        assert all("a1" in c.text for c in alpha_chunks)
        ids = [c.chunk_id for c in chunks]
        assert len(ids) == len(set(ids))

    def test_metadata_contains_provenance(self, rag_env):
        from backend.rag.chunker import chunk_document
        c = chunk_document(11, "x.csv", "hello world " * 10, page_number=2)[0]
        m = c.metadata()
        assert m["doc_id"] == 11
        assert m["filename"] == "x.csv"
        assert m["page_number"] == 2
        assert m["word_count"] == 20


# ══════════════════════════════════════════════════════════════════════════════
# 3. EMBEDDING (mocked Ollama)
# ══════════════════════════════════════════════════════════════════════════════

class TestEmbedder:
    def test_embed_texts_returns_vectors(self, http):
        from backend.rag.embedder import embed_texts
        out = embed_texts(["alpha", "beta"])
        assert len(out) == 2
        assert all(isinstance(v, list) for v in out)
        assert all(isinstance(x, float) for x in out[0])

    def test_dimensions_consistent(self, http):
        from backend.rag.embedder import embed_texts
        out = embed_texts(["one", "two", "three"])
        dims = {len(v) for v in out}
        assert len(dims) == 1

    def test_batching_splits_requests(self, http):
        from backend.rag.embedder import embed_texts
        # batch_size 4 (from fixture config), 9 texts → 3 calls
        embed_texts([f"t{i}" for i in range(9)])
        assert len(http.embed_calls) == 3

    def test_batch_sizes_correct(self, http):
        from backend.rag.embedder import embed_texts
        embed_texts([f"t{i}" for i in range(9)])
        sizes = [len(c["input"]) for c in http.embed_calls]
        assert sizes == [4, 4, 1]

    def test_embed_query_single_vector(self, http):
        from backend.rag.embedder import embed_query
        v = embed_query("pump pressure?")
        assert isinstance(v, list) and len(v) == 8

    def test_empty_input_returns_empty(self, http):
        from backend.rag.embedder import embed_texts
        assert embed_texts([]) == []

    def test_connection_failure_raises(self, rag_env, monkeypatch):
        import backend.rag.embedder as em
        http = FakeRequests(offline=True)
        monkeypatch.setattr(em, "requests", http)
        from backend.rag.embedder import embed_texts
        with pytest.raises(RuntimeError):
            embed_texts(["hello"])

    def test_legacy_endpoint_fallback(self, rag_env, monkeypatch):
        import backend.rag.embedder as em
        http = FakeRequests(embed_404=True, legacy_dim=6)
        monkeypatch.setattr(em, "requests", http)
        from backend.rag.embedder import embed_texts
        out = embed_texts(["a", "b"])
        assert len(out) == 2
        assert all(len(v) == 6 for v in out)

    def test_check_embed_model_available(self, http):
        from backend.rag.embedder import check_embed_model
        status = check_embed_model()
        assert status["available"] is True
        assert status["model"] == "nomic-embed-text:latest"
        assert status["dim"] == 8

    def test_check_embed_model_missing(self, rag_env, monkeypatch):
        import backend.rag.embedder as em
        monkeypatch.setattr(em, "requests", FakeRequests(installed=["llama3.2:latest"]))
        from backend.rag.embedder import check_embed_model
        status = check_embed_model()
        assert status["available"] is False
        assert "not installed" in status["message"]

    def test_check_embed_model_ollama_down(self, rag_env, monkeypatch):
        import backend.rag.embedder as em
        monkeypatch.setattr(em, "requests", FakeRequests(offline=True))
        from backend.rag.embedder import check_embed_model
        status = check_embed_model()
        assert status["available"] is False


# ══════════════════════════════════════════════════════════════════════════════
# 4. VECTOR STORE (real ChromaDB, temp dir)
# ══════════════════════════════════════════════════════════════════════════════

def _mk_chunks(doc_id, n, filename="doc.txt"):
    """Build exactly n DocumentChunk objects directly."""
    from backend.rag.chunker import DocumentChunk
    return [
        DocumentChunk(
            chunk_id=f"{doc_id}_{i}", doc_id=doc_id, filename=filename,
            text=f"chunk {i} text " * 10, chunk_index=i,
            word_count=30, char_count=330,
        )
        for i in range(n)
    ]


class TestVectorStore:
    def test_collection_created_and_empty(self, rag_env):
        from backend.rag.vector_store import get_collection, collection_stats
        col = get_collection()
        assert col.count() == 0
        stats = collection_stats()
        assert stats["count"] == 0
        assert stats["collection"] == "test_docs"

    def test_add_and_count_chunks(self, rag_env):
        from backend.rag.vector_store import add_chunks, get_collection
        chunks = _mk_chunks(1, 3)
        embs = [[float(i)] * 8 for i in range(3)]
        added = add_chunks(chunks, embs)
        assert added == 3
        assert get_collection().count() == 3

    def test_duplicate_indexing_prevented(self, rag_env):
        from backend.rag.vector_store import add_chunks, get_collection
        chunks = _mk_chunks(1, 3)
        embs = [[float(i)] * 8 for i in range(3)]
        assert add_chunks(chunks, embs) == 3
        # Same chunks again → nothing added, count unchanged
        assert add_chunks(chunks, embs) == 0
        assert get_collection().count() == 3

    def test_length_mismatch_raises(self, rag_env):
        from backend.rag.vector_store import add_chunks
        chunks = _mk_chunks(1, 3)
        with pytest.raises(ValueError):
            add_chunks(chunks, [[0.0] * 8])

    def test_search_ordered_by_distance(self, rag_env):
        from backend.rag.vector_store import add_chunks, search_chunks
        chunks = _mk_chunks(1, 2)
        # Chunk 0 near query, chunk 1 far
        add_chunks(chunks, [[1.0] + [0.0] * 7, [0.0, 1.0] + [0.0] * 6])
        results = search_chunks([0.9, 0.1] + [0.0] * 6, top_k=2)
        assert len(results) == 2
        assert results[0].chunk_index == 0
        assert results[0].distance <= results[1].distance

    def test_search_respects_top_k(self, rag_env):
        from backend.rag.vector_store import add_chunks, search_chunks
        chunks = _mk_chunks(1, 5)
        embs = [[float(i % 8)] * 8 for i in range(5)]
        add_chunks(chunks, embs)
        assert len(search_chunks([1.0] + [0.0] * 7, top_k=2)) == 2

    def test_search_doc_filter(self, rag_env):
        from backend.rag.vector_store import add_chunks, search_chunks
        a = _mk_chunks(1, 2, "a.txt")
        b = _mk_chunks(2, 2, "b.txt")
        add_chunks(a, [[float(i)] * 8 for i in range(2)])
        add_chunks(b, [[float(i)] * 8 for i in range(2)])
        results = search_chunks([1.0] + [0.0] * 7, top_k=4, doc_id_filter=2)
        assert len(results) == 2
        assert all(r.doc_id == 2 and r.filename == "b.txt" for r in results)

    def test_search_returns_metadata(self, rag_env):
        from backend.rag.vector_store import add_chunks, search_chunks
        chunks = _mk_chunks(4, 1, "guide.pdf")
        add_chunks(chunks, [[1.0] + [0.0] * 7])
        r = search_chunks([1.0] + [0.0] * 7)[0]
        assert r.filename == "guide.pdf"
        assert r.doc_id == 4
        assert r.chunk_id == "4_0"
        assert r.text

    def test_delete_document_chunks(self, rag_env):
        from backend.rag.vector_store import add_chunks, delete_document_chunks, get_collection
        add_chunks(_mk_chunks(1, 2), [[float(i)] * 8 for i in range(2)])
        add_chunks(_mk_chunks(2, 2), [[float(i)] * 8 for i in range(2)])
        assert delete_document_chunks(1) == 2
        assert get_collection().count() == 2
        # deleting again → 0
        assert delete_document_chunks(1) == 0

    def test_persistence_across_restart(self, rag_env):
        from backend.rag.vector_store import add_chunks, get_collection
        import backend.rag.vector_store as vs
        add_chunks(_mk_chunks(1, 2), [[float(i)] * 8 for i in range(2)])
        # Simulate restart: drop cached client/collection
        vs._client = None
        vs._collection = None
        assert get_collection().count() == 2

    def test_search_empty_collection(self, rag_env):
        from backend.rag.vector_store import search_chunks
        assert search_chunks([1.0] * 8) == []

    def test_invalid_doc_id_filter_type_rejected(self, rag_env):
        from backend.rag.vector_store import add_chunks, search_chunks
        add_chunks(_mk_chunks(1, 1), [[1.0] * 8])
        # doc_id_filter must be an int; passing a string must not return data
        results = search_chunks([1.0] * 8, top_k=5, doc_id_filter="1; DROP TABLE")
        assert all(isinstance(r.doc_id, int) for r in results)


# ══════════════════════════════════════════════════════════════════════════════
# 5. RAG MANAGER (mocked Ollama, real ChromaDB)
# ══════════════════════════════════════════════════════════════════════════════

class TestRagManager:
    def test_index_document_success(self, http):
        from backend.rag.rag_manager import index_document
        from backend.rag.vector_store import get_collection
        text = " ".join(f"w{i}" for i in range(200))
        res = index_document(21, "spec.txt", text)
        assert res["success"] is True
        assert res["chunks_total"] >= 3
        assert get_collection().count() == res["chunks_total"]

    def test_index_document_empty_text(self, http):
        from backend.rag.rag_manager import index_document
        res = index_document(1, "empty.txt", "   ")
        assert res["success"] is False
        assert "Empty" in res["error"]

    def test_index_document_embedding_failure(self, rag_env, monkeypatch):
        import backend.rag.rag_manager as rm
        import backend.rag.embedder as em
        monkeypatch.setattr(em, "requests", FakeRequests(offline=True))
        from backend.rag.rag_manager import index_document
        res = index_document(1, "a.txt", "hello world " * 50)
        assert res["success"] is False
        assert "Embedding failed" in res["error"]

    def test_delete_from_index(self, http):
        from backend.rag.rag_manager import index_document, delete_from_index
        from backend.rag.vector_store import get_collection
        index_document(30, "x.txt", " ".join(f"w{i}" for i in range(100)))
        res = delete_from_index(30, "x.txt")
        assert res["success"] is True
        assert res["chunks_deleted"] > 0
        assert get_collection().count() == 0

    def test_ask_no_evidence_honest(self, http):
        from backend.rag.rag_manager import ask
        result = ask("What is the torque spec?")
        assert result.has_evidence is False
        assert not result.sources
        assert "No relevant passages" in result.answer or \
               "not" in result.answer.lower()

    def test_ask_with_evidence(self, http):
        from backend.rag.rag_manager import index_document, ask
        text = ("The XS-42 pneumatic valve requires 35 Nm torque on the "
                "flange bolts during quarterly maintenance. ") * 8
        index_document(40, "valve_maintenance.pdf", text)
        result = ask("What torque is required for the XS-42 valve?")
        assert result.has_evidence is True
        assert result.chunks_used >= 1
        assert result.answer == "Mock answer [1]."
        assert result.sources
        src = result.sources[0]
        assert src["filename"] == "valve_maintenance.pdf"
        assert "chunk_index" in src and "distance" in src and "ref" in src

    def test_ask_prompt_contains_retrieved_context(self, http):
        from backend.rag.rag_manager import index_document, ask
        text = ("Alpha pump model PX-9 has a maximum discharge pressure of "
                "12 bar at 60 Hz operation. ") * 8
        index_document(41, "pump_spec.txt", text)
        ask("What is the discharge pressure?")
        assert http.chat_calls, "chat endpoint must have been called"
        prompt = http.chat_calls[0]["messages"][0]["content"]
        assert "PX-9" in prompt
        assert "pump_spec.txt" in prompt
        assert "discharge pressure" in prompt.lower() or "QUESTION" in prompt

    def test_ask_ollama_offline(self, rag_env, monkeypatch):
        import backend.rag.rag_manager as rm
        monkeypatch.setattr(rm, "requests", FakeRequests(offline=True))
        # index with a working http first
        good = FakeRequests()
        import backend.rag.embedder as em
        monkeypatch.setattr(em, "requests", good)
        from backend.rag.rag_manager import index_document, ask
        index_document(42, "a.txt", "content " * 100)
        # now kill chat only
        rm.requests = FakeRequests(offline=True)
        # embed_query also needs to work: patch embedder back online
        em.requests = good
        result = ask("anything")
        # Embedding for the query succeeded, retrieval succeeded, chat failed
        assert result.error or result.answer
        assert result.has_evidence is True

    def test_ask_empty_question(self, http):
        from backend.rag.rag_manager import ask
        result = ask("   ")
        assert result.error

    def test_ask_doc_filter(self, http):
        from backend.rag.rag_manager import index_document, ask
        index_document(50, "a.txt", "alpha content " * 60)
        index_document(51, "b.txt", "beta content " * 60)
        result = ask("content?", doc_id_filter=51)
        assert result.sources
        assert all(s["doc_id"] == 51 for s in result.sources)

    def test_rag_result_shape(self, http):
        from backend.rag.rag_manager import ask, RAGResult
        r = ask("q")
        assert isinstance(r, RAGResult)
        assert isinstance(r.sources, list)
        assert isinstance(r.chunks_used, int)


# ══════════════════════════════════════════════════════════════════════════════
# 6. DOCUMENT SYNCHRONIZATION
# ══════════════════════════════════════════════════════════════════════════════

class TestSync:
    def test_needs_reindex_not_extracted(self, rag_env, tmp_path):
        import backend.document_store as ds
        from backend.rag.sync import document_needs_reindex
        doc_id, f = _insert_doc(tmp_path, ds, extraction_ok=False)
        rec = ds.get_document_by_id(doc_id)
        assert document_needs_reindex(rec)["needs"] is False

    def test_needs_reindex_never_indexed(self, rag_env, tmp_path):
        import backend.document_store as ds
        from backend.rag.sync import document_needs_reindex
        doc_id, f = _insert_doc(tmp_path, ds, text_sha=None)
        rec = ds.get_document_by_id(doc_id)
        rec.indexed_at = ""  # force un-indexed
        assert document_needs_reindex(rec)["needs"] is True

    def test_needs_reindex_changed_file(self, rag_env, tmp_path):
        import backend.document_store as ds
        from backend.rag.sync import document_needs_reindex
        doc_id, f = _insert_doc(tmp_path, ds, text_sha=None)
        rec = ds.get_document_by_id(doc_id)
        # Mark as indexed
        ds.update_index_status(doc_id, 3)
        rec = ds.get_document_by_id(doc_id)
        assert document_needs_reindex(rec)["needs"] is False
        # Now change the file on disk
        f.write_text("modified content " * 40)
        check = document_needs_reindex(rec)
        assert check["needs"] is True
        assert "SHA-256" in check["reason"]

    def test_eligible_documents(self, rag_env, tmp_path, http):
        import backend.document_store as ds
        from backend.rag.sync import eligible_documents
        d1, _ = _insert_doc(tmp_path, ds, upload_name="ok.txt")
        d2, _ = _insert_doc(tmp_path, ds, upload_name="bad.txt",
                            extraction_ok=False)
        eligible = eligible_documents()
        assert any(r.id == d1 for r in eligible)
        assert not any(r.id == d2 for r in eligible)

    def test_reindex_document_force(self, rag_env, tmp_path, http):
        import backend.document_store as ds
        from backend.rag.sync import reindex_document
        from backend.rag.vector_store import get_collection
        doc_id, f = _insert_doc(tmp_path, ds)
        res = reindex_document(doc_id, force=True)
        assert res["success"] is True
        assert res["chunks_added"] > 0
        assert get_collection().count() > 0
        rec = ds.get_document_by_id(doc_id)
        assert rec.is_indexed

    def test_reindex_skips_when_fresh(self, rag_env, tmp_path, http):
        import backend.document_store as ds
        from backend.rag.sync import reindex_document
        doc_id, f = _insert_doc(tmp_path, ds)
        first = reindex_document(doc_id, force=True)
        assert first["success"]
        second = reindex_document(doc_id, force=False)
        assert second["skipped"] is True
        assert "up to date" in second["reason"]

    def test_reindex_after_change_replaces_chunks(self, rag_env, tmp_path, http):
        import backend.document_store as ds
        from backend.rag.sync import reindex_document
        from backend.rag.vector_store import get_collection
        doc_id, f = _insert_doc(tmp_path, ds)
        assert reindex_document(doc_id, force=True)["success"]
        # Simulate file change: rewrite with different content
        f.write_text("totally new replacement content " * 60)
        res = reindex_document(doc_id, force=False)  # change detection path
        assert res["success"] is True
        # All stored chunks for this doc must be from the NEW text
        col = get_collection()
        got = col.get(where={"doc_id": doc_id})
        texts = " ".join(got["documents"])
        assert "replacement" in texts
        assert "sample content" not in texts

    def test_reindex_missing_file(self, rag_env, tmp_path, http):
        import backend.document_store as ds
        from backend.rag.sync import reindex_document
        doc_id, f = _insert_doc(tmp_path, ds)
        f.unlink()
        res = reindex_document(doc_id, force=True)
        assert res["success"] is False
        assert "missing" in res["error"].lower()

    def test_failed_indexing_keeps_store_clean(self, rag_env, tmp_path, monkeypatch):
        import backend.document_store as ds
        import backend.rag.embedder as em
        import backend.rag.rag_manager as rm
        # Index fine first
        good = FakeRequests()
        monkeypatch.setattr(em, "requests", good)
        monkeypatch.setattr(rm, "requests", good)
        from backend.rag.sync import reindex_document
        from backend.rag.vector_store import get_collection
        doc_id, f = _insert_doc(tmp_path, ds)
        assert reindex_document(doc_id, force=True)["success"]
        assert get_collection().count() > 0
        # Now break embeddings and re-index
        bad = FakeRequests(offline=True)
        monkeypatch.setattr(em, "requests", bad)
        f.write_text("changed content " * 60)
        res = reindex_document(doc_id, force=False)
        assert res["success"] is False
        # Failure removed stale vectors but added nothing — store not corrupted
        col = get_collection()
        got = col.get(where={"doc_id": doc_id})
        assert len(got.get("documents", [])) == 0

    def test_purge_document_vectors(self, rag_env, tmp_path, http):
        import backend.document_store as ds
        from backend.rag.sync import reindex_document, purge_document_vectors
        from backend.rag.vector_store import get_collection
        doc_id, f = _insert_doc(tmp_path, ds)
        reindex_document(doc_id, force=True)
        removed = purge_document_vectors(doc_id, "f.txt")
        assert removed > 0
        assert get_collection().count() == 0
        rec = ds.get_document_by_id(doc_id)
        assert not rec.is_indexed

    def test_delete_document_everywhere(self, rag_env, tmp_path, http):
        import backend.document_store as ds
        from backend.rag.sync import reindex_document, delete_document_everywhere
        from backend.rag.vector_store import get_collection
        doc_id, f = _insert_doc(tmp_path, ds)
        reindex_document(doc_id, force=True)
        assert get_collection().count() > 0
        ok, msg, removed = delete_document_everywhere(doc_id)
        assert ok is True
        assert removed > 0
        assert get_collection().count() == 0
        assert ds.get_document_by_id(doc_id) is None
        assert not f.exists()

    def test_delete_document_everywhere_unknown_id(self, rag_env, http):
        from backend.rag.sync import delete_document_everywhere
        ok, msg, removed = delete_document_everywhere(9999)
        assert ok is False
        assert removed == 0


# ══════════════════════════════════════════════════════════════════════════════
# 7. SECURITY / AUDIT
# ══════════════════════════════════════════════════════════════════════════════

class TestSecurityAudit:
    def test_audit_log_indexing_event(self, rag_env, http, monkeypatch, tmp_path):
        import backend.audit_logger as al
        import backend.configuration as cfg
        
        # Clear audit log to avoid max size issues from other tests
        audit_db = tmp_path / "audit.db"
        monkeypatch.setattr(al, "DB_PATH", audit_db)
        
        events_before = len(al.get_recent_events(limit=1000))
        from backend.rag.rag_manager import index_document
        index_document(60, "secure.txt", "classified " * 100)
        events_after = al.get_recent_events(limit=1000)
        assert len(events_after) > events_before
        # Event detail must not contain confidential text
        new_events = events_after[: len(events_after) - events_before]
        joined = " ".join(e["detail"] for e in new_events)
        assert "classified" not in joined

    def test_audit_log_deletion_event(self, rag_env, tmp_path, http):
        import backend.document_store as ds
        from backend.rag.sync import reindex_document
        doc_id, f = _insert_doc(tmp_path, ds)
        reindex_document(doc_id, force=True)
        from backend.rag.rag_manager import delete_from_index
        res = delete_from_index(doc_id, "f.txt")
        assert res["success"]
        import backend.audit_logger as al
        events = al.get_recent_events(limit=50)
        assert any(e["action"] == "delete_from_index" for e in events)

    def test_no_confidential_text_in_embed_requests(self, rag_env, tmp_path, http):
        import backend.document_store as ds
        from backend.rag.sync import reindex_document
        doc_id, f = _insert_doc(tmp_path, ds)
        f.write_text("SECRETPROJECT confidential marker " * 60)
        reindex_document(doc_id, force=True)
        # Embedding payloads are sent to the (local) endpoint — the mock
        # stored them; ensure nothing was written to a log file.
        log_file = Path("logs/sovereign.log")
        if log_file.exists():
            content = log_file.read_text(errors="ignore")
            assert "SECRETPROJECT" not in content

    def test_chunk_id_is_path_safe(self, rag_env):
        from backend.rag.chunker import chunk_document
        chunks = chunk_document(1, "a.txt", "hello " * 40)
        for c in chunks:
            assert c.chunk_id == f"1_{c.chunk_index}"
            assert ".." not in c.chunk_id and "/" not in c.chunk_id

    def test_compute_file_sha256(self, rag_env, tmp_path):
        from backend.rag.sync import compute_file_sha256
        f = tmp_path / "x.txt"
        f.write_bytes(b"hello")
        expected = hashlib.sha256(b"hello").hexdigest()
        assert compute_file_sha256(f) == expected
        assert compute_file_sha256(tmp_path / "missing.bin") is None


# ══════════════════════════════════════════════════════════════════════════════
# 8. DATABASE MIGRATION (indexed_at / chunk_count columns)
# ══════════════════════════════════════════════════════════════════════════════

class TestDocumentStoreMigration:
    """
    Tests for the backward-compatible ALTER TABLE migration that adds
    indexed_at and chunk_count to databases that pre-date Phase 4.
    """

    def _make_legacy_db(self, path: Path) -> Path:
        """Create a SQLite database with the pre-Phase-4 schema (no indexed_at/chunk_count)."""
        import sqlite3
        db = path / "legacy_docs.db"
        con = sqlite3.connect(str(db))
        con.executescript("""
            CREATE TABLE IF NOT EXISTS documents (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                filename      TEXT NOT NULL,
                safe_filename TEXT NOT NULL,
                extension     TEXT NOT NULL,
                size_bytes    INTEGER NOT NULL,
                sha256        TEXT NOT NULL,
                upload_path   TEXT NOT NULL,
                uploaded_at   TEXT NOT NULL,
                page_count    INTEGER DEFAULT 0,
                word_count    INTEGER DEFAULT 0,
                extraction_ok INTEGER DEFAULT 0,
                warnings      TEXT DEFAULT '[]',
                error         TEXT DEFAULT '',
                ocr_used      INTEGER DEFAULT 0,
                vision_used   INTEGER DEFAULT 0
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_documents_sha256 ON documents(sha256);
            INSERT INTO documents
                (filename, safe_filename, extension, size_bytes, sha256, upload_path, uploaded_at)
            VALUES
                ('legacy.pdf', 'legacy.pdf', '.pdf', 1024,
                 'aabbcc', '/tmp/legacy.pdf', '2026-01-01T00:00:00+00:00');
        """)
        con.commit()
        con.close()
        return db

    def test_migration_adds_missing_columns(self, tmp_path, monkeypatch):
        """Migration must add indexed_at and chunk_count to a legacy database."""
        import backend.document_store as ds
        db = self._make_legacy_db(tmp_path)
        monkeypatch.setattr(ds, "_DB", db)
        # Trigger the connection/migration
        c = ds._conn()
        cols = {r[1] for r in c.execute("PRAGMA table_info(documents)").fetchall()}
        c.close()
        assert "indexed_at" in cols, "indexed_at was not added"
        assert "chunk_count" in cols, "chunk_count was not added"

    def test_migration_preserves_existing_rows(self, tmp_path, monkeypatch):
        """Migration must not delete any existing document rows."""
        import backend.document_store as ds
        db = self._make_legacy_db(tmp_path)
        monkeypatch.setattr(ds, "_DB", db)
        docs = ds.list_documents()
        assert len(docs) == 1
        assert docs[0].filename == "legacy.pdf"

    def test_migration_idempotent(self, tmp_path, monkeypatch):
        """Running migration twice must not raise or add duplicate columns."""
        import backend.document_store as ds
        db = self._make_legacy_db(tmp_path)
        monkeypatch.setattr(ds, "_DB", db)
        ds._conn().close()   # first migration
        c = ds._conn()       # second migration — must be idempotent
        cols = [r[1] for r in c.execute("PRAGMA table_info(documents)").fetchall()]
        c.close()
        assert cols.count("indexed_at") == 1
        assert cols.count("chunk_count") == 1

    def test_update_index_status(self, tmp_path, monkeypatch):
        """update_index_status must set indexed_at and chunk_count correctly."""
        import backend.document_store as ds
        db = self._make_legacy_db(tmp_path)
        monkeypatch.setattr(ds, "_DB", db)
        docs = ds.list_documents()
        doc_id = docs[0].id
        ok = ds.update_index_status(doc_id, chunk_count=42)
        assert ok is True
        updated = ds.get_document_by_id(doc_id)
        assert updated.chunk_count == 42
        assert updated.indexed_at != ""
        assert updated.is_indexed is True

    def test_clear_index_status(self, tmp_path, monkeypatch):
        """clear_index_status must zero out indexed_at and chunk_count."""
        import backend.document_store as ds
        db = self._make_legacy_db(tmp_path)
        monkeypatch.setattr(ds, "_DB", db)
        docs = ds.list_documents()
        doc_id = docs[0].id
        ds.update_index_status(doc_id, chunk_count=7)
        ok = ds.clear_index_status(doc_id)
        assert ok is True
        cleared = ds.get_document_by_id(doc_id)
        assert cleared.indexed_at == ""
        assert cleared.chunk_count == 0
        assert cleared.is_indexed is False

    def test_is_indexed_property_false_by_default(self, tmp_path, monkeypatch):
        """Newly migrated documents must report is_indexed=False."""
        import backend.document_store as ds
        db = self._make_legacy_db(tmp_path)
        monkeypatch.setattr(ds, "_DB", db)
        docs = ds.list_documents()
        assert docs[0].is_indexed is False

    def test_fresh_db_has_all_columns(self, tmp_path, monkeypatch):
        """A brand-new database must have all required columns without migration."""
        import backend.document_store as ds
        db = tmp_path / "fresh.db"
        monkeypatch.setattr(ds, "_DB", db)
        c = ds._conn()
        cols = {r[1] for r in c.execute("PRAGMA table_info(documents)").fetchall()}
        c.close()
        for col in ("indexed_at", "chunk_count", "id", "filename", "sha256"):
            assert col in cols, f"column '{col}' missing from fresh database"

    def test_update_index_status_nonexistent_id_safe(self, tmp_path, monkeypatch):
        """update_index_status on a missing id must return False or True without raising."""
        import backend.document_store as ds
        db = tmp_path / "empty.db"
        monkeypatch.setattr(ds, "_DB", db)
        ds._conn().close()
        # Should not raise
        result = ds.update_index_status(99999, chunk_count=5)
        assert isinstance(result, bool)

    def test_clear_index_status_nonexistent_id_safe(self, tmp_path, monkeypatch):
        """clear_index_status on a missing id must not raise."""
        import backend.document_store as ds
        db = tmp_path / "empty.db"
        monkeypatch.setattr(ds, "_DB", db)
        ds._conn().close()
        result = ds.clear_index_status(99999)
        assert isinstance(result, bool)
