# GLM-4.6V-Flash 本地化实测（2026-11-25）

结论先说：**模型已经拉到本地并且字节校验一致，但这台机器跑不动它**。
不是配置错误，是硬件代差——9B 视觉模型 vs 4GB 显存 / 16GB 内存的移动工作站。

## 一、已落地的文件

`E:\Project\ai_drama_saas\tools\models\glm-4.6v-flash\`

| 文件 | 大小（字节校验一致） | 说明 |
| --- | --- | --- |
| `GLM-4.6V-Flash-Q4_K_M.gguf` | 6,166,578,784 | unsloth 量化权重 |
| `mmproj-F16.gguf` | 1,786,960,000 | 视觉投影层（不加载就是纯文本模型） |

来源：ModelScope 镜像 `unsloth/GLM-4.6V-Flash-GGUF`（hf-mirror 实测 0.03 MB/s 不可用，
ModelScope 8~11 MB/s，合计 7.9GB 约 13 分钟）。下载脚本与日志：
`logs\download_glm4v.ps1`、`logs\download_glm4v.log`。

模型本体：9B dense（HF 报 10.29B）、MIT、128K 上下文，架构 `Glm4vForConditionalGeneration`。

## 二、这台机器的硬件

- GPU：**Quadro T2000 Max-Q，4GB 显存**（`--list-devices` 里只有 Vulkan1 可用，无 CUDA 后端）
- CPU：i7-10850H（6 核），内存 **16GB**（跑服务时空闲 2GB，清空后 8GB）
- 运行器：`D:\Dowload\MSYS\ucrt64\bin\llama-server.exe`（llama.cpp 0.7.0-dev，无 CUDA，有 Vulkan/OpenCL）

## 三、实测数据（都是真跑出来的）

| 配置 | 结果 |
| --- | --- |
| `-ngl 24`（Vulkan1，24/40 层上卡） | 加载阶段 OOM：`Device memory allocation of size 1070659584 failed`，即使 nvidia-smi 显示 3.9GB 空闲 |
| `-ngl 12`（Vulkan1） | 模型加载成功、`/health` ok，但首个请求 prompt 处理到 15% 时 `failed to allocate Vulkan1 buffer of size 540070912` → 进程崩溃，客户端 WinError 10054 |
| `-ngl 0`（纯 CPU，8 线程） | 加载 20s，prompt **10.2 tok/s**，生成 **2.0 tok/s**，48 token 用了 24.9s |

换算成业务时间：预审一次要送 3 帧，prompt 约 450 token（≈45s）+ 输出 80 token（≈40s）
≈ **每帧 1.5 分钟，一条镜头 4~5 分钟**，而且 5.74GB 权重一来就把空闲内存从 8GB 压到 1.9GB，全程在换页。
这个延迟放进「提交预审」同步路径里是不可接受的，做成异步也只会把 Celery 队列堵死。

Vulkan 这条路也不干净：4GB 卡在 Windows 上留给 Vulkan 的可用堆明显小于 nvidia-smi 报的空闲值，
24 层和 12 层分别在加载和首推时炸掉。

## 四、另外两个「本地」方案为什么也不行

- 官方 `GLM-V` 仓库（`E:\Project\GLM-V-main`）：`requirements.txt` 要 `torch>=2.10` / `transformers>=5.13`，
  权重是 **BF16 19GB**（ModelScope 官方仓库 4 个 safetensors 合计 19.2GB）。
  16GB 内存装不下，4GB 显存更不可能；`bitsandbytes` 4bit 也要 5~6GB 且这台卡没有 CUDA 后端。
- 量化更低（IQ2/IQ3 ≈ 3.5~4.6GB）能塞进显存，但 Vulkan 的 buffer 分配问题不解决，
  仍会在推理时炸；纯 CPU 的 2 tok/s 也不会因为量化变小而变快多少（瓶颈是内存带宽和 6 核算力）。

## 五、可走的三条路

1. **走智谱免费 API（推荐）**：`glm-4.6v-flash` 输入输出全免费，一张图 2~3 秒，
   代码侧已经验通 13/13，只差一把「模型标准 API」的 Key（`scripts\fill_keys.py --vision-key=xxx --check`）。
2. **换更小的本地模型**：`Qwen2.5-VL-3B-Instruct` 的 Q4 GGUF 约 2~2.3GB，能完整放进 4GB 显存，
   llama.cpp Vulkan 跑得动，速度大概能到 10+ tok/s。代价是审核准确率不如 GLM-4.6V-Flash。
3. **换机器跑 GLM-4.6V-Flash**：至少 12GB 显存（Q4_K_M 需 6.5GB 权重 + KV + 视觉塔）；
   那台 12700KF + 3060 12GB 的机器可以，但需要装 CUDA 版 llama.cpp/vLLM。

现状：模型文件保留在本地（7.9GB，未删）；`llama-server` 已停，内存已还给系统（空闲 8.0GB）。
