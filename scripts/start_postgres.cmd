@echo off
rem Ensure local PostgreSQL 16 is up on 127.0.0.1:5434 (idempotent).
rem Windows service postgresql-x64-16 is Stopped and cannot be started without admin,
rem so pg_ctl acts as the boot fallback. Run via Task Scheduler at logon.
set PGBIN=D:\Dowload\postgresql\bin
set PGDATA=D:\Dowload\postgresql\data
"%PGBIN%\pg_isready.exe" -h 127.0.0.1 -p 5434 >nul 2>&1
if %errorlevel%==0 exit /b 0
"%PGBIN%\pg_ctl.exe" -D "%PGDATA%" -l "%PGDATA%\startup.log" -w -t 60 start
exit /b %errorlevel%
