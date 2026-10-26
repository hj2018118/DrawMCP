@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

call "%~dp0_bat_common.bat" || (echo VENV_NOT_FOUND&echo RUN:create_venv_env.bat&exit /b 1)

set "ONLY="
set "NOGUI="
set "MODE=http"
:parse
if "%~1"=="" goto :parsed
if /i "%~1"=="--no-gui" ( set "NOGUI=1" & shift & goto :parse )
if /i "%~1"=="--only"   ( set "ONLY=%~2" & shift & shift & goto :parse )
if /i "%~1"=="--mock"   ( set "MODE=mock" & shift & goto :parse )
echo ARG_INVALID:%~1
echo USAGE: run_cad_mcp.bat [--mock] [--no-gui] [--only autocad^|zwcad^|freecad]
exit /b 2
:parsed

pushd "%~dp0"

if /i "%MODE%"=="mock" (
  start "cad_mcp_server mock" "%ComSpec%" /k "set CAD_BRIDGE_MODE=mock&& set MCP_PORT=9100&& \"%PYTHON_EXE%\" -m cad_mcp_server"
) else (
  if not defined ONLY (
    start "cad_mcp_server autocad" "%ComSpec%" /k "set CAD_BRIDGE_MODE=http&& set CAD_PLUGIN_BASE_URL=http://127.0.0.1:56100&& set MCP_PORT=9100&& \"%PYTHON_EXE%\" -m cad_mcp_server"
    start "cad_mcp_server freecad" "%ComSpec%" /k "set CAD_BRIDGE_MODE=http&& set CAD_PLUGIN_BASE_URL=http://127.0.0.1:56200&& set MCP_PORT=9101&& \"%PYTHON_EXE%\" -m cad_mcp_server"
    start "cad_mcp_server zwcad" "%ComSpec%" /k "set CAD_BRIDGE_MODE=http&& set CAD_PLUGIN_BASE_URL=http://127.0.0.1:56101&& set MCP_PORT=9102&& \"%PYTHON_EXE%\" -m cad_mcp_server"
  ) else if /i "%ONLY%"=="autocad" (
    start "cad_mcp_server autocad" "%ComSpec%" /k "set CAD_BRIDGE_MODE=http&& set CAD_PLUGIN_BASE_URL=http://127.0.0.1:56100&& set MCP_PORT=9100&& \"%PYTHON_EXE%\" -m cad_mcp_server"
  ) else if /i "%ONLY%"=="freecad" (
    start "cad_mcp_server freecad" "%ComSpec%" /k "set CAD_BRIDGE_MODE=http&& set CAD_PLUGIN_BASE_URL=http://127.0.0.1:56200&& set MCP_PORT=9101&& \"%PYTHON_EXE%\" -m cad_mcp_server"
  ) else if /i "%ONLY%"=="zwcad" (
    start "cad_mcp_server zwcad" "%ComSpec%" /k "set CAD_BRIDGE_MODE=http&& set CAD_PLUGIN_BASE_URL=http://127.0.0.1:56101&& set MCP_PORT=9102&& \"%PYTHON_EXE%\" -m cad_mcp_server"
  ) else (
    echo ONLY_INVALID:%ONLY%
    exit /b 2
  )
)

if not defined NOGUI (
  timeout /t 2 /nobreak >nul
  start "cad_chat_desktop" "%ComSpec%" /k "\"%PYTHON_EXE%\" -m cad_chat_desktop"
)

popd
