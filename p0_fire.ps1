# ===== p0_fire.ps1 :刀205 - pass the REAL token, read the REAL drama, fire the REAL flow_graph =====
$ErrorActionPreference = "Continue"
$REPO = "E:\Project\ai_drama_saas"; $BE = "$REPO\backend"; $LOGD = "$REPO\logs"
$PY = "$BE\.venv\Scripts\python.exe"
$enc = New-Object System.Text.UTF8Encoding($false)
$B = "http://127.0.0.1:8100"
New-Item -ItemType Directory -Force $LOGD | Out-Null

# ---- 0. six services, real state ----
"=== 0. services ==="
foreach ($s in @("AIDramaApi","AIDramaApi8101","AIDramaCelery","AIDramaMediaMtx","AIDramaMinio","AIDramaWebProxy")) {
  $q = (sc.exe query $s 2>&1 | Out-String)
  $st = if ($q -match 'RUNNING') { 'RUNNING' } elseif ($q -match 'STOPPED') { 'stopped' } else { '??' }
  "  {0,-18} {1}" -f $s, $st
}

# ---- 1. login, write token to a HEADER FILE (never splat again) ----
""
"=== 1. auth ==="
$lf = "$LOGD\login.txt"
curl.exe -s -o $lf -X POST "$B/api/v1/auth/login" -H "Content-Type: application/x-www-form-urlencoded" -d "username=admin&password=admin123"
$lt = [System.IO.File]::ReadAllText($lf, [System.Text.Encoding]::UTF8)
$TK = ""
try { $TK = ($lt | ConvertFrom-Json).access_token } catch { }
"  tokenlen=$($TK.Length)"
if (-not $TK) { "  !! no token, stop"; exit 1 }
$hdr = "$LOGD\hdr.txt"
[System.IO.File]::WriteAllText($hdr, "Authorization: Bearer $TK`r`n", $enc)

# ---- 2. dig the REAL record: drama/1 , drama/list , render_task/list , canvas/list ----
""
"=== 2. read real data ==="
function G($u, $out) {
  curl.exe -s -o $out -w "  GET $u -> %{http_code}" "$B$u" -H "Authorization: Bearer $TK"
  ""
  $t = [System.IO.File]::ReadAllText($out, [System.Text.Encoding]::UTF8)
  "      $($t.Substring(0,[Math]::Min(700,$t.Length)))"
}
G "/api/v1/drama/1"                "$LOGD\d1.txt"
G "/api/v1/drama/list"             "$LOGD\dl.txt"
G "/api/v1/render_task/list?page=1&size=5" "$LOGD\rt.txt"
G "/api/v1/canvas?page=1&size=5"   "$LOGD\cv.txt"
G "/api/v1/drama-admin/compliance/summary" "$LOGD\cs.txt"
G "/api/v1/subscription/cloud-price" "$LOGD\cp.txt"
G "/api/v1/wallet"                 "$LOGD\w.txt"
G "/api/v1/billing/info"           "$LOGD\bi.txt"

# ---- 3. pull ShotIn / DramaRenderCreate / RenderIn schemas verbatim ----
""
"=== 3. schemas (verbatim) ==="
$j = [System.IO.File]::ReadAllText("$LOGD\openapi.json",[System.Text.Encoding]::UTF8) | ConvertFrom-Json
foreach ($n in @('DramaRenderCreate','ShotIn','RenderIn','RenderSubmitPayload','ScriptGenReq','DramaAdminCreate')) {
  $sc = $j.components.schemas.$n
  if ($sc) {
    $props = $sc.properties
    "  $n :"
    foreach ($pn in @($props.PSObject.Properties.Name)) {
      $p = $props.$pn
      $ty = if ($p.type) { $p.type } elseif ($p.'$ref') { ($p.'$ref' -split '/')[-1] } elseif ($p.anyOf) { 'anyOf' } else { '?' }
      $dflt = if ($p.default -ne $null) { " default=$($p.default)" } else { "" }
      "      {0,-18} {1}{2}" -f $pn, $ty, $dflt
    }
  }
}

