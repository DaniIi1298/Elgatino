@echo off
rem Elgatino - iniciar-panel.bat
rem Arranca el panel (server.py). Se abre sin ventana, con un icono junto al reloj de Windows desde el
rem que se conecta un movil, se ve la actividad o se cierra Elgatino. Lo usan el acceso directo de
rem inicio, instalar.py y conectar-movil.bat. Para verlo en una ventana, como antes: python server.py --consola
cd /d "%~dp0"
title Elgatino
python -c "import sys" >nul 2>&1
if errorlevel 1 (py -3 server.py) else (python server.py)
rem La ventana solo se queda abierta si algo ha fallado, para poder leer el error.
if errorlevel 1 pause
