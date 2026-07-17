@echo off
REM ===================================================================
REM  Genera el ejecutable UnirPDF.exe (con icono) en la carpeta dist\
REM ===================================================================
cd /d "%~dp0"

echo Instalando dependencias necesarias...
python -m pip install --quiet PySide6 PyMuPDF pypdf pillow pyinstaller

echo Generando el icono...
python generar_icono.py

echo Compilando el ejecutable (esto puede tardar unos minutos)...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name "UnirPDF" ^
    --icon "icon.ico" ^
    --add-data "icon.ico;." ^
    app.py

echo.
if exist "dist\UnirPDF.exe" (
    echo  Ejecutable generado en:  dist\UnirPDF.exe
) else (
    echo  ERROR: no se genero el ejecutable. Revisa los mensajes de arriba.
)
pause
