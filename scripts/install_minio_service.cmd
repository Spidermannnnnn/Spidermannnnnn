@echo off
rem Promote MinIO from plan-task+supervisor to a Windows service (AIDramaMinio).
rem Disables the old guard task AIDrama-Stack (kept for rollback). ASCII only, CRLF.
setlocal
set "HERE=%~dp0"
net session >nul 2>&1
if %errorlevel% neq 0 goto needadmin
powershell -NoProfile -ExecutionPolicy Bypass -File "%HERE%install_minio_service.ps1"
set "RC=%errorlevel%"
echo.
echo ---- summary ----
echo minio service install: exit %RC%
echo verify: powershell -ExecutionPolicy Bypass -File "%HERE%check_stack.ps1" -ExpectBoot
pause
exit /b %RC%

:needadmin
echo Requesting administrator privileges...
powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
echo If the UAC prompt did not appear, right-click this file and choose Run as administrator.
pause
exit /b 0
