@echo off
setlocal
rem AI Drama SaaS - start all local services (elevated). Wraps scripts\start_all_services.ps1
set "PS1=%~dp0scripts\start_all_services.ps1"

net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Requesting administrator privileges...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"
echo.
pause