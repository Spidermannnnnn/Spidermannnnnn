# Restart the python application tier (API x2 + Celery) after a code change.
# Everything else (PG/MinIO/nginx/MediaMTX) stays untouched.
# Must run ELEVATED.
#
# Usage: powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\restart_api_services.ps1

param([string]$Root = 'E:\Project\ai_drama_saas', [int]$WaitSeconds = 90)

$ErrorActionPreference = 'Continue'
$bad = 0
function Say($m) { Write-Host $m }
function Bad($m) { Say ('[FAIL] ' + $m); $script:bad++ }
function Ok($m)  { Say ('[PASS] ' + $m) }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say '==== restart api tier ===='
Say ('admin: ' + $isAdmin + '  ' + (Get-Date -Format 'HH:mm:ss'))
if (-not $isAdmin) { Bad 'must run elevated'; exit 2 }

$svcs = @('AIDramaApi', 'AIDramaApi8101', 'AIDramaCelery')
foreach ($s in $svcs) {
    $svc = Get-Service -Name $s -ErrorAction SilentlyContinue
    if ($null -eq $svc) { Say ('  skip ' + $s + ' (not installed)'); continue }
    Stop-Service -Name $s -Force -ErrorAction SilentlyContinue
    try { $svc.WaitForStatus('Stopped', [timespan]::FromSeconds(30)) } catch { }
    Start-Service -Name $s -ErrorAction SilentlyContinue
    $svc.Refresh()
    try { $svc.WaitForStatus('Running', [timespan]::FromSeconds($WaitSeconds)) } catch { }
    $svc.Refresh()
    if ($svc.Status -eq 'Running') { Ok ('restarted ' + $s) } else { Bad ($s + ' status=' + $svc.Status) }
}

Say '[verify]'
$deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $deadline) {
    $ok = $true
    foreach ($p in 8100, 8101) {
        if (-not (Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue)) { $ok = $false }
    }
    if ($ok) { break }
    Start-Sleep -Seconds 2
}
foreach ($p in 8100, 8101) {
    if (Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue) { Ok ('port ' + $p + ' listening') } else { Bad ('port ' + $p + ' NOT listening') }
}
foreach ($u in @(@{n='8100 /healthz';p=8100}, @{n='8101 /healthz';p=8101})) {
    try { $r = Invoke-WebRequest ('http://127.0.0.1:' + $u.p + '/healthz') -UseBasicParsing -TimeoutSec 10
          if ($r.StatusCode -eq 200) { Ok ($u.n + ' HTTP 200') } else { Bad ($u.n + ' HTTP ' + $r.StatusCode) } } catch { Bad ($u.n + ' ' + $_.Exception.Message.Split("`n")[0]) }
}

Say ''
if ($bad -gt 0) { Say ('RESULT: PROBLEMS (' + $bad + ')'); exit 1 }
Say 'RESULT: ALL GREEN'; exit 0
