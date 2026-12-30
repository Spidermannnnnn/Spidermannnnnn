# Register the RTMP nginx (live ingest) as a Windows service so it survives reboot/crash.
# Binary: legacy 1.14.1 + nginx-rtmp build at D:\Dowload\nginx\nginx-rtmp-win32-dev
# (its http section was moved off 8080 to 8090 on 2026-11-25 so it cannot collide with the
#  web front door AIDramaWebProxy on 8080).
#
# Must run ELEVATED.
# Usage: powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\install_rtmp.ps1

param(
    [string]$NgDir = 'D:\Dowload\nginx\nginx-rtmp-win32-dev',
    [switch]$DryRun
)

$ErrorActionPreference = 'Continue'

$Root    = 'E:\Project\ai_drama_saas'
$Nssm    = Join-Path $Root 'tools\nssm\nssm.exe'
$SvcLog  = Join-Path $Root 'logs\services'
$SvcName = 'AIDramaRtmp'
$NgExe   = Join-Path $NgDir 'nginx.exe'
$NgConf  = Join-Path $NgDir 'conf\nginx.conf'
$bad     = 0

function Say($m) { Write-Host $m }
function Bad($m) { Write-Host ('[FAIL] ' + $m) }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say '==== install RTMP nginx service ===='
Say ('admin: ' + $isAdmin + '  dir: ' + $NgDir)
if (-not $isAdmin -and -not $DryRun) { Bad 'must run elevated'; exit 2 }
if (-not (Test-Path $NgExe))  { Bad ('nginx.exe missing: ' + $NgExe); exit 3 }
if (-not (Test-Path $NgConf)) { Bad ('nginx.conf missing: ' + $NgConf); exit 3 }
New-Item -ItemType Directory -Force -Path $SvcLog | Out-Null

$ngArgs = '-p ' + $NgDir.Replace('\', '/') + ' -c ' + $NgConf.Replace('\', '/')

# ---- 0. clear stray nginx from this folder --------------------------------------
Say ''
Say '[1/4] clearing stray nginx from this folder'
Get-Process nginx -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $NgExe } | ForEach-Object {
    Say ('  kill pid=' + $_.Id)
    if (-not $DryRun) { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }
}
Start-Sleep -Seconds 2

# ---- 1. config test -------------------------------------------------------------
Say '[2/4] nginx -t'
if ($DryRun) { Say '  DRY: skip' }
else {
    (& $NgExe -p $NgDir.Replace('\','/') -c $NgConf.Replace('\','/') -t) 2>&1 | ForEach-Object { Say ('  ' + $_) }
    if ($LASTEXITCODE -ne 0) { Bad 'rtmp nginx config invalid'; exit 4 }
}

# ---- 2. service -----------------------------------------------------------------
Say ('[3/4] registering ' + $SvcName)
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
if ($DryRun) { Say ('  DRY: nssm install ' + $SvcName + ' ' + $NgExe + ' ' + $ngArgs) }
else {
    $r = & $Nssm install $SvcName $NgExe $ngArgs 2>&1
    if ($LASTEXITCODE -ne 0) { Bad ('install failed: ' + ($r -join ' ')); exit 5 }
    & $Nssm set $SvcName AppDirectory $NgDir                                  | Out-Null
    & $Nssm set $SvcName DisplayName 'ai_drama_saas RTMP ingest (nginx-rtmp)' | Out-Null
    & $Nssm set $SvcName Description 'Live ingest on 1935, status page on 8090' | Out-Null
    & $Nssm set $SvcName Start SERVICE_AUTO_START                             | Out-Null
    & $Nssm set $SvcName AppStdout (Join-Path $SvcLog ($SvcName + '.out.log')) | Out-Null
    & $Nssm set $SvcName AppStderr (Join-Path $SvcLog ($SvcName + '.err.log')) | Out-Null
    & $Nssm set $SvcName AppRotateFiles 1                                     | Out-Null
    & $Nssm set $SvcName AppRotateBytes 10485760                              | Out-Null
    & $Nssm set $SvcName AppStopMethodConsole 3000                            | Out-Null
    Say ('  status=' + ((& $Nssm status $SvcName) -join '').Trim())
}

# ---- 3. start + verify ----------------------------------------------------------
Say '[4/4] start + verify'
if (-not $DryRun) {
    & $Nssm start $SvcName 2>&1 | ForEach-Object { if ($_ -match 'error|fail|denied') { Say ('  ' + $_) } }
    $svc = Get-Service $SvcName -ErrorAction SilentlyContinue
    try { $svc.WaitForStatus('Running', [timespan]::FromSeconds(45)) } catch { }
    $svc.Refresh()
    if ($svc.Status -ne 'Running') { Bad ($SvcName + ' status=' + $svc.Status + ' (see AIDramaRtmp.err.log)'); exit 6 }
    Say ('[PASS] ' + $SvcName + ' ' + $svc.Status + ' / ' + $svc.StartType)

    $sw = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $sw -and -not (Get-NetTCPConnection -State Listen -LocalPort 1935 -ErrorAction SilentlyContinue)) { Start-Sleep -Seconds 2 }
    if (Get-NetTCPConnection -State Listen -LocalPort 1935 -ErrorAction SilentlyContinue) { Say '[PASS] port 1935 (rtmp ingest) listening' }
    else { Bad 'port 1935 NOT listening'; $bad++ }

    if (Get-NetTCPConnection -State Listen -LocalPort 8090 -ErrorAction SilentlyContinue) { Say '[PASS] port 8090 (status page) listening' }
    else { Bad 'port 8090 NOT listening'; $bad++ }

    try {
        $r = Invoke-WebRequest 'http://127.0.0.1:8090/' -UseBasicParsing -TimeoutSec 8
        Say ('[PASS] status page HTTP ' + $r.StatusCode)
    } catch { Bad ('status page ' + $_.Exception.Message); $bad++ }
}

Say ''
Say '---- notes ----'
Say '  rtmp ingest:  rtmp://127.0.0.1:1935/live/<stream>   (application name: live)'
Say '  status page:  http://127.0.0.1:8090/'
Say ('  restart:      nssm restart ' + $SvcName)
Say '  IMPORTANT: this build is nginx/1.14.1 (2018). Keep it LAN-only; replace with MediaMTX'
Say '             before exposing live ingest to the internet.'
Say ''
if ($DryRun) { Say 'RESULT: DRY OK'; exit 0 }
if ($bad -gt 0) { Say 'RESULT: PROBLEMS'; exit 1 }
Say 'RESULT: ALL GREEN'; exit 0
