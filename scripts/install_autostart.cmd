@echo off
rem One-click installer for the boot supervisor task (AIDrama-Stack).
rem ASCII only, CRLF line endings - cmd.exe requires CRLF.
rem Registers the task as the current user (S4U, runs at startup with no login
rem and no stored password) so that pm2 processes stay owned by you.
setlocal
set "TASK=AIDrama-Stack"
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
echo === install_autostart %DATE% %TIME% ===
net session >nul 2>&1
if %errorlevel% neq 0 goto notadmin
echo Elevation OK.

set "REG=%HERE%register_task.ps1"
if not exist "%REG%" goto noreg

powershell -NoProfile -ExecutionPolicy Bypass -File "%REG%"
if %errorlevel% neq 0 goto failed

echo.
echo SUCCESS: task %TASK% registered as the current user (S4U).
echo Verify:  powershell -ExecutionPolicy Bypass -File "%HERE%check_stack.ps1"
echo Rehearse: powershell -ExecutionPolicy Bypass -File "%HERE%test_autostart.ps1"
pause
exit /b 0

:noreg
echo ERROR: register_task.ps1 not found next to this file.
pause
exit /b 1

:notadmin
echo ERROR: not running as administrator. Right-click and Run as administrator.
pause
exit /b 1

:failed
echo ERROR: registration failed with exit code %errorlevel%.
pause
exit /b 1