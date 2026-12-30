$ErrorActionPreference='Stop'
$vc='E:\Project\ai_drama_saas\frontend\vite.config.ts'
Copy-Item $vc 'E:\Project\ai_drama_saas\attic\vite.config.ts.bak2' -Force
$v=Get-Content -LiteralPath $vc -Raw -Encoding UTF8
$nl = if($v -match "`r`n"){"`r`n"}else{"`n"}
if($v -match "'/api/live'"){
  '  [skip] already has /api/live'
} else {
  $re="(?ms)^(\s*)'/api':\s*\{[^}]*?\}\s*,"
  $m=[regex]::Match($v,$re)
  if(-not $m.Success){
    '  !! no match - raw dump:'
    Get-Content $vc | Select-Object -Skip 22 -First 20 | ForEach-Object { '    [' + $_ + ']' }
  } else {
    $ind=$m.Groups[1].Value
    $blk=$m.Value.TrimStart()
    $new = $ind + "'/api/live': { target: wsTarget, ws: true, changeOrigin: true }," + $nl + $ind +
                  "'/api/avatar': { target: wsTarget, ws: true, changeOrigin: true }," + $nl + $blk
    $v = $v.Substring(0,$m.Index) + $new + $v.Substring($m.Index+$m.Length)
    '  [fix] vite: /api/live + /api/avatar inserted'
  }
}
foreach($k in @('/sse','/task/stream')){
  $p="(?m)^(\s*)'$k':\s*\{\s*target: apiTarget,\s*changeOrigin: true,\s*\},"
  if($v -match $p){
    $v=$v -replace $p,"`$1'$k': { target: apiTarget, changeOrigin: true, timeout: 0, proxyTimeout: 0 },"
    "  [fix] vite: $k timeout 0"
  }
}
Set-Content -LiteralPath $vc -Value $v -Encoding UTF8 -NoNewline
'  --- recheck ---'
Get-Content $vc | Select-String -Pattern "'/api|'/sse|task/stream|wsTarget" | ForEach-Object { '    {0}: {1}' -f $_.LineNumber,$_.Line.Trim() }
