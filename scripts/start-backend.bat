@echo off
setlocal

for %%I in ("%~dp0..") do set "PROJECT_ROOT=%%~fI"
set "BACKEND_DIR=%PROJECT_ROOT%\backend"

if not exist "%BACKEND_DIR%\src\main.py" (
    echo Backend entry point not found: "%BACKEND_DIR%\src\main.py"
    pause
    exit /b 1
)

if not exist "%BACKEND_DIR%\.env" (
    echo Backend configuration not found: "%BACKEND_DIR%\.env"
    echo Create backend\.env with the required database, Redis, and MinIO settings.
    pause
    exit /b 1
)

if exist "%BACKEND_DIR%\.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%BACKEND_DIR%\.venv\Scripts\python.exe"
) else (
    set "PYTHON_EXE=python"
)

pushd "%BACKEND_DIR%"
echo Starting FastAPI at http://127.0.0.1:8001
"%PYTHON_EXE%" -m uvicorn src.main:app --host 127.0.0.1 --port 8001 --reload
set "EXIT_CODE=%ERRORLEVEL%"
popd

if not "%EXIT_CODE%"=="0" (
    echo Backend stopped with exit code %EXIT_CODE%.
    pause
)
exit /b %EXIT_CODE%
