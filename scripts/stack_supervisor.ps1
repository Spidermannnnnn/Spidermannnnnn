# Boot supervisor: keep MinIO (9000) and the pm2 app stack (8100) alive.
# Never exits. Two modes:
#   (default)   watch MinIO + pm2 stack - use this in an interactive session,
#               because the pm2 daemon it spawns stays controllable by you.
#   -MinioOnly  watch MinIO only - use this from the boot scheduled task, since
#               a task-owned pm2 daemon lands in the service session and its
#               rpc pipe is NOT connectable from a desktop session (EPERM).
# Log: E:\Project\ai_drama_saas\logs\stack_supervisor.log
param([switch]$MinioOnly)
$ErrorActionPreference = 'Continue'
$Root = 'E:\Project\ai_drama_saas'
$LogDir = Join-Path $Root 'logs'
$Log = Join-Path $LogDir 'stack_supervisor.log'
if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir -Force | Out-Null }

function Write-Log([string]$msg) {
    $line = "{0}  {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg
    Add-Content -Path $Log -Value $line -Encoding UTF8
}

function Test-Port([int]$port) {
    try {
        $c = New-Object Net.Sockets.TcpClient
        $c.Connect('127.0.0.1', $port)
        $c.Close()
        return $true
    } catch { return $false }
}

$env:PM2_HOME = 'C:\Users\HP\.pm2'
$env:PATH = 'D:\Dowload\Node\node-v22.19.0-win-x64;C:\Users\HP\AppData\Roaming\npm;D:\Dowload\MSYS\ucrt64\bin;' + $env:PATH
$env:MINIO_ROOT_USER = 'drama'
$env:MINIO_ROOT_PASSWORD = 'Drama@2026'
$PM2 = 'C:\Users\HP\AppData\Roaming\npm\pm2.cmd'

function Start-MinIO {
    $svc = Get-Service AIDramaMinio -ErrorAction SilentlyContinue; if ($svc -and $svc.Status -eq 'Running') { Write-Log "minio: nssm AIDramaMinio already up, skip"; return }
    if (Test-Port 9000) { return }
    Write-Log 'minio: 9000 closed, starting'
    Start-Process -FilePath (Join-Path $Root 'tools\minio\minio.exe') -ArgumentList @(
        'server', (Join-Path $Root '.data\minio'), '--address', '127.0.0.1:9000',
        '--console-address', '127.0.0.1:9001'
    ) -WindowStyle Hidden `
      -RedirectStandardOutput (Join-Path $Root '.data\minio\minio.out.log') `
      -RedirectStandardError (Join-Path $Root '.data\minio\minio.err.log')
    for ($i = 0; $i -lt 10; $i++) {
        Start-Sleep -Seconds 2
        if (Test-Port 9000) { Write-Log 'minio: ready'; return }
    }
    Write-Log 'minio: still closed after 20s, will retry next tick'
}

function Format-Out([string]$tag, $out) {
    $flat = (($out | Out-String) -replace '\r\n', ' | ').Trim()
    Write-Log ($tag + ': ' + $flat)
}

function Start-Stack {
    if (Test-Port 8100) { return }
    Write-Log 'pm2: 8100 closed, running resurrect'
    Push-Location (Join-Path $Root 'backend')
    try {
        $out = & $PM2 resurrect 2>&1
        Format-Out 'pm2 resurrect' $out
        if (-not (Test-Port 8100)) {
            Start-Sleep -Seconds 5
            $out2 = & $PM2 start all 2>&1
            Format-Out 'pm2 start all' $out2
        }
    } catch {
        Write-Log ('pm2 start failed: ' + $_.Exception.Message)
    } finally { Pop-Location }
}

# Single instance guard: a named mutex per mode, so a stale duplicate cannot
# drive the stack twice. The minio-only and full instances may coexist on
# purpose (boot task = minio, your desktop session = minio + pm2).
if ($MinioOnly) { $mutexName = 'Global\AIDramaStackSupervisorMinio' } else { $mutexName = 'Global\AIDramaStackSupervisor' }
$mutex = New-Object System.Threading.Mutex($false, $mutexName)
if (-not $mutex.WaitOne(0)) {
    Write-Log ('another supervisor instance holds ' + $mutexName + ', exiting')
    exit 0
}

if ($MinioOnly) { Write-Log '---- stack supervisor boot (minio only) ----' } else { Write-Log '---- stack supervisor boot ----' }
Start-MinIO
if (-not $MinioOnly) { Start-Stack }

while ($true) {
    try {
        Start-MinIO
        if (-not $MinioOnly) { Start-Stack }
    } catch {
        Write-Log ('loop error: ' + $_.Exception.Message)
    }
    Start-Sleep -Seconds 30
}



