@echo off
REM elevated wrapper: preflight + (optional) cold reboot for boot acceptance
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0finalize_reboot.ps1" %*
echo.
pause
