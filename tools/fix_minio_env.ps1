$p='E:\Project\ai_drama_saas\backend\.env'
Copy-Item $p 'E:\Project\ai_drama_saas\attic\backend.env.bak' -Force
$c=Get-Content -LiteralPath $p
$out=@(); $seen=$false
foreach($l in $c){
  if($l -match '^MINIO_ROOT_USER='){ $out += 'MINIO_ROOT_USER=minioadmin'; $seen=$true }
  elseif($l -match '^MINIO_ROOT_PASS='){ $out += 'MINIO_ROOT_PASS=minioadmin123' }
  else { $out += $l }
}
if(-not $seen){ $out += 'MINIO_ROOT_USER=minioadmin'; $out += 'MINIO_ROOT_PASS=minioadmin123' }
Set-Content -LiteralPath $p -Value $out -Encoding UTF8
Select-String -Path $p -Pattern 'MINIO' | ForEach-Object { '  ' + $_.Line }
