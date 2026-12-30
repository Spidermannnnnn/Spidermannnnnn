param([int]$Port = 8100, [string]$Bind = "127.0.0.1", [switch]$Force)
$ErrorActionPreference = "Stop"
$ROOT="E:\Project\ai_drama_saas"; $BE="$ROOT\backend"; $PY="$ROOT\.venv\Scripts\python.exe"
$LOGD="$ROOT\logs"; New-Item $LOGD -ItemType Directory -Force | Out-Null
$PIDF="$LOGD\backend_$Port.pid"
function Victims { @((Get-NetTCPConnection -LocalPort $Port -State Listen -EA SilentlyContinue).OwningProcess) | Sort-Object -Unique | Where-Object { $_ -match '^\d+$' } }

if (Test-Path $PIDF) { & "$ROOT\scripts\stop-backend.ps1" -Port $Port | Out-Null }
$v = Victims
if ($v) {
  if (-not $Force) { throw "端口 $Port 被 $($v -join ',') 占着, 加 -Force" }
  & "$ROOT\scripts\stop-backend.ps1" -Port $Port
  if (Victims) { throw "✘ $Port 抢不回来: $(Victims -join ',')  —— 用管理员窗口, 或换 -Port 8101" }
}
$env:PYTHONIOENCODING="utf-8"; $env:PYTHONPATH="$BE;$env:PYTHONPATH"; $env:AD_HOST=$Bind; $env:AD_PORT="$Port"
$p = Start-Process -FilePath $PY -ArgumentList "$BE\serve.py" -WorkingDirectory $BE `
      -RedirectStandardOutput "$LOGD\be_out.log" -RedirectStandardError "$LOGD\be_err.log" `
      -WindowStyle Hidden -PassThru
$p.Id | Set-Content $PIDF
"  · 拉起 PID $($p.Id) (serve.py 自锁 $Bind`:$Port)"
$ok=$false
1..40 | % {
  Start-Sleep -Milliseconds 700
  try {
    $r = Invoke-RestMethod "http://$Bind`:$Port/openapi.json" -TimeoutSec 3
    $n = $r.paths.PSObject.Properties.Name.Count
    $tpl = $r.paths.PSObject.Properties.Name -match 'script/template'
    "  ✅ 活了! 路由 $n 条   template: $(if($tpl){'在 ✅✅✅'}else{'不在(前端落DEMO,不挡)'})"
    $script:ok=$true; break
  } catch {}
}
if (-not $ok) { "  ✘ 没喘上来, 遗书:"; Get-Content "$LOGD\be_err.log" -Tail 25 | % { "     $_" }; exit 1 }
"  · 谁在听: $((Victims) -join ',')   PID文件: $PIDF"
