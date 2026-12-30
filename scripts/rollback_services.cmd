@echo off
rem Rollback: remove the Windows services and give the apps back to pm2.
rem Must run elevated. ASCII only, CRLF.
setlocal
set "HERE=%~dp0"
set "NSSM=E:\Project\ai_drama_saas\tools\nssm\nssm.exe"
set "PM2=C:\Users\HP\AppData\Roaming\npm\pm2.cmd"
net session >nul 2>&1
if %errorlevel% neq 0 goto needadmin
goto work

:needadmin
echo Requesting administrator privileges...
powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
pause
exit /b 0

:work
echo === rollback_services %DATE% %TIME% ===
for %%S in (AIDramaApi AIDramaApi8101 AIDramaCelery AIDramaWeb) do call :rm %%S
echo.
echo restoring pm2 dump...
set "PM2_HOME=C:\Users\HP\.pm2"
if exist "C:\Users\HP\.pm2\dump.pm2.bak_pre_services" copy /y "C:\Users\HP\.pm2\dump.pm2.bak_pre_services" "C:\Users\HP\.pm2\dump.pm2" >nul
call "%PM2%" resurrect
echo.
echo Done. Apps are back under pm2 (log in and run: pm2 list).
pause
exit /b 0

:rm
echo removing service %1 ...
"%NSSM%" stop %1 >nul 2>&1
"%NSSM%" remove %1 confirm >nul 2>&1
exit /b 0
