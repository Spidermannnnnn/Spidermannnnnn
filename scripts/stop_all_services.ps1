# Stop the whole service tier in dependency-safe reverse order (front door -> media -> workers -> api -> storage -> cache -> database).
# Does NOT start anything back up. Must run ELEVATED (SCM control of system services).
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\stop_all_services.ps1

param(
    [string]$Root = 'E:\Project\ai_drama_saas',
    [int]$WaitSeconds = 30
)

$ErrorActionPreference = 'Continue'

$SvcLog = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $SvcLog | Out-Null
$log = Join-Path $SvcLog ('stop_all_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.log')
$bad = 0

function Say($m) { $m | Tee-Object -FilePath $log -Append | Out-Null; Write-Host $m }
function Bad($m) { Say ('[FAIL] ' + $m); $script:bad++ }
function Ok($m)  { Say ('[PASS] ' + $m) }

# down: front door -> media -> workers -> api -> storage -> cache -> database
$down = @('AIDramaWebProxy', 'AIDramaMediaMtx', 'AIDramaCelery', 'AIDramaApi8101', 'AIDramaApi', 'AIDramaMinio', 'Memurai', 'postgresql-x64-16')

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say '==== stop all local services ===='
Say ('admin: ' + $isAdmin + '  time: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
if (-not $isAdmin) { Bad 'must run elevated (SCM control)'; Say 'RESULT: PROBLEMS'; exit 2 }

function Wait-State($name, $want, $seconds) {
    $svc = Get-Service -Name $name -ErrorAction SilentlyContinue
    if ($null -eq $svc) { return $false }
    try { $svc.WaitForStatus($want, [timespan]::FromSeconds($seconds)) } catch { }
    $svc.Refresh()
    return ($svc.Status.ToString() -eq $want)
}

foreach ($s in $down) {
    $svc = Get-Service -Name $s -ErrorAction SilentlyContinue
    if ($null -eq $svc) { Say ('  skip ' + $s + ' (not installed)'); continue }
    if ($svc.Status -ne 'Stopped') {
        Stop-Service -Name $s -Force -ErrorAction SilentlyContinue
        if (Wait-State $s 'Stopped' $WaitSeconds) { Ok ('stopped ' + $s) }
        else { Bad ($s + ' did not stop') }
    } else { Say ('  already stopped ' + $s) }
}

Say ''
Say ('log: ' + $log)
if ($bad -gt 0) { Say ('RESULT: PROBLEMS (' + $bad + ')'); exit 1 }
Say 'RESULT: ALL STOPPED'; exit 0
