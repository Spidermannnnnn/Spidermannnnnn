# Convert the pm2-managed app stack into real Windows services (NSSM).
# Why: pm2 can never be driven from session 0 (pipe ACL), so the only way to get the
#      business API up on boot WITHOUT anyone logging in is to stop relying on pm2.
#
# Must run ELEVATED (service creation needs admin).
# Usage:  powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\install_services.ps1
#
# What it does:
#   1. pm2 stop all  (frees ports 8100/8101/5173)
#   2. nssm install 4 services: AIDramaApi, AIDramaApi8101, AIDramaCelery, AIDramaWeb
#      - auto start on boot, restart on crash, log rotation, depends on postgresql-x64-16
#   3. start them and verify ports + /healthz
# pm2 itself stays installed and usable; its dump is backed up first.

param(
    [switch]$SkipPm2Stop,
    [switch]$DryRun
)

$ErrorActionPreference = 'Continue'

$Root      = 'E:\Project\ai_drama_saas'
$Nssm      = Join-Path $Root 'tools\nssm\nssm.exe'
$Python    = Join-Path $Root '.venv\Scripts\python.exe'
$NodeExe   = 'D:\Dowload\Node\node-v22.19.0-win-x64\node.exe'
$Backend   = Join-Path $Root 'backend'
$Frontend  = Join-Path $Root 'frontend'
$SvcLogDir = Join-Path $Root 'logs\services'
$Pm2Cmd    = 'C:\Users\HP\AppData\Roaming\npm\pm2.cmd'
$Pm2Home   = 'C:\Users\HP\.pm2'
$SvcEnvPath = 'E:\Project\ai_drama_saas\.venv\Scripts;D:\Dowload\Node\node-v22.19.0-win-x64;D:\Dowload\MSYS\ucrt64\bin;C:\Windows\system32;C:\Windows;C:\Windows\System32\Wbem'
$Dep = 'postgresql-x64-16'

function Say($m) { Write-Host $m }
function Bad($m) { Write-Host ('[FAIL] ' + $m) }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say '==== install Windows services (NSSM) ===='
Say ('admin: ' + $isAdmin)
if (-not $isAdmin -and -not $DryRun) { Bad 'this script must run elevated (Run as administrator)'; exit 2 }
if (-not (Test-Path $Nssm))   { Bad ('nssm.exe missing: ' + $Nssm); exit 3 }
if (-not (Test-Path $Python)) { Bad ('python missing: ' + $Python); exit 3 }
if (-not (Test-Path $NodeExe)){ Bad ('node missing: ' + $NodeExe); exit 3 }
New-Item -ItemType Directory -Force -Path $SvcLogDir | Out-Null

# ---- 1. free the ports from pm2 -------------------------------------------------
if (-not $SkipPm2Stop) {
    Say ''
    Say '[1/4] stopping pm2 apps so the services can bind the ports'
    Copy-Item (Join-Path $Pm2Home 'dump.pm2') (Join-Path $Pm2Home 'dump.pm2.bak_pre_services') -Force -ErrorAction SilentlyContinue
    $env:PM2_HOME = $Pm2Home
    if (Test-Path $Pm2Cmd) {
        if ($DryRun) { Say ('  DRY: ' + $Pm2Cmd + ' stop all') }
        else { & $Pm2Cmd stop all 2>&1 | Select-Object -Last 8 | ForEach-Object { Say ('  ' + $_) } }
    } else { Say ('  pm2 CLI not found at ' + $Pm2Cmd + ' (skipping)') }

    if ($DryRun) { Say '  DRY: would wait up to 60s for ports 8100/8101/5173 to free' }
    else {
    $deadline = (Get-Date).AddSeconds(60)
    while ((Get-Date) -lt $deadline) {
        $busy = @()
        foreach ($port in 8100, 8101, 5173) {
            if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) { $busy += $port }
        }
        if ($busy.Count -eq 0) { break }
        Start-Sleep -Seconds 3
    }
    if ($busy.Count -gt 0) { Bad ('ports still busy: ' + ($busy -join ',') + ' - stop them manually and re-run'); exit 4 }
    Say '  ports 8100/8101/5173 are free'
    }
}

# ---- 2. define the services -----------------------------------------------------
$defs = @(
    @{ Name = 'AIDramaApi';     Desc = 'ai_drama_saas FastAPI 8100'; Exe = $Python; Args = '-m uvicorn src.main:app --host 127.0.0.1 --port 8100';                  Dir = $Backend;  Port = 8100 },
    @{ Name = 'AIDramaApi8101'; Desc = 'ai_drama_saas FastAPI 8101 (2 workers)'; Exe = $Python; Args = '-m uvicorn src.main:app --host 127.0.0.1 --port 8101 --workers 2'; Dir = $Backend;  Port = 8101 },
    @{ Name = 'AIDramaCelery';  Desc = 'ai_drama_saas Celery worker'; Exe = $Python; Args = '-m celery -A src.core.celery_app worker -P solo -l info --without-gossip --without-mingle'; Dir = $Backend;  Port = 0 },
    @{ Name = 'AIDramaWeb';     Desc = 'ai_drama_saas Vite frontend 5173'; Exe = $NodeExe; Args = 'node_modules\vite\bin\vite.js --host 127.0.0.1 --port 5173'; Dir = $Frontend; Port = 5173 }
)

