$ErrorActionPreference = "Stop"
$PGDUMP = "C:\Program Files\PostgreSQL\16\bin\pg_dump.exe"
$Root   = "E:\Project\ai_drama_saas\backend"
$Out    = Join-Path $Root "backups"
New-Item -ItemType Directory -Force -Path $Out | Out-Null

$env:PGCLIENTENCODING = "UTF8"
$DBURL = (Select-String -Path (Join-Path $Root ".env") `
          -Pattern "^DB_ADMIN_URL\s*=\s*(.+)"
          ).Matches.Groups[1].Value.Trim('"').Trim("'")

$stamp = Get-Date -Format yyyyMMdd_HHmm
& $PGDUMP -d $DBURL -Fc -f (Join-Path $Out "dh_saas_$stamp.dump")

# 只留最近 14 份
Get-ChildItem "$Out\dh_saas_*.dump" | Sort-Object LastWriteTime -Descending |
  Select-Object -Skip 14 | Remove-Item -Force

Get-ChildItem "$Out\dh_saas_*.dump" | Measure-Object | ForEach-Object {
  "备份完成，现存 $($_.Count) 份"}
