@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [1/2] Membuat virtual environment .venv untuk pertama kali...
    python -m venv .venv
    if errorlevel 1 (
        echo Gagal membuat .venv. Pastikan Python 3.11+ sudah terpasang di PATH.
        pause
        exit /b 1
    )
    echo [2/2] Memasang dependency dari requirements.txt...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Gagal memasang dependency.
        pause
        exit /b 1
    )
)
start "" ".venv\Scripts\pythonw.exe" main.py
