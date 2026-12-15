@echo off
setlocal
cd /d "%~dp0"

py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 (
    echo Se requiere Python 3.11 o posterior. Instala una version compatible y vuelve a ejecutar este archivo.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Preparando el entorno local...
    py -3 -m venv .venv
    if errorlevel 1 (
        echo No se pudo crear el entorno virtual.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" -c "import dotenv, fastapi, lxml, pydantic, uvicorn, docx, pdfplumber, reportlab, pypdfium2; import importlib.util; assert importlib.util.find_spec('weasyprint') is not None" >nul 2>nul
if errorlevel 1 (
    echo Instalando las dependencias de la aplicacion...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo No se pudieron instalar las dependencias.
        pause
        exit /b 1
    )
)

where ollama >nul 2>nul
if errorlevel 1 (
    echo AVISO: Ollama no esta instalado. Instala Ollama y descarga el modelo de OLLAMA_MODEL en .env.
) else (
    echo Verifica que Ollama este iniciado y que tenga descargado el modelo de OLLAMA_MODEL en .env.
)

echo Abriendo el motor local en http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
if errorlevel 1 pause
