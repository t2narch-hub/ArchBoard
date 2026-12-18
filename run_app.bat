@echo off
setlocal
set PROJECT_DIR=%~dp0
set VENV_PY=%PROJECT_DIR%.venv\Scripts\python.exe

if not exist "%VENV_PY%" (
    python -m venv "%PROJECT_DIR%.venv"
    "%PROJECT_DIR%.venv\Scripts\pip.exe" install -r "%PROJECT_DIR%requirements.txt"
)

"%VENV_PY%" "%PROJECT_DIR%main.py" %*
endlocal
