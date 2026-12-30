# 渲染链（TTS → 数字人 → 拼接 → BGM → AI 标识）

本文档说明 `backend/src/infer/` 的实现口径、外部依赖与已验证范围。

## 1. 分层设计

| 模块 | 职责 | 依赖 | 运行方式 |
|---|---|---|---|
| `src/infer/ffmpeg_merge.py` | 拼接、音轨替换、BGM 混音 | ffmpeg / ffprobe | 进程内调用 |
| `src/infer/edge_tts.py` | 文本转配音 | `edge-tts`（纯 aiohttp） | 进程内调用 |
| `src/infer/musetalk.py` | 图片 + 音频 → 口型同步视频 | torch / transformers / 权重 | **子进程**调用 MuseTalk 自己的解释器 |
| `src/core/topology.py` | Vue Flow `{nodes, edges}` 拓扑排序 | 无 | 进程内 |
| `src/core/billing.py` | 渲染时长配额校验与扣减 | SQLAlchemy | 进程内 |

为什么不把 torch 装进主后端 venv：MuseTalk 依赖 `torch==2.0.1` + `tensorflow==2.12` + `gradio`，与主后端的 FastAPI/Celery 生态版本会打架，且体积超过 4GB。子进程隔离后，主后端升级不受影响，数字人环境也可以单独重建。

## 2. 配置项（`.env`）

```ini
# 渲染输出
RENDER_OUTPUT_DIR=./output_drama
RENDER_TMP_DIR=./tmp_render
RENDER_TIMEOUT_PER_MIN=120     # 每分钟音频允许的处理秒数（超时按音频时长估算）

# TTS
EDGE_TTS_SRC=E:\Project\edge-tts-master\src
EDGE_TTS_VOICE=zh-CN-XiaoxiaoNeural
EDGE_TTS_RATE=+0%

# 数字人
MUSETALK_ROOT=E:\Project\MuseTalk
MUSETALK_PYTHON=E:\Project\MuseTalk\.venv\Scripts\python.exe
MUSETALK_VERSION=v15
MUSETALK_BATCH_SIZE=8
MUSETALK_USE_FLOAT16=true
MUSETALK_GPU_ID=0
```

## 3. 关键实现细节

**拼接必须归一化**。不同来源的片段分辨率/帧率/音频采样率不一致时 `concat` 会报错或音画错位，所以 `concat_videos()` 先逐条统一到 1080x1920 / 25fps / yuv420p / aac 44.1k 立体声，无音轨片段自动补 `anullsrc` 静音。

**`apad` 必须配 `-t`**。给短音轨补 padding 时如果只写 `-af apad`，ffmpeg 会无限产帧永不退出（本次实测踩到，表现为拼接步骤挂死）。正确写法是 `apad` + `-t <视频时长>`。

**TTS 音色参数只在非空时传**。`edge_tts.Communicate()` 的 `volume`/`pitch` 默认是 `"+0%"`，显式传 `None` 会报错。

**数字人入参转绝对路径**。推理配置 yaml 在一个临时目录里生成，MuseTalk 子进程的 cwd 是 `MUSETALK_ROOT`，如果写相对路径会解析到错误的目录。

**配额扣减幂等**。`deduct_render_minutes()` 按 `task_id + consume_type=render` 查重，Celery 重试不会重复计费。

## 4. 节点数据传递

`flow_graph` 中节点产物不再写回 `node["data"]`（原实现写回但下游读不到），改为 `outputs[node_id]` 内存表；`digital_human` 节点找音频的顺序是：

1. 节点自带的 `data.audio`
2. 上游节点的 `outputs[*]["audio"]`（即 TTS 节点的产物）

两者都找不到时抛明确错误，而不是 `KeyError`。

## 5. 自检与试跑

```powershell
cd E:\Project\ai_drama_saas\backend

# 只自检：ffmpeg / edge-tts / MuseTalk 环境（torch、CUDA、9 项权重）
..\.venv\Scripts\python.exe scripts\test_render_chain.py --check

# 试跑：TTS → 占位片段 → 拼接 → 混 BGM → 叠 AI 标识
..\.venv\Scripts\python.exe scripts\test_render_chain.py --run

# 带数字人（需先装好 MuseTalk 环境与权重）
..\.venv\Scripts\python.exe scripts\test_render_chain.py --run --with-digital-human
```

## 6. 实测记录（2026-11-24）

