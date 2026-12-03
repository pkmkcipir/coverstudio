@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [INFO] Menyiapkan lingkungan pertama kali...
    python -m venv .venv
    .venv\Scripts\pip.exe install -r requirements.txt
)

start "" .venv\Scripts\pythonw.exe -m src.main
