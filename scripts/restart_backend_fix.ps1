# Restart backend API (8100/8101) and Celery to apply the upload-dir anchor fix, then self-check.
# MUST run elevated: services are LocalSystem NSSM services.
$ErrorActionPreference = 'Continue'
$Root = 'E:\Project\ai_drama_saas'
$nssm = Join-Path $Root 'tools\nssm\nssm.exe'
$log = Join-Path $Root 'logs\restart_after_fix.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null

function Say($m) {
    $line = "{0}  {1}" -f (Get-Date -Format 'HH:mm:ss'), $m
    $line | Tee-Object -FilePath $log -Append | Write-Host
}
"=== restart backend $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File $log -Encoding utf8

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say ("isAdmin=" + $isAdmin)

function Get-Tree($rootPid) {
    $tree = @($rootPid); $q = @($rootPid)
    while ($q.Count) {
        $cur = $q[0]; $q = @($q | Select-Object -Skip 1)
        $kids = Get-CimInstance Win32_Process -Filter "ParentProcessId=$cur" -ErrorAction SilentlyContinue
        foreach ($k in $kids) { if ($tree -notcontains $k.ProcessId) { $tree += $k.ProcessId; $q += $k.ProcessId } }
    }
    return $tree
}

function Restart-Svc($s) {
    Say ">> restart $s"
    $svc = Get-Service -Name $s -ErrorAction SilentlyContinue
    if (-not $svc) { Say "   NOT INSTALLED"; return }
    $before = @(); if ($svc.ProcessId) { $before = Get-Tree $svc.ProcessId }
    Say ("   before pids=" + ($before -join ','))

    Restart-Service -Name $s -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 3
    $svc.Refresh()

    $leftover = $before | Where-Object { $_ -and (Get-Process -Id $_ -ErrorAction SilentlyContinue) }
    foreach ($pidv in $leftover) {
        Say "   kill leftover pid $pidv"
        & taskkill /F /T /PID $pidv 2>&1 | ForEach-Object { Say ("      " + $_) }
    }
    Start-Sleep -Seconds 2

    $svc.Refresh()
    if ($svc.Status -ne 'Running') {
        Say "   start $s"
        Start-Service -Name $s -ErrorAction SilentlyContinue
    }
    try { $svc.WaitForStatus('Running', [timespan]::FromSeconds(30)) } catch { }
    $svc.Refresh()
    Say ("   after status=" + $svc.Status + " pid=" + $svc.ProcessId)
}

Restart-Svc 'AIDramaCelery'
Restart-Svc 'AIDramaApi8101'
Restart-Svc 'AIDramaApi'
Start-Sleep -Seconds 6

foreach ($s in 'AIDramaApi', 'AIDramaApi8101', 'AIDramaCelery') {
    $svc = Get-Service -Name $s -ErrorAction SilentlyContinue
    Say ("svc {0}: {1} pid={2}" -f $s, $(if ($svc) { $svc.Status } else { 'NA' }), $(if ($svc) { $svc.ProcessId } else { 0 }))
}

function Test-Port([int]$p) {
    try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', $p); $c.Close(); return $true }
    catch { return $false }
}
foreach ($p in 8100, 8101, 8080, 6379, 9000) {
    Say ("port {0}: {1}" -f $p, $(if (Test-Port $p) { 'LISTEN' } else { 'DOWN' }))
}

foreach ($u in 'http://127.0.0.1:8100/healthz', 'http://127.0.0.1:8101/healthz', 'http://127.0.0.1:8080/healthz') {
    try { $r = Invoke-WebRequest $u -UseBasicParsing -TimeoutSec 10; Say ("{0} -> {1}" -f $u, $r.StatusCode) }
    catch { Say ("{0} -> ERR {1}" -f $u, $_.Exception.Message.Split("`n")[0]) }
}

try {
    $r = Invoke-WebRequest 'http://127.0.0.1:8100/api/v1/auth/login' -Method Post `
        -ContentType 'application/x-www-form-urlencoded' `
        -Body @{ username = 'admin'; password = 'admin123' } -UseBasicParsing -TimeoutSec 10
    $j = $r.Content | ConvertFrom-Json
    Say ("login 8100 -> {0} super={1}" -f $r.StatusCode, $j.is_superuser)
} catch { Say ("login 8100 -> ERR {0}" -f $_.Exception.Message.Split("`n")[0]) }

$f = 'shots/249bcd19b2654c55a64e7344676b58b8.mp4'
foreach ($b in 'http://127.0.0.1:8100', 'http://127.0.0.1:8080') {
    try { $r = Invoke-WebRequest "$b/uploads/$f" -Method Head -UseBasicParsing -TimeoutSec 10; Say ("$b/uploads/ -> {0}" -f $r.StatusCode) }
    catch { Say ("$b/uploads/ -> ERR {0}" -f $_.Exception.Response.StatusCode.value__) }
}
Say "=== done ==="
