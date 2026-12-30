$ErrorActionPreference = 'Continue'
'  ---- recharge/pay_callback 的真实实现在哪 ----'
Select-String -Path '.\src\routers\*.py' -Pattern 'recharge/pay_callback|pay_callback' |
  ForEach-Object { '  {0}:{1}  {2}' -f $_.Filename, $_.LineNumber, $_.Line.Trim() }
''
'  ---- 那句"回调签名校验失败"的出处 ----'
Select-String -Path '.\src\*.py','.\src\**\*.py' -Pattern '回调签名校验失败' -Recurse -EA SilentlyContinue |
  ForEach-Object { '  {0}:{1}' -f $_.Path, $_.LineNumber }
''
'  ---- recharge 路由里的回调定义 ----'
Select-String -Path '.\src\routers\recharge*.py' -Pattern '@router|def .*callback|Header|sign|secret|credit_recharge_order' -EA SilentlyContinue |
  ForEach-Object { '  {0,4}  {1}' -f $_.LineNumber, $_.Line.Trim() }
''
'  ---- CALLBACK_SECRET 到底被谁引用 ----'
Select-String -Path '.\src' -Pattern 'CALLBACK_SECRET' -Recurse -EA SilentlyContinue |
  ForEach-Object { '  {0}:{1}  {2}' -f $_.Filename, $_.LineNumber, $_.Line.Trim() }
''
'  ---- 谁调用了 credit_recharge_order (真实入账口) ----'
Select-String -Path '.\src' -Pattern 'credit_recharge_order\(' -Recurse -EA SilentlyContinue |
  ForEach-Object { '  {0}:{1}  {2}' -f $_.Filename, $_.LineNumber, $_.Line.Trim() }
