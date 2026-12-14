@echo off
setlocal
cd /d "%~dp0"
if not exist .venv (
  echo [ClipRush] Creating Python virtual environment...
  python -m venv .venv
  call .venv\Scripts\activate.bat
  echo [ClipRush] Installing required packages...
  python -m pip install -r requirements.txt
) else (
  call .venv\Scripts\activate.bat
)
echo [ClipRush] Launching ClipRush Studio at http://127.0.0.1:8000 ...
start "" "http://127.0.0.1:8000"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
