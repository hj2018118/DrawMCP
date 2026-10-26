@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "ROOT=%~dp0.."
set "SRC=%ROOT%\github_upload"
set "ENVROOT=%ROOT%"
set "CONDA_PKGS_DIRS=%ENVROOT%\.conda_pkgs"
set "CONDA_ENVS_PATH=%ENVROOT%"
if not exist "%CONDA_PKGS_DIRS%" mkdir "%CONDA_PKGS_DIRS%" >nul 2>nul

conda create -y -p "%CONDA_ENVS_PATH%\cad_mcp_py312" --override-channels -c conda-forge --solver classic python=3.12 pyside6
if not %ERRORLEVEL%==0 (
  echo [ERROR] conda create failed
  exit /b 1
)
conda run -p "%CONDA_ENVS_PATH%\cad_mcp_py312" python -m pip install -r "%SRC%\requirements.txt"
if not %ERRORLEVEL%==0 (
  echo [ERROR] pip install requirements failed
  exit /b 1
)
echo [OK] Environment ready: %CONDA_ENVS_PATH%\cad_mcp_py312
