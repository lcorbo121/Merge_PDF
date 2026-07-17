@echo off
setlocal
title Desinstalar Unir PDF
color 0C

set "INSTALL_DIR=%LOCALAPPDATA%\Programs\UnirPDF"

echo ==============================================
echo            DESINSTALAR  -  Unir PDF
echo ==============================================
echo.
choice /c SN /n /m "Seguro que deseas desinstalar Unir PDF? (S/N): "
if errorlevel 2 exit /b 0

echo.
echo  Cerrando la aplicacion si esta abierta...
taskkill /im UnirPDF.exe /f >nul 2>&1

echo  Eliminando accesos directos...
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Unir PDF.lnk" >nul 2>&1
del "%USERPROFILE%\Desktop\Unir PDF.lnk" >nul 2>&1

echo  Eliminando registro...
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\UnirPDF" /f >nul 2>&1

echo  Eliminando archivos...
REM se elimina la carpeta desde un proceso aparte (este .bat vive dentro de ella)
start "" /min cmd /c "timeout /t 2 >nul & rmdir /s /q ""%INSTALL_DIR%"""

echo.
echo  Unir PDF se ha desinstalado.
echo.
pause
endlocal
