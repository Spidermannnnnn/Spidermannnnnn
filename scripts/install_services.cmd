@echo off
rem One-click installer: converts the pm2 app stack into Windows services (NSSM).
rem ASCII only, CRLF line endings - cmd.exe requires CRLF.
setlocal
set "HERE=%~dp0"
net session >nul 2>&1
if %errorlevel% neq 0 goto needadmin
goto install

:needadmin
echo Requesting administrator privileges...
powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
echo If the UAC prompt did not appear, right-click this file and choose Run as administrator.
pause
exit /b 0

:install
echo === install_services %DATE% %TIME% ===
net session >nul 2>&1
if %errorlevel% neq 0 goto notadmin
echo Elevation OK.

set "PS1=%HERE%install_services.ps1"
if not exist "%PS1%" goto nops1

powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"
if %errorlevel% neq 0 goto failed

echo.
echo SUCCESS: AIDramaApi / AIDramaApi8101 / AIDramaCelery / AIDramaWeb are Windows services now.
echo They start on boot with nobody logged in. pm2 stays installed and usable.
echo Verify: powershell -ExecutionPolicy Bypass -File "%HERE%check_stack.ps1" -ExpectBoot
pause
exit /b 0

:nops1
echo ERROR: install_services.ps1 not found next to this file.
pause
exit /b 1

:notadmin
echo ERROR: not running as administrator. Right-click and Run as administrator.
pause
exit /b 1

:failed
echo ERROR: service install failed with exit code %errorlevel%.
echo See E:\Project\ai_drama_saas\logs\services\*.log
pause
exit /b 1
