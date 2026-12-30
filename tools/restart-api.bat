@echo off
chcp 65001 >nul
rem ============================================================
rem  restart-api.bat  -- Launcher for restart-api.ps1 (backend restart)
rem  Double-click to run. UAC elevation is handled inside the ps1.
rem ============================================================

set "PS1=E:\Project\ai_drama_saas\tools\restart-api.ps1"

if not exist "%PS1%" (
    echo [ERROR] Script not found: %PS1%
    pause & exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"
pause
