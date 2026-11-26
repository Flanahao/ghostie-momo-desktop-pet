@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.ps1 first. See README_CN.md.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" launch_saved.py
if errorlevel 1 pause
