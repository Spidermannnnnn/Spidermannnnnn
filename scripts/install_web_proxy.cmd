@echo off
rem One-click installer: nginx front door (dist + /api + /storage) AND the live media service (MediaMTX).
rem The legacy nginx-rtmp 1.14.1 build is NOT installed anymore - MediaMTX replaces it.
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
echo === install_web_proxy %DATE% %TIME% ===
net session >nul 2>&1
if %errorlevel% neq 0 goto notadmin
echo Elevation OK.

set "PS1=%HERE%install_web_proxy.ps1"
if not exist "%PS1%" goto nops1

powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"
set "WEBRC=%errorlevel%"

echo.
echo === install_mediamtx %DATE% %TIME% ===
set "MTX=%HERE%install_mediamtx.ps1"
if not exist "%MTX%" goto nomtx
powershell -NoProfile -ExecutionPolicy Bypass -File "%MTX%"
set "MTXRC=%errorlevel%"

echo.
echo ---- summary ----
echo web proxy (8080): exit %WEBRC%
echo live media (1935/8888/8889/9997): exit %MTXRC%
echo Verify both: powershell -ExecutionPolicy Bypass -File "%HERE%check_stack.ps1"
if not "%WEBRC%"=="0" goto failed
if not "%MTXRC%"=="0" goto failedmtx
pause
exit /b 0

:nomtx
echo WARN: install_mediamtx.ps1 not found, live media service skipped.
pause
exit /b 0

:nops1
echo ERROR: install_web_proxy.ps1 not found next to this file.
pause
exit /b 1

:notadmin
echo ERROR: not running as administrator. Right-click and Run as administrator.
pause
exit /b 1

:failedmtx
echo ERROR: mediamtx install failed with exit code %MTXRC%.
echo log: E:\Project\ai_drama_saas\logs\services\AIDramaMediaMtx.err.log
pause
exit /b 1

:failed
echo ERROR: web proxy install failed with exit code %WEBRC%.
echo nginx error log: E:\Project\ai_drama_saas\tools\nginx\logs\error.log
pause
exit /b 1
