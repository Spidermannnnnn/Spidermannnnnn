# Register the post-boot verification task: on every startup, wait 60s, run boot_check.ps1
# (which runs check_stack.ps1 -ExpectBoot) as SYSTEM and keep the verdict in logs\boot_check.latest.log.
#
# Why: after a reboot nobody has to log in - the proof lands on disk by itself.
# Must run ELEVATED.
# Usage: powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\install_bootcheck.ps1 [-DryRun]

param(
    [string]$Root = 'E:\Project\ai_drama_saas',
    [switch]$DryRun
)

$ErrorActionPreference = 'Continue'

$TaskName = 'AIDrama-BootCheck'
$Runner   = Join-Path $Root 'scripts\boot_check.ps1'
$bad      = 0

function Say($m) { Write-Host $m }
function Bad($m) { Write-Host ('[FAIL] ' + $m) }
function Ok($m)  { Write-Host ('[PASS] ' + $m) }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Say '==== install boot check task ===='
Say ('admin: ' + $isAdmin + '  task: ' + $TaskName)
if (-not $isAdmin -and -not $DryRun) { Bad 'must run elevated'; exit 2 }
if (-not (Test-Path $Runner)) { Bad ('boot_check.ps1 missing: ' + $Runner); exit 3 }

# /tr gets a quoted inner command; schtasks wants the whole /tr value in one pair of quotes
$tr = '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $Runner + '"'

$existing = & schtasks /query /tn $TaskName 2>&1
if ($LASTEXITCODE -eq 0) {
    Say '[1/3] existing task -> replacing'
    if (-not $DryRun) { & schtasks /delete /tn $TaskName /f 2>&1 | Out-Null }
} else {
    Say '[1/3] no existing task'
}

Say ('[2/3] creating (onstart + 60s, SYSTEM, highest)')
if ($DryRun) {
    Say ('  DRY: schtasks /create /tn ' + $TaskName + ' /tr ' + $tr + ' /sc onstart /delay 0001:00 /ru SYSTEM /rl HIGHEST /f')
} else {
    $r = & schtasks /create /tn $TaskName /tr $tr /sc onstart /delay 0001:00 /ru SYSTEM /rl HIGHEST /f 2>&1
    Say ('  ' + ($r -join ' '))
    if ($LASTEXITCODE -ne 0) { Bad 'schtasks create failed'; exit 4 }
}

Say '[3/3] verify + one trial run'
if (-not $DryRun) {
    & schtasks /query /tn $TaskName /fo LIST 2>&1 | Select-String -Pattern 'TaskName|Status|Task To Run|Run As User|Schedule Type|Start Time|Last Result|Next Run' | ForEach-Object { Say ('  ' + $_.Line.Trim()) }
    Say '  trial run (writes logs\boot_check.latest.log)'
    & schtasks /run /tn $TaskName 2>&1 | ForEach-Object { Say ('  ' + $_) }
    Start-Sleep -Seconds 10
    $latest = Join-Path $Root 'logs\boot_check.latest.log'
    if (Test-Path $latest) {
        Ok ('log written: ' + $latest)
        Get-Content $latest -Tail 6 | ForEach-Object { Say ('  | ' + $_) }
    } else { Bad 'no log after trial run (task may still be running, check schtasks /query)'; $bad++ }
}

Say ''
Say '---- notes ----'
Say '  after any reboot: read logs\boot_check.latest.log  (RESULT: ALL GREEN / PROBLEMS)'
Say '  also: check_stack.ps1 -ExpectBoot  has 6 hard checks incl. session-0 ownership'
Say ('  remove: schtasks /delete /tn ' + $TaskName + ' /f')
Say ''
if ($DryRun) { Say 'RESULT: DRY OK'; exit 0 }
if ($bad -gt 0) { Say 'RESULT: PROBLEMS'; exit 1 }
Say 'RESULT: ALL GREEN'; exit 0
