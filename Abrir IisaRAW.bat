@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Falta instalar las piezas de la aplicacion.
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "app.pyw"
