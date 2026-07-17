@echo off
REM ===================================================================
REM  Edicion GOUVIA SA: compila UnirPDF_Gouvia.exe (tema corporativo)
REM  y arma la carpeta "Instalador_Gouvia" lista para el pendrive.
REM ===================================================================
cd /d "%~dp0"

echo [1/3] Instalando dependencias...
python -m pip install --quiet PySide6 PyMuPDF pypdf pillow pyinstaller

echo [2/3] Generando el icono Gouvia...
python gouvia/generar_icono_gouvia.py

echo [2/3] Compilando UnirPDF_Gouvia.exe (puede tardar unos minutos)...
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "UnirPDF_Gouvia" --icon "gouvia/icon_gouvia.ico" --add-data "gouvia/icon_gouvia.ico;." --add-data "gouvia/theme.json;." --add-data "gouvia/gouvia_logo.png;." app.py

if not exist "dist\UnirPDF_Gouvia.exe" (
    echo  ERROR: fallo la compilacion. Revisa los mensajes anteriores.
    pause
    exit /b 1
)

echo [3/3] Armando la carpeta del instalador...
set "OUT=Instalador_Gouvia"
if exist "%OUT%" rmdir /s /q "%OUT%"
mkdir "%OUT%"
copy /y "dist\UnirPDF_Gouvia.exe"   "%OUT%\UnirPDF_Gouvia.exe" >nul
copy /y "gouvia\Instalar.bat"       "%OUT%\Instalar.bat"       >nul
copy /y "gouvia\Desinstalar.bat"    "%OUT%\Desinstalar.bat"    >nul
copy /y "gouvia\LEEME.txt"          "%OUT%\LEEME.txt"          >nul

echo.
echo  ============================================================
echo   LISTO.  Copia esta carpeta al pendrive:
echo     %CD%\%OUT%
echo.
echo   En el otro PC: doble clic en  Instalar.bat
echo  ============================================================
pause
