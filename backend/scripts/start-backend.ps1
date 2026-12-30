# E:\Project\ai_drama_saas\scripts\start-backend.ps1
param(
  [int]$Port = 8100,
  [string]$Host_ = "127.0.0.1",
  [switch]$Force          # -Force: 端口被占就树杀抢; 不加则报错退出
)
$ErrorActionPreference = "Stop"
$ROOT = "E:\Project\ai_drama_saas"
$BE   = "$ROOT\backend"
$PY   = "$ROOT\.venv\Scripts\python.exe"
$LOGD = "$ROOT\logs"; New-Item -ItemType Directory $LOGD -Force | Out-Null
$PIDF = "$LOGD\backend_$Port.pid"

function Get-PortPid { (Get-NetTCPConnection -LocalPort $Port -State Listen -EA SilentlyContinue).OwningProcess | Sort-Object -Unique }

# ── 1. 清场: 老 PID 文件的 + 蹲端口的, 连爹带孙子树杀 ──
if (Test-Path $PIDF) {
  $old = (Get-Content $PIDF -EA SilentlyContinue | Select-Object -First 1)
  if ($old -match '^\d+$') { & taskkill.exe /F /T /PID $old 2>&1 | Out-Null; "  · 清掉 PID 文件里的 $old" }
  Remove-Item $PIDF -Force -EA SilentlyContinue
}
$victims = Get-PortPid
if ($victims) {
  if (-not $Force) { throw "端口 $Port 被 PID $($victims -join ',') 占着, 加 -Force 抢" }
  foreach ($p in $victims) { & taskkill.exe /F /T /PID $p 2>&1 | Out-Null }
  "  · 树杀 $($victims -join ',')"
  1..20 | % { if (-not (Get-PortPid)) { break }; Start-Sleep -Milliseconds 300 }
}
if (Get-PortPid) { throw "✘ $Port 抢不回来, 还剩 $(Get-PortPid -join ',')" }

# ── 2. 起(后台, 但日志落盘, PID 落文件) ──
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONPATH       = "$BE;$env:PYTHONPATH"
$env:AD_HOST = $Host_; $env:AD_PORT = "$Port"

$p = Start-Process -FilePath $PY -ArgumentList "$BE\serve.py" `
      -WorkingDirectory $BE `
      -RedirectStandardOutput "$LOGD\be_out.log" `
      -RedirectStandardError  "$LOGD\be_err.log" `
      -WindowStyle Hidden -PassThru
$p.Id | Set-Content $PIDF
"  · 拉起 PID $($p.Id), 等它喘气…"

# ── 3. 自验: 戳 openapi(别戳 /health! 门框175), 必须拿到路由条数 ──
$ok = $false
1..30 | % {
  Start-Sleep -Milliseconds 700
  try {
    $r = Invoke-RestMethod "http://$Host_`:$Port/openapi.json" -TimeoutSec 3
    $n = $r.paths.PSObject.Properties.Name.Count
    $tpl = $r.paths.PSObject.Properties.Name -match 'script/template'
    "  ✅ 活了! 路由 $n 条   template: $(if($tpl){'在 ✅'}else{'不在(前端落DEMO,不挡)'})"
    $script:ok = $true; break
  } catch { }
}
if (-not $ok) {
  "  ✘ 30 次没喘上来, 遗书:"; Get-Content "$LOGD\be_err.log" -Tail 25 | % { "     $_" }
  exit 1
}
"  · PID 落在 $PIDF   日志: $LOGD\be_err.log"