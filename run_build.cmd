@echo off
chcp 65001 >nul
setlocal
cd /d %~dp0
set "ROOT=%CD%"
set "PY=%ROOT%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
set "DST=%ROOT%\src\core\generate_drama.py"
if not exist "%ROOT%\src\core" mkdir "%ROOT%\src\core" 2>nul

echo.
echo [1/5] shots
set "N=0"
for %%i in ("%ROOT%\assets\shots\*.png") do set /a N+=1
for %%i in ("%ROOT%\assets\shots\*.mp4") do set /a N+=1
echo   shots = %N%   (png+mp4, mp4 wins)

echo [2/5] gpu / ffmpeg / venv
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>nul
if errorlevel 1 echo   no nvidia-smi, CPU only
echo   PY = %PY%

echo [3/5] GUARD  (bom / bang / oldword / card / pct / venv)
set "GUARD_FAIL=0"
call :g_bom "%~f0" "SELF"
call :g_bom "%DST%" "PY"
call :g_must "%DST%" "returncode != 0"        "BANG"
call :g_ban  "%DST%" "guo zai"                "OLDWORD"
call :g_ban  "%DST%" "Image.new"              "CARD"
call :g_ban  "%DST%" "shen ye shi tang"       "OLDWORD"
call :g_pct
findstr /c:"%%N%%" "%~1" >nul 2>&1
if not errorlevel 1 (echo   [X] pct  :: nested %%N%% found - write single & set "GUARD_FAIL=1" & goto :eof)
findstr /c:"%%PY%%" "%~1" >nul 2>&1
if not errorlevel 1 (echo   [X] pct  :: nested %%PY%% found - write single & set "GUARD_FAIL=1" & goto :eof)
findstr /c:"%%ROOT%%" "%~1" >nul 2>&1
if not errorlevel 1 (echo   [X] pct  :: nested %%ROOT%% found - write single & set "GUARD_FAIL=1" & goto :eof)
echo   [.] pct  single  ^(for-loop %%i is legit^)
goto :eof

:g_done

:g_bom
set "_b="
for /f "skip=1 tokens=*" %%b in ('powershell -NoProfile -Command "$b=[IO.File]::ReadAllBytes('%~1')[0..2]; if($b[0] -eq 239 -and $b[1] -eq 187 -and $b[2] -eq 191){'BOM'}else{'CLEAN'}"') do set "_b=%%b"
if /i "%_b%"=="BOM" (echo   [X] %2 BOM  :: %~1 starts with EF BB BF - rewrite without BOM & set "GUARD_FAIL=1") else (echo   [.] %2 bom  clean)
goto :eof

:g_must
findstr /c:"%~2" "%~1" >nul 2>&1
if errorlevel 1 (echo   [X] %3  :: '%~2' NOT found in %~1 - shell ate a char & set "GUARD_FAIL=1") else (echo   [.] %3  alive)
goto :eof

:g_ban
findstr /i /c:"%~2" "%~1" >nul 2>&1
if not errorlevel 1 (echo   [X] %3  :: '%~2' still inside %~1 - old build & set "GUARD_FAIL=1") else (echo   [.] %3  dead)
goto :eof

:g_pct
findstr /c:"%%" "%~1" >nul 2>&1
if not errorlevel 1 (echo   [X] pct  :: double %% found in %~1 - write single & set "GUARD_FAIL=1") else (echo   [.] pct  single)
goto :eof

:g_done

echo [4/5] voices
powershell -NoProfile -Command "Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() ^| %% { '  VOICE: ' + $_.VoiceInfo.Name }" 2>nul

echo [5/5] RENDER
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
"%PY%" "%DST%"
if errorlevel 1 (
  echo.
  echo   !! RENDER FAILED - paste the traceback above
  pause
  exit /b 1
)
echo.
if exist "%ROOT%\output_drama\ep01\drama_ep01.mp4" (
  start "" "%ROOT%\output_drama\ep01\drama_ep01.mp4"
  echo   DONE -^> %ROOT%\output_drama\ep01\drama_ep01.mp4
  echo   player popped. glhf.
) else (
  echo   !! no mp4 at %ROOT%\output_drama\ep01\drama_ep01.mp4
)
echo.
endlocal