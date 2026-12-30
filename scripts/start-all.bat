@echo off
setlocal

for %%I in ("%~dp0..") do set "PROJECT_ROOT=%%~fI"
pushd "%PROJECT_ROOT%"
if errorlevel 1 (
    echo Could not access project directory: "%PROJECT_ROOT%"
    pause
    exit /b 1
)

if not exist ".env" (
    echo Missing project .env. Copy .env.example to .env and configure it first.
    popd
    pause
    exit /b 1
)

where docker >nul 2>nul
if errorlevel 1 (
    echo Docker was not found. Install and start Docker Desktop first.
    popd
    pause
    exit /b 1
)

docker compose version >nul 2>nul
if errorlevel 1 (
    echo Docker Compose is unavailable. Update Docker Desktop and try again.
    popd
    pause
    exit /b 1
)

docker compose -f docker-compose.yml -f docker-compose.local.yml config --quiet
if errorlevel 1 (
    echo Docker Compose configuration is invalid. Check the project .env file.
    popd
    pause
    exit /b 1
)

echo Starting the complete local stack. The first run may take several minutes.
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
    echo Startup failed with exit code %EXIT_CODE%.
    popd
    pause
    exit /b %EXIT_CODE%
)

docker compose -f docker-compose.yml -f docker-compose.local.yml ps
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
    echo Could not retrieve service status. Exit code %EXIT_CODE%.
    popd
    pause
    exit /b %EXIT_CODE%
)

echo Frontend: http://127.0.0.1:8080
echo API Docs:  http://127.0.0.1:8080/api/docs
echo MinIO:     http://127.0.0.1:9001
popd
exit /b %EXIT_CODE%
