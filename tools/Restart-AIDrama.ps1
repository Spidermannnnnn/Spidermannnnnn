# ============================================================
#  Restart-AIDrama.ps1  ★ 174轮定稿版 (吞掉 8100/8101 双崽 + MediaMTX 13行口)
#  铁律(每条都是一个通宵, 别删):
#   1) mediamtx_live.yml 只写标量: logLevel/logDestinations/logFile/四个Address/authMethod/authInternalUsers/api/paths
#      ★ rtmp: / hls: 嵌套段一个字都别写 —— 1.21.4 自己开 :1935 :8888 :8000 :8001 :8890 :8892, 写了就 cannot unmarshal bool
#   2) 同目录那堆 mediamtx_ORIG.yml / _live.FINAL.yml / BEFORE_* 全埋着雷 → 所以永远显式 -ArgumentList $cfg, 别让它自己捡
#   3) authMethod 在落盘文件里数一遍, 必须 == 1
#   4) authMethod 只有 internal|http, "none" 是我编的
#   5) Join-Path + Test-Path, 别 Resolve-Path, 别 -replace 改 yml
#   6) 起崽前端口必须归零, 不归零就 throw, 别"试试看"
#   7) 拔端口 TCP+UDP 都过, 按 PID 点名, 不许 taskkill /T 拖家带口
# ============================================================
$ErrorActionPreference = 'Continue'
$N      = 'E:\Project\ai_drama_saas\tools\nssm\nssm.exe'
$mmDir  = 'E:\Project\ai_drama_saas\tools\mediamtx'
$Exe    = Join-Path $mmDir 'mediamtx.exe'
$Cfg    = Join-Path $mmDir 'mediamtx_live.yml'      # ★ 就它, 13 行那个
$Legacy = Join-Path $mmDir 'mediamtx.yml'           # ★ 埋过 apiReadPass 的那份, 见 ④
$ff     = 'C:\Users\HP\AppData\Local\Microsoft\WinGet\Links\ffmpeg.exe'
$log    = 'E:\Project\ai_drama_saas\logs'
$OutDir = 'E:\Project\ai_drama_saas\output_drama'
New-Item -ItemType Directory -Force -Path $log | Out-Null
$ApiSvcs = 'AIDramaApi','AIDramaApi8101'
$MtxPortsTcp = 1935,8554,8888,9997
$MtxPortsUdp = 8000,8001,8189,8890

function say($m,$c='Cyan'){ Write-Host "  $m" -ForegroundColor $c }
function step($m){ Write-Host "`n═══ $m ═══" -ForegroundColor Magenta }

# ─────────── ① 8100/8101 双崽: 停服务 → 杀父 → 杀孙 → 端口不归零就 throw ───────────
step '① 摁死 8100 / 8101'
foreach ($s in $ApiSvcs) { & $N stop $s 2>&1 | Out-Null }
Start-Sleep 5
foreach ($port in 8100,8101) {
  $pids = @(Get-NetTCPConnection -LocalPort $port -State Listen -EA SilentlyContinue |
            Select-Object -Expand OwningProcess -Unique)
  foreach ($pp in $pids) {
    # 先点名孙(uvicorn spawn 出来的 reload 崽), 再点父 —— 不用 /T, 免得端错邻居
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$pp" -EA SilentlyContinue | % {
      say "└ 杀孙 PID $($_.ProcessId)"; Stop-Process -Id $_.ProcessId -Force -EA SilentlyContinue }
    say "杀父 PID $pp"; Stop-Process -Id $pp -Force -EA SilentlyContinue
  }
}
Start-Sleep 6
$left = @()
foreach ($port in 8100,8101) {
  if (Get-NetTCPConnection -LocalPort $port -State Listen -EA SilentlyContinue) { $left += $port }
}
if ($left) { throw "端口 $($left -join ',') 没归零，拒绝起崽" }
say '8100/8101 归零 ✔' Green

# ─────────── ② MediaMTX: TCP+UDP 双拔, 按 PID 点名(不许 taskkill /T) ───────────
step '② 拔 MediaMTX 五口 (TCP 1935/8554/8888/9997 + UDP 8000/8001/8189/8890)'
foreach ($p in $MtxPortsTcp) {
  Get-NetTCPConnection -LocalPort $p -State Listen -EA SilentlyContinue |
    Select-Object -Expand OwningProcess -Unique | % { say "  tcp $p ← PID $_"; Stop-Process -Id $_ -Force -EA SilentlyContinue }
}
foreach ($p in $MtxPortsUdp) {
  Get-NetUDPEndpoint -LocalPort $p -EA SilentlyContinue |
    Select-Object -Expand OwningProcess -Unique | % { say "  udp $p ← PID $_"; Stop-Process -Id $_ -Force -EA SilentlyContinue }
}
Get-Process mediamtx -EA SilentlyContinue | % { say "  mediamtx PID $($_.Id)"; Stop-Process -Id $_.Id -Force -EA SilentlyContinue }
Start-Sleep 3

