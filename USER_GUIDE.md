# SOVEREIGN AI Workbench — User Guide

## 1. Signing In & Roles

SOVEREIGN enforces Role-Based Access Control (RBAC):
- **Administrator**: Full platform access including User Management, System Settings, Audit Logs, Database Encryption, Backups, and Approvals.
- **Analyst**: Document upload, Knowledge Base indexing/search, AI Workbench, Agentic Workspace, Document/Image/Spreadsheet Intelligence, and Report Generation.
- **Reviewer**: Dashboard, Report viewing/previewing, Approvals queue (Approve / Reject with reason), and downloading approved reports.

On first launch, if no administrator exists, the login page presents an Initial Administrator Setup form.

## 2. Core Workflows

### Dashboard
Displays real-time local health checks (Internet probe, Ollama, installed model count, runtime status), uploaded & indexed document counts, agent execution counts, pending approvals, hardware/storage metrics, and recent audit activity.

### AI Workbench
- Choose **Automatic Routing** or pick a specific local Ollama model.
- Optionally attach a document or image directly to the conversation.
- Enable **Ground with Knowledge Base (RAG)** to answer questions using indexed organizational documents with source citations.

### Document Intelligence
- Upload PDF (native or scanned via Tesseract OCR), DOCX (paragraphs and tables), TXT, CSV, or XLSX files.
- View extraction metrics, preview text, and run targeted analyses (Executive Summary, Key Findings, Risk Identification, Recommended Actions, Custom Question).

### Knowledge Base
- **Index Documents**: Embed extracted documents into ChromaDB using `nomic-embed-text:latest`.
- **Search**: Run semantic similarity search filtered by document or across all indexed files.
- **Ask a Question**: Retrieve top-K passages and generate grounded answers distinguishing retrieved evidence from AI interpretation.

### Image Intelligence
- Upload PNG/JPG images or pick an image from the Document Store.
- Inspect equipment photos and engineering diagrams locally via `moondream:1.8b`, or extract embedded text with Tesseract OCR.

### Spreadsheet Intelligence
- Inspect multi-sheet `.xlsx` workbooks and `.csv` files.
- Review row/column counts, missing-value audits, deterministic pandas summary statistics, interactive bar/line charts, and optional AI commentary.

### Agentic Workspace
- Enter a multi-step objective (or select an industrial preset).
- Watch the agent execute `PLAN → THINK → ACT → OBSERVE → VALIDATE → COMPLETE`.
- Approve or reject sensitive write/delete tool calls when paused at the Human-in-the-Loop gate.
- Inspect execution history and generated report cards.

### Reports & Approvals
- Reports generated manually or by the agent start as **PENDING**.
- Pending and rejected reports are blocked from download at the backend.
- A **Reviewer** or **Administrator** must preview and approve a report in **Approvals** before it can be downloaded.
