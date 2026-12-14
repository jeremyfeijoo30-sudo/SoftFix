@echo off
title SoftFix - Taller Tecnico, Inventario y Caja
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [SoftFix] Creando entorno virtual...
    python -m venv .venv
    .venv\Scripts\python.exe -m pip install --upgrade pip
    .venv\Scripts\python.exe -m pip install -r requirements.txt
)

echo [SoftFix] Iniciando servidor local en http://127.0.0.1:8050 ...
start "" cmd /c "timeout /t 2 >nul & start http://127.0.0.1:8050"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8050
pause
