# CosyVoice3 本地 TTS 落地记录（2026-12-13）

> 对应四线重构 #165 遗留的 CosyVoice3 落地项。记录仓库侧解阻补丁、后端 HTTP 接入、实测结果与本机硬件约束。

## 1. 部署形态与接口契约

CosyVoice v3 以**独立 venv 拉起 OpenAI 兼容 HTTP 服务**（非子进程 CLI），后端经 HTTP 调用：

| 项 | 值 |
|---|---|
| 服务端口 | `8190`（默认 `http://127.0.0.1:8190`） |
| 健康探测 | `GET /v1/models` → 200 即就绪 |
| 合成接口 | `POST /v1/audio/speech` |
| 请求体 | `{ "input": 文本, "voice": 音色名, "response_format": "wav"|"mp3", "speed": 1.0 }` |
| 响应 | 音频二进制流（wav/mp3） |
| 仓库 | `D:\Dowload\CosyVoice-v3-main` |
| 独立 venv | `D:\AI\venv\cv3\Scripts\python.exe`（解释器转发 base Python310） |
| 权重 | `pretrained_models/Fun-CosyVoice3-0.5B`（llm.pt 1.93GB / flow.pt 1.27GB / hift.pt 79MB / 多个 onnx） |

音色为空或未命中内置 spk 时，服务端走 zero-shot 默认参考音（`asset/zero_shot_prompt.wav`）。

## 2. 仓库侧解阻补丁（`D:\Dowload\CosyVoice-v3-main`）

启动失败原始现象：`torch.load(llm.pt)` 抛 CUDA OOM，被 `weights_only=True` 包成 UnpicklingError。逐项定位并修复：

### 2.1 `cosyvoice/cli/model.py`（备份 `model.py.bak_device`）
- 新增 `_resolve_device()`：读环境变量 `COSYVOICE_DEVICE=auto|cpu|cuda`；CUDA 需 `is_available()` 且 `device_count()>0`，否则落 CPU。
- 三处 `self.device` 改用 `_resolve_device()`；CUDA stream / `synchronize()` / `empty_cache()` 条件由 `torch.cuda.is_available()` 改为 `self.device.type == 'cuda'`（避免 ndev=0 时误调 CUDA API）。
- `torch.load(..., weights_only=False)`：官方可信 `.pt`，规避老权重被 `weights_only=True` 判定为不可反序列化。

### 2.2 `cosyvoice/cli/frontend.py`（备份 `frontend.py.bak_cpu`）
- onnxruntime 分词器强制 `CPUExecutionProvider`（原按 `torch.cuda.is_available()` 选 ort-gpu EP，dll 缺失/显存不足初始化失败，报 `bad allocation`）。
- `enable_cpu_mem_arena=False`：关 CPU arena 预分配，压低加载/推理内存峰值。
- `self.device` 走 `_resolve_device()`。

### 2.3 `cosyvoice/cli/cosyvoice.py`（备份 `cosyvoice.py.bak_warmup`）
- 注释 CosyVoice3 构造末尾的 `self.model.warmup()`：启动期 dummy 推理在本机 CPU 上触发访问冲突（0xC0000005）；预热非功能必需，改为首条真实请求惰性预热。CosyVoice2 的 warmup 保留未动。

### 2.4 依赖补全
- `openai-whisper==20250625` 原安装被裁剪（缺 `audio.py/model.py/transcribe.py` 等），`whisper.log_mel_spectrogram` 缺失导致推理报 `module 'whisper' has no attribute 'log_mel_spectrogram'`。
- 处置：`pip install --force-reinstall --no-deps openai-whisper==20250625`（--no-deps 不动 torch），补回缺失模块。

## 3. 后端接入（`E:\Project\ai_drama_saas\backend`）

| 文件 | 改动 |
|---|---|
| `src/infer/cosyvoice.py` | 子进程占位 → **HTTP 客户端**：`check_env()` 探 `GET {BASE_URL}/v1/models`；`tts_infer()` POST `/v1/audio/speech` 流式落盘，按后缀选 wav/mp3，校验非空。未就绪抛 `CosyVoiceError`，不产空音频。 |
| `src/config.py` | 补 `COSYVOICE_BASE_URL`（默认 `http://127.0.0.1:8190`）、`COSYVOICE_TIMEOUT`（默认 180s）；保留 `COSYVOICE_ROOT/COSYVOICE_PYTHON` 兼容旧字段。 |
| `backend/.env` | `COSYVOICE_ENABLED=false` / `COSYVOICE_BASE_URL` / `COSYVOICE_TIMEOUT=180` / `COSYVOICE_VOICE=`。 |
| `src/infer/voice.py` | 收口逻辑不变：`tts_synthesize` 先本地后 edge，未就绪自动回退；显式 `cosyvoice` 未就绪抛 `RuntimeError`。 |