# ─────────── ③ ★ 13 行 yml 落盘: 无 BOM + authMethod 数一遍必须 =1 ───────────
step '③ 落 mediamtx_live.yml (无BOM, 只标量, 不写 rtmp:/hls: 段)'
if (-not (Test-Path (Split-Path $Cfg -Parent))) { New-Item -ItemType Directory -Force -Path (Split-Path $Cfg -Parent) | Out-Null }
$y = @(
'# MediaMTX v1.21.4 / ai_drama_saas  — 13 lines, SCALARS ONLY (174-round final)',
'# ★ 别加 rtmp: / hls: 嵌套段, 1.21.4 自己开 :1935 :8888 :8000 :8001, 加了就 cannot unmarshal bool',
'logLevel: info',
'logDestinations: [stdout, file]',
'logFile: mmtx_svc.log',
'rtmpAddress: :1935',
'rtspAddress: :8554',
'hlsAddress: :8888',
'apiAddress: :9997',
'authMethod: internal',
'authInternalUsers:',
'  - user: any',
'    pass: ""',
'    permissions:',
'      - action: publish',
'      - action: read',
'      - action: api',
'  - user: dramapusher',
'    pass: DrmaPush_8554_x9K2',
'    permissions:',
'      - action: publish',
'      - action: read',
'api: yes',
'paths:',
'  all:',
'    source: publisher',
'    record: no',
'  test/loop:',
'    source: publisher',
'    record: no',
'  drama/ep01:',
'    source: publisher',
'    record: no',
''
) -join "`n"
[IO.File]::WriteAllText($Cfg, $y, (New-Object Text.UTF8Encoding($false)))     # ★★ $false = 无 BOM

# 自证三连: 头三字节 / authMethod 计数 / 不许出现嵌套 rtmp: 段
$fs = New-Object IO.FileStream($Cfg,'Open','Read','ReadWrite'); $b3 = New-Object byte[] 3
[void]$fs.Read($b3,0,3); $fs.Close()
$hex = ($b3 | % { '{0:X2}' -f $_ }) -join ' '
$txt = Get-Content $Cfg -Raw
$nAuth = ([regex]::Matches($txt,'(?m)^\s*authMethod\s*:')).Count
$hasNest = $txt -match '(?m)^\s*(rtmp|hls|rtsp|api)\s*:\s*$'
say "头三字节 = $hex   (见 EF BB BF 就是 BOM 没死)" $(if($hex -like 'EF BB BF*'){'Red'}else{'Green'})
say "authMethod 出现次数 = $nAuth   (必须 == 1)" $(if($nAuth -eq 1){'Green'}else{'Red'})
say "嵌套段 rtmp:/hls: = $hasNest   (必须 False)" $(if(-not $hasNest){'Green'}else{'Red'})
if ($hex -like 'EF BB BF*' -or $nAuth -ne 1 -or $hasNest) { throw 'yml 自证没过, 别起, 先看上面三行' }

# ★ ④ 那颗哑弹拆了: 把埋着 apiReadPass 的 mediamtx.yml 挪走, 让它想捡都捡不着
if (Test-Path $Legacy) {
  $mv = Join-Path (Split-Path $Legacy -Parent) ("mediamtx.yml.BURIED_" + (Get-Date -Format 'HHmmss'))
  Move-Item $Legacy $mv -Force
  say "埋雷的 mediamtx.yml → 挪成 $(Split-Path $mv -Leaf) (exe 想自己捡也捡不着了)" Yellow
}

