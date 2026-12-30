$bak='E:\Project\ai_drama_saas\attic\backend.env.bak'
$tgt='E:\Project\ai_drama_saas\backend\.env'
if(-not (Test-Path $bak)){ '  !! ????, ?'; exit 1 }
$lines=[System.IO.File]::ReadAllLines($bak,[System.Text.Encoding]::UTF8)
$out=@()
foreach($l in $lines){
  if($l -match '^MINIO_ROOT_USER='){ $out += 'MINIO_ROOT_USER=minioadmin' }
  elseif($l -match '^MINIO_ROOT_PASS='){ $out += 'MINIO_ROOT_PASS=minioadmin123' }
  else { $out += $l }
}
[System.IO.File]::WriteAllLines($tgt,$out,(New-Object System.Text.UTF8Encoding($false)))
'  restored (UTF-8 no BOM), lines=' + $out.Count
Get-Content $tgt | Select-String -Pattern 'MINIO_ROOT' | ForEach-Object { '    ' + $_.Line }