配置口径：
- `TTS_PROVIDER=auto`：先 CosyVoice3，不可用回退 edge-tts；`edge` 强制在线；`cosyvoice` 强制本地。
- `COSYVOICE_ENABLED=false` 时本地链路直接判未就绪，不探测服务。

## 4. 实测结果

- 服务启动：`Model loaded. Sample rate: 24000` / `Application startup complete`，`/v1/models` 返回 200。
- 合成：`POST /v1/audio/speech` 产出 169KB wav（24000Hz 单声道，约 3.5s 音频）；**CPU 单句约 77s（RTF≈20×）**。
- 后端离线探针：开关关 / 服务不可达均判 `ok=False` 并给出原因；未就绪调 `tts_infer` 明确抛错、不写空文件。
- 回归：`pytest tests -q` → **18 passed / 12 skipped / 0 failed**。

## 5. 本机硬件约束（关键结论）

本机：i7-10850H / 16GB RAM / Quadro T2000 4GB。

- **内存不足**：模型 CPU 常驻约 5.37GB；系统其余应用 + 后端/PG/Redis/MinIO 已占约 10GB，空闲仅 1–2GB。加载 llm/flow 阶段峰值即 OOM，进程被静默杀掉（无 Python traceback，退出码 0xC0000005 / 积极拒绝）；服务启动与存活都不稳定。
- **推理过慢**：CPU RTF≈20×，单句 77s，生产不可用。
- **显存受限**：4GB 装不下 llm(1.93)+flow(1.27)+激活，GPU 路线同样 OOM。

> 结论：本机仅够做**链路打通验证**，不具备常驻本地 CosyVoice3 的生产条件。后端 HTTP 接入已与运行时解耦，生产部署无需改代码。

## 6. 启动方式（内存/显存达标环境）

```powershell
cd D:\Dowload\CosyVoice-v3-main
$env:COSYVOICE_DEVICE='cpu'   # 显存充足可改 cuda；auto 按可用性自动选
& D:\AI\venv\cv3\Scripts\python.exe -u openai_server.py --host 127.0.0.1 --port 8190 --model_dir pretrained_models/Fun-CosyVoice3-0.5B
```

后端启用本地 TTS：`.env` 置 `COSYVOICE_ENABLED=true`，`COSYVOICE_BASE_URL` 指向常驻节点（本机或独立 GPU/大内存服务器）。

## 7. 待办 / 风险

1. **生产部署**：CosyVoice3 放到带 GPU / 大内存的独立节点（或容器挂 CUDA 运行时）常驻 8190；后端指过去即可。本机维持 edge-tts 在线回退（`TTS_PROVIDER=auto/edge`）。
2. **服务化托管**：达标环境用 NSSM（Windows）/ systemd（Linux）托管 8190，配健康检查与自动拉起。
3. **文本前端**：wetext 个别 `.fst` 模型偶发 modelscope 403 限流；离线缓存/重试后可用；无前端时退化为基础文本归一化。
4. **内存余量**：本机若要临时跑通，先退出 qoder / 网盘等后台驻留、关停 WSL/Docker 释放内存，并避免同时跑 Wan2.2 / MuseTalk。
5. **样例产物**：探针 wav 位于 `D:\Dowload\CosyVoice-v3-main\_probe_tts.wav`（验证样例，非工程产物）。

## 8. 关键文件
- 后端封装：`backend/src/infer/cosyvoice.py`、`backend/src/infer/voice.py`、`backend/src/config.py`、`backend/.env`
- 仓库补丁：`D:\Dowload\CosyVoice-v3-main\cosyvoice\cli\model.py`、`frontend.py`、`cosyvoice.py`（同目录 `.bak_*` 为回滚备份）
- 健康端点：`backend/src/routers/production.py`（`/providers` → `tts`）
