@echo off
setlocal

set "PROJECT_DIR=%~dp0"
set "PYTHON_BIN=%PROJECT_DIR%.venv\Scripts\python.exe"

if not exist "%PYTHON_BIN%" (
  call "%PROJECT_DIR%init.bat"
)

"%PYTHON_BIN%" "%PROJECT_DIR%launcher.py"