| 用例 | 结果 |
|---|---|
| ffmpeg / ffprobe 探测 | ✅ 9.0.2 WinGet 版 |
| edge-tts 从本地仓库加载 | ✅ `E:\Project\edge-tts-master\src`，版本 7.3.1 |
| TTS 合成两句中文台词 | ✅ 37KB / 26KB mp3，网络可达 |
| ffmpeg 无音轨片段补静音 → 音轨替换 | ✅ 6.24s / 4.39s |
| 归一化 + 拼接 | ✅ 10.66s（帧对齐，1080x1920@25fps） |
| BGM 混音（volume 0.2） | ✅ 原声保留 |
| 收尾叠 AI 标识 | ✅ 204KB 成片，抽帧中文清晰 |
| 拓扑排序（含环检测） | ✅ n1→n2→n3；环抛 `CycleError` |
| `drama_render_task` 模块导入 | ✅ 修复了缺失的 `topology`、`billing` 依赖 |
| MuseTalk 环境 | ❌ 缺 torch（venv 是空环境）、缺 9 项权重 |

## 7. 数字人环境（已打通）

```powershell
# 一键装依赖 + 下权重（MuseTalk 侧约 1.5GB 依赖 + 4.3GB 权重）
pwsh -File E:\Project\ai_drama_saas\backend\scripts\setup_musetalk_env.ps1

# 只装依赖 / 跳过重依赖 / 换 torch 构建
... -SkipWeights
... -SkipHeavy
... -TorchVariant cu118
```

实际落地的版本组合（不要随意升级）：

| 包 | 版本 | 说明 |
|---|---|---|
| torch / torchvision / torchaudio | 2.0.1 / 0.15.2 / 2.0.2（cu118） | Quadro T2000，`torch.cuda.is_available()=True` |
| mmcv | 2.0.1（openmmlab 官方索引的 Windows wheel） | `mmcv._ext` 可加载，DWPose 依赖 |
| mmdet / mmpose / mmengine | 3.1.0 / 1.1.0 / 0.10.7 | 缺 mmdet 会报 `CSPNeXt is not in the mmpose::model registry` |
| numpy | 1.26.4 | 不能回到 1.23.5（mmdet 装时被升），也不能升 2.x（opencv 4.9 会崩） |
| huggingface_hub / transformers | 0.30.2 / 4.39.2 | 2.x 会让 transformers 不可用 |

**四个真坑（都已修）**

1. `pip install huggingface_hub[hf_xet]` 会升到 2.4.0，xet 协议在 hf-mirror 上只拿回 0 字节占位、下载卡死；必须锁 0.30.2 且设 `HF_HUB_DISABLE_XET=1`。
2. `scripts/inference.py` 里 `import musetalk` 失败：脚本在 `scripts/` 下执行，仓库根不在 `sys.path`。封装层补 `PYTHONPATH=<MUSETALK_ROOT>`。
3. MMLab 生态不在 `requirements.txt` 里：`chumpy` 在隔离构建环境 `import pip` 失败 → 改 `mmpose --no-deps` 再逐项补 `json-tricks`/`munkres`/`xtcocotools`/`pycocotools`；`mmcv` 走 `https://download.openmmlab.com/mmcv/dist/cu118/torch2.0/index.html`（Windows 有预编译 wheel，无需 VS Build Tools）。
4. `inference.py` 默认 `--unet_config ./models/musetalk/config.json` 这个文件并不存在，必须按版本显式传 `--unet_model_path` / `--unet_config` / `--ffmpeg_path`。

**嘴部黑块根因（重点）**

`--use_float16` 时上游把 `vae.vae = vae.vae.half()` 一起转半精度。`sd-vae-ft-mse` 的 GroupNorm 在 fp16 下溢出，latent 直接变 NaN，decode 出来就是**下半张脸整块纯黑**（形状与 half-mask 完全一致，所以极易被误判成面部遮罩问题）。

- 已改 `E:\Project\MuseTalk\scripts\inference.py`：**VAE 保持 fp32，只把 whisper(pe) 与 UNet 转 fp16**（`vae.vae.half()` 那行注释掉并写明原因）。
- 补丁做成幂等脚本 `E:\Project\MuseTalk\patch_vae_fp32.py`，已接入 `setup_musetalk_env.ps1` 末尾；重装或重 clone 后跑一次即可，重复执行会输出 `[skip] 已打过补丁`。
- 诊断脚本 `E:\Project\MuseTalk\diag_vae.py` 可直接复现：同图 encode→decode，fp32 输出均值 167/173/187，fp16 输出 NaN 且均值 0/0/0。
- 逐级诊断脚本 `E:\Project\MuseTalk\diag_infer.py`：打印 whisper 特征 / latent / pred_latents / 解码图 / 贴回图的统计，出问题先跑它。

