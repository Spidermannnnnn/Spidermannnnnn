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
