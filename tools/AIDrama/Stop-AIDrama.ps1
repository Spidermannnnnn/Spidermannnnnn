# ============================================================
#  Stop-AIDrama.ps1 —— orderly 收工 (postgres 默认留着, 加 -All 连它一起)
# ============================================================
param([switch]$All)
. (Join-Path $PSScriptRoot 'Lib.ps1')
Write-Step '收工'
Get-Process ffmpeg -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Write-Warn2 'ffmpeg 停了'
Stop-OptionalService $SvcMap.Gateway 'Gateway 8080'
Stop-OptionalService $SvcMap.Worker  'Worker  8101'
Stop-OptionalService $SvcMap.Backend 'Backend 8100'
Stop-OptionalService $script:Svc     'MediaMTX'
Stop-OptionalService $SvcMap.Minio   'MinIO   9000'
if ($All) { Stop-OptionalService $SvcMap.Redis 'Redis'; Stop-OptionalService $SvcMap.Postgres 'Postgres' }
else { Write-Host '  postgres/redis 留着没动 (要全停加 -All)' -ForegroundColor DarkGray }
Start-Sleep 2
& (Join-Path $PSScriptRoot 'Status-AIDrama.ps1')