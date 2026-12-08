@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==================================================
echo   CyberPond - Launching Local Relay & Web UI
echo ==================================================

where uv >nul 2>nul
if %errorlevel%==0 (
  if not exist ".venv" (
    echo Initializing Python environment with uv...
    uv sync
  )
  uv run python start_local_all_in_one.py
  goto :end
)

if exist ".venv\Scripts\python.exe" (
  .venv\Scripts\python.exe start_local_all_in_one.py
  goto :end
)

python start_local_all_in_one.py

:end
pause
