@echo off
setlocal
title Instalar CONTROL PDF
color 0A

set "APPNAME=CONTROL PDF"
set "INSTALL_DIR=%LOCALAPPDATA%\Programs\UnirPDF"
set "SRC=%~dp0UnirPDF.exe"

echo ==============================================
echo             INSTALAR  -  CONTROL PDF
echo               by Lucas Corbo
echo ==============================================
echo.

if not exist "%SRC%" (
    echo  ERROR: No se encontro UnirPDF.exe junto a este instalador.
    echo  Copia toda la carpeta del pendrive y vuelve a intentarlo.
    echo.
    pause
    exit /b 1
)

echo  Instalando en:
echo    %INSTALL_DIR%
echo.

if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
copy /y "%SRC%" "%INSTALL_DIR%\UnirPDF.exe" >nul
copy /y "%~dp0Desinstalar.bat" "%INSTALL_DIR%\Desinstalar.bat" >nul

echo  Creando accesos directos (Escritorio y Menu Inicio)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$w=New-Object -ComObject WScript.Shell; $t='%INSTALL_DIR%\UnirPDF.exe'; foreach($p in @(([Environment]::GetFolderPath('Programs')+'\CONTROL PDF.lnk'),([Environment]::GetFolderPath('Desktop')+'\CONTROL PDF.lnk'))){ $s=$w.CreateShortcut($p); $s.TargetPath=$t; $s.IconLocation=$t; $s.WorkingDirectory='%INSTALL_DIR%'; $s.Description='CONTROL PDF - herramientas PDF'; $s.Save() }"

echo  Registrando en 'Agregar o quitar programas'...
set "REGK=HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\UnirPDF"
reg add "%REGK%" /v DisplayName     /t REG_SZ    /d "CONTROL PDF"                          /f >nul
reg add "%REGK%" /v DisplayIcon     /t REG_SZ    /d "%INSTALL_DIR%\UnirPDF.exe"         /f >nul
reg add "%REGK%" /v DisplayVersion  /t REG_SZ    /d "1.0"                               /f >nul
reg add "%REGK%" /v Publisher       /t REG_SZ    /d "Lucas Corbo"                       /f >nul
reg add "%REGK%" /v InstallLocation /t REG_SZ    /d "%INSTALL_DIR%"                     /f >nul
reg add "%REGK%" /v UninstallString /t REG_SZ    /d "\"%INSTALL_DIR%\Desinstalar.bat\"" /f >nul
reg add "%REGK%" /v NoModify        /t REG_DWORD /d 1                                   /f >nul
reg add "%REGK%" /v NoRepair        /t REG_DWORD /d 1                                   /f >nul

echo.
echo  ============================================
echo   Instalacion completada correctamente.
echo   Acceso directo creado en el Escritorio.
echo  ============================================
echo.
choice /c SN /n /m "Abrir CONTROL PDF ahora? (S/N): "
if errorlevel 2 goto :end
start "" "%INSTALL_DIR%\UnirPDF.exe"
:end
endlocal
