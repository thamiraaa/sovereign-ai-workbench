# SOVEREIGN AI Workbench — Offline Deployment Guide

## 1. Pre-Provisioning Checklist (Before Air-Gapping)

On a connected staging workstation matching the target Windows/Python architecture (Windows x64, Python 3.14):

1. **Download Python Wheelhouse**:
   ```powershell
   mkdir wheelhouse
   .\.venv\Scripts\python.exe -m pip download -r requirements.txt -d .\wheelhouse
   ```
2. **Pull Local Ollama Models**:
   ```powershell
   ollama pull llama3.2:latest
   ollama pull qwen3:4b
   ollama pull qwen2.5-coder:3b
   ollama pull moondream:1.8b
   ollama pull nomic-embed-text:latest
   ```
   Copy `%USERPROFILE%\.ollama\models` to the air-gapped host if Ollama models cannot be pulled there.
3. **Stage Tesseract OCR Installer**:
   Package the offline Tesseract OCR installer (`C:\Program Files\Tesseract-OCR\tesseract.exe`).

## 2. Offline Target Installation (Zero Internet)

```powershell
cd "C:\path\to\sovereign-ai-workbench"

# 1. Install offline from local wheelhouse
.\deploy\install.ps1 -Wheelhouse ".\wheelhouse"

# 2. Generate DB encryption key & initial admin
.\deploy\configure.ps1 -Action generate-key
.\deploy\configure.ps1 -Action setup-admin

# 3. Validate offline environment
.\deploy\health_check.ps1
```

## 3. Daily Operations Commands (Windows PowerShell)

```powershell
# Start Ollama (if not running as a Windows service)
ollama serve

# Start SOVEREIGN
.\deploy\start.ps1

# Run Health Check
.\deploy\health_check.ps1

# Create Encrypted Verified Backup
.\deploy\backup.ps1 -Description "Daily backup" -Verify

# Safe Restore to Staging
.\deploy\restore.ps1 -BackupPath ".\logs\backups\backup_<timestamp>.tar.gz.enc"

# Stop SOVEREIGN
.\deploy\stop.ps1
```

## 4. What Depends on Pre-Provisioned Dependencies

- Python packages in `.venv` (including `rotki-pysqlcipher3`, `cryptography`, `chromadb`, `streamlit`, `fastapi`, `reportlab`, `python-docx`, `openpyxl`, `pandas`, `pymupdf`, `pytesseract`).
- Ollama binary and pre-pulled GGUF model blobs (`qwen3:4b`, `llama3.2:latest`, `qwen2.5-coder:3b`, `moondream:1.8b`, `nomic-embed-text:latest`).
- Tesseract OCR executable (`C:\Program Files\Tesseract-OCR\tesseract.exe`).
During normal runtime operation, zero internet connectivity is required.
