# SOVEREIGN — Secure On-Premise Multimodal Agentic AI Workbench

**SOVEREIGN** is an offline-first, locally deployable multimodal Agentic AI Workbench engineered for critical industries (oil & gas refineries, energy, PSUs, defence, heavy engineering, and manufacturing) where confidential data must remain strictly on-premise.

## Key Capabilities

- **100% Local AI Inference (Ollama)**: Zero cloud AI APIs (`openai`, `anthropic`, `google.generativeai`, `bedrock` prohibited). Enforces loopback/on-premise endpoints and suppresses external proxy/telemetry leakage (`NO_PROXY`, `ANONYMIZED_TELEMETRY=False`).
- **Intelligent Local Model Router**: Routes requests across `qwen3:4b` (reasoning), `llama3.2:latest` (general/planning), `qwen2.5-coder:3b` (coding), `moondream:1.8b` (vision), and `nomic-embed-text:latest` (embeddings), with `/api/ps` load detection, latency/error tracking, and memory-conscious model eviction.
- **Multimodal Intelligence**:
  - **Documents**: PDF (native + Tesseract OCR), DOCX (paragraphs + tables), TXT, CSV, multi-sheet XLSX.
  - **Images**: Local visual inspection via `moondream:1.8b` + Tesseract OCR.
  - **Spreadsheets**: Multi-sheet preview, missing-value detection, deterministic pandas statistics, charts, and AI analysis.
- **Local RAG Knowledge Base**: Chunking with page/sheet provenance, local embeddings (`nomic-embed-text:latest`), ChromaDB persistent storage, semantic search, and grounded Q&A.
- **Agentic Workflow Engine**: `PLAN → THINK → ACT → OBSERVE → VALIDATE → COMPLETE` orchestration across `kb_search`, `read_document`, `calculate` (AST-sandboxed), `analyse_spreadsheet`, `vision_analysis`, and `generate_report` with human-in-the-loop approval gates.
- **Enterprise Reporting & Approvals**: Branded PDF, DOCX, and XLSX report generation; backend-enforced `ApprovalManager` blocking downloads until approved by a `Reviewer` or `Administrator`.
- **Security & Database Hardening**: PBKDF2-SHA256 authentication (100k iterations), RBAC (`administrator`, `analyst`, `reviewer`), live **SQLCipher 4** database encryption (`sqlcipher3.dbapi2` / `rotki-pysqlcipher3`), WAL-safe snapshots, and encrypted `.tar.gz.enc` backups.

## Quick Start (Windows PowerShell)

```powershell
cd "C:\Users\Thamira\OneDrive\Desktop\LLM\sovereign-ai-workbench"

# 1. Install dependencies (or pass -Wheelhouse .\wheelhouse for offline install)
.\deploy\install.ps1

# 2. Generate database encryption key & create initial Administrator
.\deploy\configure.ps1 -Action generate-key
.\deploy\configure.ps1 -Action setup-admin

# 3. Verify system health & local Ollama models
.\deploy\health_check.ps1

# 4. Launch SOVEREIGN (http://localhost:8501)
.\deploy\start.ps1
```

## Documentation Index

- [Project Architecture](PROJECT_ARCHITECTURE.md)
- [Installation Guide](INSTALLATION_GUIDE.md)
- [User Guide](USER_GUIDE.md)
- [Administrator Guide](ADMIN_GUIDE.md)
- [Security Architecture](SECURITY_ARCHITECTURE.md)
- [Offline Deployment Guide](OFFLINE_DEPLOYMENT_GUIDE.md)
- [Model Configuration](MODEL_CONFIGURATION.md)
- [Agent Workflow Guide](AGENT_WORKFLOW_GUIDE.md)
- [Database Backup & Recovery](DATABASE_BACKUP_RECOVERY.md)
- [Demo Guide](DEMO_GUIDE.md)
- [Final Project Completion Report](FINAL_PROJECT_COMPLETION_REPORT.md)
