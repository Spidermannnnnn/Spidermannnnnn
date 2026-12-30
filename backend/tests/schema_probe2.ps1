$ErrorActionPreference = 'Continue'
$Base = 'http://127.0.0.1:8100'
try {
  $spec = (Invoke-WebRequest ($Base + '/openapi.json') -TimeoutSec 10 -UseBasicParsing).Content | ConvertFrom-Json
} catch {
  'OPENAPI UNREACHABLE: ' + $_.Exception.Message; exit 1
}
'==== paths (auth/wallet/recharge/order) ===='
$spec.paths.PSObject.Properties.Name | Where-Object { $_ -match 'auth|login|register|wallet|recharge|pay/order' } |
  ForEach-Object { '    ' + $_ }
''
'==== detail ===='
foreach ($p in $spec.paths.PSObject.Properties.Name) {
  if ($p -notmatch 'auth|login|register|wallet|recharge|pay/order') { continue }
  foreach ($verb in @('get','post')) {
    $node = $spec.paths.$p.$verb
    if (-not $node) { continue }
    '  ---- {0} {1} ----' -f $verb.ToUpper(), $p
    if ($node.parameters) {
      foreach ($q in $node.parameters) { '      param {0,-14} in={1} required={2}' -f $q.name, $q.in, $q.required }
    }
    $rb = $node.requestBody
    if ($rb) {
      $sch = $rb.content.'application/json'.schema
      if ($sch -and $sch.'$ref') {
        $n = $sch.'$ref'.Split('/')[-1]
        $c = $spec.components.schemas.$n
        '      body <{0}>' -f $n
        if ($c) {
          foreach ($pn in $c.properties.PSObject.Properties.Name) {
            '        {0,-18} {1,-9} req={2}' -f $pn, $c.properties.$pn.type, ($c.required -contains $pn)
          }
        }
      } else {
        '      body <inline or empty schema>'
      }
    }
  }
}
''
'==== schemas of interest ===='
foreach ($n in $spec.components.schemas.PSObject.Properties.Name) {
  if ($n -notmatch 'Register|Login|Recharge|Wallet|UserCreate') { continue }
  '  <{0}>' -f $n
  $c = $spec.components.schemas.$n
  foreach ($pn in $c.properties.PSObject.Properties.Name) {
    '    {0,-18} {1,-9} req={2}' -f $pn, $c.properties.$pn.type, ($c.required -contains $pn)
  }
}
