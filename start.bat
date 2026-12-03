@echo off
title SOVEREIGN AI Workbench

echo.
echo  ==========================================
echo   SOVEREIGN AI - ON-PREMISE WORKBENCH
echo  ==========================================
echo.

REM Check if Ollama is already running
curl -s http://localhost:11434/api/tags >nul 2>&1
if %errorlevel% == 0 (
    echo  [OK] Ollama is already running on port 11434
) else (
    echo  [INFO] Starting Ollama in background...
    start /B ollama serve
    timeout /t 3 /nobreak >nul
    echo  [OK] Ollama started
)

echo.
echo  [INFO] Launching SOVEREIGN frontend...
echo  [INFO] Open browser at: http://localhost:8501
echo.

cd /d "%~dp0"

REM Prefer the project virtual environment (packages installed there)
if exist ".venv\Scripts\python.exe" (
    set "PYCMD=.venv\Scripts\python.exe"
) else (
    set "PYCMD=python"
)

%PYCMD% -m streamlit run frontend/app.py ^
    --server.headless true ^
    --server.port 8501 ^
    --browser.gatherUsageStats false ^
    --server.enableCORS false

pause
