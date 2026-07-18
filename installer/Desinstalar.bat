@echo off
setlocal
title Desinstalar CONTROL PDF
color 0C

set "INSTALL_DIR=%LOCALAPPDATA%\Programs\UnirPDF"

echo ==============================================
echo            DESINSTALAR  -  CONTROL PDF
echo ==============================================
echo.
choice /c SN /n /m "Seguro que deseas desinstalar CONTROL PDF? (S/N): "
if errorlevel 2 exit /b 0

echo.
echo  Cerrando la aplicacion si esta abierta...
taskkill /im UnirPDF.exe /f >nul 2>&1

echo  Eliminando accesos directos...
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\CONTROL PDF.lnk" >nul 2>&1
del "%USERPROFILE%\Desktop\CONTROL PDF.lnk" >nul 2>&1

echo  Eliminando registro...
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\UnirPDF" /f >nul 2>&1

echo  Eliminando archivos...
REM se elimina la carpeta desde un proceso aparte (este .bat vive dentro de ella)
start "" /min cmd /c "timeout /t 2 >nul & rmdir /s /q ""%INSTALL_DIR%"""

echo.
echo  CONTROL PDF se ha desinstalado.
echo.
pause
endlocal
