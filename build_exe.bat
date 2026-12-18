@echo off
setlocal
set PROJECT_DIR=%~dp0
set VENV_DIR=%PROJECT_DIR%.venv
set VENV_PY=%VENV_DIR%\Scripts\python.exe
set WORK_DIR=%TEMP%\archboard_build

if not exist "%VENV_PY%" (
    echo Virtual environment not found at %VENV_DIR%
    echo Creating venv and installing requirements...
    python -m venv "%VENV_DIR%"
    "%VENV_DIR%\Scripts\pip.exe" install --upgrade pip
    "%VENV_DIR%\Scripts\pip.exe" install -r "%PROJECT_DIR%requirements.txt"
)

set EXTRA_DATA=
if exist "%PROJECT_DIR%client_secret.json" (
    echo Found root client_secret.json — bundling for 1-click Google Drive login...
    set EXTRA_DATA=--add-data "%PROJECT_DIR%client_secret.json;."
)

echo Building standalone portable ArchBoard.exe...
"%VENV_PY%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name "ArchBoard" ^
    --icon "%PROJECT_DIR%assets\app_icon.ico" ^
    --add-data "%PROJECT_DIR%assets;assets" ^
    %EXTRA_DATA% ^
    --distpath "%PROJECT_DIR%dist" ^
    --workpath "%WORK_DIR%\build" ^
    --specpath "%WORK_DIR%" ^
    --exclude-module PySide6.QtWebEngineCore ^
    --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.QtWebEngineQuick ^
    --exclude-module PySide6.QtQuick ^
    --exclude-module PySide6.QtQuickWidgets ^
    --exclude-module PySide6.QtQml ^
    --exclude-module PySide6.Qt3DCore ^
    --exclude-module PySide6.Qt3DRender ^
    --exclude-module PySide6.Qt3DInput ^
    --exclude-module PySide6.Qt3DLogic ^
    --exclude-module PySide6.Qt3DExtras ^
    --exclude-module PySide6.QtMultimedia ^
    --exclude-module PySide6.QtMultimediaWidgets ^
    --exclude-module PySide6.QtPdf ^
    --exclude-module PySide6.QtPdfWidgets ^
    --exclude-module PySide6.QtSql ^
    --exclude-module PySide6.QtCharts ^
    --exclude-module PySide6.QtDataVisualization ^
    --exclude-module PySide6.QtBluetooth ^
    --exclude-module PySide6.QtNfc ^
    --exclude-module PySide6.QtPositioning ^
    --exclude-module PySide6.QtSensors ^
    --exclude-module PySide6.QtSerialPort ^
    --exclude-module PySide6.QtWebSockets ^
    --exclude-module PySide6.QtTest ^
    --exclude-module onnxruntime ^
    --exclude-module networkx ^
    --exclude-module pymupdf_layout ^
    --exclude-module pymupdf4llm ^
    --exclude-module tkinter ^
    "%PROJECT_DIR%main.py"

if %ERRORLEVEL% NEQ 0 (
    echo Build FAILED!
    exit /b %ERRORLEVEL%
)
echo.
echo Build SUCCESS! Portable EXE saved at:
echo %PROJECT_DIR%dist\ArchBoard.exe
endlocal
