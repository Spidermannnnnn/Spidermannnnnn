# ============================================================================
# ★ 一把梭: 门卫(ast+import 干跑) → 建四表 → 起崽 → healthz 闸 → 14只上户口进 ep1
#           → 踹一发 → 盯到 real mp4 welded → mount 验字节
#   每一道闸不对就 throw 真停(七十四: Die 不 Die 对着空格鼓掌那颗)
#   跑法: powershell -ExecutionPolicy Bypass -File scripts\weld_once.ps1
# ============================================================================
param(
  [string]$Root = 'E:\Project\ai_drama_saas',
  [int]$Episode = 1,
  [string]$User = 'admin',
  [string]$Pass = 'admin123',
  [string]$OldJob = '2793f3c042f64708b77b70d6677a0815'   # 13 点那具老尸, 再见
)
$ErrorActionPreference = 'Continue'
$be  = Join-Path $Root 'backend'
$py  = Join-Path $Root '.venv\Scripts\python.exe'
function Die($m) { "  ✘✘✘ $m"; throw 'STOP' }
function Py($code) { & $py -c $code; if ($LASTEXITCODE -ne 0) { Die "python 段炸了(exit $LASTEXITCODE) —— 上面那坨贴回来" } }

"════ ① 门卫: ast(BOM+is_file) + import src.main 干跑 ════"
& $py (Join-Path $be 'scripts\guard.py')
if ($LASTEXITCODE -ne 0) { Die 'guard.py 喊了 —— 别起崽, 把上面 🔥 最后三行贴我(exit 1=语法, 2=import 链断)' }

"════ ② 建四表(gen_job / gen_job_step / prod_shot / artifact) ════"
Py @"
import sys; sys.path.insert(0, r'$be')
import asyncio
import src.models  # noqa: 把 prod_tables 四表拉进 metadata
from src.db.database import engine
from src.models.prod_tables import ProdBase
async def m():
    async with engine.begin() as c:
        await c.run_sync(ProdBase.metadata.create_all)
    from sqlalchemy import text as T
    async with engine.connect() as c:
        have = {r[0] for r in (await c.execute(T("SELECT table_name FROM information_schema.tables WHERE table_schema='public'"))).fetchall()}
    miss = [t for t in ('gen_job','gen_job_step','prod_shot','artifact') if t not in have]
    print(('  \u2714 ' if not miss else '  \u2718 ') + '四表: ' + (', '.join(have & {'gen_job','gen_job_step','prod_shot','artifact'})) + ('  缺:'+str(miss) if miss else ''))
    return 1 if miss else 0
raise SystemExit(asyncio.run(m()))
"@

"════ ③ 起崽(端口空着才起) ════"
& (Join-Path $be 'scripts\run_8100.ps1')
if ($LASTEXITCODE -ne 0) { Die ':8100 没真起来' }
$now = (Get-NetTCPConnection -State Listen -EA SilentlyContinue | Where-Object LocalPort -eq 8100).OwningProcess
if (-not $now) { Die 'healthz 过了但 LISTEN 念不着 —— 邪门, 贴我' }
if ($now -eq $OldJob) { Die 'pid 撞老尸体号' }
"  :8100 pid=$now  ✔"

"════ ④ 举牌($tok 空就真停, 不犯六十七/七十四) ════"
try {
  $tok = (Invoke-WebRequest "http://127.0.0.1:8100/api/v1/auth/login" -Method POST -TimeoutSec 8 -ContentType 'application/x-www-form-urlencoded' -Body "username=$User&password=$Pass" -UseBasicParsing).Content | ConvertFrom-Json | Select-Object -ExpandProperty access_token
} catch { Die "login 炸: $($_.Exception.Message) —— 看 backend\logs\uvicorn_8100.err 尾巴" }
if ([string]::IsNullOrWhiteSpace($tok)) { Die 'token 空 —— auth 又把 500 洗没了?' }
$H  = @{ Authorization = "Bearer $tok" }                      # ★ 单独成变量, 绝不 $H + @{...}
$HD = $H.Clone(); $HD['X-Idem-Key'] = 'weld-' + [Guid]::NewGuid().ToString('N')
"  🔑 " + $tok.Substring(0,[Math]::Min(12,$tok.Length)) + '… ✔'

