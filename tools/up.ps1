# up.ps1 - one-click start + 3 blind spots of start_all (2026-12-21)
#
#   vs start_all.ps1:
#     start_all = bring services up
#     this      = start_all + 3 more checks:
#        (1) code freshness   (edit main.py w/o restart -> 404 but ALL GREEN)
#        (2) scheduler deep   (probe only proves process alive, not reaping)
#        (3) scheduler self-heal (lease missing/zombie -> clear lease + restart API)
#
#   Usage:
#     .\up.ps1                  start + verify
#     .\up.ps1 -Check           read-only health check (safe anytime)
#     .\up.ps1 -ForceRestart    restart 8100/8101 (after editing code)
#     .\up.ps1 -Json            machine-readable output
#
#   Exit code: 0=all good  1=WARN  2=FAIL
#
#   [encoding] ASCII-only on purpose. Windows PowerShell 5.1 reads BOM-less
#   .ps1 as GBK, and multibyte glyphs (star/check/cross) eat quotes -> parse
#   error cascade. Keep this file pure ASCII.
#
[CmdletBinding()]
param(
    [switch]$Check,
    [switch]$ForceRestart,
    [switch]$Json,
    [int]$ApiPort = 8100,
    [int]$WorkerPort = 8101
)
$ErrorActionPreference = 'Continue'
$root = 'E:\Project\ai_drama_saas'
$be   = "$root\backend"
$log  = "$root\logs"
$N    = "$root\tools\nssm\nssm.exe"
$py   = "$be\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "$root\.venv\Scripts\python.exe" }
New-Item -ItemType Directory -Force -Path $log | Out-Null
$env:PYTHONIOENCODING = 'utf-8'
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$script:FAIL = @()
$script:WARN = @()
$script:OK   = @()
function Say($s) { if (-not $Json) { Write-Output $s } }
function Add-Fail($k,$m){ $script:FAIL+="$k : $m"; Say "    [FAIL] $k - $m" }
function Add-Warn($k,$m){ $script:WARN+="$k : $m"; Say "    [WARN] $k - $m" }
function Add-Ok($k,$m)  { $script:OK  +="$k : $m"; Say "    [OK]   $k - $m" }
function Test-Listen($p){ [bool](Get-NetTCPConnection -LocalPort $p -State Listen -EA SilentlyContinue) }
function Http($u){ & curl.exe -s -o NUL -w '%{http_code}' --max-time 5 $u }
function HttpBody($u){ & curl.exe -s --max-time 8 $u }

# ---- locate the real "start all" script ----------------------------------
#  start_all.ps1 is gone from repo (only attic copies + logs remain).
#  The live one is tools\Restart-AIDrama.ps1 (174-round hardened).
function Find-StartAll {
    $cand = @("$root\tools\start_all.ps1","$root\start_all.ps1",
              "$root\scripts\start_all.ps1","$be\start_all.ps1")
    foreach($c in $cand){ if(Test-Path $c){ return $c } }
    $rd = "$root\tools\Restart-AIDrama.ps1"
    if(Test-Path $rd){ return $rd }
    Get-ChildItem "$root\attic" -Recurse -Filter 'start_all*.ps1' -EA SilentlyContinue |
        select -First 1 -ExpandProperty FullName
}

