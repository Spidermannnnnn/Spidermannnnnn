# ============================================================
#  restart-api.ps1  -- Restart backend services in dependency order
#  Dependency: AIDramaWebProxy depends on AIDramaApi / AIDramaApi8101
#  Order: stop WebProxy -> restart Api/8101/Celery -> start WebProxy
#  Auto-elevates via UAC; pauses at the end so the window does not close.
#  Service status is read from Get-Service (authoritative); nssm console
#  messages are discarded so the log stays ASCII and clean.
# ============================================================

$ErrorActionPreference = 'Continue'
$nssm = 'E:\Project\ai_drama_saas\tools\nssm\nssm.exe'
$log  = 'E:\Project\ai_drama_saas\tools\restart-last.log'
$svcs = 'AIDramaApi', 'AIDramaApi8101', 'AIDramaCelery', 'AIDramaWebProxy'

# ---- Self-elevate: relaunch as admin if not already elevated ----
$isAdmin = ([Security.Principal.WindowsPrincipal]::new(
    [Security.Principal.WindowsIdentity]::GetCurrent())).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Host 'Administrator required, requesting UAC elevation...' -ForegroundColor Yellow
    Start-Process powershell -Verb RunAs -ArgumentList @(
        '-NoExit', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $PSCommandPath
    )
    exit
}

function Log($m) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $m
    Write-Host $line
    Add-Content -Path $log -Value $line -Encoding UTF8
}

function SvcStatus($name) {
    return (Get-Service -Name $name -ErrorAction Stop).Status
}

function Invoke-Nssm($action, $name, $waitSec) {
    & $nssm $action $name 2>&1 | Out-Null
    Start-Sleep -Seconds $waitSec
    Log ("{0} {1} => {2}" -f $action, $name, (SvcStatus $name))
}

try {
    if (-not (Test-Path $nssm)) { throw "nssm.exe not found: $nssm" }

    "==== restart $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ====" | Set-Content -Path $log -Encoding UTF8
    Log "nssm = $nssm"

    Invoke-Nssm 'stop'    'AIDramaWebProxy'  2
    Invoke-Nssm 'restart' 'AIDramaApi'       5
    Invoke-Nssm 'restart' 'AIDramaApi8101'   5
    Invoke-Nssm 'restart' 'AIDramaCelery'    5
    Invoke-Nssm 'start'   'AIDramaWebProxy'  3

    Start-Sleep -Seconds 3
    Log '==== Service status ===='
    foreach ($s in $svcs) {
        Log ("{0} => {1}" -f $s, (SvcStatus $s))
    }
    Log 'Done.'
}
catch {
    Log ("[ERROR] " + $_.Exception.Message)
    Log $_.ScriptStackTrace
}

Write-Host ''
Read-Host 'Press Enter to exit'
