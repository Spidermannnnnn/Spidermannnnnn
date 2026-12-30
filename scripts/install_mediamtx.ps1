# Register MediaMTX as a Windows service: modern replacement of the legacy
# nginx-rtmp 1.14.1 build (D:\Dowload\nginx\nginx-rtmp-win32-dev).
#
# MediaMTX v1.21.4 single-binary media server: RTMP ingest 1935, RTSP 8554 (loopback),
# HLS 8888, WebRTC 8889, control API 9997 (loopback), metrics 9998 (loopback).
# Config: E:\Project\ai_drama_saas\tools\mediamtx\mediamtx.yml
#
# Must run ELEVATED.
# Usage: powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\install_mediamtx.ps1 [-DryRun]

param(
    [string]$MtxDir = 'E:\Project\ai_drama_saas\tools\mediamtx',
    [switch]$DryRun
)

$ErrorActionPreference = 'Continue'

$Root    = 'E:\Project\ai_drama_saas'
$Nssm    = Join-Path $Root 'tools\nssm\nssm.exe'
$SvcLog  = Join-Path $Root 'logs\services'
$SvcName = 'AIDramaMediaMtx'
$MtxExe  = Join-Path $MtxDir 'mediamtx.exe'
$MtxConf = Join-Path $MtxDir 'mediamtx.yml'
$bad     = 0

function Say($m) { Write-Host $m }
function Bad($m) { Write-Host ('[FAIL] ' + $m) }
function Ok($m)  { Write-Host ('[PASS] ' + $m) }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say '==== install MediaMTX service ===='
Say ('admin: ' + $isAdmin + '  dir: ' + $MtxDir)
if (-not $isAdmin -and -not $DryRun) { Bad 'must run elevated'; exit 2 }
if (-not (Test-Path $MtxExe))  { Bad ('mediamtx.exe missing: ' + $MtxExe); exit 3 }
if (-not (Test-Path $MtxConf)) { Bad ('mediamtx.yml missing: ' + $MtxConf); exit 3 }
New-Item -ItemType Directory -Force -Path $SvcLog | Out-Null

# ---- 0. sanity: config must keep the ports we promise -----------------------------
Say ''
Say '[1/5] config sanity'
$cfgText = (Get-Content $MtxConf -Raw) -replace "`r", ''
$expect = @{ 'rtmp: true' = 'rtmp enabled'; 'rtmpAddress: :1935' = 'rtmp on 1935'; 'hls: true' = 'hls enabled'; 'hlsAddress: :8888' = 'hls on 8888'; 'webrtc: true' = 'webrtc enabled'; 'webrtcAddress: :8889' = 'webrtc on 8889'; 'api: true' = 'api enabled' }
foreach ($k in $expect.Keys) {
    if ($cfgText -match ('(?m)^' + [regex]::Escape($k) + '$')) { Say ('  ok   ' + $expect[$k]) }
    else { Bad ('missing in mediamtx.yml: ' + $k); $bad++ }
}
if ($bad -gt 0 -and -not $DryRun) { Say 'RESULT: CONFIG BAD'; exit 4 }

# ---- 1. clear stray mediamtx started by hand -------------------------------------
Say '[2/5] clearing stray mediamtx from this folder'
Get-Process mediamtx -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $MtxExe } | ForEach-Object {
    Say ('  kill pid=' + $_.Id)
    if (-not $DryRun) { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }
}
Start-Sleep -Seconds 2

# ---- 2. register service --------------------------------------------------------
Say ('[3/5] registering ' + $SvcName)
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
if ($DryRun) {
    Say ('  DRY: nssm install ' + $SvcName + ' ' + $MtxExe + ' ' + $MtxConf)
} else {
    $r = & $Nssm install $SvcName $MtxExe $MtxConf 2>&1
    if ($LASTEXITCODE -ne 0) { Bad ('install failed: ' + ($r -join ' ')); exit 5 }
    & $Nssm set $SvcName AppDirectory $MtxDir                                    | Out-Null
    & $Nssm set $SvcName DisplayName 'ai_drama_saas live media (MediaMTX)'       | Out-Null
    & $Nssm set $SvcName Description 'RTMP 1935 / HLS 8888 / WebRTC 8889 / API 9997' | Out-Null
    & $Nssm set $SvcName Start SERVICE_AUTO_START                                | Out-Null
    & $Nssm set $SvcName AppStdout (Join-Path $SvcLog ($SvcName + '.out.log'))  | Out-Null
    & $Nssm set $SvcName AppStderr (Join-Path $SvcLog ($SvcName + '.err.log'))  | Out-Null
    & $Nssm set $SvcName AppRotateFiles 1                                        | Out-Null
    & $Nssm set $SvcName AppRotateBytes 10485760                                 | Out-Null
    & $Nssm set $SvcName AppStopMethodConsole 3000                               | Out-Null
    Say ('  status=' + ((& $Nssm status $SvcName) -join '').Trim())
}

