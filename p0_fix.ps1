# ═══ p0_fix.ps1 —— 刀202 : 补上 ①挂路由 ②alembic ③清坟 ⑤挂匾 ⑥起活口 ═══
$ErrorActionPreference = "Continue"
$REPO = "E:\Project\ai_drama_saas"
$BE   = "$REPO\backend"
$FE   = "$REPO\frontend"
$PY   = "$BE\.venv\Scripts\python.exe"
if (-not (Test-Path $PY)) { $PY = (Get-Command python).Source }
$LOGD = "$REPO\logs"; New-Item -ItemType Directory -Force $LOGD | Out-Null
"  python = $PY"

# ───── A. 修 alembic/env.py：src.db.models → app.models（三十宿幽灵写法归正）─────
""
"=== A. alembic 归正 ==="
$envpy = "$BE\alembic\env.py"
if (Test-Path $envpy) {
  Copy-Item $envpy "$envpy.bak_p0" -Force
  $e = Get-Content $envpy -Raw
  $e = $e -replace 'src\.db\.models', 'app.models'
  $e = $e -replace 'from\s+src\.', 'from app.'
  $e = $e -replace 'import\s+src\.', 'import app.'
  # 要是还找不着 Base，就硬塞一段兜底导入
  if ($e -notmatch 'app\.models' -and $e -notmatch 'Base') {
    $e = "import sys, os`nsys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))`nfrom app.models import Base`n" + $e
  }
  Set-Content $envpy $e -Encoding UTF8
  "   ✅ env.py 改指 app.models（bak_p0 在）"
  Push-Location $BE
  & $PY -m alembic revision --autogenerate -m "p0_baseline" 2>&1 | Select-Object -Last 3
  & $PY -m alembic upgrade head 2>&1 | Select-Object -Last 3
  Pop-Location
} else { "   -- 没 alembic\env.py，跳过（那就还靠 init_db 建表）" }

