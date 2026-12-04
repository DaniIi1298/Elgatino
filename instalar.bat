@echo off
rem Elgatino - instalar.bat
rem Instalacion en Windows: doble clic y sigue las preguntas. Comprueba que hay Python 3.8 o
rem superior (si no, ofrece instalarlo con winget) y lanza instalar.py, que hace el resto.
cd /d "%~dp0"
title Elgatino - Instalacion

set "PY="
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1 && set "PY=python"
if not defined PY py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >nul 2>&1 && set "PY=py -3"
if defined PY goto :run

echo.
echo  No se ha encontrado Python 3.8 o superior, que es lo unico que necesita Elgatino.
echo.
where winget >nul 2>&1
if errorlevel 1 goto :manual
choice /c SN /m " Instalarlo ahora con winget (el instalador de Windows)"
if errorlevel 2 goto :manual
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
echo.
echo  Listo. Cierra esta ventana y vuelve a abrir instalar.bat.
pause
exit /b

:manual
echo  Descargalo de https://www.python.org/downloads/ y, al instalar, marca "Add python.exe to PATH".
echo  Despues vuelve a abrir instalar.bat.
start "" https://www.python.org/downloads/
pause
exit /b

:run
%PY% instalar.py
pause
