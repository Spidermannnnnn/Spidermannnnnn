# ★ 刀204: pre_commit 门卫 —— 缺口3(import 干跑) + 缺口9(工程化 5→50) + 七十三(BOM/目录) + 七十四(Die 真停)
# 用法:  powershell -ExecutionPolicy Bypass -File scripts\pre_commit.ps1
# 退出码非 0 就不许 Start-Process / 不许 Restart-Service / 不许踹 job。一个字都不许往下印。
param(
    [string]$Be = (Split-Path -Parent $PSScriptRoot),
    [string]$Py = (Join-Path (Split-Path -Parent $Be) '.venv\Scripts\python.exe'),
    [switch]$SkipTest
)
$ErrorActionPreference = 'Stop'
function Die($m) { Write-Host "  ✘✘✘ $m" -ForegroundColor Red; exit 1 }
function Ok($m)  { Write-Host "  ✔ $m" -ForegroundColor Green }

if (-not (Test-Path $Py)) { Die "找不到 .venv python: $Py" }

Write-Host "══ ① ast 全树(BOM 剥 + 目录跳) ══" -ForegroundColor Cyan
& $Py (Join-Path $PSScriptRoot 'guard.py') --ast-only
if ($LASTEXITCODE -ne 0) { Die 'ast 崩了 —— 别起崽' }
Ok 'ast 过'

Write-Host "══ ② import src.main 干跑(断在这儿就别 Start-Process) ══" -ForegroundColor Cyan
& $Py (Join-Path $PSScriptRoot 'guard.py')
if ($LASTEXITCODE -ne 0) { Die 'import 链断了 —— 上面 🔥 最后三行就是凶器' }
Ok 'import 链通'

Write-Host "══ ③ 野 .bak_* 不许进仓 ══" -ForegroundColor Cyan
$bak = Get-ChildItem $Be -Recurse -File -Filter '*.bak_*' -EA SilentlyContinue |
       Where-Object { $_.FullName -notmatch '\\attic\\' }
if ($bak) {
    Write-Host ("  ⚠ 发现 " + $bak.Count + " 个 .bak_*(不阻断, 但该进 attic):") -ForegroundColor Yellow
    $bak | Select-Object -First 8 | ForEach-Object { '     ' + $_.FullName.Replace($Be,'<be>') }
} else { Ok '没有野备份' }

Write-Host "══ ④ 不许再出现 ORDER BY id / except Exception 吞 auth ══" -ForegroundColor Cyan
$hit = Get-ChildItem (Join-Path $Be 'src') -Recurse -Filter *.py -File | Select-String -Pattern 'ORDER BY id\b|order_by\([^)]*\.id\.desc' -EA SilentlyContinue
if ($hit) { Write-Host '  ⚠ 这几行拿 UUID 当序号了:' -ForegroundColor Yellow; $hit | ForEach-Object { '     ' + $_.Path.Replace($Be,'<be>') + ':' + $_.LineNumber } }
$swallow = Get-ChildItem (Join-Path $Be 'src\api\v1') -Recurse -Filter 'auth*.py' -File | Select-String -Pattern 'except Exception' -EA SilentlyContinue
if ($swallow) { Die 'auth.py 里还有 except Exception —— 它一宿骗了你六屏, 换成 auth_patch.map_login_error' }
Ok '没拿 UUID 排序号 / auth 没吞 500'

if (-not $SkipTest) {
    Write-Host "══ ⑤ pytest ══" -ForegroundColor Cyan
    & $Py -m pytest -q (Join-Path $Be 'tests') 2>&1 | Select-Object -Last 6
    if ($LASTEXITCODE -ne 0) { Die 'pytest 红了 —— 别交付' }
    Ok 'pytest 绿'
}

Write-Host "════ 门卫全过, 这才配起崽 ════" -ForegroundColor Green
exit 0