Say ''
Say '[2/4] registering services'
foreach ($d in $defs) {
    $n = $d.Name
    $out = Join-Path $SvcLogDir ($n + '.out.log')
    $err = Join-Path $SvcLogDir ($n + '.err.log')

    $existing = Get-Service -Name $n -ErrorAction SilentlyContinue
    if ($existing) {
        Say ('  ' + $n + ' exists -> removing first')
        if (-not $DryRun) {
            & $Nssm stop $n 2>&1 | Out-Null
            Start-Sleep -Seconds 2
            & $Nssm remove $n confirm 2>&1 | Out-Null
            Start-Sleep -Seconds 2
        }
    }

    Say ('  ' + $n + ' : ' + $d.Exe + ' ' + $d.Args + '  (cwd ' + $d.Dir + ')')
    if ($DryRun) { Say '    DRY: skip nssm install/set'; continue }

    $r = & $Nssm install $n $d.Exe $d.Args 2>&1
    if ($LASTEXITCODE -ne 0) { Bad ($n + ' install failed: ' + ($r -join ' ')); continue }

    & $Nssm set $n AppDirectory $d.Dir            | Out-Null
    & $Nssm set $n DisplayName $d.Desc            | Out-Null
    & $Nssm set $n Description $d.Desc            | Out-Null
    & $Nssm set $n Start SERVICE_AUTO_START       | Out-Null
    & $Nssm set $n AppStdout $out                 | Out-Null
    & $Nssm set $n AppStderr $err                 | Out-Null
    & $Nssm set $n AppRotateFiles 1               | Out-Null
    & $Nssm set $n AppRotateOnline 1              | Out-Null
    & $Nssm set $n AppRotateBytes 10485760        | Out-Null
    & $Nssm set $n AppRestartDelay 15000          | Out-Null
    & $Nssm set $n AppThrottle 15000              | Out-Null
    & $Nssm set $n AppStopMethodSkip 0            | Out-Null
    & $Nssm set $n AppEnvironmentExtra USERPROFILE=C:\Users\HP HOME=C:\Users\HP TEMP=C:\Users\HP\AppData\Local\Temp TMP=C:\Users\HP\AppData\Local\Temp PYTHONUNBUFFERED=1 PYTHONUTF8=1 PYTHONIOENCODING=utf-8 ("PATH=" + $SvcEnvPath) | Out-Null
    if ($n -notin @('AIDramaWeb')) { & $Nssm set $n DependOnService $Dep | Out-Null }

    $st = & $Nssm status $n 2>&1
    Say ('    registered, status=' + ($st -join '').Trim())
}

# ---- 3. start + verify ----------------------------------------------------------
Say ''
Say '[3/4] starting services'
foreach ($d in $defs) {
    if ($DryRun) { continue }
    & $Nssm start $d.Name 2>&1 | ForEach-Object { if ($_ -match 'error|fail|denied') { Say ('    ' + $d.Name + ': ' + $_) } }
}

Say ''
Say '[4/4] verification'
# NOTE: nssm reports SERVICE_START_PENDING for a few seconds after the child already listens.
#       Waiting on the port alone gives a false FAIL, so wait for the SCM status first.
$overall = 0
foreach ($d in $defs) {
    if ($DryRun) { Say ('  DRY ' + $d.Name); continue }
    $svc = Get-Service -Name $d.Name -ErrorAction SilentlyContinue
    if ($null -eq $svc) { Bad ($d.Name + ' not registered'); $overall++; continue }
    try { $svc.WaitForStatus('Running', [timespan]::FromSeconds(90)) } catch { }
    $svc.Refresh()
    if ($svc.Status -ne 'Running') { Bad ($d.Name + ' status=' + $svc.Status + ' (see ' + $d.Name + '.err.log)'); $overall++; continue }
    Say ('[PASS] ' + $d.Name + ' ' + $svc.Status + ' / ' + $svc.StartType)
    if ($d.Port -ne 0) {
        $sw = (Get-Date).AddSeconds(90)
        while ((Get-Date) -lt $sw) {
            if (Get-NetTCPConnection -State Listen -LocalPort $d.Port -ErrorAction SilentlyContinue) { break }
            Start-Sleep -Seconds 3
        }
        $open = [bool](Get-NetTCPConnection -State Listen -LocalPort $d.Port -ErrorAction SilentlyContinue)
        if ($open) { Say ('       port ' + $d.Port + ' listening') }
        else { Bad ($d.Name + ' port ' + $d.Port + ' NOT listening'); $overall++ }
    }
}

Say ''
try {
    $r = Invoke-WebRequest 'http://127.0.0.1:8100/healthz' -UseBasicParsing -TimeoutSec 10
    Say ('[PASS] api /healthz HTTP ' + $r.StatusCode)
} catch { Bad ('api /healthz ' + $_.Exception.Message); $overall++ }

try {
    $r = Invoke-WebRequest 'http://127.0.0.1:5173/' -UseBasicParsing -TimeoutSec 10
    Say ('[PASS] web / HTTP ' + $r.StatusCode)
} catch { Bad ('web / ' + $_.Exception.Message); $overall++ }

Say ''
Say '---- notes ----'
Say '  python runs with PYTHONUNBUFFERED=1 so logs flush line by line (block buffering made'
Say '  the first install produce 0-byte log files for minutes).'
Say '  pm2 is still installed and usable (pm2 list / pm2 logs), it just no longer owns these apps.'
Say '  restart one app now:      nssm restart AIDramaApi'
Say '  stop everything:          nssm stop AIDramaApi; nssm stop AIDramaCelery; nssm stop AIDramaWeb'
Say '  per-service logs:         E:\Project\ai_drama_saas\logs\services\*.log'
Say ('  pm2 dump backed up at:    ' + (Join-Path $Pm2Home 'dump.pm2.bak_pre_services'))
Say ''
if ($overall -eq 0) { Say 'RESULT: ALL GREEN'; exit 0 } else { Say ('RESULT: ' + $overall + ' PROBLEM(S)'); exit 1 }
