param([switch]$Fix, [int]$Port = 8100)
$ROOT="E:\Project\ai_drama_saas"
"═══ 端口台账 ═══"
@(8080,8100,8101,5173,8190) | % {
  $c = Get-NetTCPConnection -LocalPort $_ -State Listen -EA SilentlyContinue | Select-Object -First 1
  if ($c) { $pr = Get-Process -Id $c.OwningProcess -EA SilentlyContinue
            "  $_  ✔ PID $($c.OwningProcess)  $($pr.ProcessName)" } else { "  $_  ✘ 空" }
}
"═══ 8100 认人(条数辨身份, 门框180) ═══"
try {
  $j = Invoke-RestMethod "http://127.0.0.1:$Port/openapi.json" -TimeoutSec 4
  $n = $j.paths.PSObject.Properties.Name.Count
  "  路由 $n 条  $(if($n -gt 100){'(全量老实例)'}else{'(src.main 裸实例 ✅)'})"
  "  template : $(if($j.paths.PSObject.Properties.Name -match 'script/template'){'在 ✅'}else{'不在 → 前端落DEMO'})"
  "  generate : $(if($j.paths.'/api/v1/drama/generate'){'在 ✅'}else{'✘ 没这条'})"
} catch { "  ✘ $Port 不回话" }
"═══ 走 8080 点卡 ═══"
@('/api/v1/drama/generate','/api/v1/drama/jobs','/api/v1/drama/list','/api/v1/auth/login','/api/v1/tts/voices') | % {
  $c = curl.exe -s -o NUL -w "%{http_code}" --max-time 4 "http://127.0.0.1:8080$_"
  "  {0,-30} {1} {2}" -f $_,$c,$(switch($c){'404'{'✘'}'000'{'端口空'}'401'{'在,没票'}'405'{'在(方法不对,正常)'}default{'✅'}})
}
"═══ output_drama ═══"
Get-ChildItem "$ROOT\output_drama" -EA SilentlyContinue | Sort-Object LastWriteTime -Desc | Select-Object -First 3 |
  % { "  {0}  {1:N2}MB  {2}" -f $_.Name,($_.Length/1MB),$_.LastWriteTime }
if ($Fix) {
  "═══ --Fix ═══"
  if (-not (Get-NetTCPConnection -LocalPort $Port -State Listen -EA SilentlyContinue)) {
    & "$ROOT\scripts\start-backend.ps1" -Port $Port -Force
  } else { "  $Port 有人, 不折腾" }
  if (-not (Get-NetTCPConnection -LocalPort 8080 -State Listen -EA SilentlyContinue)) {
    Start-Process "E:\Project\ai_drama_saas\nginx\nginx.exe" -ArgumentList '-p','E:\Project\ai_drama_saas\nginx'; "  · nginx 起了"
  }
}
