$ErrorActionPreference = 'Continue'
$Base = 'http://127.0.0.1:8100'
function Show-Schema([string]$path, [string]$verb) {
  try {
    $spec = (Invoke-WebRequest ($Base + '/openapi.json') -TimeoutSec 10).Content | ConvertFrom-Json
    $node = $spec.paths.$path.$verb
    if (-not $node) { "  $path $verb  NOT FOUND"; return }
    "  ---- $verb $path ----"
    $rb = $node.requestBody
    if ($rb) {
      $sch = $rb.content.'application/json'.schema
      if ($sch.'$ref') {
        $name = $sch.'$ref'.Split('/')[-1]
        $comp = $spec.components.schemas.$name
        "    body ref: $name"
        foreach ($pn in $comp.properties.PSObject.Properties.Name) {
          $t = $comp.properties.$pn
          "      {0,-16} {1,-10} {2}" -f $pn, $t.type, ($t.description -replace '\s+',' ')
        }
        "    required: " + ($comp.required -join ', ')
      } else {
        foreach ($pn in $sch.properties.PSObject.Properties.Name) {
          "      {0,-16} {1,-10}" -f $pn, $sch.properties.$pn.type
        }
        "    required: " + ($sch.required -join ', ')
      }
    }
    $params = $node.parameters
    if ($params) {
      "    params:"
      foreach ($p in $params) { "      {0,-16} in={1} required={2}" -f $p.name, $p.in, $p.required }
    }
    ""
  } catch { "  ERROR: " + $_.Exception.Message.Substring(0,[Math]::Min(60,$_.Exception.Message.Length)) }
}
"==== auth candidates ===="
Show-Schema '/api/v1/auth/register' 'post'
Show-Schema '/api/v1/auth/login'    'post'
Show-Schema '/api/v1/register'      'post'
Show-Schema '/api/v1/login'         'post'
"==== recharge / wallet ===="
Show-Schema '/api/v1/recharge'      'post'
Show-Schema '/api/v1/wallet'        'get'
"==== all auth/wallet paths ===="
try {
  $spec = (Invoke-WebRequest ($Base + '/openapi.json') -TimeoutSec 10).Content | ConvertFrom-Json
  $spec.paths.PSObject.Properties.Name | Where-Object { $_ -match 'auth|login|register|wallet|recharge' } |
    ForEach-Object { "    $_" }
} catch { "    openapi unreachable" }
