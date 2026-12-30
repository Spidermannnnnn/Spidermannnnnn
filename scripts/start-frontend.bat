@echo off
setlocal

for %%I in ("%~dp0..") do set "PROJECT_ROOT=%%~fI"
set "FRONTEND_DIR=%PROJECT_ROOT%\frontend"

if not exist "%FRONTEND_DIR%\package.json" (
    echo Frontend package.json not found: "%FRONTEND_DIR%\package.json"
    pause
    exit /b 1
)

where npm >nul 2>nul
if errorlevel 1 (
    echo npm was not found. Install Node.js and ensure npm is on PATH.
    pause
    exit /b 1
)

if not exist "%FRONTEND_DIR%\node_modules" (
    echo Dependencies are not installed. Run npm ci in the frontend directory first.
    pause
    exit /b 1
)

pushd "%FRONTEND_DIR%"
echo Starting Vite at http://127.0.0.1:5173
npm run dev -- --host 127.0.0.1 --strictPort
set "EXIT_CODE=%ERRORLEVEL%"
popd

if not "%EXIT_CODE%"=="0" (
    echo Frontend stopped with exit code %EXIT_CODE%.
    pause
)
exit /b %EXIT_CODE%
