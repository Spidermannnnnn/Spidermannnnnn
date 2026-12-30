param(
  [string]$User = 'c53345',
  [string]$Pass = 'Test@12345',
  [string]$Base = 'http://127.0.0.1:8100',
  [string[]]$Path = @('/api/v1/wallet','/api/v1/subscription/my','/api/v1/billing/info','/api/v1/canvas'),
  [string]$Log  = 'E:\Project\ai_drama_saas\logs\api-stderr.log'
)
$ErrorActionPreference = 'Stop'
Clear-Content $Log -EA SilentlyContinue

try{
  $r = Invoke-RestMethod "$Base/api/v1/auth/login" -Method Post `
    -ContentType 'application/x-www-form-urlencoded' -UseBasicParsing `
    -Body "grant_type=password&username=$User&password=$Pass" -TimeoutSec 10
}catch{ throw "X login failed ($($_.Exception.Response.StatusCode.value__)): $($_.ErrorDetails.Message)" }
if(-not $r.access_token){ throw 'X HTTP 200 but no access_token' }
"OK login ($User)  token $($r.access_token.Length)"

$h = @{ Authorization = 'Bearer ' + $r.access_token }
foreach($p in $Path){
  try{
    Invoke-RestMethod "$Base$p" -Headers $h -TimeoutSec 12 -UseBasicParsing | Out-Null
    "  OK   $p"
  }catch{ "  $($_.Exception.Response.StatusCode.value__)   $p" }
}
Start-Sleep 3
''
$hit = Select-String -Path $Log -Pattern 'TENANT_FALLBACK' -EA SilentlyContinue
if($hit){ "TENANT_FALLBACK $($hit.Count) hits:"; $hit | Select-Object -Last 10 | ForEach-Object { '  ' + $_.Line.Trim() } }
else { 'TENANT_FALLBACK none' }
