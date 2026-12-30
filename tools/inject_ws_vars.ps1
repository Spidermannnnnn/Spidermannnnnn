$ErrorActionPreference='Stop'
$fe='E:\Project\ai_drama_saas\frontend\src\views'
$attic='E:\Project\ai_drama_saas\attic\ws_vars_'+(Get-Date -Format yyyyMMdd_HHmmss)
New-Item -ItemType Directory -Force $attic | Out-Null
$enc=New-Object System.Text.UTF8Encoding($false)

function Inject($Rel,$Need,$Decl){
  $full=Join-Path $fe $Rel
  if(-not(Test-Path $full)){ throw '!! missing: '+$Rel }
  Copy-Item $full (Join-Path $attic ($Rel -replace '\\','_')) -Force
  $t=[System.IO.File]::ReadAllText($full,[System.Text.Encoding]::UTF8)
  $rune=$null
  foreach($v in $Need){ if($t -notmatch ('const\s+'+$v+'\s*=')){ $rune=$v; break } }
  if($null -eq $rune){ '  [skip] '+$Rel+' ????'; return }
  if($t -notmatch "from\s+'vue-router'"){ throw '!! '+$Rel+' ?? vue-router import, ?' }
  $t2=$t
  if($t2 -notmatch 'useRoute'){ $t2=$t2 -replace "(import\s*\{[^}]*?)\}", '$1, useRoute }' }
  if($Decl -eq ''){ $Decl="const route = useRoute()`n" }
  $anchor='</script>'
  $idx=$t2.LastIndexOf($anchor)
  if($idx -lt 0){ throw '!! '+$Rel+' ??? </script>' }
  $t2=$t2.Substring(0,$idx)+"`n// --- ws params ---`n"+$Decl+$t2.Substring($idx)
  [System.IO.File]::WriteAllText($full,$t2,$enc)
  '  [fix] '+$Rel+' ?: '+$rune
}
Inject 'h5\LiveH5.vue' @('streamKey','canvasId') "const route = useRoute()`nconst streamKey = (route.params.key ?? route.query.key ?? 'drama001') as string`nconst canvasId = (route.query.canvas_id ?? 1) as string`n"
Inject 'h5\PlayH5.vue' @('streamKey') "const route = useRoute()`nconst streamKey = (route.params.key ?? route.query.key ?? 'drama001') as string`n"
Inject 'AvatarLive.vue' @('avatarId') "const route = useRoute()`nconst avatarId = (route.query.avatar_id ?? 'avatar01') as string`n"
'  backup: '+$attic
