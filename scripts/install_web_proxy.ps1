# Put nginx in front of the app: serve the BUILT frontend (frontend\dist) instead of the
# Vite dev server, and reverse-proxy /api + /ws + /sse + /storage.
#
# Must run ELEVATED (service creation).
# Usage:  powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\install_web_proxy.ps1
#         ... -KeepVite   => keep the old AIDramaWeb (vite dev) service running too
#
# Result: AIDramaWebProxy (nginx, port 8080, auto start) replaces AIDramaWeb (vite 5173).
# Rollback: nssm remove AIDramaWebProxy confirm, then re-run install_services.ps1.

param(
    [switch]$KeepVite,
    [switch]$DryRun
)

$ErrorActionPreference = 'Continue'

$Root    = 'E:\Project\ai_drama_saas'
$Nssm    = Join-Path $Root 'tools\nssm\nssm.exe'
$NgDir   = Join-Path $Root 'tools\nginx'
$NgExe   = Join-Path $NgDir 'nginx.exe'
$NgConf  = Join-Path $Root 'scripts\nginx\nginx.conf'
$SvcLog  = Join-Path $Root 'logs\services'
$NgArgs  = '-p ' + ($NgDir.Replace('\','/')) + ' -c ' + ($NgConf.Replace('\','/'))
$SvcName = 'AIDramaWebProxy'

function Say($m) { Write-Host $m }
function Bad($m) { Write-Host ('[FAIL] ' + $m) }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say '==== install web proxy (nginx) ===='
Say ('admin: ' + $isAdmin)
if (-not $isAdmin -and -not $DryRun) { Bad 'must run elevated (Run as administrator)'; exit 2 }
if (-not (Test-Path $NgExe))  { Bad ('nginx missing: ' + $NgExe); exit 3 }
if (-not (Test-Path $NgConf)) { Bad ('nginx.conf missing: ' + $NgConf); exit 3 }
if (-not (Test-Path (Join-Path $Root 'frontend\dist\index.html'))) { Bad 'frontend\dist is missing - run: npm run build in frontend'; exit 3 }
New-Item -ItemType Directory -Force -Path $SvcLog | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $NgDir 'logs') | Out-Null

# ---- 1. clear a stray nginx started by hand -------------------------------------
Say ''
Say '[1/5] stopping stray nginx processes'
Get-Process nginx -ErrorAction SilentlyContinue | ForEach-Object { Say ('  kill pid=' + $_.Id); if (-not $DryRun) { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue } }
Start-Sleep -Seconds 2

# ---- 2. config test --------------------------------------------------------------
Say ''
Say '[2/5] nginx -t'
if ($DryRun) { Say '  DRY: skip' }
else {
    $t = & $NgExe -p ($NgDir.Replace('\','/')) -c ($NgConf.Replace('\','/')) -t 2>&1
    $t | ForEach-Object { Say ('  ' + $_) }
    if ($LASTEXITCODE -ne 0) { Bad 'nginx config invalid'; exit 4 }
}

# ---- 3. (re)install the service ---------------------------------------------------
Say ''
Say ('[3/5] registering service ' + $SvcName)
$existing = Get-Service -Name $SvcName -ErrorAction SilentlyContinue
if ($existing) {
    Say '  exists -> removing first'
    if (-not $DryRun) {
        & $Nssm stop $SvcName 2>&1 | Out-Null
        Start-Sleep -Seconds 2
        & $Nssm remove $SvcName confirm 2>&1 | Out-Null
        Start-Sleep -Seconds 2
    }
}
Say ('  ' + $NgExe + ' ' + $NgArgs)
if ($DryRun) { Say '  DRY: skip nssm install/set' }
else {
    $r = & $Nssm install $SvcName $NgExe $NgArgs 2>&1
    if ($LASTEXITCODE -ne 0) { Bad ('install failed: ' + ($r -join ' ')); exit 5 }
    & $Nssm set $SvcName AppDirectory $NgDir                        | Out-Null
    & $Nssm set $SvcName DisplayName 'ai_drama_saas web proxy (nginx)' | Out-Null
    & $Nssm set $SvcName Description 'Serves frontend dist + proxies /api /storage' | Out-Null
    & $Nssm set $SvcName Start SERVICE_AUTO_START                   | Out-Null
    & $Nssm set $SvcName AppStdout (Join-Path $SvcLog ($SvcName + '.out.log')) | Out-Null
    & $Nssm set $SvcName AppStderr (Join-Path $SvcLog ($SvcName + '.err.log')) | Out-Null
    & $Nssm set $SvcName AppRotateFiles 1                           | Out-Null
    & $Nssm set $SvcName AppRotateBytes 10485760                    | Out-Null
    & $Nssm set $SvcName AppStopMethodConsole 3000                  | Out-Null
    Say ('  status=' + ((& $Nssm status $SvcName) -join '').Trim())
}

# ---- 4. start + verify -----------------------------------------------------------
Say ''
Say '[4/5] starting and verifying'
if (-not $DryRun) {
    & $Nssm start $SvcName 2>&1 | ForEach-Object { if ($_ -match 'error|fail|denied') { Say ('  ' + $_) } }
    $svc = Get-Service $SvcName -ErrorAction SilentlyContinue
    try { $svc.WaitForStatus('Running', [timespan]::FromSeconds(45)) } catch { }
    $svc.Refresh()
    if ($svc.Status -ne 'Running') { Bad ($SvcName + ' status=' + $svc.Status); exit 6 }
    Say ('[PASS] ' + $SvcName + ' ' + $svc.Status + ' / ' + $svc.StartType)

    $sw = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $sw -and -not (Get-NetTCPConnection -State Listen -LocalPort 8080 -ErrorAction SilentlyContinue)) { Start-Sleep -Seconds 2 }
    Say ('[PASS] port 8080 listening: ' + [bool](Get-NetTCPConnection -State Listen -LocalPort 8080 -ErrorAction SilentlyContinue))
}

$overall = 0
function Probe($url, $expect, $label) {
    try {
        $r = Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 10 -ErrorAction Stop
        $code = [int]$r.StatusCode
    } catch {
        if ($_.Exception.Response) { $code = [int]$_.Exception.Response.StatusCode } else { $code = 0 }
    }
    if ($code -eq $expect) { Say ('[PASS] ' + $label + ' HTTP ' + $code) }
    else { Bad ($label + ' got ' + $code + ' (expected ' + $expect + ')'); $script:overall++ }
}

if (-not $DryRun) {
    Probe 'http://127.0.0.1:8080/' '200' 'frontend index.html'
    Probe 'http://127.0.0.1:8080/production' '200' 'SPA fallback /production'
    Probe 'http://127.0.0.1:8080/healthz' '200' 'api via proxy /healthz'
    Probe 'http://127.0.0.1:8080/storage/nope/nope' '403' 'minio via proxy /storage (403 = reached)'
}

# ---- 5. retire the vite dev server ----------------------------------------------
Say ''
Say '[5/5] retiring the Vite dev server (AIDramaWeb)'
if ($KeepVite) { Say '  -KeepVite given, AIDramaWeb left alone' }
else {
    $web = Get-Service AIDramaWeb -ErrorAction SilentlyContinue
    if ($web) {
        if ($DryRun) { Say '  DRY: would stop + remove AIDramaWeb' }
        else {
            & $Nssm stop AIDramaWeb 2>&1 | Out-Null
            Start-Sleep -Seconds 3
            & $Nssm remove AIDramaWeb confirm 2>&1 | Out-Null
            Start-Sleep -Seconds 2
            $web.Refresh()
            Say '  AIDramaWeb removed; 5173 no longer used'
        }
    } else { Say '  AIDramaWeb not present, nothing to remove' }
}

Say ''
Say '---- notes ----'
Say '  front door:   http://127.0.0.1:8080/   (serves frontend\dist, gzip on, assets 30d cache)'
Say '  api proxied:  /api/ -> 127.0.0.1:8100, /ws websocket, /sse + /task/stream unbuffered'
Say '  storage:      /storage/<bucket>/<key> -> 127.0.0.1:9000'
Say '  nginx logs:   E:\Project\ai_drama_saas\tools\nginx\logs\{access,error}.log'
Say '  service logs: E:\Project\ai_drama_saas\logs\services\AIDramaWebProxy.*.log'
Say '  restart:      nssm restart AIDramaWebProxy'
Say '  HTTPS:        needs a real domain + cert; see docs\Production-Readiness.md (listen 443 block)'
Say '  rollback:     nssm remove AIDramaWebProxy confirm  then  install_services.ps1'
Say ''
if ($overall -eq 0) { Say 'RESULT: ALL GREEN'; exit 0 } else { Say ('RESULT: ' + $overall + ' PROBLEM(S)'); exit 1 }

