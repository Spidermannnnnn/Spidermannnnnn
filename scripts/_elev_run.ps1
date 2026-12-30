$ErrorActionPreference = 'Continue'
$ErrorActionPreference2 = $null
try {
    $o = & { . 'E:\Project\ai_drama_saas\scripts\_elev_cmd.ps1' } 2>&1 | Out-String
} catch { $o = "EXCEPTION: $($_.Exception.Message)" }
$stamp = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
"[$stamp]`n$o`n--- END ---" | Set-Content 'E:\Project\ai_drama_saas\scripts\_elev_out.log' -Encoding UTF8
