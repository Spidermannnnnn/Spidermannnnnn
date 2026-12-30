# Promote native MinIO from "scheduled task + supervisor guard" to a real Windows service.
#
# Before: task AIDrama-Stack -> stack_supervisor.ps1 -MinioOnly watches 9000 and starts minio.exe.
# After:  service AIDramaMinio (NSSM) runs minio.exe directly, restart on crash (15s), auto start.
#         The scheduled task is DISABLED (not deleted) so rollback is one command.
#
# Must run ELEVATED.
# Usage: powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\install_minio_service.ps1 [-DryRun]

param(
    [string]$Root = 'E:\Project\ai_drama_saas',
    [switch]$DryRun
)

$ErrorPreference = 'Continue'
$ErrorActionPreference = 'Continue'

$Nssm     = Join-Path $Root 'tools\nssm\nssm.exe'
$MinioExe = Join-Path $Root 'tools\minio\minio.exe'
$MinioData= Join-Path $Root '.data\minio'
$SvcLog   = Join-Path $Root 'logs\services'
$SvcName  = 'AIDramaMinio'
$TaskName = 'AIDrama-Stack'
$bad      = 0

function Say($m) { Write-Host $m }
function Bad($m) { Write-Host ('[FAIL] ' + $m) }
function Ok($m)  { Write-Host ('[PASS] ' + $m) }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say '==== install MinIO service ===='
Say ('admin: ' + $isAdmin + '  exe: ' + $MinioExe)
if (-not $isAdmin -and -not $DryRun) { Bad 'must run elevated'; exit 2 }
if (-not (Test-Path $Nssm))     { Bad ('nssm missing: ' + $Nssm); exit 3 }
if (-not (Test-Path $MinioExe)) { Bad ('minio.exe missing: ' + $MinioExe); exit 3 }
if (-not (Test-Path $MinioData)){ Bad ('data dir missing: ' + $MinioData); exit 3 }
New-Item -ItemType Directory -Force -Path $SvcLog | Out-Null

# credentials live in backend\.env; read them so the service does not need a wrapper script
$envFile = Join-Path $Root 'backend\.env'
$user = $null; $pass = $null
if (Test-Path $envFile) {
    Get-Content $envFile | ForEach-Object {
        if ($_ -match '^\s*MINIO_ROOT_USER\s*=\s*(.+)$')     { $user = $Matches[1].Trim() }
        if ($_ -match '^\s*MINIO_ROOT_PASSWORD\s*=\s*(.+)$') { $pass = $Matches[1].Trim() }
    }
}
if (-not $user -or -not $pass) { Bad 'MINIO_ROOT_USER / MINIO_ROOT_PASSWORD not found in backend\.env'; exit 3 }
Say ('  creds from backend\.env: user=' + $user + ' password=***')

$minioArgs = 'server "' + $MinioData + '" --address 127.0.0.1:9000 --console-address 127.0.0.1:9006'

# ---- 1. stop the scheduled-task guard first (otherwise it re-spawns minio and we race) ----
Say ''
Say ('[1/5] disabling scheduled task ' + $TaskName)
if ($DryRun) { Say '  DRY: schtasks /change /disable' }
else {
    $bk = Join-Path $Root 'logs\backup'
    New-Item -ItemType Directory -Force -Path $bk | Out-Null
    & schtasks /query /tn $TaskName /xml 2>$null | Out-File (Join-Path $bk 'AIDrama-Stack.task.xml') -Encoding utf8
    & schtasks /change /tn $TaskName /disable 2>&1 | ForEach-Object { Say ('  ' + $_) }
    if (Test-Path (Join-Path $bk 'AIDrama-Stack.task.xml')) { Ok ('task xml backed up: logs\backup\AIDrama-Stack.task.xml') }
}

