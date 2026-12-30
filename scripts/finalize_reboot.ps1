# Pre-flight for the cold-reboot acceptance + optional reboot.
#
# 1) 补服务启动依赖：现在 AIDramaApi* 只依赖 postgres，缺 Memurai(Redis) 与 MinIO，
#    开机可能出现「API 先起、Redis 还没监听」→ 启动失败 → NSSM 15 秒后才重拉。
# 2) 校验全部服务 StartType=Automatic、开机验收任务 Ready，然后安排一次定时重启。
#
# 用法（必须提权）：
#   powershell -ExecutionPolicy Bypass -File ...\finalize_reboot.ps1              # 校验通过后 120 秒重启
#   powershell -ExecutionPolicy Bypass -File ...\finalize_reboot.ps1 -NoReboot    # 只校验
#
# 提权窗口一关输出就没了，所以全过程落盘到 logs\finalize_reboot_<时间戳>.log

param(
    [switch]$NoReboot,
    [int]$DelaySeconds = 120,
    [string]$Root = 'E:\Project\ai_drama_saas'
)

$ErrorActionPreference = 'Continue'

$logDir = Join-Path $Root 'logs'
if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }
$logFile = Join-Path $logDir ('finalize_reboot_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.log')
try { Start-Transcript -Path $logFile -Append -Force | Out-Null } catch { }

$bad = 0
function Say($m) { Write-Host $m }
function Ok($m) { Write-Host ('[PASS] ' + $m) }
function Bad($m) { Write-Host ('[FAIL] ' + $m); $script:bad++ }
function Finish($code) {
    try { Stop-Transcript | Out-Null } catch { }
    exit $code
}

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say '==== preflight: reboot acceptance ===='
Say ('admin: ' + $isAdmin + '  ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
Say ('log:   ' + $logFile)
if (-not $isAdmin) { Bad 'must run elevated'; Finish 2 }

Say ''
Say '[1/4] 补服务启动依赖'
$deps = @{}
$deps['AIDramaApi'] = @('postgresql-x64-16', 'Memurai', 'AIDramaMinio')
$deps['AIDramaApi8101'] = @('postgresql-x64-16', 'Memurai', 'AIDramaMinio')
$deps['AIDramaCelery'] = @('postgresql-x64-16', 'Memurai', 'AIDramaMinio')
$deps['AIDramaWebProxy'] = @('AIDramaApi', 'AIDramaApi8101')

foreach ($name in $deps.Keys) {
    $key = 'HKLM:\SYSTEM\CurrentControlSet\Services\' + $name
    if (-not (Test-Path $key)) { Bad ($name + ' 不存在，跳过'); continue }
    $want = $deps[$name]
    $cur = @((Get-ItemProperty $key -Name DependOnService -ErrorAction SilentlyContinue).DependOnService)
    $cur = @($cur | Where-Object { $_ })
    $missing = @($want | Where-Object { $cur -notcontains $_ })
    if ($missing.Count -eq 0) {
        Ok ($name + ' 依赖已齐 [' + ($want -join ',') + ']')
        continue
    }
    $merged = @(@($cur + $missing) | Where-Object { $_ } | Select-Object -Unique)
    $scOut = & "$env:SystemRoot\System32\sc.exe" config $name depend= ($merged -join '/') 2>&1
    $now = @((Get-ItemProperty $key -Name DependOnService).DependOnService)
    $still = @($want | Where-Object { $now -notcontains $_ })
    if ($still.Count -eq 0) {
        Ok ($name + ' 依赖已设为 [' + ($now -join ',') + ']')
    } else {
        Bad ($name + ' 依赖写入失败，仍缺 [' + ($still -join ',') + '] sc=' + ($scOut -join ' '))
    }
}

Say ''
Say '[2/4] 服务自启状态'
$need = @('postgresql-x64-16', 'Memurai', 'AIDramaMinio', 'AIDramaApi', 'AIDramaApi8101', 'AIDramaCelery', 'AIDramaMediaMtx', 'AIDramaWebProxy')
foreach ($s in $need) {
    $svc = Get-Service -Name $s -ErrorAction SilentlyContinue
    if ($null -eq $svc) { Bad ($s + ' 未安装'); continue }
    if ($svc.StartType -eq 'Automatic') {
        Ok ('{0,-18} Automatic / {1}' -f $s, $svc.Status)
    } else {
        Bad ('{0,-18} StartType={1}，开机不会自起' -f $s, $svc.StartType)
    }
}

Say ''
Say '[3/4] 开机验收任务 AIDrama-BootCheck'
$t = Get-ScheduledTask -TaskName 'AIDrama-BootCheck' -ErrorAction SilentlyContinue
if ($null -eq $t) {
    Bad 'AIDrama-BootCheck 不存在'
} else {
    $trg = @($t.Triggers | ForEach-Object { $_.CimClass.CimClassName + ':' + $_.Enabled }) -join '|'
    Ok ('存在 state=' + $t.State + ' triggers=' + $trg + ' user=' + $t.Principal.UserId)
    if ($t.State -ne 'Ready') { Bad ('任务状态异常: ' + $t.State) }
    $act = @($t.Actions)[0]
    Ok ('动作: ' + $act.Execute + ' ' + $act.Arguments)
}

Say ''
Say '[4/4] 结论'
if ($bad -gt 0) {
    Say ('PREFLIGHT: PROBLEMS (' + $bad + ') -> 不重启')
    Finish 1
}
Say 'PREFLIGHT: ALL GREEN'
if ($NoReboot) { Say '-NoReboot 指定，未安排重启'; Finish 0 }

Say ('安排重启：' + $DelaySeconds + ' 秒后（取消：shutdown /a）')
& "$env:SystemRoot\System32\shutdown.exe" /r /t $DelaySeconds /c "AIDrama cold-boot acceptance" | Out-Null
if ($LASTEXITCODE -eq 0) {
    Ok ('重启已排程，' + $DelaySeconds + ' 秒后执行')
    Say '开机 60 秒后看: E:\Project\ai_drama_saas\logs\boot_check.latest.log'
    Finish 0
} else {
    Bad ('shutdown 返回 ' + $LASTEXITCODE)
    Finish 1
}
