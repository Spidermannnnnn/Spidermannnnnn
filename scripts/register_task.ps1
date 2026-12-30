# Register the boot supervisor task as the CURRENT USER (S4U: runs at startup
# whether or not you are logged on, no password stored) instead of SYSTEM.
# Why: a SYSTEM-run pm2 daemon owns the RPC named pipe, so a normal user's
# `pm2` CLI gets "connect EPERM \\.\pipe\rpc.sock" and cannot list/restart apps.
# S4U keeps every process owned by the user, so daily pm2 usage keeps working.
# Must be run elevated:  powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\register_task.ps1
$ErrorActionPreference = 'Stop'
$Root  = 'E:\Project\ai_drama_saas'
$Task  = 'AIDrama-Stack'
$Sup   = Join-Path $Root 'scripts\stack_supervisor.ps1'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Write-Host 'ERROR: must run as administrator.'; exit 1 }
if (-not (Test-Path $Sup)) { Write-Host ('ERROR: missing ' + $Sup); exit 1 }

$user = $env:USERDOMAIN + '\' + $env:USERNAME
Write-Host ('registering task ' + $Task + ' for ' + $user + ' (S4U)')

$act = New-ScheduledTaskAction -Execute 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' `
       -Argument ('-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $Sup + '" -MinioOnly')
$trg = New-ScheduledTaskTrigger -AtStartup
$trg.Delay = 'PT20S'
$prn = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Highest
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) `
       -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
       -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
       -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $Task -Action $act -Trigger $trg -Principal $prn -Settings $set -Force | Out-Null
if ($LASTEXITCODE -ne 0) { }

$t = Get-ScheduledTask -TaskName $Task
Write-Host ''
Write-Host ('TaskName  : ' + $t.TaskName)
Write-Host ('State     : ' + $t.State)
Write-Host ('Principal : ' + $t.Principal.UserId + '  LogonType=' + $t.Principal.LogonType + '  RunLevel=' + $t.Principal.RunLevel)
Write-Host ('Exec      : ' + $t.Actions.Execute + ' ' + $t.Actions.Arguments)
Write-Host ('Start     : ' + $t.Triggers.CStartBoundary + '  delay=' + $t.Triggers.Delay)
Write-Host ''
Write-Host 'OK. Now restart the stack so processes are owned by this user again:'
Write-Host '  powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\test_autostart.ps1'