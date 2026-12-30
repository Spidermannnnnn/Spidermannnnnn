# Multi-tenant health check. Exit 1 if anything mismatches.
$ErrorActionPreference = 'Stop'
$env:PGPASSWORD = 'Drama@2026'
$P = 'C:\Program Files\PostgreSQL\16\bin\psql.exe'
$bad = 0

function Chk($name, $sql) {
  $r = & $P -h 127.0.0.1 -p 5434 -U drama_app -d dh_saas -t -A -c $sql
  if ($r -and $r -ne '0') { Write-Host "  [FAIL] $name : $r"; return 1 }
  Write-Host "  [ok] $name"; return 0
}

Write-Host '--- tenant 0 residue ---'
$bad += Chk 'rows on tenant 0' "
select count(*) from (select 1 from users where tenant_id=0
union all select 1 from wallet where tenant_id=0
union all select 1 from user_roles where user_id in (select id from users where tenant_id=0)) x"

Write-Host '--- user/wallet tenant alignment ---'
$bad += Chk 'u_t <> w_t' "
select count(*) from users u join wallet w on w.user_id=u.id where u.tenant_id<>w.tenant_id"

Write-Host '--- users without wallet ---'
$bad += Chk 'missing wallet' "
select count(*) from users u left join wallet w on w.user_id=u.id where w.id is null"

Write-Host '--- subscription orphans ---'
$bad += Chk 'orphan subscription' "
select count(*) from user_subscription s left join users u on u.tenant_id=s.tenant_id where u.id is null"

Write-Host '--- service ---'
try {
  $h = (Invoke-WebRequest 'http://127.0.0.1:8100/healthz' -TimeoutSec 6 -UseBasicParsing -EA Stop).StatusCode
  Write-Host "  [ok] healthz $h"
} catch { Write-Host '  [FAIL] healthz'; $bad++ }

$l = (Get-NetTCPConnection -LocalPort 8100 -State Listen -EA SilentlyContinue | Measure-Object).Count
if ($l -eq 1) { Write-Host '  [ok] 8100 single instance' } else { Write-Host "  [FAIL] 8100 listeners: $l"; $bad++ }

Write-Host ''
if ($bad -eq 0) { Write-Host '=== ALL GREEN ===' } else { Write-Host "=== $bad issue(s) ==="; exit 1 }