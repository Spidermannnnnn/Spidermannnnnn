@echo off
REM elevated wrapper: restart the python app tier after a code change
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0restart_api_services.ps1" %*
echo.
pause
