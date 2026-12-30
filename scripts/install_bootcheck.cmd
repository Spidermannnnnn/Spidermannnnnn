@echo off
rem Register the post-boot verification task (AIDrama-BootCheck) - writes logs\boot_check.latest.log
rem after every startup, no login needed. ASCII only, CRLF line endings.
setlocal
set "HERE=%~dp0"
net session >nul 2>&1
if %errorlevel% neq 0 goto needadmin
powershell -NoProfile -ExecutionPolicy Bypass -File "%HERE%install_bootcheck.ps1"
set "RC=%errorlevel%"
echo.
echo ---- summary ----
echo boot check task: exit %RC%
echo log after reboot: E:\Project\ai_drama_saas\logs\boot_check.latest.log
pause
exit /b %RC%

:needadmin
echo Requesting administrator privileges...
powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
echo If the UAC prompt did not appear, right-click this file and choose Run as administrator.
pause
exit /b 0