Say '[2/5] stopping supervisor + stray minio'
if (-not $DryRun) {
    $sups = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like '*stack_supervisor*' })
    foreach ($s in $sups) { Say ('  kill supervisor pid=' + $s.ProcessId); Stop-Process -Id $s.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 2
    Get-Process minio -ErrorAction SilentlyContinue | ForEach-Object {
        Say ('  kill minio pid=' + $_.Id)
        Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 3
}

# ---- 2. register service --------------------------------------------------------------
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
    Say ('  DRY: nssm install ' + $SvcName + ' ' + $MinioExe + ' ' + $minioArgs)
} else {
    $r = & $Nssm install $SvcName $MinioExe $minioArgs 2>&1
    if ($LASTEXITCODE -ne 0) { Bad ('install failed: ' + ($r -join ' ')); exit 5 }
    & $Nssm set $SvcName AppDirectory $Root                                        | Out-Null
    # both vars in ONE call: AppEnvironmentExtra is a multi-string, a second single-value
    # call can overwrite the first instead of appending.
    & $Nssm set $SvcName AppEnvironmentExtra ('MINIO_ROOT_USER=' + $user) ('MINIO_ROOT_PASSWORD=' + $pass) | Out-Null
    & $Nssm set $SvcName DisplayName 'ai_drama_saas object storage (MinIO)'        | Out-Null
    & $Nssm set $SvcName Description 'S3 compatible storage on 9000, console 9006' | Out-Null
    & $Nssm set $SvcName Start SERVICE_AUTO_START                                  | Out-Null
    & $Nssm set $SvcName AppStdout (Join-Path $SvcLog ($SvcName + '.out.log'))    | Out-Null
    & $Nssm set $SvcName AppStderr (Join-Path $SvcLog ($SvcName + '.err.log'))    | Out-Null
    & $Nssm set $SvcName AppRotateFiles 1                                          | Out-Null
    & $Nssm set $SvcName AppRotateBytes 10485760                                   | Out-Null
    & $Nssm set $SvcName AppStopMethodConsole 3000                                 | Out-Null
    & $Nssm set $SvcName AppRestartDelay 15000                                     | Out-Null
    Say ('  status=' + ((& $Nssm status $SvcName) -join '').Trim())
}

# ---- 3. start + verify ----------------------------------------------------------------
Say '[4/5] start'
if (-not $DryRun) {
    & $Nssm start $SvcName 2>&1 | ForEach-Object { if ($_ -match 'error|fail|denied') { Say ('  ' + $_) } }
    $svc = Get-Service $SvcName -ErrorAction SilentlyContinue
    try { $svc.WaitForStatus('Running', [timespan]::FromSeconds(60)) } catch { }
    $svc.Refresh()
    if ($svc.Status -ne 'Running') { Bad ($SvcName + ' status=' + $svc.Status + ' (see logs\services\' + $SvcName + '.err.log)'); exit 6 }
    Ok ($SvcName + ' ' + $svc.Status + ' / ' + $svc.StartType)
}

Say '[5/5] verify'
if (-not $DryRun) {
    $deadline = (Get-Date).AddSeconds(45)
    while ((Get-Date) -lt $deadline -and -not (Get-NetTCPConnection -State Listen -LocalPort 9000 -ErrorAction SilentlyContinue)) { Start-Sleep -Seconds 2 }
    foreach ($p in 9000, 9006) {
        if (Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue) { Ok ('port ' + $p + ' listening') }
        else { Bad ('port ' + $p + ' NOT listening'); $bad++ }
    }
    try {
        $r = Invoke-WebRequest 'http://127.0.0.1:9000/minio/health/live' -UseBasicParsing -TimeoutSec 8
        if ($r.StatusCode -eq 200) { Ok 'minio health/live HTTP 200' } else { Bad ('minio health HTTP ' + $r.StatusCode); $bad++ }
    } catch { Bad ('minio health ' + $_.Exception.Message.Split("`n")[0]); $bad++ }

    $c = Get-NetTCPConnection -State Listen -LocalPort 9000 -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) {
        $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
        if ($p) { if ($p.SessionId -eq 0) { Ok ('minio owned by service session session=0 pid=' + $p.Id) } else { Bad ('minio session=' + $p.SessionId); $bad++ } }
    }
}

Say ''
Say '---- notes ----'
Say '  s3 endpoint:  http://127.0.0.1:9000   console: http://127.0.0.1:9006'
Say ('  restart:      nssm restart ' + $SvcName)
Say ('  guard task:   ' + $TaskName + ' is DISABLED (minio is a service now; NSSM restarts it on crash)')
Say '  rollback:     schtasks /change /tn AIDrama-Stack /enable  then  nssm remove AIDramaMinio confirm'
Say ''
if ($DryRun) { Say 'RESULT: DRY OK'; exit 0 }
if ($bad -gt 0) { Say 'RESULT: PROBLEMS'; exit 1 }
Say 'RESULT: ALL GREEN'; exit 0