# ---- (1) code freshness ---------------------------------------------------
function Test-CodeFreshness {
    Say ''
    Say '==== (0) code freshness (blind spot of start_all) ===='
    $main="$be\src\main.py"; $probe="$be\src\core\sched_probe.py"
    if(-not (Test-Path $main)){ Add-Fail 'main.py' 'not found'; return }
    $mt=(Get-Item $main).LastWriteTime
    $pt= if(Test-Path $probe){(Get-Item $probe).LastWriteTime}else{$null}
    Say ("    main.py  modified : {0}" -f $mt)
    if($pt){ Say ("    probe    modified : {0}" -f $pt) } else { Add-Warn 'sched_probe.py' 'missing, endpoint will 500' }
    $he=(Select-String -Path $main -Pattern 'healthz/scheduler' -EA SilentlyContinue|measure).Count -gt 0
    Say ("    main.py has endpoint : {0}" -f $he)
    $c=Get-NetTCPConnection -LocalPort $ApiPort -State Listen -EA SilentlyContinue|select -First 1
    if($c){
        $pr=Get-Process -Id $c.OwningProcess -EA SilentlyContinue
        if($pr -and $pr.StartTime){
            Say ("    API pid={0} started {1}" -f $pr.Id,$pr.StartTime)
            if($mt -gt $pr.StartTime){ Add-Warn 'code-age' 'main.py newer than process -> run -ForceRestart' }
            else { Add-Ok 'code-age' 'process runs latest code' }
        }
    }
    if(Test-Path $py){
        & $py -c "import ast;ast.parse(open(r'$main',encoding='utf-8').read())" 2>&1|Out-Null
        if($LASTEXITCODE -eq 0){Add-Ok 'syntax' 'main.py OK'}else{Add-Fail 'syntax' 'main.py syntax error'}
        if($pt){
            & $py -c "import ast;ast.parse(open(r'$probe',encoding='utf-8').read())" 2>&1|Out-Null
            if($LASTEXITCODE -eq 0){Add-Ok 'syntax' 'sched_probe.py OK'}else{Add-Fail 'syntax' 'sched_probe.py syntax error'}
        }
    } else { Add-Warn 'venv' "python not found: $py" }
}