# ---- 3. start + wait Running ----------------------------------------------------
Say '[4/5] start'
if (-not $DryRun) {
    & $Nssm start $SvcName 2>&1 | ForEach-Object { if ($_ -match 'error|fail|denied') { Say ('  ' + $_) } }
    $svc = Get-Service $SvcName -ErrorAction SilentlyContinue
    try { $svc.WaitForStatus('Running', [timespan]::FromSeconds(60)) } catch { }
    $svc.Refresh()
    if ($svc.Status -ne 'Running') { Bad ($SvcName + ' status=' + $svc.Status + ' (see logs\services\' + $SvcName + '.err.log)'); exit 6 }
    Ok ($SvcName + ' ' + $svc.Status + ' / ' + $svc.StartType)
}

# ---- 4. verify ports + api + webrtc page ----------------------------------------
Say '[5/5] verify'
if (-not $DryRun) {
    $deadline = (Get-Date).AddSeconds(40)
    $ports = @(1935, 8888, 8889, 9997)
    while ((Get-Date) -lt $deadline) {
        $all = $true
        foreach ($pp in $ports) { if (-not (Get-NetTCPConnection -State Listen -LocalPort $pp -ErrorAction SilentlyContinue)) { $all = $false } }
        if ($all) { break }
        Start-Sleep -Seconds 2
    }
    foreach ($pp in $ports) {
        if (Get-NetTCPConnection -State Listen -LocalPort $pp -ErrorAction SilentlyContinue) { Ok ('port ' + $pp + ' listening') }
        else { Bad ('port ' + $pp + ' NOT listening'); $bad++ }
    }

    try {
        $r = Invoke-RestMethod 'http://127.0.0.1:9997/v3/config/global/get' -TimeoutSec 8
        if ($r.rtmp -eq $true) { Ok ('api 9997 ok (rtmp=' + $r.rtmpAddress + ')') } else { Bad 'api says rtmp disabled'; $bad++ }
    } catch { Bad ('api 9997 ' + $_.Exception.Message.Split("`n")[0]); $bad++ }

    try {
        # NOTE: "/" answers 404 by design (webserver root has no page). Probe a path player page.
        $w = Invoke-WebRequest 'http://127.0.0.1:8889/live/healthcheck' -UseBasicParsing -TimeoutSec 8
        if ($w.StatusCode -eq 200 -and $w.Headers['Content-Type'] -match 'text/html') { Ok ('webrtc player page HTTP 200 (' + $w.RawContentLength + ' bytes)') }
        else { Bad ('webrtc player page unexpected: ' + $w.StatusCode); $bad++ }
    } catch { Bad ('webrtc player page ' + $_.Exception.Message.Split("`n")[0]); $bad++ }

    try {
        $m = Invoke-WebRequest 'http://127.0.0.1:9998/metrics' -UseBasicParsing -TimeoutSec 8
        Ok ('metrics 9998 HTTP ' + $m.StatusCode)
    } catch { Bad ('metrics ' + $_.Exception.Message.Split("`n")[0]); $bad++ }
}

Say ''
Say '---- notes ----'
Say '  rtmp ingest:  rtmp://127.0.0.1:1935/live/<stream>'
Say '  hls play:     http://127.0.0.1:8888/live/<stream>/index.m3u8'
Say '  webrtc play:  http://127.0.0.1:8889/live/<stream>'
Say '  control api:  http://127.0.0.1:9997/v3/paths/list  (loopback only)'
Say ('  restart:      nssm restart ' + $SvcName)
Say '  legacy nginx-rtmp (D:\Dowload\nginx\nginx-rtmp-win32-dev, 1.14.1) is NOT started: retire it.'
Say ''
if ($DryRun) { Say 'RESULT: DRY OK'; exit 0 }
if ($bad -gt 0) { Say 'RESULT: PROBLEMS'; exit 1 }
Say 'RESULT: ALL GREEN'; exit 0
