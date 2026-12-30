# One-command health self-check after a reboot / cold start.
# Usage:  powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\check_stack.ps1
#         ... check_stack.ps1 -ExpectBoot
#            => adds a hard check: the last "stack supervisor boot" line must be NEWER than
#               this machine's last boot time, i.e. the scheduled task really fired at startup.
#         ... check_stack.ps1 -BootAfter '2026-11-25 14:30'
#            => same check, but compared against a time you give by hand.
# Exit code 0 = all green, 1 = something failed.

param(
    [switch]$ExpectBoot,
    [string]$BootAfter = ''
)

$ErrorActionPreference = 'Continue'
$Root = 'E:\Project\ai_drama_saas'
$Log = Join-Path $Root 'logs\stack_supervisor.log'
$fail = 0

function Show([string]$name, [bool]$ok, [string]$extra = '') {
    if ($ok) { $tag = 'PASS' } else { $tag = 'FAIL'; $script:fail++ }
    Write-Host ('[{0}] {1,-28} {2}' -f $tag, $name, $extra)
}

function Test-Port([int]$port) {
    try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', $port); $c.Close(); return $true }
    catch { return $false }
}

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

Write-Host '==== stack self check ===='
Write-Host ('time: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '  admin: ' + $isAdmin)
Write-Host ''

$svc = Get-Service postgresql-x64-16 -ErrorAction SilentlyContinue
if ($null -eq $svc) { Show 'postgresql-x64-16' $false 'service missing' }
else { Show 'postgresql-x64-16' ($svc.Status -eq 'Running') ($svc.Status.ToString() + ' / ' + $svc.StartType.ToString()) }

# ports that must be there; 5173 (vite dev) and 8080 (nginx) depend on which web tier is installed
$wantPorts = @(5434, 6379, 9000, 8100, 8101)
if (Get-Service AIDramaWeb      -ErrorAction SilentlyContinue) { $wantPorts += 5173 }
if (Get-Service AIDramaWebProxy -ErrorAction SilentlyContinue) { $wantPorts += 8080 }
if (Get-Service AIDramaRtmp     -ErrorAction SilentlyContinue) { $wantPorts += 1935 }
$mtx = Get-Service AIDramaMediaMtx -ErrorAction SilentlyContinue
if ($mtx) { $wantPorts += 1935, 8888, 8889, 9997 }
foreach ($p in $wantPorts) {
    Show ('port ' + $p) (Test-Port $p) ''
}

try {
    $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8100/healthz' -UseBasicParsing -TimeoutSec 8
    Show 'api /healthz' ($r.StatusCode -eq 200) ('HTTP ' + $r.StatusCode)
} catch { Show 'api /healthz' $false $_.Exception.Message }

try {
    $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8100/healthz/capacity' -UseBasicParsing -TimeoutSec 8
    Show 'api /healthz/capacity' ($r.StatusCode -eq 200) ('HTTP ' + $r.StatusCode)
} catch { Show 'api /healthz/capacity' $false $_.Exception.Message }

try {
    $r = Invoke-WebRequest -Uri 'http://127.0.0.1:9000/minio/health/live' -UseBasicParsing -TimeoutSec 8
    Show 'minio health/live' ($r.StatusCode -eq 200) ('HTTP ' + $r.StatusCode)
} catch { Show 'minio health/live' $false $_.Exception.Message }

# front door: only when nginx is installed, and it must serve the built UI + reach the api
if (Get-Service AIDramaWebProxy -ErrorAction SilentlyContinue) {
    try {
        $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8080/' -UseBasicParsing -TimeoutSec 8
        Show 'web proxy / (dist)' ($r.StatusCode -eq 200) ('HTTP ' + $r.StatusCode)
    } catch { Show 'web proxy / (dist)' $false $_.Exception.Message }

    try {
        $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8080/healthz' -UseBasicParsing -TimeoutSec 8
        Show 'web proxy /healthz' ($r.StatusCode -eq 200) ('HTTP ' + $r.StatusCode + ' via nginx')
    } catch { Show 'web proxy /healthz' $false $_.Exception.Message }

    try {
        $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8080/production' -UseBasicParsing -TimeoutSec 8
        Show 'web proxy SPA fallback' ($r.StatusCode -eq 200) ('HTTP ' + $r.StatusCode)
    } catch { Show 'web proxy SPA fallback' $false $_.Exception.Message }
}

# task visibility: a SYSTEM task is unreadable to a non-elevated token, so only judge it as admin
if ($isAdmin) {
    schtasks /query /tn AIDrama-Stack > $null 2>&1
    if ($LASTEXITCODE -eq 0) { Show 'task AIDrama-Stack' $true 'registered' }
    else { Show 'task AIDrama-Stack' $false 'not found' }
} else {
    Show 'task AIDrama-Stack' $true 'unchecked (needs admin)'
}

# app services (NSSM) - if they exist they are the proof that the API comes up with no login
foreach ($svcName in @('AIDramaApi', 'AIDramaApi8101', 'AIDramaCelery', 'AIDramaMinio', 'AIDramaWebProxy', 'AIDramaWeb', 'AIDramaMediaMtx', 'AIDramaRtmp')) {
    $s = Get-Service -Name $svcName -ErrorAction SilentlyContinue
    if ($null -eq $s) {
        $why = switch ($svcName) {
            'AIDramaWebProxy' { 'not installed (no reverse proxy)' }
            'AIDramaWeb'      { 'not installed (vite dev retired)' }
            'AIDramaMinio'    { 'not installed (minio still guarded by plan task)' }
            'AIDramaMediaMtx' { 'not installed (no live media server)' }
            'AIDramaRtmp'     { 'not installed (legacy nginx-rtmp, retired)' }
            default           { 'not installed (apps still under pm2/logon)' }
        }
        Write-Host ('[INFO] service ' + $svcName.PadRight(20) + $why)
    } else {
        Show ('service ' + $svcName.PadRight(20)) ($s.Status -eq 'Running' -and $s.StartType -eq 'Automatic') ($s.Status.ToString() + ' / ' + $s.StartType.ToString())
    }
}

# live media: MediaMTX (rtmp/hls/webrtc) - control api tells the truth, not just the port
if ($mtx) {
    try {
        $r = Invoke-RestMethod -Uri 'http://127.0.0.1:9997/v3/config/global/get' -TimeoutSec 8
        Show 'mediamtx api /v3' ($r.rtmp -eq $true) ('rtmp=' + $r.rtmpAddress + ' hls=' + $r.hls + ' webrtc=' + $r.webrtc)
    } catch { Show 'mediamtx api /v3' $false $_.Exception.Message }

    try {
        $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8889/live/healthcheck' -UseBasicParsing -TimeoutSec 8
        Show 'mediamtx webrtc portal' ($r.StatusCode -eq 200) ('HTTP ' + $r.StatusCode)
    } catch { Show 'mediamtx webrtc portal' $false $_.Exception.Message }

    try {
        $r = Invoke-RestMethod -Uri 'http://127.0.0.1:9997/v3/paths/list' -TimeoutSec 8
        Show 'mediamtx paths' $true ('itemCount=' + $r.itemCount + ' ' + (($r.items | ForEach-Object { $_.name + '/' + $_.tracks -join ',' }) -join ' '))
    } catch { Show 'mediamtx paths' $false $_.Exception.Message }
}

$bootLines = @(Get-Content $Log -Tail 300 -ErrorAction SilentlyContinue | Select-String -Pattern '---- stack supervisor boot')
$lastBootLine = if ($bootLines.Count -gt 0) { $bootLines[-1].ToString().Trim() } else { '' }
Write-Host ('[INFO] last supervisor boot         ' + $(if ($lastBootLine) { $lastBootLine } else { '(no boot line found)' }))

# timestamp carried by the last boot line
$lastBootTime = $null
if ($lastBootLine -match '(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})') {
    try { $lastBootTime = [datetime]::ParseExact($Matches[1], 'yyyy-MM-dd HH:mm:ss', $null) } catch { }
}

$osBoot = $null
try { $osBoot = (Get-CimInstance Win32_OperatingSystem -ErrorAction Stop).LastBootUpTime } catch { }

if ($null -ne $osBoot) {
    Write-Host ('[INFO] os last boot                 ' + $osBoot.ToString('yyyy-MM-dd HH:mm:ss') + '  (uptime ' + [math]::Round(((Get-Date) - $osBoot).TotalMinutes, 1) + ' min)')
}

# who owns minio.exe right now: session 0 = started by the boot task (survives logout)
# NOTE: use Get-Process.SessionId, not tasklist CSV - on a Chinese Windows the CSV header
#       is localized ("会话#"), so $mt[0].'Session#' silently yields $null and the check lies.
$minioPid = $null
$minioSess = $null
$minioProc = Get-Process minio -ErrorAction SilentlyContinue | Select-Object -First 1
if ($null -ne $minioProc) { $minioPid = $minioProc.Id; $minioSess = $minioProc.SessionId }
if ($null -ne $minioSess) {
    if ($minioSess -eq 0) { Write-Host ('[INFO] minio.exe                    pid=' + $minioPid + ' session=0 (service session - survives logout)') }
    else { Write-Host ('[INFO] minio.exe                    pid=' + $minioPid + ' session=' + $minioSess + ' (user logon session - will die on logout)') }
} else {
    Write-Host '[INFO] minio.exe                    (not running)'
}

# session of whoever owns a listening port: 0 = service session (survives logout),
# >=1 = a user logon session (dies on logout). Same primitive as the minio check.
function Get-OwnerSession([int]$Port) {
    $c = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($null -eq $c) { return $null }
    $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
    if ($null -eq $p) { return $null }
    return $p.SessionId
}
$webSess = Get-OwnerSession 8080
$mtxSess = Get-OwnerSession 1935
$apiSess = Get-OwnerSession 8100

function ShowSess($label, $sess) {
    if ($null -eq $sess) { Write-Host ('[INFO] ' + $label.PadRight(28) + '(no listener)') }
    elseif ($sess -eq 0) { Write-Host ('[INFO] ' + $label.PadRight(28) + 'session=0 (service session - survives logout)') }
    else { Write-Host ('[INFO] ' + $label.PadRight(28) + 'session=' + $sess + ' (user logon session - dies on logout)') }
}
ShowSess 'nginx front door' $webSess
ShowSess 'mediamtx (1935)' $mtxSess
ShowSess 'api (8100)' $apiSess

# hard check: did the startup task actually run after this boot?
if ($ExpectBoot -or $BootAfter -ne '') {
    $ref = $null
    if ($BootAfter -ne '') {
        try {
            $ref = [datetime]::Parse($BootAfter, [Globalization.CultureInfo]::InvariantCulture)
        } catch {
            Show 'boot after (bad -BootAfter)' $false ('cannot parse: ' + $BootAfter)
        }
    } elseif ($null -ne $osBoot) {
        $ref = $osBoot
    }

    if ($null -ne $ref) {
        # two generations of the boot chain exist:
        #   legacy = plan task AIDrama-Stack + stack_supervisor.ps1 guarding minio
        #   current = everything is an NSSM service (no task, no supervisor)
        $legacyGuard = ($null -eq (Get-Service AIDramaMinio -ErrorAction SilentlyContinue))

        if ($legacyGuard) {
            if ($null -eq $lastBootTime) { Show 'supervisor booted after startup' $false 'no parsable boot line' }
            else {
                $okBoot = ($lastBootTime -ge $ref)
                $delta = [int][math]::Round(($lastBootTime - $ref).TotalSeconds)
                Show 'supervisor booted after startup' $okBoot ('last=' + $lastBootTime.ToString('HH:mm:ss') + ' ref=' + $ref.ToString('HH:mm:ss') + ' delta=' + $delta + 's')
            }

            # the logon-shortcut supervisor also writes a boot line, so the check above can be
            # satisfied by logon alone. this one is specific: the minio-only line comes from
            # the scheduled task, i.e. it proves startup happened WITHOUT anyone logging in.
            $mo = @(Get-Content $Log -Tail 300 -ErrorAction SilentlyContinue | Select-String -Pattern 'boot \(minio only\)')
            $moTime = $null
            if ($mo.Count -gt 0 -and $mo[-1].ToString() -match '(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})') {
                try { $moTime = [datetime]::ParseExact($Matches[1], 'yyyy-MM-dd HH:mm:ss', $null) } catch { }
            }
            if ($null -eq $moTime) {
                Show 'boot task fired after startup' $false 'no (minio only) boot line'
            } else {
                $d2 = [int][math]::Round(($moTime - $ref).TotalSeconds)
                Show 'boot task fired after startup' ($moTime -ge $ref) ('task boot=' + $moTime.ToString('HH:mm:ss') + ' ref=' + $ref.ToString('HH:mm:ss') + ' delta=' + $d2 + 's')
            }
        } else {
            Write-Host '[INFO] boot task / supervisor     skipped (MinIO runs as service AIDramaMinio)'
        }

        # session 0 is the third part of the proof: task-owned, not logon-owned
        Show 'minio owned by service session' ($minioSess -eq 0) ('session=' + $(if ($null -ne $minioSess) { $minioSess } else { 'n/a' }))

        # same proof for the production tier: all of these must come up with no login at all
        if ($null -ne $webSess) { Show 'nginx owned by service session' ($webSess -eq 0) ('session=' + $webSess) }
        if ($null -ne $mtxSess) { Show 'mediamtx owned by service session' ($mtxSess -eq 0) ('session=' + $mtxSess) }
        if ($null -ne $apiSess) { Show 'api 8100 owned by service session' ($apiSess -eq 0) ('session=' + $apiSess) }

        # strongest single line: every tier process must have been (re)spawned AFTER this boot,
        # i.e. the boot chain really started them and nothing was left over from before.
        $tierPorts = [ordered]@{ 'api 8100' = 8100; 'api 8101' = 8101; 'nginx 8080' = 8080; 'mediamtx 1935' = 1935; 'minio 9000' = 9000 }
        $miss = @()
        foreach ($k in $tierPorts.Keys) {
            $pp = $tierPorts[$k]
            $c = Get-NetTCPConnection -State Listen -LocalPort $pp -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($null -eq $c) { $miss += ($k + '=noport'); continue }
            # CIM CreationDate, not Get-Process.StartTime: StartTime on a session-0 process
            # comes back empty for a non-elevated caller, so every tier looked "not started".
            $pc = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $c.OwningProcess) -ErrorAction SilentlyContinue
            $st = $pc.CreationDate
            if ($null -eq $st -or $st -lt $ref.AddSeconds(-10)) { $miss += ($k + ' start=' + $st) }
        }
        Show 'tier processes started after boot' ($miss.Count -eq 0) ($(if ($miss.Count -eq 0) { '5/5 (8100/8101/8080/1935/9000)' } else { ($miss -join '; ') }))
    }
}

$sup = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like '*stack_supervisor*' })
Write-Host ('[INFO] supervisor instances          count=' + $sup.Count + ' (processes in the service session may be invisible here)')

$py = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like '*ai_drama_saas*' })
Write-Host ('[INFO] app python processes          count=' + $py.Count + ' (ports 8100/8101 are the real signal)')

Write-Host ''
Write-Host '---- supervisor log (last 6) ----'
if (Test-Path $Log) { Get-Content $Log -Tail 6 | ForEach-Object { Write-Host ('  ' + $_) } } else { Write-Host '  (no log yet)' }

Write-Host ''
if ($fail -eq 0) { Write-Host 'RESULT: ALL GREEN'; exit 0 }
else { Write-Host ('RESULT: ' + $fail + ' CHECK(S) FAILED'); exit 1 }

