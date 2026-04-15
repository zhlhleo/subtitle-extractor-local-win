@echo off
setlocal

set "PROJECT_DIR=%~dp0"
cd /d "%PROJECT_DIR%"

where py >nul 2>nul
if %errorlevel%==0 (
  set "PYTHON_BOOTSTRAP=py -3"
) else (
  where python >nul 2>nul
  if not %errorlevel%==0 (
    echo Python 3 not found. Please install Python 3 first.
    pause
    exit /b 1
  )
  set "PYTHON_BOOTSTRAP=python"
)

if not exist "%PROJECT_DIR%.venv\Scripts\python.exe" (
  %PYTHON_BOOTSTRAP% -m venv .venv
)

"%PROJECT_DIR%.venv\Scripts\pip.exe" install -r requirements.txt