**成片体检（黑块兜底）**

即使用同一套参数，fp16 推理仍会**偶发**黑块（实测 3 次里有 1 次）。因此封装层在拿到产物后会做体检：

- 用 `ffmpeg -ss 2 -vf "crop=iw*0.36:ih*0.20:iw*0.32:ih*0.42,signalstats,metadata=print"` 取嘴部区域平均亮度 `YAVG`；
- 正常约 110-130，黑块约 70-80，阈值定在 90（`DARK_MOUTH_LUMA`）；
- 低于阈值自动重跑一次（此时坐标已缓存，重跑约 1 分钟）；再失败直接抛 `MuseTalkError`，日志会指向 VAE fp32 补丁，而不是给一个坏成片。

实测 2026-11-24：第一次 `YAVG=79.6` 判黑 → 自动重跑 → `YAVG=125.1` 通过，整链 449.9s。

**4GB 显存实测（Quadro T2000 Max-Q，v1.5，batch_size=1 + fp16）**

| 项 | 数值 |
|---|---|
| 权重加载 + landmark 提取（DWPose） | 约 5.5 分钟（只算一次，见下） |
| 156 帧 UNet+VAE 推理（6.24s 成片 @25fps） | 约 45s，3.5 it/s |
| 单帧耗时 | 1.4-1.5s |
| 显存峰值 | 未 OOM，跑完剩余约 3.2GB |

**坐标缓存**：`MuseTalk` 侧 landmark 提取占了大头（5 分钟），封装层现在把 `.pkl` 缓存到 `RENDER_TMP_DIR/musetalk_coord/<图名>_<签名>.pkl`（签名含图路径/大小/mtime/bbox_shift），换音频复用同一张人像时自动带 `--use_saved_coord`，这一步骤直接跳过。

## 8. 已打通范围与剩余项

已打通：TTS（edge-tts）→ 数字人（MuseTalk v1.5）→ 拼接 → BGM → 叠 AI 标识，全链路出片，`digital_human` 节点不再是占位。

### 8.1 镜头级 Provider 验收（2026-11-26，绿灯）

正式镜头级 `LocalProvider` 单镜头验收脚本：

```powershell
Set-Location E:\Project\ai_drama_saas\backend
..\.venv\Scripts\python.exe scripts\acceptance_local_provider.py --text '你好。' --duration 1.5 --quality draft --provider local
```

最新证据目录：`logs/musetalk_acceptance/20261126_003701/`

| 检查项 | 结果 |
|---|---|
| Provider 可用性 | ✅ `local` available / reason=ok |
| 成片文件 | ✅ `local_provider_shot.mp4`，222,468 字节 |
| 视频流 | ✅ H.264，1330×1772，25fps |
| 音频流 | ✅ AAC |
| 时长 | ✅ 1.200s |
| 抽帧 | ✅ 3 帧均抽取成功（75,579 / 75,541 / 75,475 字节） |
| 总耗时 | 149.26s；TTS 2.13s；MuseTalk 封装层 141.5s |
| 验收退出码 | ✅ `EXIT=0`，`status=success`，六项 checks 全 true |

本次验收顺带修掉两个本机阻塞点：

1. **奇数尺寸无法编码**：`linwan.png` 原始高度 1773 为奇数，`libx264/yuv420p` 要求宽高均为偶数，图片序列转 MP4 阶段报错。`LocalProvider` 现在先把参考图裁到偶数尺寸（仅裁最右/最底 1 像素，不改构图比例），再进入 MuseTalk。
2. **4GB 显存上同进程 landmark 残留挤压 UNet**：DWPose/FaceAlignment 先在主推理进程常驻会把 UNet+VAE 挤到慢速推理。现在 landmark 拆成独立子进程 `backend/scripts/musetalk_landmark.py`，坐标 pkl 落盘后子进程退出释放显存；主推理进程再带 `--use_saved_coord` 加载 UNet/VAE。

剩余：

- 数字人只验证了「单张立绘 + 短台词」：多人同框、视频驱动、长音频未测。
- 上游 `inference.py` 收尾有个无关 bug（`save_dir_full` 未定义），发生在音频合成之后，产物已落盘，不影响使用；日志里会出现 `Error occurred during processing`，可忽略。
- 改完 `video_provider.py` / `musetalk.py` 后，需要提权重启 `AIDramaApi`、`AIDramaApi8101`、`AIDramaCelery`，常驻服务才会加载新代码。
