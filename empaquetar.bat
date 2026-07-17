@echo off
REM ===================================================================
REM  Compila el .exe y arma la carpeta "Instalador_UnirPDF" lista
REM  para copiar a un pendrive e instalar en cualquier Windows 10/11.
REM ===================================================================
cd /d "%~dp0"

echo [1/4] Instalando dependencias...
python -m pip install --quiet PySide6 PyMuPDF pypdf pillow pyinstaller

echo [2/4] Generando el icono...
python generar_icono.py

echo [3/4] Compilando UnirPDF.exe (puede tardar unos minutos)...
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "UnirPDF" --icon "icon.ico" --add-data "icon.ico;." app.py

if not exist "dist\UnirPDF.exe" (
    echo  ERROR: fallo la compilacion. Revisa los mensajes anteriores.
    pause
    exit /b 1
)

echo [4/4] Armando la carpeta del instalador...
set "OUT=Instalador_UnirPDF"
if exist "%OUT%" rmdir /s /q "%OUT%"
mkdir "%OUT%"
copy /y "dist\UnirPDF.exe"          "%OUT%\UnirPDF.exe"     >nul
copy /y "installer\Instalar.bat"    "%OUT%\Instalar.bat"    >nul
copy /y "installer\Desinstalar.bat" "%OUT%\Desinstalar.bat" >nul
copy /y "installer\LEEME.txt"       "%OUT%\LEEME.txt"       >nul

echo.
echo  ============================================================
echo   LISTO.  Copia esta carpeta al pendrive:
echo     %CD%\%OUT%
echo.
echo   En el otro PC: doble clic en  Instalar.bat
echo  ============================================================
pause
