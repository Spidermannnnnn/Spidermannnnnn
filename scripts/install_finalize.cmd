@echo off
rem One double-click: MinIO -> service AIDramaMinio, then register startup task AIDrama-BootCheck.
rem ASCII only, CRLF line endings.
setlocal
set "HERE=%~dp0"
net session >nul 2>&1
if %errorlevel% neq 0 goto needadmin
echo === install_finalize %DATE% %TIME% ===
powershell -NoProfile -ExecutionPolicy Bypass -File "%HERE%install_finalize.ps1"
set "RC=%errorlevel%"
echo.
echo ---- summary ----
echo finalize: exit %RC%
echo after rebooting: type E:\Project\ai_drama_saas\logs\boot_check.latest.log
pause
exit /b %RC%

:needadmin
echo Requesting administrator privileges...
powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
echo If the UAC prompt did not appear, right-click this file and choose Run as administrator.
pause
exit /b 0
