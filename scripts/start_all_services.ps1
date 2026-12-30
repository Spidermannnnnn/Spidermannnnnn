# Start the full local Windows service stack without restarting already-running services.
#
# Dependency-safe order: PostgreSQL -> Redis -> MinIO -> API -> Celery -> MediaMTX -> Nginx.
# Existing Running services are left untouched; stopped/missing services are started and verified.
# A docker container that publishes a stack port is a duplicate deployment and is stopped when it
# belongs to THIS compose project (the local Windows stack owns 8080/8100/6379/5434/9000/1935).
# Must run ELEVATED (SCM control of system services).
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\start_all_services.ps1
#   ... start_all_services.ps1 -Check    => read-only status report, runs UNELEVATED
#
# For a full stop/start cycle instead, use restart_all_services.ps1.

param(
    [string]$Root = 'E:\Project\ai_drama_saas',
    [int]$WaitSeconds = 90,
    [switch]$Check   # read-only: report status only, never start services / resurrect pm2 / stop containers
)

$ErrorActionPreference = 'Continue'

$SvcLog = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $SvcLog | Out-Null
$log = Join-Path $SvcLog ('start_all_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.log')
$bad = 0

function Say($m) { $m | Tee-Object -FilePath $log -Append | Out-Null; Write-Host $m }
function Bad($m) { Say ('[FAIL] ' + $m); $script:bad++ }
function Ok($m)  { Say ('[PASS] ' + $m) }
function Warn($m) { Say ('[WARN] ' + $m) }

function Test-Port([int]$port) {
    try {
        $c = New-Object Net.Sockets.TcpClient
        $c.Connect('127.0.0.1', $port)
        $c.Close()
        return $true
    } catch { return $false }
}

function Wait-State($name, $want, $seconds) {
    $svc = Get-Service -Name $name -ErrorAction SilentlyContinue
    if ($null -eq $svc) { return $false }
    try { $svc.WaitForStatus($want, [timespan]::FromSeconds($seconds)) } catch { }
    $svc.Refresh()
    return ($svc.Status.ToString() -eq $want)
}

# A service may have started its app process itself (nssm -> python -> workers);
# match the listener against its process tree, not just "first socket on the port",
# because Docker / WSL relays can hold a second socket on the same port.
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

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say '==== start all local services ===='
Say ('admin: ' + $isAdmin + '  time: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
if ($Check) { Say '[check] read-only: no service start / no pm2 resurrect / no docker stop' }
if (-not $isAdmin -and -not $Check) { Bad 'must run elevated (SCM control)'; Say 'RESULT: PROBLEMS'; exit 2 }

$ports = @(5434, 6379, 9000, 8100, 8080, 1935, 8888, 8889, 9997)

# Service name / TCP port it must serve / whether it must own a Session 0 listener.
$svcOrder = @(
    @{ Name = 'postgresql-x64-16'; Port = 5434; Session0 = $true },
    @{ Name = 'Memurai';           Port = 6379; Session0 = $true },
    @{ Name = 'AIDramaMinio';      Port = 9000; Session0 = $true },
    @{ Name = 'AIDramaApi';        Port = 8100; Session0 = $true },
    @{ Name = 'AIDramaCelery';     Port = 0;    Session0 = $true },
    @{ Name = 'AIDramaMediaMtx';   Port = 1935; Session0 = $true },
    @{ Name = 'AIDramaWebProxy';   Port = 8080; Session0 = $true }
)

Say ''
Say '[0/3] docker port contention'
$docker = Get-Command docker -ErrorAction SilentlyContinue
if ($null -eq $docker) {
    Say '  skip docker check (docker cli not found)'
} else {
    # no embedded double quotes in --format: PS 5.1 mangles them and docker then prints nothing
    $rows = @(& docker ps --format '{{.Names}}|{{.Ports}}' 2>$null)
    $code = $LASTEXITCODE
    if ($rows.Count -eq 0 -and $code -ne 0) { Warn 'docker ps failed - port contention check skipped' }
    $hit = $false
    foreach ($row in $rows) {
        if (-not $row) { continue }
        $parts = $row.Split('|')
        if ($parts.Count -lt 2) { continue }
        $name = $parts[0]; $map = $parts[1]
        $hostPorts = @([regex]::Matches($map, ':(\d+)->') | ForEach-Object { [int]$_.Groups[1].Value })
        $conflict = @($hostPorts | Where-Object { $ports -contains $_ } | Select-Object -Unique)
        if ($conflict.Count -eq 0) { continue }
        $hit = $true
        # this repo's compose file pins container_name: ai_drama_* - that prefix is the duplicate deploy
        if ($name -like 'ai_drama_*') {
            if ($Check) {
                Warn ('duplicate container ' + $name + ' publishes ' + ($conflict -join ',') + ' - would be stopped')
                continue
            }
            Say ('  [FIX] stopping duplicate container ' + $name + ' (publishes ' + ($conflict -join ',') + ')')
            & docker stop $name 2>&1 | Out-Null
            Ok ('stopped duplicate ' + $name)
        } else {
            Warn ('container ' + $name + ' publishes stack port(s) ' + ($conflict -join ',') + ' - foreign deploy, not stopping it')
        }
    }
    if (-not $hit) { Ok 'no docker container publishes stack ports' }
}

Say ''
Say '[1/3] starting stopped services'
foreach ($d in $svcOrder) {
    $svc = Get-Service -Name $d.Name -ErrorAction SilentlyContinue
    if ($null -eq $svc) { Say ('  skip ' + $d.Name + ' (not installed)'); continue }
    if ($svc.Status -eq 'Running') {
        Ok ($d.Name + ' already Running')
        continue
    }
    if ($Check) { Warn ($d.Name + ' is ' + $svc.Status + ' (would be started)'); continue }
    Start-Service -Name $d.Name -ErrorAction SilentlyContinue
    if (Wait-State $d.Name 'Running' $WaitSeconds) { Ok ('started ' + $d.Name) }
    else { Bad ($d.Name + ' did not reach Running') }
}
Start-Sleep -Seconds 2

Say ''
Say '[2/3] verifying ports'
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $deadline) {
    $open = @($ports | Where-Object { Test-Port $_ })
    if ($open.Count -eq $ports.Count) { break }
    Start-Sleep -Seconds 2
}
foreach ($p in $ports) {
    if (Test-Port $p) { Ok ('port ' + $p + ' listening') }
    else { Bad ('port ' + $p + ' NOT listening') }
}

