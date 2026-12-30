# ============================================================
#  Status-AIDrama.ps1 —— 只读体检, 一个字节都不改
# ============================================================
. (Join-Path $PSScriptRoot 'Lib.ps1')
Write-Step 'AIDrama 体检表'
$rows = @()
foreach ($k in $SvcMap.Keys) {
    $n = $SvcMap[$k]; $port = @{Postgres='5434';Redis='6379';Minio='9000';Backend='8100';Worker='8101';Gateway='8080'}[$k]
    $s = Get-Service $n -ErrorAction SilentlyContinue
    $st = if (-not $s) { '未装' } else { "$($s.Status)" }
    $hp = switch ($k) {
        'Minio'   { Test-Http 'http://127.0.0.1:9000/minio/health/live' }
        'Backend' { Test-Http 'http://127.0.0.1:8100/healthz' }
        'Gateway' { Test-Http 'http://127.0.0.1:8080/healthz' }
        default   { if (Get-NetTCPConnection -State Listen -LocalPort $port -EA SilentlyContinue) {'LISTEN'} else {'-'} }
    }
    $rows += [pscustomobject]@{ 位=$k; 端口=$port; 服务名=$n; 状态=$st; 探针=$hp }
}
$rows | Format-Table -AutoSize | Out-String | Write-Host

$ms = Get-Service $Svc -EA SilentlyContinue
Write-Host ("MediaMTX : {0,-9} PID {1}" -f $(if($ms){"$($ms.Status)"}else{'未装'}), $((Get-NetTCPConnection -State Listen -LocalPort 1935 -EA SilentlyContinue | Select-Object -First 1).OwningProcess)) -ForegroundColor $(if($ms -and $ms.Status -eq 'Running'){'Green'}else{'Red'})
Show-MtxPorts
$j = Get-MtxPathJson
if ($j) {
    Write-Host '  paths:' -ForegroundColor Cyan
    ([regex]::Matches($j,'"name":\s*"([^"]+)".*?"ready":\s*(true|false)') | % { "    {0,-14} ready={1}" -f $_.Groups[1].Value, $_.Groups[2].Value }) | Write-Host
} else { Write-Bad '  API 9997 戳不通' }
$ff = Get-Process ffmpeg -EA SilentlyContinue
Write-Host ("  ffmpeg   : {0}" -f $(if($ff){"活着 PID $($ff.Id -join ',')"}else{'没在推'})) -ForegroundColor $(if($ff){'Green'}else{'DarkGray'})
$top = Get-ChildItem $script:OutDir -Recurse -File -Filter *.mp4 -EA SilentlyContinue | Sort-Object Length -Desc | Select-Object -First 1
if ($top) { Write-Host ("  正片候选 : {0}  {1}MB" -f $top.Name, [math]::Round($top.Length/1MB,2)) -ForegroundColor DarkGray }