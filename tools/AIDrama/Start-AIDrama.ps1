# ============================================================
#  Start-AIDrama.ps1 —— 整栈拉起 + 推正片 + 打一张状态表
#  用法(管理员窗):  powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\tools\AIDrama\Start-AIDrama.ps1
#                   ... -NoPush        # 只起服务不推流
#                   ... -Force         # MediaMTX 连壳砸了重装
# ============================================================
param(
    [switch]$NoPush,
    [switch]$Force,
    [int]$ApiWaitSec = 60
)
. (Join-Path $PSScriptRoot 'Lib.ps1')
$sw = [Diagnostics.Stopwatch]::StartNew()
Write-Host "`n████  AIDrama SaaS 起栈  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  ████`n" -ForegroundColor Magenta

# ---- ① 基础设施 ----
Write-Step '① 基础设施 (postgres / redis / minio)'
Start-OptionalService $SvcMap.Postgres 'Postgres 5434'
Start-OptionalService $SvcMap.Redis    'Redis    6379'
Start-OptionalService $SvcMap.Minio    'MinIO    9000'
$minio = Test-Http 'http://127.0.0.1:9000/minio/health/live'
Write-Host ("  MinIO health/live → {0}" -f $(if($minio -eq '200'){"200 ✔"}else{"$minio (服务名对不上就改 SvcMap.Minio)"})) -ForegroundColor $(if($minio -eq '200'){'Green'}else{'Yellow'})

# ---- ② 业务 ----
Write-Step '② 业务 (8100 backend / 8101 worker / 8080 gateway)'
Start-OptionalService $SvcMap.Backend 'Backend  8100'
Start-OptionalService $SvcMap.Worker  'Worker   8101'
Start-OptionalService $SvcMap.Gateway 'Gateway  8080'

$dl = (Get-Date).AddSeconds($ApiWaitSec)
while ((Get-Date) -lt $dl -and (Test-Http 'http://127.0.0.1:8100/healthz') -ne '200') { Start-Sleep 3 }
$b = Test-Http 'http://127.0.0.1:8100/healthz'
Write-Host ("  8100 /healthz → {0}" -f $(if($b -eq '200'){"200 ✔"}else{"$b ✘ (看 logs\ 下 uvicorn 原话)"})) -ForegroundColor $(if($b -eq '200'){'Green'}else{'Red'})
$g = Test-Http 'http://127.0.0.1:8080/healthz'
Write-Host ("  8080 /healthz → {0}" -f $(if($g -eq '200'){"200 ✔"}else{"$g (nginx 没 healthz 也正常, 看 8080/ 是不是有响应)"})) -ForegroundColor $(if($g -eq '200'){'Green'}else{'Yellow'})

# ---- ③ MediaMTX ----
Write-Step '③ MediaMTX (yml无BOM → 裸跑验 → nssm → sess=0 四口)'
$mtxArgs = @('-ExecutionPolicy','Bypass','-File',(Join-Path $PSScriptRoot 'Ensure-MediaMTX.ps1'))
if ($Force) { $mtxArgs += '-ForceReinstall' }
& powershell @mtxArgs
$mtxCode = $LASTEXITCODE

# ---- ④ 推正片 ----
if (-not $NoPush -and $mtxCode -eq 0) {
    Write-Step '④ 推正片'
    & (Join-Path $PSScriptRoot 'Push-Episode.ps1') -NoEnsure
} elseif ($mtxCode -ne 0) {
    Write-Bad "MediaMTX exit $mtxCode, 跳过推流 —— 上面 [bare]/[svc] 那几行就是病因"
}

# ---- ⑤ 状态表 ----
& (Join-Path $PSScriptRoot 'Status-AIDrama.ps1')
$sw.Stop()
Write-Host "`n████  起栈耗时 $([math]::Round($sw.Elapsed.TotalSeconds,1))s  ████`n" -ForegroundColor Magenta