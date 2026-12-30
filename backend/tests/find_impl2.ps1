$ErrorActionPreference = 'Continue'
function Grep([string]$pat, [string]$label) {
  ""
  "  ---- $label ----"
  Get-ChildItem '.\\src' -Recurse -Filter '*.py' | Select-String -Pattern $pat |
    ForEach-Object { '  {0}:{1}  {2}' -f $_.Filename, $_.LineNumber, $_.Line.Trim() }
}
Grep 'CALLBACK_SECRET'                   'CALLBACK_SECRET refs'
Grep 'credit_recharge_order\('            'credit_recharge_order callers'
Grep 'with_for_update'                    'row locks'
""
"  ---- pay_callback full body (recharge_order.py 238-300) ----"
Get-Content '.\\src\\routers\\recharge_order.py' | Select-Object -Skip 237 -First 63 |
  ForEach-Object -Begin { $i = 237 } -Process { $i++; '{0,4}  {1}' -f $i, $_ }