# ---- (a) bring stack up ---------------------------------------------------
function Start-Stack {
    if($Check){ Say ''; Say '==== (1) skipped (-Check read-only) ===='; return }
    Say ''; Say '==== (1) bring services up ===='
    $sa = Find-StartAll
    if($sa){
        Say "    -> calling $sa"
        & powershell -ExecutionPolicy Bypass -File $sa 2>&1 | select -First 40 | % { Say "      $_" }
    } else {
        Say '    . no start_all found, minimal flow'
        foreach($pp in 5434,6379,9000){ if(-not (Test-Listen $pp)){ Say "      :$pp not listening" } }
        if(-not (Test-Listen $ApiPort)){
            Say "    -> bare start API :$ApiPort"
            $ap="-m uvicorn src.main:app --host 127.0.0.1 --port $ApiPort --env-file $be\.env"
            Start-Process $py -ArgumentList ($ap -split '\s+') -WorkingDirectory $be -WindowStyle Hidden `
                -RedirectStandardOutput "$log\up_8100.out" -RedirectStandardError "$log\up_8100.err"
            foreach($i in 1..12){ Start-Sleep 2; if(Test-Listen $ApiPort){ Say "      up :$ApiPort"; break } }
        }
    }
    if($ForceRestart){
        Say '    -> -ForceRestart'
        foreach($sv in 'AIDramaApi','AIDramaApi8101'){ & $N restart $sv 2>&1|Out-Null; Say "      restart $sv" }
        Start-Sleep 12
    }
}

# ---- (2) endpoints --------------------------------------------------------
function Test-Endpoints {
    Say ''; Say '==== (2) endpoint check ===='
    $m=[ordered]@{
        "/healthz"             ="http://127.0.0.1:$ApiPort/healthz"
        "/healthz/ready"       ="http://127.0.0.1:$ApiPort/healthz/ready"
        "/healthz/capacity"    ="http://127.0.0.1:$ApiPort/healthz/capacity"
        "/healthz/scheduler *" ="http://127.0.0.1:$ApiPort/healthz/scheduler"
        "8101 /healthz"        ="http://127.0.0.1:$WorkerPort/healthz"
        "8101 scheduler *"     ="http://127.0.0.1:$WorkerPort/healthz/scheduler"
        "MinIO live"           ="http://127.0.0.1:9000/minio/health/live"
    }
    foreach($k in $m.Keys){
        $c=Http $m[$k]
        if($c -eq '200'){Add-Ok $k '200'}
        elseif($c -eq '503'){Add-Fail $k '503 dependency down'}
        elseif($c -eq '404'){ if($k -match 'scheduler'){Add-Fail $k '404 stale code, need -ForceRestart'}else{Add-Warn $k '404'} }
        elseif($c -eq '000'){Add-Warn $k 'not up'}
        else{Add-Warn $k "code=$c"}
    }
}

# ---- (3) scheduler deep check (TTL waveform) ------------------------------
#  temp process imports a FRESH scheduler -> tick_count/is_leader are useless.
#  Only Redis-side data (leader/TTL/hbTTL) + HTTP endpoint are trustworthy.
function Test-SchedulerDeep {
    Say ''; Say '==== (3) scheduler deep (TTL waveform) ===='
    $code=@'
import asyncio,sys,json
sys.path.insert(0, r"BE")
async def m():
    from src.core.task_scheduler import LEADER_KEY,HB_KEY
    from src.core.redis_client import get_redis
    r=get_redis(); out={}
    try:
        out["leader"]=await r.get(LEADER_KEY)
        out["lease_ttl"]=await r.ttl(LEADER_KEY)
        out["hb_ttl"]=await r.ttl(HB_KEY)
    except Exception as e:
        out["redis_error"]=f"{type(e).__name__}: {e}"
    seq=[]
    try:
        for i in range(7):
            t=await r.ttl(LEADER_KEY); seq.append(t); await asyncio.sleep(5)
        out["seq"]=seq
        out["ttl_rose"]=sum(1 for i in range(1,len(seq))
                            if isinstance(seq[i],int) and isinstance(seq[i-1],int) and seq[i]>seq[i-1])
    except Exception:
        out["ttl_rose"]=None
    print("JSON_START"+json.dumps(out,ensure_ascii=False)+"JSON_END")
asyncio.run(m())
'@
    $code=$code.Replace('r"BE"',"r'$be'")
    $tmp="$log\_up_probe.py"; Set-Content -Path $tmp -Value $code -Encoding UTF8
    $raw=& $py $tmp 2>&1|Out-String; Remove-Item $tmp -EA SilentlyContinue
    $j=$null
    if($raw -match 'JSON_START(.+?)JSON_END'){ try{ $j=$matches[1]|ConvertFrom-Json }catch{} }
    if(-not $j){ Add-Warn 'scheduler' "no JSON from probe: $($raw.Substring(0,[Math]::Min(120,$raw.Length)))"; return }

    Say ("    leader  = {0}  (leaseTTL={1} hbTTL={2})" -f $j.leader,$j.lease_ttl,$j.hb_ttl)
    if($j.seq){ Say ("    TTL seq = {0}" -f ($j.seq -join ' -> ')) }
    Say ("    TTL rose= {0} times (35s window, tick=15s)" -f $j.ttl_rose)

    if($j.redis_error){ Add-Fail 'scheduler' "redis down: $($j.redis_error)" }
    elseif($null -eq $j.leader -or "$($j.lease_ttl)" -eq '-2'){ Add-Fail 'scheduler' 'lease has no owner = truly down' }
    elseif($j.hb_ttl -le 0){ Add-Fail 'scheduler' "heartbeat gone (zombie lease) hbTTL=$($j.hb_ttl)" }
    elseif($j.ttl_rose -ge 1){ Add-Ok 'scheduler' "healthy: leader=$($j.leader) TTL rose $($j.ttl_rose)x" }
    else { Add-Warn 'scheduler' 'no TTL rise in 35s, recheck with 55s window' }

    Say ''
    Say '    -- per-instance view (from HTTP, not temp process) --'
    foreach($pp in @($ApiPort,$WorkerPort)){
        $b=HttpBody "http://127.0.0.1:$pp/healthz/scheduler"
        $li='?'; $tr='?'; $ta='?'
        if($b -match '"local_is_leader"\s*:\s*(\w+)'){ $li=$matches[1] }
        if($b -match '"task_running"\s*:\s*(\w+)'){ $tr=$matches[1] }
        if($b -match '"last_tick_ago"\s*:\s*([0-9.]+)'){ $ta=$matches[1] }
        Say ("      :{0}  local_is_leader={1} task_running={2} last_tick_ago={3}" -f $pp,$li,$tr,$ta)
    }
    Say '      (follower task_running=true is normal: coroutine runs but lost election)'
}

# ---- (4) self-heal (scheduler only) ---------------------------------------
function Invoke-Heal {
    if($Check){ Say ''; Say '==== (4) skipped (-Check read-only) ===='; return }
    Say ''; Say '==== (4) self-heal ===='
    $sf=$script:FAIL|?{ $_ -match '^scheduler' }
    if(-not $sf){ Say '    . nothing to heal'; return }
    Say "    -> hit: $($sf -join '; ')"
    $code=@'
import asyncio,sys
sys.path.insert(0, r"BE")
async def m():
    from src.core.task_scheduler import LEADER_KEY,HB_KEY
    from src.core.redis_client import get_redis
    r=get_redis(); l=await r.get(LEADER_KEY); n=await r.delete(LEADER_KEY,HB_KEY)
    print(f"deleted={n} old={l}")
asyncio.run(m())
'@
    $code=$code.Replace('r"BE"',"r'$be'")
    $tmp="$log\_up_heal.py"; Set-Content -Path $tmp -Value $code -Encoding UTF8
    $o=& $py $tmp 2>&1|Out-String; Remove-Item $tmp -EA SilentlyContinue
    Say "    clear lease: $($o.Trim())"
    & $N restart AIDramaApi 2>&1|Out-Null
    foreach($i in 1..15){ Start-Sleep 2; if((Http "http://127.0.0.1:$ApiPort/healthz/scheduler") -eq '200'){ Say '    probe 200 OK'; break } }
}

# ---- (5) report -----------------------------------------------------------
function Show-Report {
    Say ''; Say '==== (5) result ===='
    Say ("    OK={0} WARN={1} FAIL={2}" -f $script:OK.Count,$script:WARN.Count,$script:FAIL.Count)
    if($script:OK.Count -gt 0)  { Say '  -- OK --';   $script:OK|%{Say "    + $_"} }
    if($script:WARN.Count -gt 0){ Say '  -- WARN --'; $script:WARN|%{Say "    ! $_"} }
    if($script:FAIL.Count -gt 0){ Say '  -- FAIL --'; $script:FAIL|%{Say "    x $_"} }
    Say ''
    if($script:FAIL.Count -gt 0){ Say '  * scheduler 404 -> .\up.ps1 -ForceRestart' }
    elseif($script:WARN.Count -gt 0){ Say '  * usable, WARN not blocking' }
    else { Say '  * all green (includes probe + TTL deep check)' }
    Say ''
    Say '  usage:'
    Say '    .\up.ps1               start + verify'
    Say '    .\up.ps1 -Check        read-only (safe anytime)'
    Say '    .\up.ps1 -ForceRestart after editing main.py'
    Say '    .\up.ps1 -Json         for CI / probe'
    if($Json){ [pscustomobject]@{ok=($script:FAIL.Count -eq 0);fail=$script:FAIL;warn=$script:WARN;ok_list=$script:OK;time=(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')}|ConvertTo-Json -Depth 4 }
}

Say '==== up.ps1 ===='
Say ("  mode={0} time={1}" -f $(if($Check){'Check'}elseif($ForceRestart){'ForceRestart'}else{'Start'}),(Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
Test-CodeFreshness
Start-Stack
Start-Sleep 3
Test-Endpoints
Test-SchedulerDeep
Invoke-Heal
Show-Report
if($script:FAIL.Count -gt 0){exit 2}elseif($script:WARN.Count -gt 0){exit 1}else{exit 0}
