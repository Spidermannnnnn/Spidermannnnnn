# ===== p0_truth.ps1 :刀204 - STOP guessing.  map the REAL repo, then fire the REAL route =====
$ErrorActionPreference = "Continue"
$REPO = "E:\Project\ai_drama_saas"
$BE   = "$REPO\backend"
$PY   = "$BE\.venv\Scripts\python.exe"
$LOGD = "$REPO\logs"; New-Item -ItemType Directory -Force $LOGD | Out-Null
$enc  = New-Object System.Text.UTF8Encoding($false)
$B    = "http://127.0.0.1:8100"
function J($t) { if ($t) { @("Authorization: Bearer $t") } else { @() } }

# ---------- 0. WHICH PROCESS IS REALLY ON 8100 (the nssm fossil?) ----------
"=== 0. who owns 8100 / 8101 ==="
foreach ($p in @(8100, 8101)) {
  $c = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($c) {
    $pr = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
    $cl = (Get-CimInstance Win32_Process -Filter "ProcessId=$($c.OwningProcess)" -ErrorAction SilentlyContinue).CommandLine
    "  $p pid=$($c.OwningProcess) name=$($pr.ProcessName) start=$($pr.StartTime)"
    "      cmd=$cl"
  } else { "  $p -- nothing" }
}
"  services: $((sc.exe query state= all 2>&1 | Out-String) -split "`r`n" | Where-Object { $_ -match 'SERVICE_NAME.*(AIDrama|drama)' } | ForEach-Object { $_.Trim() }) -join ' | ')"

# ---------- 1. MAP the real package tree (no more guessing) ----------
""
"=== 1. real tree ==="
Get-ChildItem "$BE" -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name | ForEach-Object { "  BE/  $_" }
Get-ChildItem "$BE\src" -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name | ForEach-Object { "  src/  $_" }
"  -- src/routers --"
Get-ChildItem "$BE\src\routers" -Filter *.py -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name | ForEach-Object { "      $_" }
"  -- auth real location --"
Get-ChildItem "$BE" -Recurse -Filter "auth*.py" -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '\\legacy\\' } | Select-Object -First 5 | ForEach-Object { "      $($_.FullName.Replace($REPO,''))" }
"  -- models real location --"
Get-ChildItem "$BE" -Recurse -Filter "models*.py" -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '\\legacy\\' } | Select-Object -First 5 | ForEach-Object { "      $($_.FullName.Replace($REPO,''))" }
"  -- drama router (the 'ghost') --"
Get-ChildItem "$BE" -Recurse -Filter "drama*.py" -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch '\\legacy\\' } | Select-Object -First 8 | ForEach-Object { "      $($_.FullName.Replace($REPO,''))  $((Get-Item $_).Length) bytes" }

# ---------- 2. pull the REAL schemas off the live openapi (no source reading needed) ----------
""
"=== 2. real schemas from openapi ==="
$oj = "$LOGD\openapi.json"
curl.exe -s -o $oj "$B/openapi.json"
$j = [System.IO.File]::ReadAllText($oj,[System.Text.Encoding]::UTF8) | ConvertFrom-Json
$paths = @($j.paths.PSObject.Properties.Name)
foreach ($k in @('drama-render/create','drama-admin','drama/{drama_id}/state','render_task/list','drama/list')) {
  $hit = @($paths | Where-Object { $_ -like "*$k*" })
  "  *$k* -> $($hit -join ', ')"
}
"  -- drama-render/create requestBody --"
$dr = @($paths | Where-Object { $_ -like '*drama-render/create*' }) | Select-Object -First 1
if ($dr) {
  $op = $j.paths.$dr.post
  $rb = $op.requestBody.content
  foreach ($ct in $rb.PSObject.Properties.Name) {
    "    content-type: $ct"
    $ref = $rb.$ct.schema.'$ref'
    "    schema ref : $ref"
    if ($ref) {
      $nm = ($ref -split '/')[-1]
      $props = $j.components.schemas.$nm.properties
      if ($props) { "    FIELDS: $((@($props.PSObject.Properties.Name)) -join ', ')" }
    }
  }
}
"  -- all component schema names (grep drama/render/shot) --"
"    $((@($j.components.schemas.PSObject.Properties.Name) | Where-Object { $_ -match 'drama|render|shot|script|Render|Drama' }) -join ', ')"