# ─────────── ⑤ 裸跑验(秒退就把原话糊脸上, 别急着起服务) ───────────
step '④ 裸跑验 yml'
if (-not (Test-Path $Exe)) { throw "mediamtx.exe 不在 → $Exe" }
$v = (& $Exe --version 2>&1 | Select-Object -First 1); say "exe 版本 = $v"
Remove-Item "$mmDir\mmtx_svc.log","$mmDir\mmtx_svc.err.log" -EA SilentlyContinue
$bare = Start-Process -FilePath $Exe -WorkingDirectory $mmDir -ArgumentList $Cfg `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput "$mmDir\mmtx_svc.log" -RedirectStandardError "$mmDir\mmtx_svc.err.log"
Start-Sleep 7
if ($bare.HasExited) {
  Get-Content "$mmDir\mmtx_svc.err.log" -Tail 15 -EA SilentlyContinue | % { Write-Host "    [err] $_" -ForegroundColor Red }
  Get-Content "$mmDir\mmtx_svc.log"     -Tail 10 -EA SilentlyContinue | % { Write-Host "    [out] $_" -ForegroundColor Red }
  throw 'mediamtx 裸跑秒退 —— 上面就是原话, 别往下走'
}
say "裸跑 PID=$($bare.Id) 活着=True ✔" Green
Get-Content "$mmDir\mmtx_svc.log" -Tail 9 -EA SilentlyContinue | Select-String 'RTMP|HLS|API|RTSP|ERR' | % { say "$_" DarkGray }

# ─────────── ⑥ 起双崽 + 四口点名 ───────────
step '⑤ 起 8100 / 8101'
foreach ($s in $ApiSvcs) { & $N start $s | Out-Null }
Start-Sleep 22
Get-CimInstance Win32_Process -Filter "Name='python.exe'" -EA SilentlyContinue |
  ? { $_.CommandLine -match 'uvicorn src\.main' } | Select ProcessId,CreationDate | Format-Table -Auto | Out-String | Write-Host

step '⑥ MediaMTX 四口点名'
$probe = @()
foreach ($p in $MtxPortsTcp) {
  $c = Get-NetTCPConnection -State Listen -LocalPort $p -EA SilentlyContinue | Select -First 1
  if ($c) { say ("port {0,-6} PID {1} sess={2} ✔" -f $p,$c.OwningProcess,(Get-Process -Id $c.OwningProcess -EA SilentlyContinue).SessionId) Green }
  else    { say ("port {0,-6} 空 ✘" -f $p) Red; $probe += $p }
}
$api = & curl.exe -s --max-time 5 http://127.0.0.1:9997/v3/paths/list | Out-String
if ($api) { say "API 空手戳通 → $($api.Substring(0,[math]::Min(160,$api.Length)))…" Green } else { say 'API 戳不通 ✘' Red }

# ─────────── ⑦ 顺手把正片推上(服务刚起, 手别抖) ───────────
step '⑦ 推正片'
if (-not (Test-Path $ff)) { say "ffmpeg 不在, 跳过推流" Yellow } else {
  $top = Get-ChildItem $OutDir -Recurse -File -Filter *.mp4 -EA SilentlyContinue | Sort-Object Length -Desc | Select -First 1
  if (-not $top) { say 'output_drama 没 mp4, 跳过' Yellow } else {
    Get-Process ffmpeg -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
    Start-Process $ff -ArgumentList @('-re','-stream_loop','-1','-i',"`"$($top.FullName)`"",
      '-c:v','libx264','-preset','ultrafast','-tune','zerolatency','-pix_fmt','yuv420p','-g','30',
      '-c:a','aac','-ar','44100','-ac','2','-f','flv','rtmp://127.0.0.1:1935/drama/ep01') `
      -WindowStyle Hidden -RedirectStandardError "$log\ff_final.err"
    Start-Sleep 11
    say "推 $($top.Name) $([math]::Round($top.Length/1MB,2))MB  活=$([bool](Get-Process ffmpeg -EA SilentlyContinue))" `
        $(if(Get-Process ffmpeg -EA SilentlyContinue){'Green'}else{'Red'})
    $j = & curl.exe -s --max-time 5 http://127.0.0.1:9997/v3/paths/list | Out-String
    if ($j -match '"name":\s*"drama/ep01".*?"ready":\s*true') { say '★ drama/ep01 ready:true ✔' Green } else { say 'drama/ep01 还没 ready, 看 logs\ff_final.err' Yellow }
    $m3 = & curl.exe -s -o NUL -w '%{http_code}' --max-time 8 -L http://127.0.0.1:8888/drama/ep01/index.m3u8
    say "m3u8 → $m3" $(if($m3 -eq '200'){'Green'}else{'Red'})
    if (-not (Get-Process ffmpeg -EA SilentlyContinue)) { Get-Content "$log\ff_final.err" -Tail 3 -EA SilentlyContinue | % { Write-Host "    [ff] $_" -ForegroundColor Red } }
  }
}

step '收'
'bassword' | Out-Null
Write-Host @"

  ▶ rtmp://127.0.0.1:1935/drama/ep01
  ▶ http://127.0.0.1:8888/drama/ep01/index.m3u8
  ▶ 8100 /healthz  ← $(& curl.exe -s -o NUL -w '%{http_code}' --max-time 5 http://127.0.0.1:8100/healthz)
  ▶ 8101 /healthz  ← $(& curl.exe -s -o NUL -w '%{http_code}' --max-time 5 http://127.0.0.1:8101/healthz)

  ★ Running + sess=0 + ready:true 三样齐了 → 手离开键盘, 别再踹。
"@ -ForegroundColor Cyan