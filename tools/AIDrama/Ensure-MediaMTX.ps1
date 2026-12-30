# ============================================================
#  Ensure-MediaMTX.ps1 —— 把 MediaMTX 从"趴着"弄到"sess=0 四口全开"
#  用法:  powershell -ExecutionPolicy Bypass -File tools\AIDrama\Ensure-MediaMTX.ps1
#         powershell ... -ForceReinstall   # 连 nssm 壳一起砸了重装
#         powershell ... -Paths all,test/loop,drama/ep01,live/room01
#  幂等: 已经健康就一句话退出, 不踹服务(门框二百七八: Running+sess=0 手离开键盘)
# ============================================================
param(
    [string[]]$Paths       = @('all','test/loop','drama/ep01'),
    [switch]$ForceReinstall,
    [int]$WaitSec          = 25
)
. (Join-Path $PSScriptRoot 'Lib.ps1')

Write-Step "MediaMTX 保活  (exe / yml / nssm / 四口)"

# ---- ⓪ 硬闸: 文件在不在, 一口气压死 ----
if (-not (Assert-Path $script:Exe 'mediamtx.exe')) { Write-Bad "去下了再跑: winget install Bluenviron.MediaMTX"; exit 1 }
$v = (& $script:Exe --version 2>&1 | Select-Object -First 1)
Write-Ok "exe = $script:Exe  版本 = $v"

# ---- ① 已经是健康的就别动它 ----
$cur = Get-Service $script:Svc -ErrorAction SilentlyContinue
$apiNow = Test-Http 'http://127.0.0.1:9997/v3/paths/list'
if ($cur -and $cur.Status -eq 'Running' -and $apiNow -eq '200' -and -not $ForceReinstall) {
    Write-Ok "MediaMTX 已经 Running 且 API 200 —— 手离开键盘, 啥也不干"
    Show-MtxPorts
    Get-MtxPathJson | % { Write-Host "  · $_" -ForegroundColor DarkGray }
    exit 0
}

# ---- ② 无 BOM 重写 yml ----
if (-not (New-MediaMTXConfig -Paths $Paths)) { Write-Bad 'yml 生成失败, 停'; exit 1 }

# ---- ③ ★ 裸跑验(秒退原话直接印窗里, 门框二百七六) ----
Get-Process mediamtx -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep 1
$bareOut = Join-Path $LogDir 'mtx_bare.out'; $bareLog = Join-Path $LogDir 'mtx_bare.log'
Remove-Item $bareOut,$bareLog -ErrorAction SilentlyContinue
$bare = Start-Process -FilePath $script:Exe -WorkingDirectory $script:MtxDir -ArgumentList 'mediamtx.yml' `
        -WindowStyle Hidden -PassThru -RedirectStandardError $bareOut -RedirectStandardOutput $bareLog
Start-Sleep 7
if ($bare.HasExited) {
    Write-Bad "裸跑秒退 —— 原话在下面, yml 别往下推"
    Get-Content $bareOut -Tail 15 -ErrorAction SilentlyContinue | % { Write-Host "    [bare.out] $_" -ForegroundColor Red }
    Get-Content $bareLog -Tail 10 -ErrorAction SilentlyContinue | % { Write-Host "    [bare]     $_" -ForegroundColor Red }
    Stop-Process -Id $bare.Id -Force -ErrorAction SilentlyContinue
    exit 2
}
Write-Ok "裸跑 PID=$($bare.Id) 活着=True —— yml 这版是活的"
Get-Content $bareLog -Tail 4 -ErrorAction SilentlyContinue | % { Write-Host "    [bare] $_" -ForegroundColor DarkGray }

# ---- ④ nssm 壳(没有 / 回读对不上 / 强制 → 砸了重装) ----
$needInstall = $ForceReinstall -or (-not (Test-Path $script:Nssm)) -or (-not $cur) -or
               ((Get-NssmValue $script:Svc Application) -ne $script:Exe)
if ($needInstall) {
    Write-Step "nssm 壳不对 → remove + install(字面量)"
    if (-not (Install-MediaMTXService)) { Write-Bad 'nssm 装壳失败'; Stop-Process -Id $bare.Id -Force -EA SilentlyContinue; exit 3 }
} else {
    & $script:Nssm set $script:Svc AppThrottle 0 | Out-Null      # 雷顺手再归零一次, 不贵
    Write-Ok "nssm 壳没问题, AppThrottle 保持 0"
}

# ---- ⑤ 请裸跑下来, 换服务 ----
Stop-Process -Id $bare.Id -Force -ErrorAction SilentlyContinue
Get-Process mediamtx -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep 3
if ($cur.Status -eq 'Paused') { Resume-Service $script:Svc -ErrorAction SilentlyContinue | Out-Null; Stop-Service $script:Svc -Force -EA SilentlyContinue }
Start-Service $script:Svc -ErrorAction SilentlyContinue
$dl = (Get-Date).AddSeconds($WaitSec)
while ((Get-Date) -lt $dl -and (Get-Service $script:Svc -ErrorAction SilentlyContinue).Status -ne 'Running') { Start-Sleep 2 }
$st = (Get-Service $script:Svc -ErrorAction SilentlyContinue).Status
if ($st -ne 'Running') {
    Write-Bad "服务 = $st (不是 Running) —— [svc] 遗言:"
    Get-Content (Join-Path $LogDir 'svc_mediamtx_err.log') -Tail 10 -ErrorAction SilentlyContinue | % { Write-Host "    [svc] $_" -ForegroundColor Red }
    Get-Content (Join-Path $LogDir 'svc_mediamtx_out.log') -Tail 5  -ErrorAction SilentlyContinue | % { Write-Host "    [out] $_" -ForegroundColor Red }
    exit 4
}
Write-Ok "Status = Running (不是 Paused!)"

# ---- ⑥ 四口 + API 空手戳 ----
$allUp = $true
foreach ($p in $script:MtxPorts) { if (-not (Wait-Port $p 10)) { $allUp = $false } }
Show-MtxPorts
$j = Get-MtxPathJson
if ($j) { Write-Ok "API 空手戳通 → $j" } else { Write-Bad 'API 还是戳不通'; $allUp = $false }

if ($allUp) { Write-Host "`n🏁 MediaMTX 就位 (sess=0, 四口全开, authMethod=internal+空密码)" -ForegroundColor Green; exit 0 }
else        { Write-Warn2 '有口没起来, 看上面 ✘ 那行'; exit 5 }