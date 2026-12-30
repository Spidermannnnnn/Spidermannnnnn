$ErrorActionPreference = 'Continue'
$log = 'E:\Project\ai_drama_saas\scripts\wsl_recover.log'
function W($m) { "$([DateTime]::Now.ToString('HH:mm:ss')) $m" | Tee-Object -FilePath $log -Append }

W "== start (elevated) =="
W ("admin=" + ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator))

W "stop WSLService"
sc.exe stop WSLService | Out-String | ForEach-Object { W $_ }
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Seconds 2
    $st = (Get-Service WSLService).Status
    if ($st -eq 'Stopped') { break }
}
W ("WSLService status=" + (Get-Service WSLService).Status)

W "kill VM processes"
foreach ($name in @('vmwp.exe', 'vmmemWSL.exe', 'wslhost.exe', 'wslrelay.exe', 'wsl.exe', 'wslservice.exe')) {
    $p = Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension($name)) -ErrorAction SilentlyContinue
    if ($p) {
        W ("kill {0} pid={1}" -f $name, ($p.Id -join ','))
        taskkill.exe /f /im $name 2>&1 | Out-String | ForEach-Object { W $_ }
    } else {
        W ("no process {0}" -f $name)
    }
}
Start-Sleep -Seconds 4
W ("remaining: " + ((Get-Process -Name 'vmwp', 'vmmemWSL' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id) -join ','))

W "start WSLService"
sc.exe start WSLService | Out-String | ForEach-Object { W $_ }
Start-Sleep -Seconds 6
W ("WSLService status=" + (Get-Service WSLService).Status)

W "test vhdx lock"
try {
    $fs = [IO.File]::Open('D:\DockerData\DockerDesktopWSL\main\ext4.vhdx', 'Open', 'ReadWrite', 'None')
    $fs.Close()
    W "vhdx free"
} catch {
    W ("vhdx locked: " + $_.Exception.Message)
}

W "test wsl -l -v"
$out = & wsl.exe -l -v 2>&1 | Out-String
W $out
W "== done =="
