@echo off
setlocal
title Desinstalar CONTROL PDF - Gouvia SA
color 0C

set "INSTALL_DIR=%LOCALAPPDATA%\Programs\UnirPDF_Gouvia"

echo ==============================================
echo      DESINSTALAR  -  CONTROL PDF (Gouvia SA)
echo ==============================================
echo.
choice /c SN /n /m "Seguro que deseas desinstalar CONTROL PDF - Gouvia SA? (S/N): "
if errorlevel 2 exit /b 0

echo.
echo  Cerrando la aplicacion si esta abierta...
taskkill /im UnirPDF_Gouvia.exe /f >nul 2>&1

echo  Eliminando accesos directos...
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\CONTROL PDF - Gouvia SA.lnk" >nul 2>&1
del "%USERPROFILE%\Desktop\CONTROL PDF - Gouvia SA.lnk" >nul 2>&1

echo  Eliminando registro...
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\UnirPDFGouvia" /f >nul 2>&1

echo  Eliminando archivos...
start "" /min cmd /c "timeout /t 2 >nul & rmdir /s /q ""%INSTALL_DIR%"""

echo.
echo  CONTROL PDF - Gouvia SA se ha desinstalado.
echo.
pause
endlocal
