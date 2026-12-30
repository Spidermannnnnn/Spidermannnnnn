Start-Service AIDramaWebProxy -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3
$svc = Get-Service AIDramaWebProxy
"proxy status: $($svc.Status)" | Tee-Object -FilePath 'E:\Project\ai_drama_saas\scripts\proxy.log'
try {
  $r = Invoke-WebRequest 'http://127.0.0.1:8080/' -UseBasicParsing -TimeoutSec 10
  "8080 HTTP $($r.StatusCode)" | Tee-Object -FilePath 'E:\Project\ai_drama_saas\scripts\proxy.log' -Append
} catch {
  "8080 err: $($_.Exception.Message)" | Tee-Object -FilePath 'E:\Project\ai_drama_saas\scripts\proxy.log' -Append
}