# ---------- 3. login (real) ----------
""
"=== 3. auth ==="
$lf = "$LOGD\login.txt"
curl.exe -s -o $lf -w '  login http=%{http_code}' -X POST "$B/api/v1/auth/login" -H 'Content-Type: application/x-www-form-urlencoded' -d 'username=admin&password=admin123'
""
$TK = ""
try { $TK = ([System.IO.File]::ReadAllText($lf,[System.Text.Encoding]::UTF8) | ConvertFrom-Json).access_token } catch { }
"  token len = $($TK.Length)"
$H = @("Content-Type: application/json") + (J $TK)

# ---------- 4. fire the REAL route (drama-render/create), not my fake /pipeline ----------
""
"=== 4. fire REAL render route ==="
$tryBodies = @(
  '{"title":"MidnightDiner","episode":1,"script":[{"role":"narrator","text":"01:00 in Optics Valley."},{"role":"boss","text":"Sit down, pot is still on."},{"role":"girl","text":"Seventh rewrite, when do you close?"}]}',
  '{"title":"MidnightDiner","episode":1,"shots":[{"role":"narrator","text":"01:00 in Optics Valley."},{"role":"boss","text":"Sit down, pot is still on."},{"role":"girl","text":"Seventh rewrite, when do you close?"}]}',
  '{"title":"MidnightDiner","content":"01:00 in Optics Valley.\nBoss: Sit down.\nGirl: Seventh rewrite, when do you close?"}'
)
$target = @($paths | Where-Object { $_ -like '*drama-render/create*' }) | Select-Object -First 1
if (-not $target) { $target = "/api/v1/drama-render/create" }
$i = 0
foreach ($bd in $tryBodies) {
  $i++
  $bf = "$BE\_body$i.json"; [System.IO.File]::WriteAllText($bf, $bd, $enc)
  $of = "$LOGD\render_$i.txt"
  curl.exe -s -o $of -w "  try#$i POST $target http=%{http_code}" -X POST "$B$target" @H --data-binary "@$bf"
  ""
  $s = [System.IO.File]::ReadAllText($of,[System.Text.Encoding]::UTF8)
  "      -> $($s.Substring(0,[Math]::Min(260,$s.Length)))"
  if ($s -match 'task_id|job_id|"id"') { "      ^^ HIT. remember body#$i"; break }
}

# ---------- 5. list whatever got created + render_task queue ----------
""
"=== 5. lists ==="
foreach ($u in @('/api/v1/drama-render/list','/api/v1/render_task/list?size=5','/api/v1/drama/list','/api/v1/healthz/capacity','/healthz/capacity')) {
  $of = "$LOGD\lst.txt"
  curl.exe -s -o $of -w "  GET $u -> %{http_code}  " "$B$u" @H
  $t = [System.IO.File]::ReadAllText($of,[System.Text.Encoding]::UTF8)
  "  $($t.Substring(0,[Math]::Min(200,$t.Length)))"
}

# ---------- 6. nuke my two wrong files so they stop confusing the import graph ----------
""
"=== 6. quarantine my mistakes ==="
New-Item -ItemType Directory -Force "$REPO\tools\legacy\my_wrong_201_203" | Out-Null
foreach ($f in @("$BE\app\api\v1\pipeline.py", "$BE\app\pipeline\render.py", "$BE\app\pipeline\visual.py", "$BE\app\pipeline\sink.py", "$BE\app\pipeline\__init__.py", "$BE\app\pipeline\_gen_worker_legacy.py")) {
  if (Test-Path $f) { Move-Item $f "$REPO\tools\legacy\my_wrong_201_203\" -Force -ErrorAction SilentlyContinue; "  moved $($f.Replace($REPO,''))" }
}
if (Test-Path "$BE\app\main.py.bak_p0") {
  Copy-Item "$BE\app\main.py.bak_p0" "$BE\app\main.py" -Force   # ★ roll back my inserted include_router
  "  ★ main.py ROLLED BACK to bak_p0 (my 刀201 insert removed) -- restart 8100 to pick up"
}
if (Test-Path "$BE\alembic\env.py.bak_p0b") { Copy-Item "$BE\alembic\env.py.bak_p0b" "$BE\alembic\env.py" -Force; "  alembic/env.py rolled back to bak_p0b (pre-my-regex)" }

""
"=== SUMMARY ==="
"  ports : $((Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in @(8080,8100,8101,8102,5434,5173) } | Select-Object -ExpandProperty LocalPort | Sort-Object -Unique) -join ', ')"
"  routes: $($paths.Count)   (openapi -> $oj)"
"  LESSON: drama.py was NEVER a ghost. 192 routes were live the whole time."