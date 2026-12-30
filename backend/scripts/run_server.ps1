# 生产/压测启动脚本（Windows PowerShell）
#
# 用法：
#   .\scripts\run_server.ps1                 # 4 worker，监听 8000
#   .\scripts\run_server.ps1 -Workers 8 -Port 8080
#   .\scripts\run_server.ps1 -Dev            # 单进程 + 热重载
#
# 说明：
# - 必须从 backend 目录启动，.env 才会被正确加载（CWD 决定配置来源）；
# - worker 数经验值 = CPU 核数 × 1（IO 密集可 ×2），但要满足
#   workers × (DB_POOL_SIZE + DB_MAX_OVERFLOW) ≤ PostgreSQL max_connections，
#   不够就上 PgBouncer 或把 DB_POOL_SIZE 调小；
# - Windows 下 uvicorn 多 worker 用 spawn，启动比 Linux 慢，探活要等够（约 15-25 秒）。
param(
    [int]$Workers = 4,
    [int]$Port = 8000,
    [switch]$Dev
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = Join-Path (Split-Path -Parent $Root) ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { $Py = "python" }

$env:PYTHONPATH = $Root

if ($Dev) {
    Write-Host "开发模式：单进程 + reload → http://127.0.0.1:$Port"
    & $Py -m uvicorn src.main:app --host 127.0.0.1 --port $Port --log-level info
    exit $LASTEXITCODE
}

# 并发相关环境变量按 worker 数收敛，避免多 worker 把连接池打爆
$poolSize = if ($env:DB_POOL_SIZE) { [int]$env:DB_POOL_SIZE } else { 20 }
$maxOverflow = if ($env:DB_MAX_OVERFLOW) { [int]$env:DB_MAX_OVERFLOW } else { 20 }
$totalConns = $Workers * ($poolSize + $maxOverflow)

Write-Host "启动 $Workers 个 worker，端口 $Port"
Write-Host "单 worker DB 连接池 $poolSize + $maxOverflow，总上限 $totalConns（需 ≤ PostgreSQL max_connections）"
if ($totalConns -gt 100) {
    Write-Warning "总连接数 $totalConns 已超过 PostgreSQL 默认 max_connections=100，建议调小 DB_POOL_SIZE 或使用 PgBouncer"
}

& $Py -m uvicorn src.main:app --host 127.0.0.1 --port $Port --workers $Workers --log-level warning --no-access-log
