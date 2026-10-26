@echo off
setlocal EnableExtensions
call "%~dp0_bat_common.bat" || (echo VENV_NOT_FOUND&echo RUN:create_venv_env.bat&exit /b 1)
pushd "%~dp0"
"%PYTHON_EXE%" -m cad_chat_desktop
popd
