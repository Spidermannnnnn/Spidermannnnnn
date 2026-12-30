# Runs the two remaining elevated installers in one go and keeps their output on disk.
# Called via Start-Process -Verb RunAs (one UAC prompt for both).
#
# 1) install_minio_service.ps1  - MinIO becomes service AIDramaMinio (task AIDrama-Stack disabled)
# 2) install_bootcheck.ps1      - startup task AIDrama-BootCheck writes logs\boot_check.latest.log
#
# Usage (elevated): powershell -ExecutionPolicy Bypass -File scripts\install_finalize.ps1

param(
    [string]$Root = 'E:\Project\ai_drama_saas'
)

$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDir = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir ('elevated_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.log')

function Section($title) {
    Write-Host ''
    Write-Host ('==== ' + $title + ' ====')
}

$codes = @{}

Section '1/2 install_minio_service'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here 'install_minio_service.ps1') 2>&1 |
    Tee-Object -FilePath $log
$codes['minio_service'] = $LASTEXITCODE

Section '2/2 install_bootcheck'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here 'install_bootcheck.ps1') 2>&1 |
    Tee-Object -Append -FilePath $log
$codes['bootcheck'] = $LASTEXITCODE

Section 'summary'
foreach ($k in $codes.Keys) {
    Write-Host ('  ' + $k.PadRight(16) + 'exit=' + $codes[$k])
}
Write-Host ('  log: ' + $log)

# 0 only when both green; 1 when anything failed
$worst = 0
foreach ($k in $codes.Keys) { if ($codes[$k] -ne 0) { $worst = 1 } }
Add-Content -Path $log -Value ('finalize exit=' + $worst + '  at=' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
exit $worst
