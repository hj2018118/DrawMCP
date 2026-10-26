@echo off
setlocal EnableExtensions
set "ROOT=%~dp0"
pushd "%ROOT%"

set "VENV_DIR=%ROOT%..\_env\.venv312"
if defined CAD_VENV_DIR set "VENV_DIR=%CAD_VENV_DIR%"

set "PY_CMD=py -3.12"
%PY_CMD% -c "import sys" >nul 2>nul || set "PY_CMD=py -3.13"
%PY_CMD% -c "import sys" >nul 2>nul || set "PY_CMD=py -3.11"
%PY_CMD% -c "import sys" >nul 2>nul || set "PY_CMD=py -3.10"
%PY_CMD% -c "import sys" >nul 2>nul || set "PY_CMD=py -3.9"
%PY_CMD% -c "import sys" >nul 2>nul || set "PY_CMD=py"
%PY_CMD% -c "import sys" >nul 2>nul || (echo PY_NOT_FOUND&popd&exit /b 1)

if not exist "%VENV_DIR%\Scripts\python.exe" (
  %PY_CMD% -m venv "%VENV_DIR%" || (popd&exit /b 1)
)

"%VENV_DIR%\Scripts\python.exe" -m pip install -U pip || (popd&exit /b 1)
"%VENV_DIR%\Scripts\python.exe" -m pip install -r "%ROOT%requirements.txt" || (popd&exit /b 1)

popd
echo OK:%VENV_DIR%
