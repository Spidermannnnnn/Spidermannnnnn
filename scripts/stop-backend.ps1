param([int]$Port = 8100)
$ErrorActionPreference = "SilentlyContinue"
function Victims { @((Get-NetTCPConnection -LocalPort $Port -State Listen -EA SilentlyContinue).OwningProcess) |
    Sort-Object -Unique | Where-Object { $_ -match '^\d+$' } }
$PIDF = "E:\Project\ai_drama_saas\logs\backend_$Port.pid"
if (Test-Path $PIDF) { $v += (Get-Content $PIDF | Select-Object -First 1) }
$v = @($v) + @(Victims) | Sort-Object -Unique | Where-Object { $_ -match '^\d+$' }
if (-not $v) { "  8100 本来就空"; exit 0 }
# ★ 连爹带爷挖 4 层, 专治"杀了又生"
$tree = @()
foreach ($p in $v) {
  $cur = $p
  for ($d=0; $d -lt 4 -and $cur -and $cur -gt 4; $d++) {
    $tree += $cur
    $pp = (Get-CimInstance Win32_Process -Filter "ProcessId=$cur" -EA SilentlyContinue).ParentProcessId
    if (-not $pp -or $pp -le 4 -or ($tree -contains $pp)) { break }
    $cur = $pp
  }
}
$tree = $tree | Sort-Object -Unique
foreach ($p in $tree) {
  $n = (Get-CimInstance Win32_Process -Filter "ProcessId=$p" -EA SilentlyContinue)
  "  · 树杀 $p  $($n.Name)"
  & taskkill.exe /F /T /PID $p 2>&1 | Out-Null
}
# ★ 死等真净, 最多 20 秒; 不净就喊
$deadline = (Get-Date).AddSeconds(20)
while ((Get-Date) -lt $deadline) {
  $left = Victims
  if (-not $left) { break }
  Start-Sleep -Milliseconds 400
}
$left = Victims
if ($left) {
  "  ✘✘ 还剩 $($left -join ',') 端不掉 —— 多半不是管理员窗口, 或者有守护在重生"
  foreach ($p in $left) {
    $c = Get-CimInstance Win32_Process -Filter "ProcessId=$p" -EA SilentlyContinue
    "       PID $p  $($c.Name)  爹=$($c.ParentProcessId)  ::  $($c.CommandLine)"
  }
  exit 1
}
Remove-Item $PIDF -Force -EA SilentlyContinue
"  ✅ $Port 真·净空 (0 个监听)"
