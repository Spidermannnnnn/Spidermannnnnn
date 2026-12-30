$ErrorActionPreference="SilentlyContinue"
$root="E:\Project\ai_drama_saas"; $be="$root\backend"; $PY="$be\.venv\Scripts\python.exe"; $ns="$root\tools\nssm\nssm.exe"
function Line($s){ Write-Host ("-- " + $s) -ForegroundColor Cyan }
Line "P0-1  nssm wild services"
$svc = sc.exe query | Select-String "AIDramaApi"
if($svc){ $svc | ForEach-Object { Write-Host ("  [WILD] " + $_.Line.Trim()) -ForegroundColor Red }; & $ns get AIDramaApi8101 Application | ForEach-Object { Write-Host ("        8101 Application = " + $_.Trim()) -ForegroundColor Red }; Write-Host "  FIX: nssm stop AIDramaApi8101 / AIDramaApi, then nssm set Application -> .venv" -ForegroundColor Yellow } else { Write-Host "  [ OK ] no nssm service, den clean" -ForegroundColor Green }
Line "P0-2  uvicorn ID card"
$ps = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match "uvicorn" }
if(-not $ps){ Write-Host "  .. no uvicorn up" -ForegroundColor DarkGray }
$ps | ForEach-Object { $wild = $_.CommandLine -notmatch "ai_drama_saas\\\\\.venv"; $port = if($_.CommandLine -match "--port\s+(\d+)"){$Matches[1]}else{"?"}; $envf = if($_.CommandLine -match "--env-file\s+(\S+)"){$Matches[1]}else{"(none -> CWD .env)"}; $msg = "  " + $(if($wild){"[WILD]"}else{"[ OK ]"}) + " PID " + $_.ProcessId + "  port=" + $port + "  env=" + $envf; if($wild){ Write-Host $msg -ForegroundColor Red } else { Write-Host $msg -ForegroundColor Green } }
Line "P0-3  _kick_scm.ps1 den (nssm / bare python)"
$k="$root\_kick_scm.ps1"
if(Test-Path $k){ Select-String -Path $k -Pattern "python|uvicorn|AIDramaApi|nssm|Start-Process|WorkingDirectory" | ForEach-Object { $bad = ($_.Line -notmatch "\.venv\\Scripts\\python\.exe") -and ($_.Line -match "python|uvicorn|AIDramaApi"); $msg = "  " + $(if($bad){"[WILD]"}else{"[ OK ]"}) + " " + $_.LineNumber + ": " + $_.Line.Trim(); if($bad){ Write-Host $msg -ForegroundColor Red } else { Write-Host $msg -ForegroundColor Green } } } else { Write-Host "  [WILD] _kick_scm.ps1 missing" -ForegroundColor Red }
Line "P0-4  config.py defaults"
$cp="$be\src\config.py"
Select-String -Path $cp -Pattern "^\s*(DB_USER|DB_PORT|DB_HOST|DB_NAME|DB_PASS|USER_CACHE_ENABLED)\s*[:=]" | ForEach-Object { $bad = ($_.Line -match "postgres") -or ($_.Line -match "5432") -or ($_.Line -match "drama_saas") -or ($_.Line -match "USER_CACHE_ENABLED\s*:\s*bool\s*=\s*True"); $msg = "  " + $(if($bad){"[WILD]"}else{"[ OK ]"}) + " " + $_.LineNumber + ": " + $_.Line.Trim(); if($bad){ Write-Host $msg -ForegroundColor Red } else { Write-Host $msg -ForegroundColor Green } }
Line "P0-5  auth.py 500->401 mask (search whole src!)"
Get-ChildItem -Recurse -Path "$be\src" -Filter *.py | Select-String -Pattern "except\s+Exception" | ForEach-Object { Write-Host ("  [WILD] " + $_.Path.Replace("$be\src\","") + ":" + $_.LineNumber + ": " + $_.Line.Trim()) -ForegroundColor Red }
Write-Host "  (empty above = mask off; auth.py was clean, it lives in dependencies.py)" -ForegroundColor Yellow
Line ".env family"
Get-ChildItem -Force -Path $root,$be -Filter ".env*" -ErrorAction SilentlyContinue | ForEach-Object { $t = Get-Content $_.FullName; $hasDB = ($t -match "^\s*DB_(USER|HOST|PORT)").Count -gt 0; $msg = "  " + $(if($hasDB){"[ OK ]"}else{"[WILD]"}) + " " + $_.FullName.Replace("$root\","").PadRight(26) + " lines=" + $t.Count + "  " + $(if($hasDB){"[HAS-DB]"}else{"[EMPTY-BOWL]"}); if($hasDB){ Write-Host $msg -ForegroundColor Green } else { Write-Host $msg -ForegroundColor Red } }
Line "DB + HTTP (temp .py, no quote gymnastics)"
$p = "$env:TEMP\_p0probe.py"
@("import sys; sys.path.insert(0, r'" + $be + "')","print('  exe =', sys.executable)","import asyncio","from src.config import settings","print('  DB =', settings.DB_DRIVER, '//', settings.DB_USER, '@', settings.DB_HOST, ':', settings.DB_PORT, '/', settings.DB_NAME, '| CACHE =', settings.USER_CACHE_ENABLED)","from src.db.database import engine","from sqlalchemy import text","async def m():","    async with engine.connect() as c:","        r=(await c.execute(text('select current_user,inet_server_port(),current_database()'))).one(); print('  CONN OK ->', r[0], r[1], r[2])","asyncio.run(m())") | Set-Content $p -Encoding ASCII
& $PY $p; Remove-Item $p -Force
try { $h=(Invoke-RestMethod "http://127.0.0.1:8101/healthz" -TimeoutSec 4).status; Write-Host ("  health 8101 -> " + $h) -ForegroundColor Green } catch { Write-Host "  health 8101 DOWN" -ForegroundColor DarkGray }
$p2 = "$env:TEMP\_p0one.py"
@("import sys; sys.path.insert(0, r'" + $be + "')","import jwt,time,httpx","import src.config as C","t=jwt.encode({'sub':'admin','exp':time.time()+600}, C.settings.SECRET_KEY, algorithm=C.settings.ALGORITHM)","r=httpx.get('http://127.0.0.1:8101/api/v1/recharge',headers={'Authorization':'Bearer '+t},timeout=6)","print('  ONE-SEC ->', r.status_code, r.text[:90])") | Set-Content $p2 -Encoding ASCII
& $PY $p2; Remove-Item $p2 -Force
Write-Host ""; Write-Host "== all [WILD] clean => P0 done ==" -ForegroundColor Cyan
