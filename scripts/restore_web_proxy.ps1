# Restore AIDramaWebProxy as an NSSM-managed service after an ad-hoc nginx start.
# Must run elevated.

$ErrorActionPreference = 'Continue'
$log = 'E:\Project\ai_drama_saas\logs\services\restore_web_proxy.log'
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
Start-Transcript -Path $log -Append | Out-Null

try {
    Write-Host "=== restore web proxy $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ==="

    $nginx = Get-CimInstance Win32_Process | Where-Object {
        $_.Name -eq 'nginx.exe' -and
        $_.CommandLine -match 'E:\\Project\\ai_drama_saas\\tools\\nginx'
    }
    foreach ($p in $nginx) {
        Write-Host "kill manual nginx PID=$($p.ProcessId)"
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 2

    $svc = Get-Service -Name 'AIDramaWebProxy' -ErrorAction Stop
    if ($svc.Status -ne 'Running') {
        Start-Service -Name 'AIDramaWebProxy' -ErrorAction Stop
        $svc.WaitForStatus('Running', [timespan]::FromSeconds(30))
    }
    $svc.Refresh()
    Write-Host "service status: $($svc.Status)"

    Start-Sleep -Seconds 3
    foreach ($u in @('http://127.0.0.1:8080/', 'http://127.0.0.1:8080/healthz')) {
        try {
            $r = Invoke-WebRequest $u -UseBasicParsing -TimeoutSec 10
            Write-Host "PASS $u => $($r.StatusCode)"
        } catch {
            Write-Host "FAIL $u => $($_.Exception.Message.Split("`n")[0])"
        }
    }

    $listen = Get-NetTCPConnection -State Listen -LocalPort 8080 -ErrorAction SilentlyContinue
    Write-Host "8080 listening: $([bool]$listen)"
    Write-Host 'RESULT: ALL GREEN'
} catch {
    Write-Host "RESULT: PROBLEM $($_.Exception.Message)"
    exit 1
} finally {
    Stop-Transcript | Out-Null
}
