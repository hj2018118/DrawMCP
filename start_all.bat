@echo off
setlocal EnableExtensions
call "%~dp0_bat_common.bat" || (echo VENV_NOT_FOUND&echo RUN:create_venv_env.bat&exit /b 1)

set "MODE=%~1"
if "%MODE%"=="" set "MODE=mock"

set "CAD_BRIDGE_MODE="
set "CAD_PLUGIN_BASE_URL="
set "MCP_PORT="

if /I "%MODE%"=="mock" (
  set "CAD_BRIDGE_MODE=mock"
  set "MCP_PORT=9100"
) else if /I "%MODE%"=="autocad" (
  set "CAD_BRIDGE_MODE=http"
  set "CAD_PLUGIN_BASE_URL=http://127.0.0.1:56100"
  set "MCP_PORT=9100"
) else if /I "%MODE%"=="zwcad" (
  set "CAD_BRIDGE_MODE=http"
  set "CAD_PLUGIN_BASE_URL=http://127.0.0.1:56101"
  set "MCP_PORT=9102"
) else if /I "%MODE%"=="freecad" (
  set "CAD_BRIDGE_MODE=http"
  set "CAD_PLUGIN_BASE_URL=http://127.0.0.1:56200"
  set "MCP_PORT=9101"
) else (
  echo MODE_INVALID:%MODE%
  echo MODE=mock^|autocad^|zwcad^|freecad
  exit /b 2
)

if not "%~2"=="" set "MCP_PORT=%~2"

pushd "%~dp0"
start "cad_mcp_server %MODE%" "%ComSpec%" /k "\"%PYTHON_EXE%\" -m cad_mcp_server"
timeout /t 2 /nobreak >nul
start "cad_chat_desktop" "%ComSpec%" /k "\"%PYTHON_EXE%\" -m cad_chat_desktop"
popd
