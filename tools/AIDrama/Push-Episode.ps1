# ============================================================
#  Push-Episode.ps1 —— 把 output_drama 里最新的 mp4 推进 MediaMTX
#  用法: ... -File Push-Episode.ps1                 # 最大的那个 mp4 → drama/ep01
#        ... -File Push-Episode.ps1 -Input 'E:\...\xxx.mp4' -PathName 'drama/ep02'
#        ... -File Push-Episode.ps1 -LoopPath test/loop -Input 'tools\mediamtx\loop10.mp4'
# ============================================================
param(
    [string]$Input,
    [string]$PathName    = 'drama/ep01',
    [int]$WaitReadySec   = 25,
    [switch]$NoEnsure
)
. (Join-Path $PSScriptRoot 'Lib.ps1')

if (-not $NoEnsure) {
    & (Join-Path $PSScriptRoot 'Ensure-MediaMTX.ps1')
    if ($LASTEXITCODE -ne 0) { Write-Bad "MediaMTX 没就位(exit $LASTEXITCODE), 不推了"; exit $LASTEXITCODE }
}
if (-not (Assert-Path $script:Ffmpeg 'ffmpeg.exe')) { exit 1 }

if ([string]::IsNullOrWhiteSpace($Input)) {
    $top = Get-ChildItem $script:OutDir -Recurse -File -Filter *.mp4 -ErrorAction SilentlyContinue |
           Sort-Object Length -Descending | Select-Object -First 1
    if (-not $top) { Write-Bad "output_drama 里一个 mp4 都没有"; exit 1 }
    $Input = $top.FullName
}
if (-not (Assert-Path $Input '正片 mp4')) { exit 1 }
$mb = [math]::Round((Get-Item $Input).Length/1MB,2)
Write-Step "推流  $(Split-Path $Input -Leaf)  ${mb}MB  →  rtmp://127.0.0.1:1935/$PathName"

Get-Process ffmpeg -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
$errLog = Join-Path $LogDir ("ff_" + ($PathName -replace '[\\/]','_') + ".err")
Remove-Item $errLog -ErrorAction SilentlyContinue
Start-Process $script:Ffmpeg -ArgumentList @(
    '-re','-stream_loop','-1','-i',"`"$Input`"",
    '-c:v','libx264','-preset','ultrafast','-tune','zerolatency',
    '-pix_fmt','yuv420p','-g','30',
    '-c:a','aac','-ar','44100','-ac','2',
    '-f','flv',"rtmp://127.0.0.1:1935/$PathName"
) -WindowStyle Hidden -RedirectStandardError $errLog
Start-Sleep 10

$alive = [bool](Get-Process ffmpeg -ErrorAction SilentlyContinue)
if (-not $alive) {
    Write-Bad "ffmpeg 秒死 —— 十有八九还是 -138, 原话:"
    Get-Content $errLog -Tail 5 -ErrorAction SilentlyContinue | % { Write-Host "    [ff] $_" -ForegroundColor Red }
    exit 6
}
Write-Ok "ffmpeg 活着 = True (-138 刑满)"

if (Test-MtxReady $PathName $WaitReadySec) {
    $j = Get-MtxPathJson
    if ($j -match '"width":\s*(\d+),"height":\s*(\d+)[^}]*"level":\s*"([\d.]+)"') { Write-Ok "画面 $($Matches[1])x$($Matches[2]) level $($Matches[3])" }
    Write-Ok "paths/list → `"$PathName`" ready:true  (${mb}MB 淌进去了)"
} else { Write-Warn2 "$PathName 还没 ready, 看 [ff] $errLog" }

$m3 = Test-Http "http://127.0.0.1:8888/$PathName/index.m3u8"
Write-Host ("  m3u8 → {0}" -f $(if ($m3 -eq '200') { "200 ✔  http://127.0.0.1:8888/$PathName/index.m3u8" } else { "$m3 ✘" })) -ForegroundColor $(if ($m3 -eq '200') {'Green'} else {'Red'})
Get-Content $errLog -Tail 1 -ErrorAction SilentlyContinue | % { Write-Host "    [ff] $_" -ForegroundColor DarkGray }
Write-Host "`n  ▶ rtmp://127.0.0.1:1935/$PathName" -ForegroundColor Cyan