Say ''
Say '[pm2] ensuring pm2 processes ...'
if (Test-Port 8100) {
    Ok 'pm2 already up - skip resurrect'
} else {
    # 8100 is the business entry: bring the pm2 app stack back only when nothing serves it
    $pm2 = Join-Path $env:APPDATA 'npm\pm2.cmd'
    $nodeDir = 'D:\Dowload\Node\node-v22.19.0-win-x64'
    if (-not (Test-Path $pm2)) {
        Bad ('pm2 not found: ' + $pm2)
    } elseif ($Check) {
        Warn ('8100 closed, pm2 would be resurrected from ' + $pm2)
    } else {
        $env:PM2_HOME = Join-Path $env:USERPROFILE '.pm2'
        if (Test-Path $nodeDir) { $env:PATH = $nodeDir + ';' + (Join-Path $env:APPDATA 'npm') + ';' + $env:PATH }
        Push-Location (Join-Path $Root 'backend')
        try { $out = & $pm2 resurrect 2>&1 } finally { Pop-Location }
        Say ('  ' + ((($out | Out-String) -replace '\r?\n', ' | ').Trim()))
        $deadline = (Get-Date).AddSeconds(30)
        while ((Get-Date) -lt $deadline -and -not (Test-Port 8100)) { Start-Sleep -Seconds 2 }
        if (Test-Port 8100) { Ok 'pm2 resurrect opened 8100' } else { Bad 'pm2 resurrect did not open 8100' }
    }
}

Say ''
Say '[3/3] verifying HTTP endpoints'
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

# NSSM app listeners must be Session 0; a logon-session listener dies on logout.
foreach ($d in $svcOrder) {
    if (-not $d.Session0 -or $d.Port -eq 0) { continue }
    $svcCim = Get-CimInstance Win32_Service -Filter "Name='$($d.Name)'" -ErrorAction SilentlyContinue
    if ($null -eq $svcCim -or -not $svcCim.ProcessId) { continue }
    $tree = Get-DescendantPids $svcCim.ProcessId
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $d.Port -ErrorAction SilentlyContinue)
    $mine = @($listeners | Where-Object { $tree -contains $_.OwningProcess })
    if ($mine.Count -eq 0) {
        # port can be served by a user-session process (pm2-held business app) - report, do not fail
        $other = $listeners | Select-Object -First 1
        if ($null -eq $other) { Bad ($d.Name + ' port ' + $d.Port + ' has no listener'); continue }
        $p = Get-Process -Id $other.OwningProcess -ErrorAction SilentlyContinue
        $sid = if ($null -ne $p) { $p.SessionId } else { '?' }
        Ok ($d.Name + ' port ' + $d.Port + ' served outside service tree (pid=' + $other.OwningProcess + ' session=' + $sid + ')')
        continue
    }
    $p = Get-Process -Id $mine[0].OwningProcess -ErrorAction SilentlyContinue
    if ($null -eq $p) { continue }
    if ($p.SessionId -eq 0) { Ok ($d.Name + ' session=0 pid=' + $p.Id) } else { Bad ($d.Name + ' session=' + $p.SessionId) }
}

Say ''
Say ('log: ' + $log)
if ($bad -gt 0) { Say ('RESULT: PROBLEMS (' + $bad + ')'); exit 1 }
Say 'RESULT: ALL GREEN'; exit 0