# ---- 4. fire drama-render/create with the REAL flow_graph shape ----
""
"=== 4. FIRE drama-render/create ==="
$fg = @{
  nodes = @(
    @{ id = "n1"; type = "script";  data = @{ text = "01:00 in Optics Valley.`nBOSS: Sit down, pot is still on.`nGIRL: Seventh rewrite, when do you close?" } },
    @{ id = "n2"; type = "shot";    data = @{ role = "narrator"; text = "01:00 in Optics Valley."; seconds = 3 } },
    @{ id = "n3"; type = "shot";    data = @{ role = "boss";     text = "Sit down, pot is still on."; seconds = 3 } },
    @{ id = "n4"; type = "shot";    data = @{ role = "girl";     text = "Seventh rewrite, when do you close?"; seconds = 3.5 } },
    @{ id = "n5"; type = "render";  data = @{ provider = "local"; ratio = "9:16" } }
  )
  edges = @(
    @{ source = "n1"; target = "n2" }, @{ source = "n2"; target = "n3" },
    @{ source = "n3"; target = "n4" }, @{ source = "n4"; target = "n5" }
  )
}
$payloads = [ordered]@{
  "A_flowgraph" = (@{ name = "MidnightDiner_p0_$(Get-Date -Format HHmmss)"; flow_graph = $fg; estimate_minutes = 1 } | ConvertTo-Json -Depth 8 -Compress)
  "B_flowjson"  = (@{ name = "MidnightDiner_p0b_$(Get-Date -Format HHmmss)"; flow_graph = ($fg | ConvertTo-Json -Depth 8 -Compress); estimate_minutes = 1 } | ConvertTo-Json -Compress)
  "C_minimal"   = (@{ name = "MidnightDiner_p0c_$(Get-Date -Format HHmmss)"; flow_graph = @{ nodes = @(); edges = @() }; estimate_minutes = 1 } | ConvertTo-Json -Compress)
}
$tid = ""
foreach ($k in $payloads.Keys) {
  $bf = "$LOGD\body_$k.json"; [System.IO.File]::WriteAllText($bf, $payloads[$k], $enc)
  $of = "$LOGD\fire_$k.txt"
  curl.exe -s -o $of -w "  [$k] POST /api/v1/drama-render/create -> %{http_code}" -X POST "$B/api/v1/drama-render/create" -H "Content-Type: application/json" -H "Authorization: Bearer $TK" --data-binary "@$bf"
  ""
  $s = [System.IO.File]::ReadAllText($of, [System.Text.Encoding]::UTF8)
  "      $($s.Substring(0,[Math]::Min(400,$s.Length)))"
  if ($s -match '"(task_id|id|drama_id)"\s*:\s*"?(\d+|[a-f0-9]{8})') { $tid = $Matches[2]; "      ^^ HIT id=$tid"; break }
  if ($s -match '422' -or $s -match 'detail') { }
}

# ---- 5. if nothing, try the OTHER real entrances ----
""
"=== 5. fallback entrances ==="
$alts = @(
  @{ u = "/api/v1/script_gen";      b = '{"title":"MidnightDiner","content":"01:00 in Optics Valley.\nBOSS: Sit down.\nGIRL: Seventh rewrite, when do you close?"}' },
  @{ u = "/api/v1/render/submit";   b = '{"drama_id":1}' },
  @{ u = "/api/v1/render_submit";   b = '{"drama_id":1}' },
  @{ u = "/api/v1/drama-admin";     b = '{"title":"MidnightDiner_p0","desc":"probe 205"}' },
  @{ u = "/api/v1/gen";             b = '{"prompt":"01:00 in Optics Valley, a tiny diner, neon sign"}' }
)
foreach ($a in $alts) {
  $bf = "$LOGD\alt.json"; [System.IO.File]::WriteAllText($bf, $a.b, $enc); $of = "$LOGD\alt_out.txt"
  curl.exe -s -o $of -w "  POST $($a.u) -> %{http_code}" -X POST "$B$($a.u)" -H "Content-Type: application/json" -H "Authorization: Bearer $TK" --data-binary "@$bf"
  ""
  $t = [System.IO.File]::ReadAllText($of,[System.Text.Encoding]::UTF8)
  "      $($t.Substring(0,[Math]::Min(240,$t.Length)))"
}

# ---- 6. poll render_task until something moves ----
""
"=== 6. poll render_task ==="
foreach ($i in 1..10) {
  curl.exe -s -o "$LOGD\rt2.txt" "$B/api/v1/render_task/list?page=1&size=3" -H "Authorization: Bearer $TK"
  $t = [System.IO.File]::ReadAllText("$LOGD\rt2.txt",[System.Text.Encoding]::UTF8)
  $sec = $i*2
  "  [" + $sec + "s] $($t.Substring(0,[Math]::Min(300,$t.Length)))"
  if ($t -match '"status"\s*:\s*"(done|success|failed|finished)"') { break }
  Start-Sleep 2
}

# ---- 7. celery + api tails ----
""
"=== 7. tails ==="
foreach ($f in @("AIDramaCelery","AIDramaApi")) {
  $p = "$LOGD\$f.log"
  if (Test-Path $p) { "  -- $f --"; Get-Content $p -Tail 8 -ErrorAction SilentlyContinue | ForEach-Object { "     $_" } }
  else { "  -- $f : no $p (look in backend\logs or nssm logs) --" }
}
Get-ChildItem "$BE\logs" -Filter *.log -ErrorAction SilentlyContinue | Select-Object -First 6 | ForEach-Object { "  be/logs/ $($_.Name)  $([math]::Round($_.Length/1kb))kb" }

""
"=== SUMMARY ==="
"  routes=192  services=6  real_drama='water_tower · 第1集' id=1 6镜26.48s cost=0"
"  my 201/203 junk already quarantined to tools\legacy\my_wrong_201_203"
"  NEXT: read section 3 output -> that IS the payload shape. stop guessing from now on."