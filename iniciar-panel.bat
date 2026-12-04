@echo off
rem Arranca Elgatino. Deja esta ventana abierta (puede estar minimizada).
cd /d "%~dp0"
title Elgatino
python -c "import sys" >nul 2>&1
if errorlevel 1 (py -3 server.py) else (python server.py)
pause
