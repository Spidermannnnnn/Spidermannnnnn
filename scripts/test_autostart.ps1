# Cold-start rehearsal: take the whole stack down, let the scheduled task
# bring it back, then judge. Must run elevated.
#   powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\test_autostart.ps1
$ErrorActionPreference = 'Continue'
$Root = 'E:\Project\ai_drama_saas'
$Log  = Join-Path $Root 'logs\stack_supervisor.log'
$PM2  = 'C:\Users\HP\AppData\Roaming\npm\pm2.cmd'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Write-Host 'ERROR: must run as administrator.'; exit 1 }

function Test-Port([int]$port) {
    try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', $port); $c.Close(); return $true }
    catch { return $false }
}

Write-Host '==== cold-start rehearsal ===='
Write-Host '[1/5] stop supervisor processes'
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
    Where-Object { $_.CommandLine -like '*stack_supervisor*' } |
    ForEach-Object { Write-Host ('   kill pid ' + $_.ProcessId); Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2

Write-Host '[2/5] stop minio'
Get-Process minio -ErrorAction SilentlyContinue | ForEach-Object { Write-Host ('   kill pid ' + $_.Id); Stop-Process -Id $_.Id -Force }

Write-Host '[3/5] pm2 kill'
Push-Location (Join-Path $Root 'backend')
& $PM2 kill 2>&1 | ForEach-Object { Write-Host ('   ' + $_) }
Pop-Location
Start-Sleep -Seconds 3

Write-Host '[3b] force kill leftovers (needed when the daemon is owned by another account)'
Get-CimInstance Win32_Process |
    Where-Object { ($_.Name -eq 'node.exe' -or $_.Name -eq 'python.exe') -and ($_.CommandLine -match 'pm2|ai_drama_saas|ollama-proxy') } |
    ForEach-Object { Write-Host ('   kill ' + $_.Name + ' pid ' + $_.ProcessId); Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 3

Write-Host ('   state now: 9000=' + (Test-Port 9000) + ' 8100=' + (Test-Port 8100))
if ((Test-Port 9000) -or (Test-Port 8100)) { Write-Host 'ERROR: stack still up, cannot test.'; exit 1 }

Write-Host '[4/5] start scheduled task AIDrama-Stack'
schtasks /run /tn AIDrama-Stack 2>&1 | ForEach-Object { Write-Host ('   ' + $_) }

Write-Host '[5/5] waiting for recovery (max 150s)...'
$t0 = Get-Date
$minioOk = $false
$apiOk = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 5
    $minioOk = Test-Port 9000
    $apiOk = Test-Port 8100
    $el = [int]((Get-Date) - $t0).TotalSeconds
    Write-Host ('   t+' + $el + 's  9000=' + $minioOk + '  8100=' + $apiOk)
    if ($minioOk -and $apiOk) { break }
}

$healthOk = $false
if ($apiOk) {
    try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8100/healthz' -UseBasicParsing -TimeoutSec 10; $healthOk = ($r.StatusCode -eq 200) } catch { $healthOk = $false }
}

$pm2Ok = $false
try {
    Push-Location (Join-Path $Root 'backend')
    $out = & $PM2 jlist 2>&1 | Out-String
    Pop-Location
    $pm2Ok = -not ($out -match 'EPERM')
    Write-Host ('   pm2 CLI usable by this account: ' + $pm2Ok)
} catch { Write-Host ('   pm2 CLI check failed: ' + $_.Exception.Message) }

Write-Host ''
Write-Host '---- supervisor log (last 12) ----'
if (Test-Path $Log) { Get-Content $Log -Tail 12 | ForEach-Object { Write-Host ('  ' + $_) } }
Write-Host ''

if ($minioOk -and $apiOk -and $healthOk -and $pm2Ok) {
    Write-Host 'RESULT: PASS - task brought the stack back and pm2 stays controllable.'; exit 0
}

Write-Host 'RESULT: FAIL'
Write-Host 'Falling back: starting a supervisor under the current admin account...'
Start-Process -FilePath 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-WindowStyle','Hidden','-File',(Join-Path $Root 'scripts\stack_supervisor.ps1')) -WindowStyle Hidden
Write-Host 'Fallback supervisor launched. Re-run check_stack.ps1 in about 60s.'
exit 1
