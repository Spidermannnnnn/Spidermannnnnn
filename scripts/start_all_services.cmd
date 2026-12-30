@echo off
REM elevated wrapper: start stopped local services without restarting Running ones
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_all_services.ps1" %*
echo.
pause
