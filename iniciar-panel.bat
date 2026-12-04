@echo off
rem Elgatino - iniciar-panel.bat
rem Arranca el panel (server.py) con Python. Deja esta ventana abierta (puede estar minimizada):
rem si se cierra, el movil pierde la conexion. Lo usan el acceso directo de inicio e instalar.py.
cd /d "%~dp0"
title Elgatino
python -c "import sys" >nul 2>&1
if errorlevel 1 (py -3 server.py) else (python server.py)
pause
