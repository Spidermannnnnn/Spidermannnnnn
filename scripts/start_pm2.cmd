@echo off
rem Ensure the pm2 app stack (8100) is up. Idempotent: exits if 8100 already listens.
rem Logon fallback; the boot path is the AIDrama-Stack scheduled task (SYSTEM, at startup).
powershell -NoProfile -Command "try { $c=New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1',8100); $c.Close(); exit 0 } catch { exit 1 }" >nul 2>&1
if %errorlevel%==0 exit /b 0
set PM2_HOME=C:\Users\HP\.pm2
set PATH=D:\Dowload\Node\node-v22.19.0-win-x64;C:\Users\HP\AppData\Roaming\npm;%PATH%
cd /d E:\Project\ai_drama_saas\backend
pm2 resurrect
if not %errorlevel%==0 pm2 start all
exit /b 0