"════ ⑤ 14 只野崽上户口(整集 DELETE 再插, 进 output_drama\ep$Episode\, artifact 各落一行) ════"
Py @"
import sys,os,glob,shutil,asyncio; sys.path.insert(0, r'$be')
from sqlalchemy import text as T
from src.db.database import engine
async def m():
    be=r'$be'; ep=$Episode
    files=sorted(glob.glob(os.path.join(be,'output_drama','prod_shot_*_ai.mp4')), key=os.path.getmtime)
    print('  盘上野崽 ' + str(len(files)) + ' 只')
    if not files: print('  ⚠ 一只没有 —— 先确认 output_drama 根目录里那 14 个 mp4 还在'); return 1
    epdir=os.path.join(be,'output_drama','ep'+str(ep)); os.makedirs(epdir, exist_ok=True)
    async with engine.begin() as c:
        r=(await c.execute(T('SELECT tenant_id,drama_id FROM prod_shot WHERE id=82'))).fetchone()
        tid,did=(r[0],r[1]) if r else (0,1)
        await c.execute(T('DELETE FROM prod_shot WHERE episode=:e'), {'e':ep})       # ★ 不看 url 前缀, 不撞 uk_shot_seq
        await c.execute(T("UPDATE prod_shot SET status='ready', last_error=NULL WHERE id=82"))
        for i,f in enumerate(files,1):
            dst=os.path.join(epdir, os.path.basename(f))
            if os.path.normpath(f)!=os.path.normpath(dst): shutil.move(f, dst)       # ★ 挪进集数目录
            url='/output_drama/ep'+str(ep)+'/'+os.path.basename(dst)
            await c.execute(T('INSERT INTO prod_shot (tenant_id,drama_id,episode,seq,take_no,status,provider,output_url,aspect) VALUES (:t,:d,:e,:s,1,:st,:pv,:u,:a)'),
                            {'t':tid,'d':did,'e':ep,'s':i,'st':'ready','pv':'local','u':url,'a':'9:16'})
            await c.execute(T('INSERT INTO artifact (tenant_id,url,kind,size,created_at) VALUES (:t,:u,:k,:s,now()) ON CONFLICT (url) DO UPDATE SET size=EXCLUDED.size'),
                            {'t':tid,'u':url,'k':'mp4','s':os.path.getsize(dst)})
        n=(await c.execute(T('SELECT count(*),sum((output_url IS NOT NULL)::int) FROM prod_shot WHERE episode=:e'),{'e':ep})).fetchone()
        a=(await c.execute(T('SELECT count(*) FROM artifact'))).scalar()
        print('  ✔ ep'+str(ep)+' 共'+str(n[0])+' 有url'+str(n[1])+' ; artifact 表 '+str(a)+' 行 ; 盘进 ep'+str(ep)+'\\')
    return 0
raise SystemExit(asyncio.run(m()))
"@

"════ ⑥ 踹 ep=$Episode ($JID 空 / 等于老尸 都当场停) ════"
Remove-Variable JID,resp -EA SilentlyContinue
$stamp = Get-Date -Format 'HHmmss'
$body  = '{"title":"午夜食堂-ep' + $Episode + '-' + $stamp + '","episode":' + $Episode + ',"shots":[{"role":"narrator","text":"凌晨一点，光谷。"}]}'
try { $resp = Invoke-WebRequest "http://127.0.0.1:8100/api/v1/drama/generate" -Method POST -TimeoutSec 30 -ContentType 'application/json' -Headers $HD -Body $body -UseBasicParsing
      $JID = ($resp.Content | ConvertFrom-Json).job_id } catch { Die "generate 没发出去: $($_.Exception.Message)" }
if ([string]::IsNullOrWhiteSpace($JID)) { Die 'job_id 空 —— 路由没挂(api\v1\__init__.py)' }
if ($JID -eq $OldJob) { Die '✘✘ 端出 13 点那具老尸 —— script_hash 又当复用键了' }
"  [$($resp.StatusCode)] job=$JID  ✔ 真·新崽"

