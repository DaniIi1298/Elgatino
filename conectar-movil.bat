@echo off
rem Elgatino - conectar-movil.bat
rem Para conectar un movil nuevo o volver a ver la direccion: arranca el panel si no esta en marcha
rem y abre en el navegador la pagina con el codigo QR y la direccion.
cd /d "%~dp0"
title Elgatino - Conectar un movil
python -c "import sys" >nul 2>&1
if errorlevel 1 (py -3 instalar.py --conectar) else (python instalar.py --conectar)
echo.
pause
