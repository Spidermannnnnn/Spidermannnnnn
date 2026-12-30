# ===== p0_readsrc.ps1 :刀207 - STOP knocking.  READ the damn file. =====
$ErrorActionPreference = "Continue"
$REPO="E:\Project\ai_drama_saas"; $BE="$REPO\backend"; $LOGD="$REPO\logs"
$PY="$BE\.venv\Scripts\python.exe"; $enc=New-Object System.Text.UTF8Encoding($false)
$B="http://127.0.0.1:8100"; New-Item -ItemType Directory -Force $LOGD|Out-Null

"=== 0. login ==="
curl.exe -s -o "$LOGD\login.txt" -X POST "$B/api/v1/auth/login" -H "Content-Type: application/x-www-form-urlencoded" -d "username=admin&password=admin123"
$TK=([System.IO.File]::ReadAllText("$LOGD\login.txt",[System.Text.Encoding]::UTF8)|ConvertFrom-Json).access_token
$AH="Authorization: Bearer $TK"
"  tokenlen=$($TK.Length)"

""
"=== 1. READ drama_render.py OUT LOUD (every route + every .delay/.apply_async) ==="
$f = "$BE\src\routers\drama_render.py"
"  file: $f  ($([math]::Round((Get-Item $f).Length/1kb,1)) kb, $((Get-Content $f).Count) lines)"
"  ---- all decorators (the REAL doorplates) ----"
Select-String -Path $f -Pattern '@router\.(get|post|put|delete|patch)' -ErrorAction SilentlyContinue |
  ForEach-Object { "    L{0,-5} {1}" -f $_.LineNumber, $_.Line.Trim() }
"  ---- who pushes to the queue ----"
Select-String -Path $f -Pattern '\.delay\(|\.apply_async|send_task|add_job|enqueue|celery|task_id|background|create_task|asyncio' -ErrorAction SilentlyContinue |
  Select-Object -First 20 | ForEach-Object { "    L{0,-5} {1}" -f $_.LineNumber, $_.Line.Trim().Substring(0,[Math]::Min(120,$_.Line.Trim().Length)) }
"  ---- which ORM model / table ----"
Select-String -Path $f -Pattern 'from src\.models|import.*Model|db\.query|Session|\.add\(|\.commit\(' -ErrorAction SilentlyContinue |
  Select-Object -First 12 | ForEach-Object { "    L{0,-5} {1}" -f $_.LineNumber, $_.Line.Trim().Substring(0,[Math]::Min(120,$_.Line.Trim().Length)) }

""
"=== 2. the {id} handler body - why 任务不存在 ? ==="
$lines = Get-Content $f
$dec = Select-String -Path $f -Pattern '@router\.get\("/\{'  | Select-Object -First 1
if ($dec) {
  $s = [Math]::Max(0, $dec.LineNumber-2); $e = [Math]::Min($lines.Count-1, $dec.LineNumber+28)
  "  ---- L$($dec.LineNumber) .. L$e ----"
  for ($i=$s; $i -le $e; $i++) { "    {0,-5}| {1}" -f ($i+1), $lines[$i] }
}

""
"=== 3. grep the WHOLE src for where task_id 9311be8d would land ==="
Get-ChildItem "$BE\src" -Recurse -Filter *.py -ErrorAction SilentlyContinue |
  Where-Object { $_.FullName -notmatch '\\legacy\\' } |
  Select-String -Pattern '任务不存在' -ErrorAction SilentlyContinue |
  Select-Object -First 10 | ForEach-Object { "  !! $($_.Path.Replace($BE,'')):$($_.LineNumber)  $($_.Line.Trim())" }

""
"=== 4. hit EVERY drama-render doorplate with the uuid AND the int ==="
$uuid = "9311be8d8ed24c8ea605ef582eadfac2"
$doors = @('/api/v1/drama-render/35', "/api/v1/drama-render/$uuid", '/api/v1/drama-render/list',
           '/api/v1/drama-render/35/state', "/api/v1/drama-render/$uuid/state", '/api/v1/drama-admin/list')
foreach ($d in $doors) {
  curl.exe -s -o "$LOGD\door.txt" -w "  GET $d -> %{http_code}  " "$B$d" -H $AH
  $t=[System.IO.File]::ReadAllText("$LOGD\door.txt",[System.Text.Encoding]::UTF8)
  "  $($t.Substring(0,[Math]::Min(240,$t.Length)))"
}

""
# ---- 刀209: here-string 雷管整段切除, 改成调外部 .py ----
$py = "$BE\_probe207.py"
if (Test-Path $py) { & $PY $py 2>&1 | Select-Object -Last 40 } else { "  !! _probe207.py 不存在, 看下面第二行自己造" }
