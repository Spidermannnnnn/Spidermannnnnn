Restart-Service AIDramaApi,AIDramaApi8101 -Force
Start-Sleep 14
"8100 -> " + $(try{(Invoke-RestMethod "http://127.0.0.1:8100/healthz" -TimeoutSec 4).status}catch{'dead'})
"8101 -> " + $(try{(Invoke-RestMethod "http://127.0.0.1:8101/healthz" -TimeoutSec 4).status}catch{'dead'})
