$ErrorActionPreference='Stop'
$fe='E:\Project\ai_drama_saas\frontend\src\views'
$attic='E:\Project\ai_drama_saas\attic\ws_vars2_'+(Get-Date -Format yyyyMMdd_HHmmss)
New-Item -ItemType Directory -Force $attic | Out-Null
$enc=New-Object System.Text.UTF8Encoding($false)
function Fix($Rel,$After,$Block,$Check){
  $full=Join-Path $fe $Rel
  if(-not(Test-Path $full)){ throw '!! missing: '+$Rel }
  Copy-Item $full (Join-Path $attic ($Rel -replace '\\','_')) -Force
  $t=[System.IO.File]::ReadAllText($full,[System.Text.Encoding]::UTF8)
  if($t -match $Check){ '  [skip] '+$Rel+' ???'; return }
  $i=$t.IndexOf($After)
  if($i -lt 0){ throw '!! '+$Rel+' anchor miss' }
  $p=$i+$After.Length
  $t2=$t.Substring(0,$p)+"`n"+$Block+$t.Substring($p)
  [System.IO.File]::WriteAllText($full,$t2,$enc)
  '  [fix] '+$Rel
}
Fix 'h5\LiveH5.vue' 'import {ref, onMounted} from "vue";' `
  'import {useRoute} from "vue-router"`nconst route = useRoute()`nconst streamKey = (route.params.key ?? route.query.key ?? ''drama001'') as string`nconst canvasId = (route.query.canvas_id ?? 1) as string' `
  'const\s+streamKey\s*='
Fix 'h5\PlayH5.vue' '  const scriptId = urlParams.get("script_id")' `
  '  const streamKey = urlParams.get(''stream_key'') ?? ''drama001''' `
  'const\s+streamKey\s*='
Fix 'AvatarLive.vue' 'const videoRef = ref<HTMLVideoElement>()' `
  'const avatarId = new URLSearchParams(location.search).get(''avatar_id'') ?? ''avatar01''' `
  'const\s+avatarId\s*='
'  backup: '+$attic
