$ErrorActionPreference = 'Continue'
$root = 'E:\Project\ai_drama_saas'
$N = "$root\tools\nssm\nssm.exe"
$ports = 5434,6379,9000,9001,1935,8888,9997,8100,8101,8080
Write-Output ("  IsAdmin = {0}" -f ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator))
Write-Output ("  nssm    = {0}" -f (Test-Path -LiteralPath $N))
Write-Output ("  main.py = {0} bytes" -f (Get-Item -LiteralPath "$root\backend\src\main.py" -ErrorAction SilentlyContinue).Length)
Write-Output ("  database.py = {0} bytes" -f (Get-Item -LiteralPath "$root\backend\src\db\database.py" -ErrorAction SilentlyContinue).Length)
Write-Output ""
Write-Output "=== nssm list ==="
if (Test-Path -LiteralPath $N) {
  foreach ($s in (& $N list 2>&1 | Where-Object { $_ -match '\S' })) {
    $st = (& $N status $s 2>&1) -join ' '
    Write-Output ("  {0,-18} {1}" -f $s, $st)
    foreach ($k in 'AppParameters','AppDirectory') {
      $v = (& $N get $s $k 2>&1) -join ' '
      Write-Output ("      {0,-13} = {1}" -f $k, $v)
    }
  }
} else { Write-Output "  nssm.exe NOT at $N" }
Write-Output ""
Write-Output "=== windows services ==="
Get-Service -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'postgres|minio|redis|nginx|media|AIDrama' } | ForEach-Object {
  Write-Output ("  {0,-24} {1}" -f $_.Name, $_.Status)
}
Write-Output ""
Write-Output "=== ports ==="
foreach ($p in $ports) {
  $c = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($c) {
    $pr = Get-CimInstance Win32_Process -Filter ("ProcessId=" + $c.OwningProcess) -ErrorAction SilentlyContinue
    $tag = ''
    if ($c.OwningProcess -eq 14436) { $tag = '   <== old buddy, untouched' }
    Write-Output ("  {0,-6} LISTEN  pid={1,-7} {2}{3}" -f $p, $c.OwningProcess, $pr.Name, $tag)
  } else { Write-Output ("  {0,-6} ----    empty" -f $p) }
}
Write-Output ""
Write-Output "=== docker ==="
if (Get-Command docker -ErrorAction SilentlyContinue) {
  $v = & docker version --format '{{.Server.Version}}' 2>&1
  if ($LASTEXITCODE -eq 0 -and ($v -join ' ') -notmatch 'error|cannot') {
    Write-Output "  daemon=$v"
    & docker ps -a --format '  {{.Names}}  {{.Status}}  {{.Ports}}'
  } else { Write-Output "  docker installed but daemon down" }
} else { Write-Output "  no docker" }
Write-Output ""
Write-Output "=== compose files ==="
Get-ChildItem -LiteralPath $root -Recurse -Depth 3 -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'docker-compose.*\.ya?ml$|^compose\.ya?ml$' } | ForEach-Object { Write-Output ("  " + $_.FullName) }
Write-Output ""
Write-Output "=== helper exes ==="
Get-ChildItem -LiteralPath $root -Recurse -Depth 4 -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^(nginx|minio|redis-server|mediamtx.*)\.exe$' } | Select-Object -First 12 | ForEach-Object { Write-Output ("  {0,9}  {1}" -f $_.Length, $_.FullName.Replace($root,'.')) }
Write-Output ""
Write-Output "=== DONE ==="
