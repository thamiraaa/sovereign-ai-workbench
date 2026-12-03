# SOVEREIGN — On-Premise Agentic AI Workbench

A local-first, multi-model, agentic AI workbench for sensitive industrial environments.
All inference, document processing, embeddings, and storage run entirely on-device.

---

## Target Environments

- Oil and gas refineries
- Public Sector Undertakings (PSUs)
- Defence-linked manufacturing
- Government organisations
- Critical infrastructure

---

## Architecture

```
frontend/app.py          — Streamlit UI (10-page navigation)
backend/model_router.py  — Keyword-based task classification + Ollama routing
backend/document_processor.py — Local PDF/DOCX/TXT/CSV/image extraction
backend/audit_logger.py  — SQLite audit trail (logs/audit.db)
tests/test_phase1.py     — pytest test suite
```

---

## Prerequisites

### 1. Python 3.12+
### 2. Ollama (local inference runtime)

Download: https://ollama.com

Pull required models (run once, requires internet):
```
ollama pull qwen3:4b
ollama pull qwen2.5-coder:3b
ollama pull llama3.2:latest
ollama pull nomic-embed-text:latest
```

### 3. Tesseract OCR (optional — for scanned PDFs and images)

Windows installer: https://github.com/UB-Mannheim/tesseract/wiki

After installation, ensure `tesseract` is on your system PATH.

---

## Installation

```bash
cd sovereign-ai-workbench
pip install -r requirements.txt
```

All packages install locally. After installation, no internet connection is required for normal operation.

---

## Running SOVEREIGN

```bash
# 1. Start Ollama (keep running in background)
ollama serve

# 2. Launch the workbench
streamlit run frontend/app.py
```

Open: http://localhost:8501

---

## Running Tests

```bash
python -m pytest tests/test_phase1.py -v
```

---

## Navigation

| Page | Status |
|---|---|
| Overview | ✅ Live |
| AI Workbench | ✅ Live — multi-model chat with auto-routing |
| Model Intelligence | ✅ Live — availability check + routing config |
| Document Intelligence | ✅ Live — PDF/DOCX/TXT/CSV/image extraction + AI analysis |
| Knowledge Base | ✅ Live — local RAG: ChromaDB + nomic-embed-text, grounded answers with source references |
| Agentic Workspace | 🔄 Phase 4 — agent orchestration |
| Code Sandbox | 🔄 Phase 5 — restricted execution |
| Report Generation | 🔄 Phase 6 — DOCX/PDF/XLSX output |
| Audit & Security | ✅ Live — SQLite audit log viewer + CSV export |
| System Settings | ✅ Live — endpoint, routing, storage config |

---

## Model Routing

| Task Type | Model |
|---|---|
| Reasoning / Analysis | qwen3:4b |
| Coding | qwen2.5-coder:3b |
| General | llama3.2:latest |
| Embeddings (RAG) | nomic-embed-text:latest |

Routing is automatic based on keyword classification. Manual model selection is also available in AI Workbench.

---

## Document Intelligence

Supported formats: PDF, scanned PDF (OCR), TXT, DOCX, CSV, PNG, JPG, JPEG

Analysis modes:
- Executive Summary
- Key Findings
- Risk Identification
- Recommended Actions
- Custom Question (document-grounded Q&A)

AI analysis uses only extracted document content. The model is instructed not to invent information absent from the source.

---

## Knowledge Base (RAG) — Phase 4

Upload documents in Document Intelligence, then index them in the **Knowledge Base** page.

Pipeline (fully local):

```
document → chunking (word-based, configurable size/overlap)
        → nomic-embed-text via Ollama (localhost:11434)
        → ChromaDB PersistentClient (knowledge_base/chroma)
        → semantic search (cosine)
        → grounded answer from a local reasoning model
```

Features:
- Per-document and index-all management with real progress reporting
- Semantic search with filename / page / sheet references and distance scores
- Question answering grounded in retrieved evidence, with source references
- Insufficient-evidence answers are stated explicitly — never invented
- SHA-256 change detection triggers re-indexing of modified files
- Deleting a document removes its file, record and vector entries together

Configuration lives in `sovereign.toml` under `[rag]` (chunk size, overlap, top_k, embedding model, collection, timeouts, batch size).

Verification: `python tests/verify_phase4.py` (requires Ollama running).

---

## Audit Logging

All platform actions are recorded to `logs/audit.db` (SQLite).

Categories logged: `workbench`, `document_intelligence`, `model_intelligence`, `code_sandbox`, `audit`, `settings`

Export audit log to CSV from the Audit & Security page.

---

## Security Notes

- All inference runs on `localhost:11434` (Ollama). No data leaves the machine during inference.
- Documents are processed in-memory; they are not persisted to disk unless explicitly saved.
- Network isolation has **not** been verified. Do not claim air-gap status without independent network monitoring (Phase 7).
- Code sandbox execution restrictions are **not yet implemented** (Phase 5). Do not execute AI-generated code without manual review.

---

## Development Phases

| Phase | Description | Status |
|---|---|---|
| 1 | Dashboard, document extraction, audit logging | ✅ Complete |
| 2 | Document intelligence — full pipeline | ✅ Included in Phase 1 |
| 3 | Local RAG — ChromaDB + nomic-embed-text | ✅ Complete (65 Phase 4 tests + real local verification) |
| 4 | Agent orchestration engine | 🔄 Planned |
| 5 | Restricted code execution sandbox | 🔄 Planned |
| 6 | Automated report generation | 🔄 Planned |
| 7 | Network monitoring + audit hardening | 🔄 Planned |
| 8 | Full integration + offline testing | 🔄 Planned |

---

## Offline Operation

After initial setup (model pulls + pip install), SOVEREIGN operates fully offline:

1. Disconnect network.
2. Start Ollama: `ollama serve`
3. Launch app: `streamlit run frontend/app.py`
4. All features marked ✅ above function without internet access.
