# Reset the stack to the "user-session owns pm2" model.
# Must run elevated.
#   powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\reset_stack.ps1
# Why this exists: when the boot task owns the pm2 daemon, that daemon lives in
# the service session and its rpc pipe cannot be reached from a desktop
# session (connect EPERM). So: task = minio only, pm2 = started by you.
$ErrorActionPreference = 'Continue'
$Root = 'E:\Project\ai_drama_saas'
$Log  = Join-Path $Root 'logs\stack_supervisor.log'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Write-Host 'ERROR: must run as administrator.'; exit 1 }

function Test-Port([int]$port) {
    try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', $port); $c.Close(); return $true }
    catch { return $false }
}

Write-Host '[1/4] stopping every supervisor / pm2 / app / minio instance'
Get-CimInstance Win32_Process |
    Where-Object {
        ($_.Name -eq 'powershell.exe' -and $_.CommandLine -like '*stack_supervisor*') -or
        ($_.Name -eq 'minio.exe') -or
        ($_.Name -eq 'node.exe' -and $_.CommandLine -match 'pm2|drama|ollama-proxy') -or
        ($_.Name -eq 'python.exe' -and $_.CommandLine -like '*ai_drama_saas*')
    } |
    ForEach-Object { Write-Host ('   kill ' + $_.Name + ' pid ' + $_.ProcessId); Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 4

Write-Host ('   ports now: 9000=' + (Test-Port 9000) + ' 8100=' + (Test-Port 8100))

Write-Host '[2/4] resetting task state, then starting it (minio only)'
schtasks /end /tn AIDrama-Stack 2>&1 | ForEach-Object { Write-Host ('   ' + $_) }
schtasks /run /tn AIDrama-Stack 2>&1 | ForEach-Object { Write-Host ('   ' + $_) }

Write-Host '[3/4] waiting for minio (max 40s)'
for ($i = 0; $i -lt 10; $i++) {
    Start-Sleep -Seconds 4
    if (Test-Port 9000) { break }
}
Write-Host ('   9000 listening: ' + (Test-Port 9000))

Write-Host '[4/4] log tail'
if (Test-Path $Log) { Get-Content $Log -Tail 8 | ForEach-Object { Write-Host ('   ' + $_) } }

Write-Host ''
Write-Host 'DONE. Expected state now: 9000 up, 8100 down (apps start with your login).'
Write-Host 'Next, in a NORMAL PowerShell window (not admin):'
Write-Host '   E:\Project\ai_drama_saas\scripts\start_pm2.cmd'
Write-Host '   powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\check_stack.ps1'
