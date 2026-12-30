# Runs check_stack.ps1 -ExpectBoot and keeps the verdict on disk.
# Registered as the startup task "AIDrama-BootCheck" (SYSTEM, onstart + 60s), so a reboot
# is judged WITHOUT anyone logging in - the log is the evidence.
#
# Usage: powershell -ExecutionPolicy Bypass -File scripts\boot_check.ps1
# Output: logs\boot_check_<yyyyMMdd_HHmmss>.log  (+ logs\boot_check.latest.log)
# Exit:   0 = all green, 1 = something failed (same as check_stack.ps1)

param(
    [string]$Root = 'E:\Project\ai_drama_saas',
    [int]$KeepLogs = 20
)

$ErrorActionPreference = 'Continue'

$logDir  = Join-Path $Root 'logs'
$checker = Join-Path $Root 'scripts\check_stack.ps1'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

if (-not (Test-Path $checker)) {
    Write-Host ('[FAIL] checker missing: ' + $checker)
    exit 2
}

$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$out   = Join-Path $logDir ('boot_check_' + $stamp + '.log')
$latest = Join-Path $logDir 'boot_check.latest.log'

& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $checker -ExpectBoot *>&1 | Tee-Object -FilePath $out
$code = $LASTEXITCODE

Add-Content -Path $out -Value ''
Add-Content -Path $out -Value ('boot_check exit=' + $code + '  at=' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
Copy-Item -Path $out -Destination $latest -Force

# prune old runs (keep the newest $KeepLogs)
Get-ChildItem $logDir -Filter 'boot_check_*.log' | Sort-Object LastWriteTime -Descending |
    Select-Object -Skip $KeepLogs | ForEach-Object { Remove-Item $_.FullName -Force -ErrorAction SilentlyContinue }

exit $code
