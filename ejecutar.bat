@echo off
REM Lanzador de la aplicacion Unir PDF
cd /d "%~dp0"
python app.py
if errorlevel 1 pause
