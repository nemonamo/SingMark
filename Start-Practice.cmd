@echo off
cd /d "%~dp0"
if exist "%~dp0.venv\Scripts\pythonw.exe" (
  start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0app.py"
  exit /b 0
)
python -c "import PySide6" >nul 2>&1
if errorlevel 1 (
  echo PySide6 is required. Run: python -m pip install -r requirements.txt
  pause
  exit /b 1
)
start "" pythonw "%~dp0app.py"
