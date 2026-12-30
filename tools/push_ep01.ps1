$ErrorActionPreference='Continue'
$ff='C:\Users\HP\AppData\Local\Microsoft\WinGet\Links\ffmpeg.exe'
$log='E:\Project\ai_drama_saas\logs'; New-Item -ItemType Directory -Force -Path $log|Out-Null
$top=Get-ChildItem 'E:\Project\ai_drama_saas\output_drama' -Recurse -File -Filter *.mp4|Sort-Object Length -Desc|Select-Object -First 1
if ((Get-Service AIDramaMediaMtx).Status -ne 'Running') { Start-Service AIDramaMediaMtx; Start-Sleep 8 }
Get-Process ffmpeg -EA SilentlyContinue|Stop-Process -Force -EA SilentlyContinue
"  · $($top.Name) $([math]::Round($top.Length/1MB,2))MB -> rtmp://127.0.0.1:1935/drama/ep01"
Start-Process $ff -ArgumentList @('-re','-stream_loop','-1','-i',"`"$($top.FullName)`"",
  '-c:v','libx264','-preset','ultrafast','-tune','zerolatency','-pix_fmt','yuv420p','-g','30',
  '-c:a','aac','-ar','44100','-ac','2','-f','flv','rtmp://127.0.0.1:1935/drama/ep01') `
  -WindowStyle Hidden -RedirectStandardError "$log\ff_push.err"
Start-Sleep 10
curl.exe -s --max-time 5 http://127.0.0.1:9997/v3/paths/list | Select-String '"drama/ep01"' | Out-Null
curl.exe -s --max-time 5 http://127.0.0.1:9997/v3/paths/list
""
"  ▶ http://127.0.0.1:8888/drama/ep01/index.m3u8"
"  ▶ rtmp://127.0.0.1:1935/drama/ep01"
