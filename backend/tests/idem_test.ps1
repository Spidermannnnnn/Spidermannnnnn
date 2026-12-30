$ErrorActionPreference = 'Continue'
$Base  = 'http://127.0.0.1:8100'
$Token = 'REPLACE_WITH_CALLBACK_SECRET'

function J([string]$m, [string]$p, $bodyObj, $hdr) {
  try {
    $a = @{ Uri = ($Base + $p); Method = $m; Headers = $hdr; TimeoutSec = 20; UseBasicParsing = $true
            ContentType = 'application/json' }
    if ($bodyObj -ne $null) { $a.Body = ($bodyObj | ConvertTo-Json -Compress) }
    $r = Invoke-WebRequest @a
    return @{ code = [int]$r.StatusCode; json = ($r.Content | ConvertFrom-Json) }
  } catch {
    return @{ code = [int]$_.Exception.Response.StatusCode.value__; json = $null; err = $_.ErrorDetails.Message }
  }
}
function FormLogin([string]$u, [string]$pw) {
  $f = 'grant_type=password&username=' + [Uri]::EscapeDataString($u) + '&password=' + [Uri]::EscapeDataString($pw) + '&scope='
  try {
    $r = Invoke-WebRequest ($Base + '/api/v1/auth/login') -Method Post -Body $f `
          -ContentType 'application/x-www-form-urlencoded' -TimeoutSec 20 -UseBasicParsing
    return @{ code = [int]$r.StatusCode; json = ($r.Content | ConvertFrom-Json) }
  } catch {
    return @{ code = [int]$_.Exception.Response.StatusCode.value__; json = $null; err = $_.ErrorDetails.Message }
  }
}

$tag  = (Get-Date -Format 'yyyyMMddHHmmss')
$user = 'idem' + $tag
$pass = 'Test1234!'

$r = J 'Post' '/api/v1/auth/register' @{ username = $user; password = $pass } @{}
'  1 register : {0}' -f $r.code
if ($r.code -ge 400) { '     ' + $r.err; exit 1 }

$r = FormLogin $user $pass
'  2 login    : {0}' -f $r.code
if ($r.code -ne 200) { '     ' + $r.err; exit 1 }
$tk = $r.json.access_token
$h  = @{ Authorization = 'Bearer ' + $tk }

$r = J 'Get' '/api/v1/auth/me' $null $h
$uid = $r.json.id
'  3 me       : id={0}' -f $uid

$r = J 'Get' ('/api/v1/wallet?user_id=' + $uid) $null @{}
$before = $r.json.balance
'  4 balance  : {0}' -f $before

$r = J 'Post' '/api/v1/recharge' @{ amount = 10.00; pay_method = 'manual' } $h
if ($r.code -ge 400) { '  5 order    : FAIL {0} {1}' -f $r.code, $r.err; exit 1 }
$ono = $r.json.order_no; $amt = $r.json.amount
'  5 order    : {0} amount={1}' -f $ono, $amt

$cb = '/api/v1/recharge/pay_callback?order_no=' + $ono + '&amount=' + $amt
$ch = @{ 'X-Callback-Token' = $Token }
''
'  ---- T1 concurrent x5 ----'
$jobs = 1..5 | ForEach-Object {
  Start-Job -ScriptBlock {
    param($u,$t,$n)
    try {
      $x = Invoke-WebRequest $u -Method Post -Headers @{ 'X-Callback-Token' = $t } -Body '{}' `
           -ContentType 'application/json' -TimeoutSec 25 -UseBasicParsing
      '    #{0} = {1}' -f $n, [int]$x.StatusCode
    } catch { '    #{0} = {1}' -f $n, [int]$_.Exception.Response.StatusCode.value__ }
  } -ArgumentList $cb,$Token,$_
}
$jobs | Wait-Job | Out-Null
$jobs | Receive-Job | Sort-Object
$jobs | Remove-Job

$r1 = J 'Post' $cb '{}' $ch
$r2 = J 'Post' $cb '{}' $ch
'  T2 replay      : {0} -> {1}   (expect 200 -> 200)' -f $r1.code, $r2.code
$r3 = J 'Post' ('/api/v1/recharge/pay_callback?order_no=' + $ono + '&amount=999.99') '{}' $ch
'  T3 tamper amt  : {0}            (expect 400)' -f $r3.code
try {
  Invoke-WebRequest $cb -Method Post -Headers @{ 'X-Callback-Token' = 'wrong' } -Body '{}' `
    -ContentType 'application/json' -TimeoutSec 15 -UseBasicParsing | Out-Null
} catch { '  T4 wrong token : {0}            (expect 401)' -f [int]$_.Exception.Response.StatusCode.value__ }

Start-Sleep 2
$after = (J 'Get' ('/api/v1/wallet?user_id=' + $uid) $null @{}).json.balance
$delta = [decimal]$after - [decimal]$before
''
'  ---- RESULT ----'
'  balance {0} -> {1}   delta={2}   expect={3}' -f $before, $after, $delta, $amt
if ($delta -eq [decimal]$amt) { '  PASS  credited exactly once' }
else { '  FAIL  expected +{0} got {1}' -f $amt, $delta }
