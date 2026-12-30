# Restart the whole service tier in dependency-safe order and prove it came back.
#
# Order matters: storage (MinIO) first on the way up, front door (nginx) last;
# on the way down the reverse, so nothing serves 502 while its backend is down.
# Must run ELEVATED (SCM control of system services).
#
# Usage: powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\restart_all_services.ps1

param(
    [string]$Root = 'E:\Project\ai_drama_saas',
    [int]$WaitSeconds = 90
)

$ErrorActionPreference = 'Continue'

$SvcLog = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $SvcLog | Out-Null
$log = Join-Path $SvcLog ('restart_all_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.log')
$bad = 0

function Say($m) { $m | Tee-Object -FilePath $log -Append | Out-Null; Write-Host $m }
function Bad($m) { Say ('[FAIL] ' + $m); $script:bad++ }
function Ok($m)  { Say ('[PASS] ' + $m) }

# down: front door -> media -> workers -> api -> storage -> cache -> database
# up:   database -> cache -> storage -> api -> api8101 -> celery -> media -> front door
$down = @('AIDramaWebProxy', 'AIDramaMediaMtx', 'AIDramaCelery', 'AIDramaApi8101', 'AIDramaApi', 'AIDramaMinio', 'Memurai', 'postgresql-x64-16')
$up   = @('postgresql-x64-16', 'Memurai', 'AIDramaMinio', 'AIDramaApi', 'AIDramaApi8101', 'AIDramaCelery', 'AIDramaMediaMtx', 'AIDramaWebProxy')
$portOf = @{ 'postgresql-x64-16' = 5434; 'Memurai' = 6379; 'AIDramaMinio' = 9000; 'AIDramaApi' = 8100; 'AIDramaApi8101' = 8101; 'AIDramaMediaMtx' = 1935; 'AIDramaWebProxy' = 8080 }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say '==== restart all services ===='
Say ('admin: ' + $isAdmin + '  time: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
if (-not $isAdmin) { Bad 'must run elevated (SCM control)'; Say 'RESULT: PROBLEMS'; exit 2 }

function Wait-State($name, $want, $seconds) {
    $svc = Get-Service -Name $name -ErrorAction SilentlyContinue
    if ($null -eq $svc) { return $false }
    try { $svc.WaitForStatus($want, [timespan]::FromSeconds($seconds)) } catch { }
    $svc.Refresh()
    return ($svc.Status.ToString() -eq $want)
}

Say ''
Say '[1/3] stopping'
foreach ($s in $down) {
    $svc = Get-Service -Name $s -ErrorAction SilentlyContinue
    if ($null -eq $svc) { Say ('  skip ' + $s + ' (not installed)'); continue }
    if ($svc.Status -ne 'Stopped') {
        Stop-Service -Name $s -Force -ErrorAction SilentlyContinue
        if (Wait-State $s 'Stopped' 30) { Say ('  stopped ' + $s) } else { Bad ($s + ' did not stop') }
    } else { Say ('  already stopped ' + $s) }
}
Start-Sleep -Seconds 2

Say ''
Say '[2/3] starting'
foreach ($s in $up) {
    $svc = Get-Service -Name $s -ErrorAction SilentlyContinue
    if ($null -eq $svc) { Say ('  skip ' + $s + ' (not installed)'); continue }
    Start-Service -Name $s -ErrorAction SilentlyContinue
    if (Wait-State $s 'Running' $WaitSeconds) { Ok ('started ' + $s) } else { Bad ($s + ' did not reach Running') }
}

Say ''
Say '[3/3] verifying ports + endpoints'
$deadline = (Get-Date).AddSeconds(60)
$ports = @(5434, 6379, 9000, 8100, 8101, 8080, 1935, 8888, 8889)
while ((Get-Date) -lt $deadline) {
    $open = @($ports | Where-Object { Get-NetTCPConnection -State Listen -LocalPort $_ -ErrorAction SilentlyContinue })
    if ($open.Count -eq $ports.Count) { break }
    Start-Sleep -Seconds 2
}
foreach ($p in $ports) {
    if (Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue) { Ok ('port ' + $p + ' listening') }
    else { Bad ('port ' + $p + ' NOT listening') }
}

$probes = @(
    @{ n = 'minio health/live';     u = 'http://127.0.0.1:9000/minio/health/live' },
    @{ n = 'api /healthz';          u = 'http://127.0.0.1:8100/healthz' },
    @{ n = 'api /healthz/capacity'; u = 'http://127.0.0.1:8100/healthz/capacity' },
    @{ n = 'front door /';          u = 'http://127.0.0.1:8080/' },
    @{ n = 'front door /healthz';   u = 'http://127.0.0.1:8080/healthz' },
    @{ n = 'mediamtx api';          u = 'http://127.0.0.1:9997/v3/paths/list' }
)
foreach ($pr in $probes) {
    try {
        $r = Invoke-WebRequest -Uri $pr.u -UseBasicParsing -TimeoutSec 10
        if ($r.StatusCode -eq 200) { Ok ($pr.n + ' HTTP 200') } else { Bad ($pr.n + ' HTTP ' + $r.StatusCode) }
    } catch { Bad ($pr.n + ' ' + $_.Exception.Message.Split("`n")[0]) }
}

# every tier process must be session 0 again (services, not a logon session).
# Match listeners owned by THIS service's own process tree (nssm -> app master -> workers),
# not the first socket on the port: Docker/WSL relays may hold another socket on the same port.
function Get-DescendantPids($rootPid) {
    $tree = @($rootPid)
    $queue = @($rootPid)
    while ($queue.Count -gt 0) {
        $cur = $queue[0]; $queue = @($queue | Select-Object -Skip 1)
        $kids = Get-CimInstance Win32_Process -Filter "ParentProcessId=$cur" -ErrorAction SilentlyContinue
        foreach ($k in $kids) {
            if ($tree -notcontains $k.ProcessId) { $tree += $k.ProcessId; $queue += $k.ProcessId }
        }
    }
    return $tree
}

foreach ($k in $portOf.Keys) {
    $svcCim = Get-CimInstance Win32_Service -Filter "Name='$k'" -ErrorAction SilentlyContinue
    if ($null -eq $svcCim -or -not $svcCim.ProcessId) { continue }
    $tree = Get-DescendantPids $svcCim.ProcessId
    $mine = @(Get-NetTCPConnection -State Listen -LocalPort $portOf[$k] -ErrorAction SilentlyContinue |
        Where-Object { $tree -contains $_.OwningProcess })
    if ($mine.Count -eq 0) { Bad ($k + ' no listener in own process tree (port held by another process?)'); continue }
    $p = Get-Process -Id $mine[0].OwningProcess -ErrorAction SilentlyContinue
    if ($null -eq $p) { continue }
    if ($p.SessionId -eq 0) { Ok ($k + ' session=0 pid=' + $p.Id) } else { Bad ($k + ' session=' + $p.SessionId) }
}

Say ''
Say ('log: ' + $log)
if ($bad -gt 0) { Say ('RESULT: PROBLEMS (' + $bad + ')'); exit 1 }
Say 'RESULT: ALL GREEN'; exit 0

