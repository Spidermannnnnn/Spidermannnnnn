@echo off
set PM2_HOME=C:\Users\HP\.pm2
set NODE_DIR=D:\Dowload\Node\node-v22.19.0-win-x64
set PATH=%NODE_DIR%;%APPDATA%\npm;%SystemRoot%\System32;%SystemRoot%
set PM2=%APPDATA%\npm\pm2.cmd
echo [%DATE% %TIME%] resurrect start user=%USERNAME% >> "E:\Project\ai_drama_saas\logs\pm2_boot.log"
where node >> "E:\Project\ai_drama_saas\logs\pm2_boot.log" 2>&1
if not exist "%PM2%" goto :fallback
"%PM2%" resurrect >> "E:\Project\ai_drama_saas\logs\pm2_boot.log" 2>&1
goto :done
:fallback
echo pm2.cmd missing, fallback to global >> "E:\Project\ai_drama_saas\logs\pm2_boot.log"
call pm2 resurrect >> "E:\Project\ai_drama_saas\logs\pm2_boot.log" 2>&1
:done
echo [%DATE% %TIME%] done exit=%ERRORLEVEL% >> "E:\Project\ai_drama_saas\logs\pm2_boot.log"
