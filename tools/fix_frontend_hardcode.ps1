$ErrorActionPreference='Stop'
$fe='E:\Project\ai_drama_saas\frontend'
$attic='E:\Project\ai_drama_saas\attic\fe_fix_'+(Get-Date -Format yyyyMMdd_HHmmss)
New-Item -ItemType Directory -Force $attic|Out-Null
"  backup: $attic"
function Rep($Rel,$Anchor,$New){
  $full=Join-Path $fe $Rel
  if(-not(Test-Path $full)){throw "!! missing: $Rel"}
  Copy-Item $full (Join-Path $attic ((Split-Path $Rel -Leaf)+'.bak')) -Force
  $lines=[System.Collections.ArrayList]@(Get-Content -LiteralPath $full -Encoding UTF8)
  $hit=-1
  for($i=0;$i -lt $lines.Count;$i++){ if($lines[$i].Trim() -eq $Anchor.Trim()){$hit=$i;break} }
  if($hit -lt 0){throw "!! anchor miss: $Rel`n   $($Anchor.Trim())"}
  $ind=''; if($lines[$hit] -match '^(\s+)'){$ind=$matches[1]}
  $lines[$hit]=$ind+$New
  Set-Content -LiteralPath $full -Value $lines -Encoding UTF8
  "  [fix] $Rel`:$($hit+1)"
}
Rep 'src\views\ScriptGen.vue' 'const res = await fetch("http://127.0.0.1:8005/api/v1/script/generate",{' 'const res = await fetch("/api/v1/script/generate",{'
Rep 'src\views\h5\LiveH5.vue' 'ws = new WebSocket(`ws://127.0.0.1:8005/api/v1/live/danmaku/branch/drama001?script_id=1`)' 'const _wp = location.protocol === ''https:'' ? ''wss'' : ''ws''; ws = new WebSocket(`${_wp}://${location.host}/api/v1/live/danmaku/branch/${streamKey}?canvas_id=${canvasId}`)'
Rep 'src\views\h5\PlayH5.vue' 'ws = new WebSocket(`ws://127.0.0.1:8005/api/v1/live/danmaku/branch/drama001?script_id=${scriptId}`)' 'const _wp = location.protocol === ''https:'' ? ''wss'' : ''ws''; ws = new WebSocket(`${_wp}://${location.host}/api/v1/live/danmaku/branch/${streamKey}?canvas_id=${scriptId}`)'
Rep 'src\views\AvatarLive.vue' 'ws = new WebSocket(`ws://127.0.0.1:8005/api/v1/avatar/rtc?avatar_id=avatar01`)' 'const _wp = location.protocol === ''https:'' ? ''wss'' : ''ws''; ws = new WebSocket(`${_wp}://${location.host}/api/v1/avatar/rtc?avatar_id=${avatarId}`)'
$vc=Join-Path $fe 'vite.config.ts'
Copy-Item $vc (Join-Path $attic 'vite.config.ts.bak') -Force
$v=Get-Content -LiteralPath $vc -Raw -Encoding UTF8
$a="        '/api': {`r`n          target: apiTarget,`r`n          changeOrigin: true,`r`n        },"
if($v -notmatch "'/api/live'"){
  if($v -match [regex]::Escape($a)){
    $i2="        // WS upgrade`r`n        '/api/live': { target: wsTarget, ws: true, changeOrigin: true },`r`n        '/api/avatar': { target: wsTarget, ws: true, changeOrigin: true },`r`n"+$a
    $v=$v -replace [regex]::Escape($a),$i2
    '  [fix] vite.config.ts: /api/live + /api/avatar'
  } else {'  !! /api anchor miss'}
} else {'  [skip] already has /api/live'}
foreach($k in @('/sse','/task/stream')){
  $p="(?m)^(\s+)'$k': \{\s*target: apiTarget,\s*changeOrigin: true,\s*\},"
  if($v -match $p){ $v=$v -replace $p,"`$1'$k': { target: apiTarget, changeOrigin: true, timeout: 0, proxyTimeout: 0 },"; "  [fix] vite: $k timeout 0" }
}
Set-Content -LiteralPath $vc -Value $v -Encoding UTF8 -NoNewline
$b=0
Get-ChildItem $fe -Recurse -Include '*.ts','*.vue' -ErrorAction SilentlyContinue|%{ if((Get-Content $_.FullName -Raw -ErrorAction SilentlyContinue) -match '127\.0\.0\.1:8005'){"  !! still 8005: $($_.Name)";$b++} }
if($b -eq 0){'  8005 clear'}
'  rollback: git checkout -- frontend/'
