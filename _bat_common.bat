@echo off
set "ROOT=%~dp0"
set "VENV_DIR=%ROOT%..\_env\.venv312"
if defined CAD_VENV_DIR set "VENV_DIR=%CAD_VENV_DIR%"
set "PYTHON_EXE=%VENV_DIR%\Scripts\python.exe"
if not exist "%PYTHON_EXE%" exit /b 1
