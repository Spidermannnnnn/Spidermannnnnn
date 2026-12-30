#Requires -Version 5.1
<#
  宣传样片合成：8 镜渐变底 + 双行字幕 -> promo_raw.mp4
  修复点（对照历史四轮失败日志）：
    1) 不读缺失底图：固定 lavfi gradients 渐变底，杜绝 $real=null 导致 -i 空、-t 被当输入文件。
    2) 字体用 shots 内相对名 font.ttc（无盘符冒号），不写 C:/... 绝对路径，绕开滤镜冒号截断。
    3) 中文字幕走 textfile（每行一个文件），不内联进命令行，绕开传参编码与特殊字符转义；
       本机 ffmpeg drawtext 无 line 选项，故标题/小字拆成两个文件各绘一次。
    4) 参数 splat 数组化，空参不再错位；} else { 同行，修 PowerShell 语法。
  产物：shots\c01..c08.mp4、shots\promo_raw.mp4
#>

$ErrorActionPreference = 'Stop'
# PS7 默认 Windows 传参会把滤镜串里的 = / : 拆错，切 Standard 让 -vf 整串作为单参数透传
$PSNativeCommandArgumentPassing = 'Standard'

$root   = 'E:\Project\ai_drama_saas'
$shots  = Join-Path $root 'shots'

# 8 镜时长（秒）：3/5/6/6/6/6/6/7，合计 45
$durations = @(3, 5, 6, 6, 6, 6, 6, 7)
# 每镜渐变配色（深色商务风）
$grad = @(
    @{ c0 = '0x142013'; c1 = '0x15803d' },
    @{ c0 = '0x101826'; c1 = '0x1d4ed8' },
    @{ c0 = '0x1a1026'; c1 = '0x7c3aed' },
    @{ c0 = '0x0b1d2a'; c1 = '0x0891b2' },
    @{ c0 = '0x2a1010'; c1 = '0xdc2626' },
    @{ c0 = '0x1c1430'; c1 = '0x0ea5e9' },
    @{ c0 = '0x101c16'; c1 = '0x65a30d' },
    @{ c0 = '0x18181b'; c1 = '0x475569' }
)

# 定位 ffmpeg / ffprobe
function Find-Tool($name) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $winget = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links'
    $cand = Join-Path $winget "$name.exe"
    if (Test-Path $cand) { return $cand }
    throw "未找到 $name，请先安装并加入 PATH"
}
$ffmpeg  = Find-Tool 'ffmpeg'
$ffprobe = Find-Tool 'ffprobe'

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

Push-Location $shots
try {
    if ($durations.Count -ne 8) { throw "时长数组必须 8 项" }

    # 1) 把 subNN.txt 两行拆成 tNN.txt（标题）/ dNN.txt（小字），UTF8 无 BOM
    for ($i = 1; $i -le 8; $i++) {
        $src = Join-Path $shots ("sub{0:d2}.txt" -f $i)
        if (-not (Test-Path $src)) { throw "缺字幕文件 $src" }
        $lines = [System.IO.File]::ReadAllLines($src, [System.Text.Encoding]::UTF8)
        if ($lines.Count -lt 2) { throw "$src 不足两行" }
        [System.IO.File]::WriteAllText((Join-Path $shots ("t{0:d2}.txt" -f $i)), $lines[0].TrimEnd(), $utf8NoBom)
        [System.IO.File]::WriteAllText((Join-Path $shots ("d{0:d2}.txt" -f $i)), $lines[1].TrimEnd(), $utf8NoBom)
    }

    # 2) 逐镜渲染
    $clips = @()
    for ($i = 1; $i -le 8; $i++) {
        $idx   = "{0:d2}" -f $i
        $dur   = $durations[$i - 1]
        $g     = $grad[$i - 1]
        $title = 't' + $idx + '.txt'
        $desc  = 'd' + $idx + '.txt'
        $out   = 'c' + $idx + '.mp4'
        $clips += (Join-Path $shots $out)

        $filter = (
            "drawtext=fontfile=font.ttc:textfile=$($title):fontsize=72:fontcolor=white:" +
            "bordercolor=black@0.55:borderw=5:x=(w-text_w)/2:y=h*0.42," +
            "drawtext=fontfile=font.ttc:textfile=$($desc):fontsize=34:fontcolor=0xE2E8F0:" +
            "bordercolor=black@0.55:borderw=3:x=(w-text_w)/2:y=h*0.55," +
            "drawtext=fontfile=font.ttc:text='AI DRAMA SaaS':fontsize=28:fontcolor=0x94A3B8:" +
            "x=(w-text_w)/2:y=h-150," +
            "format=yuv420p"
        )

        $lavfi = "gradients=s=1080x1920:c0=$($g.c0):c1=$($g.c1):speed=0.04"

        $args = @(
            '-y', '-v', 'error',
            '-f', 'lavfi', '-i', $lavfi,
            '-t', $dur,
            '-vf', $filter,
            '-r', '25',
            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
            '-pix_fmt', 'yuv420p',
            $out
        )
        Write-Output "[$idx] 渲染 $dur s ..."
        & $ffmpeg @args
        if ($LASTEXITCODE -ne 0) { throw "镜头 $idx 渲染失败 (exit $LASTEXITCODE)" }
        if (-not (Test-Path $out)) { throw "镜头 $idx 未产出 $out" }
    }

    # 3) concat 清单（ASCII + 正斜杠 + -safe 0）
    $list = Join-Path $shots '_list.txt'
    $lines = foreach ($c in $clips) {
        $u = ($c -replace '\\', '/')
        "file '$u'"
    }
    [System.IO.File]::WriteAllLines($list, $lines, $utf8NoBom)

    $promo = Join-Path $shots 'promo_raw.mp4'
    $concatArgs = @(
        '-y', '-v', 'error',
        '-f', 'concat', '-safe', '0', '-i', '_list.txt',
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
        '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
        'promo_raw.mp4'
    )
    Write-Output '[concat] 合并 8 镜 ...'
    & $ffmpeg @concatArgs
    if ($LASTEXITCODE -ne 0) { throw "concat 失败 (exit $LASTEXITCODE)" }

    # 4) 校验成片
    $probe = @(
        '-v', 'error', '-select_streams', 'v:0',
        '-show_entries', 'stream=width,height,nb_frames:format=duration',
        '-of', 'default=noprint_wrappers=1', $promo
    )
    & $ffprobe @probe
    Write-Output "完成：$promo  ($((Get-Item $promo).Length) B)"
}
finally {
    Pop-Location
}
