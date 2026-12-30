# =====================================================================
# 局域网联调一键启动（后端 0.0.0.0:8000 + 打印手机访问地址）
# 用法：  pwsh -File scripts\lan-dev.ps1
# 参数：  -Port 8000        后端端口
#         -OpenFirewall    需要管理员权限，自动放行 8000 入站
#         -H5Port 5173     H5 调试页端口（仅用于提示，不影响后端）
#   当前环境：Windows + PowerShell 7，Bash 不可用
# =====================================================================
param(
    [int]$Port = 8000,
    [int]$H5Port = 5173,
    [switch]$OpenFirewall,
    [switch]$Dev          # 开发热重载（--reload）
)

$ErrorActionPreference = 'Stop'
$root   = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$python  = Join-Path $root '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) { throw "找不到 venv Python：$python" }
if (-not (Test-Path $backend)) { throw "找不到 backend 目录：$backend" }

# ---------- 1. 找本机局域网 IP（优先无线/有线物理网卡，排除 WSL/虚拟网卡） ----------
$ips = Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object {
        $_.IPAddress -notlike '127.*' -and
        $_.IPAddress -notlike '169.254.*' -and
        $_.InterfaceAlias -notlike '*vEthernet*' -and
        $_.InterfaceAlias -notlike '*Loopback*' -and
        $_.PrefixOrigin -ne 'WellKnown'
    } | Sort-Object InterfaceMetric

$lanIp = ($ips | Select-Object -First 1).IPAddress
if (-not $lanIp) {
    # 兜底：允许虚拟网卡，至少给个可用地址
    $lanIp = (Get-NetIPAddress -AddressFamily IPv4 |
        Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
        Select-Object -First 1).IPAddress
}
if (-not $lanIp) { throw "未找到局域网 IPv4 地址，请检查网络连接" }

# ---------- 2. 端口占用检查 ----------
$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($busy) {
    Write-Host "[!] 端口 $Port 已被占用（PID $($busy.OwningProcess -join ',')）" -ForegroundColor Yellow
    Write-Host "    先停掉旧进程： Stop-Process -Id $($busy.OwningProcess -join ',') -Force" -ForegroundColor Yellow
    exit 1
}

# ---------- 3. 可选：放行防火墙 ----------
if ($OpenFirewall) {
    $ruleName = "ai_drama_saas backend $Port"
    $existing = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
    if (-not $existing) {
        try {
            New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow `
                -Protocol TCP -LocalPort $Port -Profile Private | Out-Null
            Write-Host "[+] 已添加防火墙入站规则：$ruleName（仅专用网络）" -ForegroundColor Green
        } catch {
            Write-Host "[!] 添加防火墙规则失败（需要管理员）：$($_.Exception.Message)" -ForegroundColor Yellow
        }
    } else {
        Write-Host "[=] 防火墙规则已存在：$ruleName" -ForegroundColor DarkGray
    }
}

# ---------- 4. 打印手机侧需要的信息 ----------
Write-Host ""
Write-Host "==================== 局域网联调信息 ====================" -ForegroundColor Cyan
Write-Host " 本机局域网 IP : $lanIp"
Write-Host " 后端接口      : http://${lanIp}:$Port/api/v1"
Write-Host " 健康检查      : http://${lanIp}:$Port/health"
Write-Host " 接口文档      : http://${lanIp}:$Port/docs"
Write-Host " H5 调试页     : http://${lanIp}:$H5Port  （需另开终端跑 H5 构建，见 docs\LAN-Debug.md）"
Write-Host "--------------------------------------------------------"
Write-Host " 手机侧动作："
Write-Host "   1) 手机连同一个 Wi-Fi（不是 4G/5G）"
Write-Host "   2) 浏览器先开 http://${lanIp}:$Port/health，返回 json 说明通"
Write-Host "   3) APP / 小程序：把 uniapp-client\utils\config.js 的"
Write-Host "      MANUAL_LAN_BASE_URL 改成 http://${lanIp}:$Port"
Write-Host "=========================================================" -ForegroundColor Cyan
Write-Host ""

# ---------- 5. 启动 uvicorn（0.0.0.0 监听） ----------
$uvArgs = @('-m', 'uvicorn', 'src.main:app', '--host', '0.0.0.0', '--port', "$Port")
if ($Dev) { $uvArgs += '--reload' }

Write-Host "[i] 启动后端：$python $($uvArgs -join ' ')" -ForegroundColor DarkGray
Write-Host "[i] Ctrl+C 停止。后端日志如下 ↓" -ForegroundColor DarkGray

Push-Location $backend
try {
    & $python @uvArgs
} finally {
    Pop-Location
}
