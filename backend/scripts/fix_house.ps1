# ============================================================================
# ★ 缺口11(拆野崽产房) + 缺口9(仨 .env 三国杀) + 缺口14(三件假货摆上台面)
#   跑法:  powershell -ExecutionPolicy Bypass -File scripts\fix_house.ps1
#   幂等:  重复跑不炸; 动服务前先 .bak_house_<时间戳>
# ============================================================================
param(
  [string]$Root = 'E:\Project\ai_drama_saas',
  [string]$DbUrl = 'postgresql+asyncpg://drama_app:dh_saas@127.0.0.1:5434/dh_saas',
  [switch]$StopServices     # 加了这个才真动 Windows 服务(默认只念不改)
)
$ErrorActionPreference = 'Continue'
$be   = Join-Path $Root 'backend'
$venv = Join-Path $Root '.venv\Scripts\python.exe'
$st   = Get-Date -Format 'yyyyMMdd_HHmmss'
function Say($m) { "  $m" }

"════ ⓵ 仨 .env 归一: 真源只留 backend\.env, 另外两个改成'指路牌' ════"
$real = Join-Path $be '.env'
$body = @"
# ★ 刀203 唯一真源 (生成于 $st) —— 根 .env / .env.8101 不再藏值
APP_ENV=development
API_HOST=127.0.0.1
API_PORT=8100
DB_URL=$DbUrl
DB_USER=drama_app
DB_PASS=dh_saas
DB_HOST=127.0.0.1
DB_PORT=5434
DB_NAME=dh_saas
DEFAULT_TENANT_ID=0
OUTPUT_ROOT=$be\output_drama
RECHARGE_MAX=50000
# ↓ 三件假货摆上台面: 上线前必须改, /healthz 会把它们吼出来
PAY_PROVIDER=mock
ARK_API_KEY=
ARK_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
ALLOW_PLACEHOLDER=true
WELD_TIMEOUT_SEC=600
DEV_TOKEN=dev-local-please-change
"@
foreach ($p in $real, (Join-Path $Root '.env'), (Join-Path $Root '.env.8101')) {
  if (Test-Path $p) { Copy-Item $p "$p.bak_house_$st" -Force; Say "↺ $(Split-Path $p -Leaf).bak_house_$st" }
}
Set-Content -Path $real -Value $body -Encoding UTF8
foreach ($p in (Join-Path $Root '.env'), (Join-Path $Root '.env.8101')) {
  Set-Content -Path $p -Value @("# ★ 已退役($st): 真源在 backend\.env, 别再往这儿写值", 'DOTENV_SOURCE=backend/.env') -Encoding UTF8
}
Say "✔ backend\.env 成唯一真源; 根 .env / .env.8101 只剩指路牌"

"════ ⓶ 产房: 服务 binPath 必须指 .venv, 指系统 Python 的一律不许启动 ════"
Get-Service AIDrama* -EA SilentlyContinue | ForEach-Object {
  $cfg = sc.exe qc $_.Name | Select-String 'BINARY_PATH_NAME'
  $line = ($cfg -join '').Replace('BINARY_PATH_NAME', '').Trim()
  Say "$($_.Name)  [$($_.Status)]  $line"
  if ($line -notmatch [regex]::Escape('.venv')) {
    Say "  ✘✘ binPath 不是 .venv —— 这就是'杀六个冒一个'的那具野崽产房"
    if ($StopServices) {
      sc.exe stop $_.Name | Out-Null
      $nb = '"' + $venv + '" -m uvicorn src.main:app --host 127.0.0.1 --port 8100 --app-dir "' + $be + '"'
      sc.exe config $_.Name binPath= $nb start= demand | Out-Null
      Say "  ✔ 已改钉: $nb"
    } else {
      Say "  (只念不改; 真要拆加 -StopServices)"
    }
  } else { Say "  ✔ 已经钉在 .venv 了" }
}
if (-not (Get-Service AIDrama* -EA SilentlyContinue)) { Say "  · 没装服务 —— 那就一直用 scripts\run_8100.ps1 裸起, 别再 sc create 了" }

"════ ⓷ 起崽脚本(关窗口不死, 端口空着才起, $now 空着当场喊) ════"
$run = Join-Path $be 'scripts\run_8100.ps1'
@'
param([int]$Port = 8100)
$be   = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$venv = Join-Path (Split-Path $be -Parent) '.venv\Scripts\python.exe'
$old = (Get-NetTCPConnection -State Listen -EA SilentlyContinue | ? LocalPort -eq $Port).OwningProcess
if ($old) { "  端口 $Port 被 pid=$old 占着 —— 先 Stop-Process 再起(10048 不犯第二回)"; Stop-Process -Id $old -Force -EA SilentlyContinue; Start-Sleep 3 }
New-Item -ItemType Directory "$be\logs" -Force | Out-Null
$p = Start-Process -WindowStyle Hidden -FilePath $venv -ArgumentList '-m','uvicorn','src.main:app','--host','127.0.0.1','--port',"$Port" `
     -WorkingDirectory $be -RedirectStandardOutput "$be\logs\uvicorn_$Port.out" -RedirectStandardError "$be\logs\uvicorn_$Port.err" -PassThru
foreach ($i in 1..8) {
  Start-Sleep 2
  $now = (Get-NetTCPConnection -State Listen -EA SilentlyContinue | ? LocalPort -eq $Port).OwningProcess
  if (-not $now) { "  💓[$i] LISTEN 空"; continue }
  try { $h = Invoke-WebRequest "http://127.0.0.1:$Port/healthz" -TimeoutSec 5 -UseBasicParsing
        if ($h.StatusCode -eq 200) { "  💓 :$Port healthz 200 pid=$now ✔ 真站着 (spawned $($p.Id))"; exit 0 } } catch { "  💓[$i] $($_.Exception.Message)" }
}
"  ✘✘✘ :$Port 没起来 —— 尾巴贴出来:"; Get-Content "$be\logs\uvicorn_$Port.err" -Tail 15
exit 1
'@ | Set-Content -Path $run -Encoding UTF8
Say "✔ scripts\run_8100.ps1 落了 (8101 就 -Port 8101)"

"════ ⓸ 卫生: models_pay 怪目录 + 十世 .bak 打包进 attic(不删, 挪走) ════"
foreach ($d in (Get-ChildItem $be\src -Directory -EA SilentlyContinue | ? { $_.Name -like 'models_pay*' })) {
  $n = (Get-ChildItem $d.FullName -Recurse -File -EA SilentlyContinue | Measure-Object).Count
  if ($n -eq 0) { Remove-Item $d.FullName -Recurse -Confirm:$false -EA SilentlyContinue; Say "· 空目录 $($d.Name) 清了" }
  else { $at = Join-Path $Root "attic\$($d.Name)_$st"; New-Item (Split-Path $at) -ItemType Directory -Force | Out-Null; Move-Item $d.FullName $at; Say "· $($d.Name)($n 个文件) → attic" }
}
$attic = Join-Path $Root "attic\baks_$st"; New-Item $attic -ItemType Directory -Force | Out-Null
Get-ChildItem $Root -Recurse -File -Filter '*.bak_*' -EA SilentlyContinue |
  ? { $_.FullName -notlike "$attic*" -and $_.FullName -notlike '*node_modules*' } | ForEach-Object {
    Move-Item $_.FullName (Join-Path $attic ($_.BaseName -replace '[:\\]','_')) -Force -EA SilentlyContinue }
Say "✔ 野 .bak_* 全进 attic\baks_$st (pre_commit.ps1 往后见一个喊一个)"
"── 完. 下一步:  & `"$be\scripts\run_8100.ps1`"" 