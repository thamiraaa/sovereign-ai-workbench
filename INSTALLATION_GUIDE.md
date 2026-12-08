# SOVEREIGN AI Workbench — Installation Guide (Windows)

## 1. Prerequisites

- **Operating System**: Windows 10 / Windows 11 (PowerShell 5.1+)
- **Python**: Python 3.12+ (tested on Python 3.14.6)
- **Local AI Runtime**: [Ollama](https://ollama.com/) running at `http://localhost:11434`
- **OCR Engine**: Tesseract OCR (`winget install UB-Mannheim.TesseractOCR` or `C:\Program Files\Tesseract-OCR\tesseract.exe`)
- **RAM**: 16 GB recommended for running local 3B–4B models sequentially on CPU

## 2. Pull Required Local Ollama Models

```powershell
ollama pull llama3.2:latest
ollama pull qwen3:4b
ollama pull qwen2.5-coder:3b
ollama pull moondream:1.8b
ollama pull nomic-embed-text:latest
ollama list
```

## 3. Automated Installation (PowerShell)

Navigate to the project root and run:

```powershell
cd "C:\Users\Thamira\OneDrive\Desktop\LLM\sovereign-ai-workbench"
.\deploy\install.ps1
```

For air-gapped / offline installation using a pre-staged wheel directory:

```powershell
.\deploy\install.ps1 -Wheelhouse ".\wheelhouse"
```

## 4. Initial Security & Admin Configuration

```powershell
# 1. Generate a 256-bit database encryption key (~/.sovereign/db.key)
.\deploy\configure.ps1 -Action generate-key

# 2. Create the initial Administrator account (min 12-character password)
.\deploy\configure.ps1 -Action setup-admin

# 3. Validate dependencies, paths, databases, Ollama, and models
.\deploy\configure.ps1 -Action validate
```

## 5. Start & Verify

```powershell
.\deploy\health_check.ps1
.\deploy\start.ps1
```

Open your browser at `http://localhost:8501`.
