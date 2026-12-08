# SOVEREIGN AI Workbench — End-to-End Demonstration Guide

All demonstration files in `demo_data/` are **100% synthetic** and clearly labeled `[SYNTHETIC DEMO DATA]`.

## Synthetic Dataset (`demo_data/`)

1. `SYNTHETIC_Refinery_CDU4_Inspection_Report.pdf` (2-page inspection report with UT wall-thickness table)
2. `SYNTHETIC_Pump_P104B_Maintenance_History.docx` (Maintenance log table WO-8812 to WO-9788)
3. `SYNTHETIC_PID_CDU4_Overhead_System_Spec.txt` (P&ID instrumentation, interlocks, piping spec)
4. `SYNTHETIC_Safety_Incident_NearMiss_2026.pdf` (Near-miss LEL & LOTO incident report)
5. `SYNTHETIC_Vendor_Quotation_Comparison.xlsx` (3-sheet procurement workbook: `Vendor_Quotes`, `Technical_Specs`, `Lifecycle_Cost`)
6. `SYNTHETIC_Pump_P104B_Inspection_Diagram.png` (Synthetic pump & flange corrosion inspection diagram)

## Step-by-Step Live Demonstration (Demos 1–8)

### Demo 1: Document Ingestion
1. Sign in as an **Analyst** (or **Administrator**).
2. Open **Document Intelligence** and upload `SYNTHETIC_Refinery_CDU4_Inspection_Report.pdf` and `SYNTHETIC_Pump_P104B_Maintenance_History.docx`.
3. Verify extraction metrics (2 pages / 252 words; DOCX table extraction) and open **Knowledge Base → Index Documents → Index All Eligible Documents**.

### Demo 2: Knowledge Retrieval (RAG)
1. In **Knowledge Base → Ask a Question**, enter:
   `What inspection findings are documented in this report?`
2. Verify returned answer cites `SYNTHETIC_Refinery_CDU4_Inspection_Report.pdf [Page 1]` / `[Page 2]` (Findings F-01, F-02, F-03).

### Demo 3: Multimodal Image Analysis
1. Open **Image Intelligence** and upload `SYNTHETIC_Pump_P104B_Inspection_Diagram.png`.
2. Click **Analyse Image** (`moondream:1.8b`) and inspect the **LIVE** local inference output and Tesseract OCR text.

### Demo 4: Spreadsheet Analysis
1. Open **Spreadsheet Intelligence** and upload `SYNTHETIC_Vendor_Quotation_Comparison.xlsx`.
2. Switch between `Vendor_Quotes`, `Technical_Specs`, and `Lifecycle_Cost`; verify deterministic pandas statistics, missing-value check, bar chart comparison, and local AI analysis.

### Demo 5 & Demo 6: Agentic Workflow & Report Generation
1. Open **Agentic Workspace** and submit:
   `Analyze the inspection report, identify documented findings, compare them with the maintenance history, and prepare a report with evidence-backed recommendations.`
2. Observe `PLAN → THINK → ACT → OBSERVE`, approve `generate_report` at the human-in-the-loop gate, and inspect the generated report card (`PENDING` status).

### Demo 7: Security, RBAC & Approvals
1. Verify Analyst cannot approve reports or open **Audit Logs** / **System Settings**.
2. Sign out and sign in as a **Reviewer**.
3. Open **Approvals**, preview the generated report, click **Approve Report**, and verify download unlocks only after approval.
4. Sign in as **Administrator** and inspect **Audit Logs** (`audit.db` + `auth.db`).

### Demo 8: Offline / Air-Gapped Operation
1. Disable Wi-Fi / Ethernet on the host while keeping local Ollama running (`http://localhost:11434`).
2. Refresh **Dashboard** → Internet probe shows `OFFLINE`, Ollama shows `ONLINE`, and Demos 1–6 continue working with zero external requests.
