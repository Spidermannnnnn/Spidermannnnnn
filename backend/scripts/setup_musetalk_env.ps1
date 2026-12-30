# MuseTalk 数字人环境一键安装（Windows / PowerShell）
#
# 背景：torch + transformers + diffusers 这类依赖很重，装在独立 venv 里，主后端只通过子进程调用。
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\backend\scripts\setup_musetalk_env.ps1
#   -SkipWeights  只装 Python 依赖，不下模型权重
#   -SkipHeavy    跳过 tensorflow / tensorboard / gradio / gdown（推理用不到，省约 900MB）
#   -TorchVariant cu118  指定 CUDA 版本（默认 cu118；torch 2.0.1 没有 cu121 构建）
#   -Stage deps   只装依赖（等同 -SkipWeights 且不跑自检之外的东西）
#
# 预计体积：依赖约 4GB，权重约 3.5GB；网络好 40-70 分钟

param(
  [string]$MuseTalkRoot = "E:\Project\MuseTalk",
  [string]$TorchVariant = "cu118",
  [switch]$SkipWeights,
  [switch]$SkipHeavy
)

$ErrorActionPreference = "Stop"
$py = Join-Path $MuseTalkRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "找不到 MuseTalk venv：$py" }

function Invoke-Pip {
  param([string[]]$PipArgs)
  & $py @PipArgs
  if ($LASTEXITCODE -ne 0) { throw ("pip 执行失败：" + ($PipArgs -join ' ')) }
}

Write-Host "=== 1/5 升级 pip（清华源）===" -ForegroundColor Cyan
Invoke-Pip @("-m","pip","install","-U","pip","-i","https://pypi.tuna.tsinghua.edu.cn/simple")

Write-Host "=== 2/5 安装 torch ($TorchVariant) ===" -ForegroundColor Cyan
$torchArgs = @(
  "-m","pip","install",
  "torch==2.0.1+$TorchVariant",
  "torchvision==0.15.2+$TorchVariant",
  "torchaudio==2.0.2+$TorchVariant",
  "--index-url","https://download.pytorch.org/whl/$TorchVariant",
  "--timeout","600"
)
& $py @torchArgs
if ($LASTEXITCODE -ne 0) {
  throw "torch 安装失败（$TorchVariant）。网络受限时可手动下载对应 whl 后本地 pip install。"
}

Write-Host "=== 3/5 安装其余依赖（清华源）===" -ForegroundColor Cyan
$req = Join-Path $MuseTalkRoot "requirements.txt"
$tmp = Join-Path $env:TEMP "musetalk_req_filtered.txt"
if ($SkipHeavy) {
  Get-Content $req -Encoding utf8 |
    Where-Object { $_ -notmatch "^tensorflow|^tensorboard|^gradio|^gdown" } |
    Set-Content $tmp -Encoding utf8
} else {
  Copy-Item $req $tmp -Force
}
Write-Host ("安装清单：" + ((Get-Content $tmp -Encoding utf8) -join ' | ')) -ForegroundColor DarkGray
Invoke-Pip @("-m","pip","install","-r",$tmp,"-i","https://pypi.tuna.tsinghua.edu.cn/simple","--timeout","600")

Write-Host "=== 4/5 校验 torch / CUDA ===" -ForegroundColor Cyan
$probe = "import torch; print('torch', torch.__version__); print('cuda', torch.cuda.is_available()); print('device', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu')"
& $py -c $probe

if (-not $SkipWeights) {
  Write-Host "=== 5/5 下载模型权重（hf-mirror）===" -ForegroundColor Cyan
  $env:HF_ENDPOINT = "https://hf-mirror.com"
  Invoke-Pip @("-m","pip","install","-U","huggingface_hub[hf_xet]","-i","https://pypi.tuna.tsinghua.edu.cn/simple")

  Push-Location $MuseTalkRoot
  try {
    foreach ($d in @("musetalk","musetalkV15","syncnet","dwpose","face-parse-bisent","sd-vae","whisper")) {
      New-Item -ItemType Directory -Force -Path (Join-Path "models" $d) | Out-Null
    }
    $downloads = @(
      @{ repo='TMElyralab/MuseTalk'; dir='models'; patterns=$null },
      @{ repo='stabilityai/sd-vae-ft-mse'; dir='models/sd-vae'; patterns='config.json,diffusion_pytorch_model.bin' },
      @{ repo='openai/whisper-tiny'; dir='models/whisper'; patterns='config.json,pytorch_model.bin,preprocessor_config.json' },
      @{ repo='yzd-v/DWPose'; dir='models/dwpose'; patterns='dw-ll_ucoco_384.pth' },
      @{ repo='ManyOtherFunctions/face-parse-bisent'; dir='models/face-parse-bisent'; patterns='79999_iter.pth,resnet18-5c106cde.pth' }
    )
    foreach ($d in $downloads) {
      Write-Host ("  -> " + $d.repo) -ForegroundColor DarkGray
      if ($d.patterns) {
        $pyCode = "from huggingface_hub import snapshot_download as s; s('$($d.repo)', local_dir='$($d.dir)', allow_patterns='$($d.patterns)'.split(','))"
      } else {
        $pyCode = "from huggingface_hub import snapshot_download as s; s('$($d.repo)', local_dir='$($d.dir)')"
      }
      & $py -c $pyCode
      if ($LASTEXITCODE -ne 0) { throw "权重下载失败：$($d.repo)" }
    }
  } finally {
    Pop-Location
  }
}

Write-Host "=== 给 MuseTalk 打「VAE 保持 fp32」补丁（避免嘴部黑块） ===" -ForegroundColor Green
& $py "E:\Project\MuseTalk\patch_vae_fp32.py"

Write-Host "=== 完成，跑渲染链自检 ===" -ForegroundColor Green
Push-Location "E:\Project\ai_drama_saas\backend"
try {
  & "E:\Project\ai_drama_saas\.venv\Scripts\python.exe" "scripts\test_render_chain.py" --check
} finally {
  Pop-Location
}
