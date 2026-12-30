$NSSM="E:\Project\ai_drama_saas\tools\nssm\nssm.exe"
& $NSSM stop AIDramaWebProxy; & $NSSM stop AIDramaCelery; Start-Sleep 4
& $NSSM stop AIDramaApi8101;  & $NSSM stop AIDramaApi; Start-Sleep 5
& $NSSM start AIDramaApi; & $NSSM start AIDramaApi8101; Start-Sleep 10
& $NSSM start AIDramaCelery; & $NSSM start AIDramaWebProxy; Start-Sleep 8
Get-NetTCPConnection -LocalPort 8100,8101 -EA SilentlyContinue | select LocalPort,OwningProcess
try{ "healthz: $((Invoke-WebRequest 'http://127.0.0.1:8100/healthz' -TimeoutSec 6).StatusCode)" }catch{ "DOWN" }