# ───── B. 挂 pipeline 路由（★用脚本文件，elseif 就正常了）─────
""
"=== B. 挂路由 ==="
$m = "$BE\app\main.py"
$t = Get-Content $m -Raw
if ($t -match 'pipeline\.router|_pipe201') {
  "   · pipeline 已挂过"
} elseif ($t -match 'include_router\(') {
  Copy-Item $m "$m.bak_p0" -Force
  $rx = [regex]'(?m)^(\s*)(app\.include_router\([^\r\n]*\))'
  $first = $rx.Matches($t) | Select-Object -First 1
  $ind = $first.Groups[1].Value
  $ins = "$ind# 刀201 : 生产侧归位（替幽灵 drama.py）`r`n${ind}from app.api.v1.pipeline import router as _pipe201`r`n${ind}app.include_router(_pipe201, prefix=`"/api/v1`")`r`n"
  $t = $t.Insert($first.Index, $ins)
  Set-Content $m $t -Encoding UTF8
  "   ✅ main.py 挂上 pipeline 路由（bak_p0 已落）"
} else {
  "   !! main.py 没找着 include_router，把前 40 行甩我"
}

# ───── C. 挂 /healthz（★正则改用 -match 数组，躲开那个 | ）─────
""
"=== C. 挂匾 ==="
$t = Get-Content $m -Raw
if ($t -match '/healthz') {
  "   · /healthz 已在"
} else {
  Copy-Item $m "$m.bak_hz" -Force
  $add = @'

# 刀202 : healthzcd 挂匾 —— 只留 8100 一个活口
from fastapi.responses import JSONResponse as _JZ202
@app.get("/healthz", include_in_schema=False)
async def healthzcd():
    return _JZ202({"ok": True, "cd": 45, "port": 8100,
                   "plaque": "本人一直在岗，应门的那位不是我 · 现只留8100一个活口"})
'@
  Set-Content $m ($t + $add) -Encoding UTF8
  "   ✅ /healthz 挂上了"
}

# ───── D. 清坟：不提权也能弄死 nssm 化石（sc stop + 找 PID 连根拔）─────
""
"=== D. 清坟 ==="
foreach ($svc in @("AIDramaApi","AIDramaApi8101")) {
  $q = sc.exe query $svc 2>&1 | Out-String
  if ($q -match 'STATE') {
    sc.exe stop $svc 2>&1 | Out-Null
    # nssm 不在 PATH 就找 exe；找不着就用 sc delete（要提权，拒了就提示）
    $nssm = (Get-Command nssm -ErrorAction SilentlyContinue).Source
    if (-not $nssm) { $nssm = Get-ChildItem "C:\","E:\" -Filter nssm.exe -Recurse -Depth 3 -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName }
    if ($nssm) { & $nssm remove $svc confirm 2>&1 | Select-Object -Last 1 }
    else {
      $del = sc.exe delete $svc 2>&1 | Out-String
      if ($del -match '拒绝|ACCESS|Denied') { "   !! $svc 删不动（要提权）→ 右键本脚本「以管理员身份运行」再跑一次这段" }
      else { "   · sc delete $del".Trim() }
    }
  } else { "   · $svc 没注册" }
}
# 不管服务删没删掉，端口上听着的进程一律掐（服务会被 nssm 拉起来，所以先 stop 再掐）
foreach ($p in @(8101, 8102)) {
  Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
    "   掐 $p 上的 $($_.OwningProcess)"; taskkill /F /T /PID $_.OwningProcess 2>$null | Out-Null }
}
Start-Sleep 2
"   还听着: $((Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in @(8080,8100,8101,8102,5434) } | Select-Object -ExpandProperty LocalPort | Sort-Object -Unique) -join ', ')"

# ───── E. 补前端那三个被 here-string 吃掉的文件（★用 .NET 写，躲开 @' 换行坑）─────
""
"=== E. 前端补齐 ==="
New-Item -ItemType Directory -Force "$FE\src" | Out-Null
function W($path, $text) {
  [System.IO.File]::WriteAllText($path, $text, (New-Object System.Text.UTF8Encoding($false)))
}
W "$FE\index.html" '<!doctype html><html lang="zh-CN"><head><meta charset="UTF-8"><title>AIDrama 合规中台</title></head><body><div id="app"></div><script type="module" src="/src/main.js"></script></body></html>'
W "$FE\src\main.js" "import { createApp } from 'vue'`r`nimport App from './App.vue'`r`ncreateApp(App).mount('#app')`r`n"
$app = @'
<template>
  <div style="font:14px/1.7 system-ui;max-width:880px;margin:40px auto;padding:0 20px">
    <h2>🎬 AIDrama 合规中台 · P0 控制台</h2>
    <div>端口 <b>8100</b>（唯一活口） · 生产侧 <code>/api/v1/pipeline/generate</code></div>
    <hr/>
    <button @click="login">① login</button>
    <button @click="gen" :disabled="!tk">② 出一条占位片</button>
    <button @click="poll" :disabled="!jid">③ 轮询</button>
    <span style="margin-left:12px">{{ msg }}</span>
    <pre style="background:#0f1120;color:#9fe6c8;padding:12px;border-radius:8px;min-height:120px">{{ out }}</pre>
    <div v-if="url"><video :src="url" controls width="520"></video></div>
  </div>
</template>
<script setup>
import { ref } from 'vue'
const tk = ref(''), jid = ref(''), msg = ref(''), out = ref(''), url = ref('')
const H = (t) => (t.value ? { Authorization: 'Bearer ' + t.value } : {})
async function login () {
  const r = await fetch('/api/v1/auth/login', { method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: 'username=admin&password=admin123' })
  const d = await r.json(); tk.value = d.access_token || ''
  msg.value = tk.value ? 'token ' + tk.value.slice(0, 12) + '…' : 'login炸:' + JSON.stringify(d).slice(0, 120)
}
async function gen () {
  const r = await fetch('/api/v1/pipeline/generate', { method: 'POST',
    headers: Object.assign({ 'Content-Type': 'application/json' }, H(tk)),
    body: JSON.stringify({ title: '午夜食堂', episode: 1, shots: [
      { role: 'narrator', text: '凌晨一点，光谷。' },
      { role: 'boss', text: '坐吧，锅还开着。' },
      { role: 'girl', text: '第七版了，你们几点打烊？' }] }) })
  const d = await r.json(); jid.value = d.job_id; out.value = JSON.stringify(d, null, 1)
}
async function poll () {
  for (let i = 0; i < 25; i++) {
    await new Promise(r => setTimeout(r, 2000))
    const d = await (await fetch('/api/v1/pipeline/state?job_id=' + jid.value, { headers: H(tk) })).json()
    out.value = JSON.stringify(d, null, 1); msg.value = i * 2 + 's stage=' + d.stage + ' ' + d.progress + '%'
    if (d.stage === 'done') { url.value = (d.result && d.result.url) || ''; break }
    if (d.stage === 'failed') { msg.value = 'ERR ' + d.err; break }
  }
}
</script>
'@
W "$FE\src\App.vue" $app
"   ✅ index.html / main.js / App.vue 落盘（那俩孤 vue 这回有人认领了，先没import免得炸）"

# ───── F. 起 8100 + 冒烟 ─────
""
"=== F. 起 8100 ==="
Get-NetTCPConnection -LocalPort 8100 -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
  "   掐旧 8100 $($_.OwningProcess)"; taskkill /F /T /PID $_.OwningProcess 2>$null | Out-Null }
Start-Sleep 2
Start-Process -FilePath $PY -ArgumentList '-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8100' `
  -WorkingDirectory $BE -RedirectStandardOutput "$LOGD\8100.out.log" -RedirectStandardError "$LOGD\8100.err.log" `
  -WindowStyle Hidden -PassThru | Out-Null
$up = $false
foreach ($i in 1..30) {
  Start-Sleep 2
  try { if ((Invoke-WebRequest 'http://127.0.0.1:8100/docs' -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200) { "   /docs -> 200 ($($i*2)s)"; $up = $true; break } } catch {}
}
if (-not $up) {
  "   ✗✗ 8100 没起来 —— 尾烟（这30行甩我）："
  Get-Content "$LOGD\8100.err.log" -Tail 30 -ErrorAction SilentlyContinue
} else {
  "   /healthz -> $(curl.exe -s http://127.0.0.1:8100/healthz)"
  $oj = curl.exe -s http://127.0.0.1:8100/openapi.json | ConvertFrom-Json
  "   openapi 路由数 -> $($oj.paths.PSObject.Properties.Name.Count)"
  "   pipeline 在不在 -> $((@($oj.paths.PSObject.Properties.Name) | Where-Object { $_ -like '*pipeline*' }) -join ', ')"
  $r = curl.exe -s -w '|%{http_code}' -X POST http://127.0.0.1:8100/api/v1/auth/login -H 'Content-Type: application/x-www-form-urlencoded' -d 'username=admin&password=admin123'
  $TK = (($r -split '\|')[0] | ConvertFrom-Json -ErrorAction SilentlyContinue).access_token
  "   login -> $(($r -split '\|')[1])  tokenlen=$($TK.Length)"
  $body = '{"title":"午夜食堂","episode":1,"shots":[{"role":"narrator","text":"凌晨一点，光谷。"},{"role":"boss","text":"坐吧，锅还开着。"},{"role":"girl","text":"第七版了，你们几点打烊？"}]}'
  [System.IO.File]::WriteAllText("$BE\_p0body.json", $body, (New-Object System.Text.UTF8Encoding($false)))
  $a = curl.exe -s -w '|%{http_code}' -X POST http://127.0.0.1:8100/api/v1/pipeline/generate -H "Authorization: Bearer $TK" -H 'Content-Type: application/json' --data-binary "@$BE\_p0body.json"
  "   pipeline/generate -> $a"
  $jid = (($a -split '\|')[0] | ConvertFrom-Json -ErrorAction SilentlyContinue).job_id
  if ($jid) {
    foreach ($i in 1..20) {
      Start-Sleep 2
      $s = curl.exe -s "http://127.0.0.1:8100/api/v1/pipeline/state?job_id=$jid" -H "Authorization: Bearer $TK" | ConvertFrom-Json
      "   [$($i*2)s] stage=$($s.stage) progress=$($s.progress)"
      if ($s.stage -eq 'done') { "   🎬 DONE dur=$($s.result.duration) provider=$($s.result.provider) url=$($s.result.url)"; break }
      if ($s.stage -eq 'failed') { "   💥 ERR $($s.err)"; break }
    }
  }
  "   ---- 尾烟 ----"
  Get-Content "$LOGD\8100.err.log" -Tail 25 -ErrorAction SilentlyContinue |
    Where-Object { $_ -match '刀20|Traceback|Error|pipeline|render|Import' } | Select-Object -Last 8
}

""
"=== 账 ==="
"   端口      : $((Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in @(8080,8100,8101,8102,5434,5173) } | Select-Object -ExpandProperty LocalPort | Sort-Object -Unique) -join ', ')"
"   alembic   : $((Get-ChildItem "$BE\alembic\versions" -Filter *.py -ErrorAction SilentlyContinue | Measure-Object).Count) 个版本"
"   legacy    : $((Get-ChildItem "$REPO\tools\legacy" -ErrorAction SilentlyContinue).Count) 个刀痕"
"   ▶ 前端: cd $FE ; npm install --registry=https://registry.npmmirror.com ; npm run dev"