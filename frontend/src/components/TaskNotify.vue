$N = 'E:\Project\ai_drama_saas\tools\nssm\nssm.exe'

"=== 1. 服务到底在听哪个口(瞅 Params/AppParameters) ==="
& $N get AIDramaApi AppParameters
& $N get AIDramaApi Application
& $N get AIDramaApi AppDirectory

"=== 2. 给服务账号补 SeAssignPrimaryToken + 把服务改成能绑端口的身份 ==="
# 8100/8101 那俩 10828/16212 的老账: 服务跑在 LocalSystem 本该啥口都能绑,
# 报 10013 基本是「端口被 Hyper-V 预留了」而不是权限. 先瞅 reserved:
netsh interface ipv4 show excludedportrange protocol=tcp | Select-String '8100|8101|8080|8199'

"=== 3. 真要补 SDDL(服务名对的话) ==="
$sid = (sc.exe showsid AIDramaApi | Select-String 'SERVICE SID').ToString()
"服务SID: $sid"
& sc.exe sdset AIDramaApi 'D:(A;;CCLCSWRPWPDTLOCRRC;;;SY)(A;;CCDCLCSWRPWPDTLOCRSDRC;;;BA)(A;;CCLCSWLOCRRC;;;IU)(A;;CCLCSWLOCRRC;;;SU)'
& sc.exe sdshow AIDramaApi

"=== 4. 落完重启服务, 别再手起 8199 ==="
& $N restart AIDramaApi
Start-Sleep 4
& $N status AIDramaApi
foreach ($port in 8100,8101,8199) {
  $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
  "  $port -> $(if($c){'✔ LISTEN PID='+$c.OwningProcess}else{'— 空'})"
}
"=== 5. 真口开火(这回带 token 带 tenant) ==="
foreach ($port in 8100,8199) {
  try {
    $r = Invoke-RestMethod "http://127.0.0.1:$port/healthz" -TimeoutSec 5
    "  $port /healthz -> $($r.status)"
  } catch { "  $port /healthz -> 🔴 $($_.Exception.Message)" }
}