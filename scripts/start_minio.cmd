@echo off
rem Start native MinIO server (removes the Docker/WSL dependency).
rem Idempotent: exits if 127.0.0.1:9005 already accepts connections.
powershell -NoProfile -Command "try { $c=New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1',9005); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>&1
if %errorlevel%==0 exit /b 0
set MINIO_ROOT_USER=drama
set MINIO_ROOT_PASSWORD=Drama@2026
start "" /b "E:\Project\ai_drama_saas\tools\minio\minio.exe" server "E:\Project\ai_drama_saas\.data\minio" --address 127.0.0.1:9005 --console-address 127.0.0.1:9006 >> "E:\Project\ai_drama_saas\.data\minio\minio.log" 2>&1
exit /b 0