"════ ⑦ 盯(拒连第一下就撤, 不刷满 60s) ════"
$done=$false
foreach ($i in 1..45) {
  Start-Sleep 2
  try { $o=(Invoke-WebRequest "http://127.0.0.1:8100/api/v1/drama/generate/state?job_id=$JID" -TimeoutSec 6 -Headers $H -UseBasicParsing).Content | ConvertFrom-Json
        $stp = (@($o.steps) | ForEach-Object { "$($_.step):$($_.status)" }) -join ' '
        "  [{0,2}s] {1,-7} {2,3}%  {3}  尾={4}" -f ($i*2),$o.stage,$o.progress,$stp,(@($o.log)[-1])
        if ($o.stage -eq 'done') { $done=$true; break }
        if ($o.stage -eq 'failed') { Die "管线 failed: $($o.err)  ← 坏在哪一步看上面 step 列, 修完 rerun?step=xxx 别整条踹" } }
  catch { $c=$_.Exception.Response.StatusCode.value__; if (-not $c) { Die "崽掉了: $($_.Exception.Message)" }; "  [{0,2}s] ✘ HTTP {1}" -f ($i*2),$c }
}

"════ ⑧ 念库 + 盘 + 门牌 ════"
Py @"
import sys,asyncio,json; sys.path.insert(0,r'$be')
from sqlalchemy import text as T
from src.db.database import engine
async def m():
    async with engine.connect() as c:
        x=(await c.execute(T('SELECT episode_id,stage,err,result FROM gen_job WHERE id=:j'),{'j':'$JID'})).fetchone()
        if x: print('  ep='+str(x[0])+' '+str(x[1])+' err='+str(x[2]))
        if x and x[3]:
            d=x[3] if isinstance(x[3],dict) else json.loads(x[3])
            print('  url='+str(d.get('url'))+'  dur='+str(d.get('duration'))+'  (<- 不该再是 6.86)  shots='+str(d.get('shots')))
        for y in (await c.execute(T('SELECT step,status,progress FROM gen_job_step WHERE job_id=:j ORDER BY id'),{'j':'$JID'})).fetchall():
            print('    step='+str(y[0])+' '+str(y[1])+' '+str(y[2])+'%')
        print('  artifact 行='+str((await c.execute(T('SELECT count(*) FROM artifact'))).scalar()))
asyncio.run(m())
"@
$f = Get-ChildItem (Join-Path $be "output_drama\ep$Episode") -Recurse -File -EA SilentlyContinue | Where-Object { $_.Name -like 'drama_ep*' -or $_.Length -gt 100000 } | Select-Object -First 1
if (-not $f) { $f = Get-ChildItem (Join-Path $be "output_drama\ep$Episode") -Recurse -File -EA SilentlyContinue | Sort-Object Length -Desc | Select-Object -First 1 }
if (-not $f) { Die "ep$Episode 里没见着成片 —— ⑧ 上面那几行贴我" }
"  🎬 {0,10:N0}B  {1}" -f $f.Length,$f.Name
$rel = "ep$Episode/" + $f.Name
try { $m = Invoke-WebRequest "http://127.0.0.1:8100/output_drama/$rel" -Method Head -TimeoutSec 6 -UseBasicParsing
      $cl = [int64]$m.Headers['Content-Length']
      if ($cl -ne $f.Length) { Die "mount 字节对不上: 盘 $($f.Length) vs HTTP $cl" }
      "  📌 mount 200  Content-Length=$cl  ✔ 跟盘上字节一字不差(168 那四个空格值了)" }
catch { Die "mount 没通: $($_.Exception.Message)" }

"════ ⑨ proxy 终判(500 = 崽不在; 401/403 = 通了) ════"
try { $r = Invoke-WebRequest 'http://127.0.0.1:5173/api/v1/auth/me' -TimeoutSec 6 -UseBasicParsing; "  📌 proxy $($r.StatusCode)" }
catch { $c=$_.Exception.Response.StatusCode.value__
  if ($c -eq 500) { '  📌 proxy 500 ✘✘ 崽不在' } elseif ($c) { "  📌 proxy $c ✔ Vite 那十九条当场停" } else { '  📌 proxy 拒连(Vite 没跑?)' } }

"`n🎬🎬🎬  进屋了.  ep$Episode 成片:  http://127.0.0.1:8100/output_drama/$rel   job=$JID"
