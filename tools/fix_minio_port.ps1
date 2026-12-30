$p='E:\Project\ai_drama_saas\frontend\vite.config.ts'
Copy-Item $p 'E:\Project\ai_drama_saas\attic\vite.config.ts.bak3' -Force
$v=Get-Content -LiteralPath $p -Raw -Encoding UTF8
if($v -match '127\.0\.0\.1:9005'){
  $v=$v -replace '127\.0\.0\.1:9005','127.0.0.1:9000'
  Set-Content -LiteralPath $p -Value $v -Encoding UTF8 -NoNewline
  '  [fix] MinIO proxy 9005 -> 9000'
} else { '  [skip] no 9005 found' }
Select-String -Path $p -Pattern '9000|9005' | ForEach-Object { '    {0}: {1}' -f $_.LineNumber,$_.Line.Trim() }
