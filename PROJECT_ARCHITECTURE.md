# SOVEREIGN AI Workbench — Project Architecture

## 1. System Overview

SOVEREIGN is an offline-first, on-premises multimodal Agentic AI Workbench designed for critical industries (oil & gas, energy, PSUs, defence, heavy engineering, and manufacturing). All inference, document extraction, OCR, vision analysis, embeddings, vector retrieval, agent orchestration, reporting, authentication, and database storage execute locally on the host machine.

## 2. Architectural Layers

```
┌───────────────────────────────────────────────────────────────────────────┐
│                         STREAMLIT ENTERPRISE UI                           │
│  frontend/login.py  |  frontend/app.py  |  frontend/views/enterprise_views│
│  frontend/styles.py |  frontend/health.py | frontend/report_viewer.py     │
└───────────────────────────────────┬───────────────────────────────────────┘
                                    │ Role-Based Access Control (RBAC)
┌───────────────────────────────────▼───────────────────────────────────────┐
│                       BACKEND APPLICATION SERVICES                        │
│  Auth & RBAC (backend/auth.py)     | Audit Logger (backend/audit_logger)  │
│  Model Router (model_router.py)    | Model Registry (model_registry.py)   │
│  Doc Processor (document_processor)| Upload/OCR/Vision Managers           │
│  RAG Pipeline (backend/rag/)       | Agent Engine (backend/agent/)        │
│  Report Center (backend/report/)   | Backup/Crypto (db_encryption/backup) │
└───────────────┬───────────────────────────────┬───────────────────────────┘
                │ Localhost HTTP (NO_PROXY)     │ Local Storage
┌───────────────▼───────────────┐ ┌─────────────▼───────────────────────────┐
│     LOCAL OLLAMA RUNTIME      │ │          LOCAL DATA STORES              │
│   http://localhost:11434      │ │ SQLCipher 4 / SQLite (logs/*.db)        │
│ - qwen3:4b (reasoning)        │ │ ChromaDB (knowledge_base/chroma/)       │
│ - llama3.2:latest (general)   │ │ Uploads, Outputs & Encrypted Backups    │
│ - qwen2.5-coder:3b (coding)   │ └─────────────────────────────────────────┘
│ - moondream:1.8b (vision)     │
│ - nomic-embed-text (embed)    │
└───────────────────────────────┘
```

## 3. Core Subsystems

- **Centralized Configuration (`backend/configuration.py`, `sovereign.toml`)**: Enforces `NO_PROXY` for loopback hosts, disables ChromaDB anonymized telemetry (`ANONYMIZED_TELEMETRY=False`), and resolves paths, Ollama endpoints, OCR binary paths, RAG settings, and agent limits.
- **Local Model Router (`backend/model_router.py`, `backend/model_registry.py`)**: Detects installed (`/api/tags`) and loaded (`/api/ps`) models, routes requests by capability (`reasoning`, `coding`, `general`, `vision`, `embeddings`), tracks latency and errors, blocks non-local endpoints, and supports local fallbacks.
- **Multimodal Document Pipeline (`backend/document_processor.py`, `ocr_manager.py`, `vision_manager.py`, `upload_manager.py`)**: Extracts text from PDF (native + Tesseract OCR fallback), DOCX (paragraphs + tables), TXT, CSV, multi-sheet XLSX, and PNG/JPG images, with SHA-256 deduplication.
- **RAG Pipeline (`backend/rag/`)**: Word-based chunking preserving page and sheet provenance, local batch embeddings via `nomic-embed-text:latest`, persistent ChromaDB vector storage, and grounded Q&A.
- **Agentic Workflow Engine (`backend/agent/`)**: Implements `PLAN -> THINK -> ACT -> OBSERVE -> VALIDATE -> COMPLETE` using sandboxed tools (`kb_search`, `read_document`, `calculate`, `analyse_spreadsheet`, `generate_report`, `vision_analysis`) with human approval gates for write/delete tools.
- **Report Center & Approval Governance (`backend/report/`)**: Generates formatted PDF, DOCX, and XLSX reports; enforces `ApprovalManager` pending/approved/rejected state and backend `download_report()` blocking.
- **Database Security (`backend/db_encryption.py`, `backend/db_backup.py`)**: Live SQLCipher 4 (`sqlcipher3.dbapi2`) encryption for application-owned SQLite databases, WAL-safe online snapshots, and integrity-verified encrypted `.tar.gz.enc` backups.
