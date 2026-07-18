@echo off
setlocal
title Instalar CONTROL PDF - Gouvia SA
color 0B

set "APPNAME=CONTROL PDF - Gouvia SA"
set "INSTALL_DIR=%LOCALAPPDATA%\Programs\UnirPDF_Gouvia"
set "SRC=%~dp0UnirPDF_Gouvia.exe"

echo ==============================================
echo        INSTALAR  -  CONTROL PDF
echo             GOUVIA S.A.
echo ==============================================
echo.

if not exist "%SRC%" (
    echo  ERROR: No se encontro UnirPDF_Gouvia.exe junto a este instalador.
    echo  Copia toda la carpeta del pendrive y vuelve a intentarlo.
    echo.
    pause
    exit /b 1
)

echo  Instalando en:
echo    %INSTALL_DIR%
echo.

if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
copy /y "%SRC%" "%INSTALL_DIR%\UnirPDF_Gouvia.exe" >nul
copy /y "%~dp0Desinstalar.bat" "%INSTALL_DIR%\Desinstalar.bat" >nul

echo  Creando accesos directos (Escritorio y Menu Inicio)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$w=New-Object -ComObject WScript.Shell; $t='%INSTALL_DIR%\UnirPDF_Gouvia.exe'; foreach($p in @(([Environment]::GetFolderPath('Programs')+'\CONTROL PDF - Gouvia SA.lnk'),([Environment]::GetFolderPath('Desktop')+'\CONTROL PDF - Gouvia SA.lnk'))){ $s=$w.CreateShortcut($p); $s.TargetPath=$t; $s.IconLocation=$t; $s.WorkingDirectory='%INSTALL_DIR%'; $s.Description='CONTROL PDF - Gouvia SA'; $s.Save() }"

echo  Registrando en 'Agregar o quitar programas'...
set "REGK=HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\UnirPDFGouvia"
reg add "%REGK%" /v DisplayName     /t REG_SZ    /d "CONTROL PDF - Gouvia SA"               /f >nul
reg add "%REGK%" /v DisplayIcon     /t REG_SZ    /d "%INSTALL_DIR%\UnirPDF_Gouvia.exe"   /f >nul
reg add "%REGK%" /v DisplayVersion  /t REG_SZ    /d "1.0"                                /f >nul
reg add "%REGK%" /v Publisher       /t REG_SZ    /d "Gouvia SA (by lcorbo)"              /f >nul
reg add "%REGK%" /v InstallLocation /t REG_SZ    /d "%INSTALL_DIR%"                      /f >nul
reg add "%REGK%" /v UninstallString /t REG_SZ    /d "\"%INSTALL_DIR%\Desinstalar.bat\""  /f >nul
reg add "%REGK%" /v NoModify        /t REG_DWORD /d 1                                    /f >nul
reg add "%REGK%" /v NoRepair        /t REG_DWORD /d 1                                    /f >nul

echo.
echo  ============================================
echo   Instalacion completada correctamente.
echo   Acceso directo creado en el Escritorio.
echo  ============================================
echo.
choice /c SN /n /m "Abrir CONTROL PDF - Gouvia SA ahora? (S/N): "
if errorlevel 2 goto :end
start "" "%INSTALL_DIR%\UnirPDF_Gouvia.exe"
:end
endlocal
