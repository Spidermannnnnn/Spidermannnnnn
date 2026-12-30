# =============================================================================
# set_pagefile_24gb.ps1
# 调大 Windows 页面文件（虚拟内存），避免 MuseTalk / mmpose 拉起 arpack 原生
# 扩展时因提交内存（页面文件）顶满，报 "DLL load failed: 页面文件太小"。
#
# 用法：
#   1. 以管理员身份打开 PowerShell
#   2. 执行：powershell -ExecutionPolicy Bypass -File .\set_pagefile_24gb.ps1
#   3. 重启电脑后生效
#
# 机器现状：物理内存 15.8GB，原页面文件 C: 手动 13.7GB 偏小；这里固定给到 24GB。
# 想交回系统自动管理：把 UseAutomaticManagedPagefile 设回 $true 即可（脚本末尾有注释）。
# =============================================================================

#Requires -RunAsAdministrator

$pfDrive = "C:"
$pfFile  = "C:\pagefile.sys"
$initialMB = 24576   # 24 GB
$maxMB     = 24576

Write-Host "当前页面文件设置：" -ForegroundColor Cyan
Get-CimInstance Win32_PageFileUsage |
    Select-Object Name, AllocatedBaseSize, CurrentUsage, PeakUsage | Format-Table -AutoSize

# 1) 关闭“自动管理所有驱动器的分页文件大小”
$cs = Get-CimInstance Win32_ComputerSystem
if ($cs.AutomaticManagedPagefile) {
    Write-Host "关闭自动管理页面文件..." -ForegroundColor Yellow
    $cs | Set-CimInstance -Property @{ AutomaticManagedPagefile = $false }
}

# 2) 删除旧的固定页面文件配置（若存在）
$existing = Get-CimInstance Win32_PageFileSetting -Filter "Name='$pfFile'" -ErrorAction SilentlyContinue
if ($existing) {
    Remove-CimInstance $existing
}

# 3) 新建固定页面文件
New-CimInstance -ClassName Win32_PageFileSetting -Property @{
    Name             = $pfFile
    InitialSize     = $initialMB
    MaximumSize     = $maxMB
} | Out-Null

Write-Host ("已配置 {0} 页面文件：初始 {1}MB / 最大 {2}MB" -f $pfDrive, $initialMB, $maxMB) -ForegroundColor Green
Write-Host "请重启电脑后生效。" -ForegroundColor Cyan

# 如需恢复系统自动管理，取消下面注释并以管理员执行：
# $cs = Get-CimInstance Win32_ComputerSystem
# $cs | Set-CimInstance -Property @{ AutomaticManagedPagefile = $true }
# Remove-CimInstance (Get-CimInstance Win32_PageFileSetting -Filter "Name='$pfFile'")
