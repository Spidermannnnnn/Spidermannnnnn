# 创作生产线 v3：多轨时间轴 + 画面级审核 + 本地数字人真实链路

> 基于 v2（资产库 / 分镜 / 局部重拍 / 预审 / Provider 抽象）继续深化。
> 本轮三件事：把 MuseTalk 真接进镜头级链路、加多轨时间轴（转场/字幕/配乐站内完成）、
> 接画面级模型审核并进入发布预审。全部改动已重启生效，回归 26/32/34 全绿。

## 一、结论先行

| 事项 | 状态 | 关键证据 |
| --- | --- | --- |
| 多轨时间轴（表 + 接口 + 合成任务 + 前端） | **完成，实跑通过** | 两镜 4.0s+3.0s → 转场 0.5s → 成片 **6.5s / 1629KB**，抽帧白色像素 1.2%（字幕真烧进去了） |
| 画面级审核（文本 + 抽帧 + 模型三层） | **完成，已接火山方舟** | 黑屏片报 `frame_black/frame_flat` major；未配 key 明确 `moderation_unverified` warn；火山适配器回归 17/17 |
| MuseTalk 接进镜头级链路 | **代码完成，本机跑不出片** | Celery 真路径 4 次尝试全部在 unet 加载段 OOM；已把峰值从 6.5GB 压到 ~3GB（fp16），仍差在可用内存 |

MuseTalk 这条我不打算说成"已接好可用"。代码是通的（TTS→MuseTalk→探时长→落 MinIO 全链在
`LocalProvider.generate` 里），但**这台 15.8GB 机器给不出一次成功出片**，原因和证据见第四节。

## 二、多轨时间轴

### 2.1 数据表 `prod_timeline`

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `tenant_id / drama_id / episode` | int | 唯一索引 `ux_prod_timeline_ep`，一集一条时间轴 |
| `config` | JSON | 转场 / 字幕 / 配乐 / 规格，缺省自动合并 |
| `status` | varchar(16) | `draft → queued → exporting → ready / failed` |
| `task_id / output_url / duration / last_error` | — | 任务追踪、成片地址、时长、失败原因 |

config 形态（前端只写差异项，后端 `merge_config` 补默认）：

```json
{
  "transition": {"type": "fade", "duration": 0.4},
  "subtitle": {"enabled": true, "font_size": 26, "color": "white", "margin_v": 80},
  "bgm": {"url": "", "volume": 0.3},
  "size": "1080x1920", "fps": 30
}
```

### 2.2 接口

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| GET | `/api/v1/production/dramas/{id}/timeline?episode=1` | 读配置 + **轨道预览**（每镜 start/dur、字幕条、配乐、总时长） |
| PUT | `/api/v1/production/dramas/{id}/timeline` | 保存配置；`size` 限三档、转场 0~2 秒，越界 400 |
| POST | `/api/v1/production/dramas/{id}/timeline/export` | 预扣额度 → 入 Celery → 返回 `task_id`；导出中重复提交 409 |

轨道预览时长按**转场重叠**算：`total = Σdur - t×(n-1)`。两镜 4.0+3.0、转场 0.5 → 6.5s，前端时间轴条与成片时长一致。

### 2.3 合成任务 `src/tasks/timeline_task.py`

流水线：取分镜 → 逐条下载 → **归一化** → `xfade` 转场链 → SRT 烧字幕 → BGM `amix` → MinIO → settle。

- 归一化：`scale + pad`（不拉伸，等比加黑边）到目标分辨率、`setsar=1`、`fps=30`、无音轨的补 `anullsrc`。先各自归一化再拼，坏一条只坏一条，不会让整张滤镜图失败。
- 转场：`xfade=transition=fade:duration=t:offset=累计-上一镜`；音轨用同参数的 `acrossfade`，避免音画错位。
- 字幕：按镜头顺序 + 重叠扣减生成 SRT；`subtitles` 滤镜烧制。**Windows 坑已处理**：路径 `\`→`/`，盘符冒号转义成 `\:`，字体显式指定 `Microsoft YaHei`。
- 配乐：`-stream_loop -1` + `volume` + `amix:duration=first`，成片长度不被 BGM 拉长。
- 有配乐时字幕放到混音那一步烧（否则烧两遍）。
- 计费：`TIMELINE_EXPORT_COST_PER_MIN=1.0` 分钟额度/成片分钟，导出失败自动 release。

### 2.4 前端（`Production.vue` 新增 tab「多轨时间轴」）

三轨可视化：视频轨（每镜宽度按时长占比，绿点=已出片）、字幕轨（按台词生成）、配乐轨；右侧配置区可改转场类型/时长/成片规格/字幕开关/字号/边距/配乐地址与音量；`导出成片` 后 2.5s 轮询状态，失败直接显示 `last_error`。分镜表格新增「台词」列，新增镜头弹窗新增「台词」「音色」输入。构建产物 `Production chunk 22.85kB`。

## 三、画面级审核

`src/core/content_moderation.py`，三层缺一层都算没审：

1. **文本层**：台词/提示词过敏感词库（一次加载词库、子串匹配），命中 → major `sensitive_text`。
2. **抽帧层**：按 20%/50%/80% 抽 3 帧，PIL 算亮度均值与标准差；`luma<16` → major `frame_black`；`std<6` → major `frame_flat`（疑似纯色/没内容）。
3. **模型层**：可插拔 HTTP 网关 `POST {MODERATION_API_BASE}/audit`，提交 base64 帧，返回 `{labels, suggestion: pass|review|block}`。`block` → major，`review` → warn；调用异常 → warn `moderation_api_error`。
4. **未配置 key**：返回 `passed=None`，预审记 warn `moderation_unverified` —— 不假装通过，这是合规红线。

接入 `submit-review`：最多审 `MODERATION_MAX_SHOTS=3` 条已出片镜头（控制预审耗时），审核问题带 `shot_id` 一起进 issues，仍按 `score = 100 - major×20 - warn×5` 折算，`major>0 → rejected`。返回体新增 `moderation: {shots_checked, shots_covered, api}`。

实测：黑屏片 → 2 条 major；正常片 → 只有 `moderation_unverified` warn；两镜剧目预审 `score=70`（1 major `shot_not_ready` + 2 warn）。

## 四、MuseTalk 镜头级链路（代码完成，本机跑不出片）

### 4.1 已接通的部分

`LocalProvider.generate`：参考图落地（本地路径 / MinIO / http）→ `tts_generate_sync(台词 or 提示词[:80], 音色)` → `musetalk_infer` → `probe_video` 取时长分辨率 → 返回 `meta{width,height,tts_sec,elapsed,text_len}`。任务侧把 `shot.dialogue`、`shot.voice_id or 角色资产 voice_id` 传进去；`prod_shot` 已加 `dialogue`、`voice_id` 两列。

### 4.2 四次真跑的证据（都走 Celery，非沙箱）

| # | 条件 | 结果 |
| --- | --- | --- |
| 1 | 直连 shell，默认 batch | OOM：分配 88MB 失败 |
| 2 | `MUSETALK_BATCH_SIZE=1` | OOM：1.6MB 失败 |
| 3 | `wsl --shutdown` 后（free 7.4GB） | OOM：22MB 失败（fp32 峰值 6.5GB） |
| 4 | 转 fp16 权重后（free 7.0GB） | OOM：1.6MB 失败 |

日志顺序固定：`加载 dwpose → cuda start → load unet → OOM`。单独测试证明：`UNet(use_float16=True)` 在 free 5.79GB 时能加载成功；inference.py 进程里还要同时压着 dwpose（RTMPose）+ CUDA 上下文 + VAE + whisper，多出 ~2GB，就卡在最后几 MB。

### 4.3 本轮做的两处真实优化

- **fp16 权重**：`scripts/make_musetalk_fp16.py` 逐张量转换（边转边释放，避免二次 OOM），得到 `unet_fp16.pth` 1.58GB；`musetalk/models/unet.py` 改为「按 fp16 默认 dtype 建结构 + 加载 fp16 权重」，加载峰值从 ~6.5GB 降到 ~3GB。已实测单进程加载成功（0.85B 参数，`torch.float16`）。
- **内存守卫**：`LocalProvider.available()` 增加 `VIDEO_LOCAL_MIN_FREE_GB`（默认/`.env` 6.0）检查，不够就直接返回「可用内存 X GB < 需要 6GB，MuseTalk 会在加载 unet 时 OOM；先关掉 Docker/WSL/大内存应用」，不再让任务白跑 40 秒后抛堆栈。`/production/providers` 现在如实显示：

```json
{"local": {"available": false, "reason": "可用内存 3.1GB < 需要的 6GB，..."}}
```

### 4.4 这台机器要跑起来需要什么

- 可用内存（commit headroom）≥ 6GB。当前开 Docker Desktop(WSL ~1.5GB) + 浏览器 + 豆包客户端时只有 3~4GB，`wsl --shutdown` 能到 7.4GB 但也只是勉强够 fp32、不够 fp16+其他模型同时驻留。
- 建议：32GB 内存机器，或出片前停掉 Docker Desktop / WSL / 大内存应用后再跑；`MUSETALK_USE_FLOAT16=true` 保持开启。
- 确认可用后跑一次验收：`POST /production/shots/{id}/rerender {"provider":"local"}`，看 `pm2 logs drama-celery` 里是否出现 `[unet] ... free=XGB` 之后的推理帧输出。

## 五、审核接火山方舟（本轮新增）

选了火山之后，审核模型层落地为 **方舟视觉理解模型**（`src/core/volc_moderation.py`）。

为什么不用 veImageX 智能审核：那套要 `ServiceId` + 先把图上传到图片服务再查任务，对"预审"这个场景太重；方舟是 OpenAI 兼容接口，一次请求拿结论，接入和运维都轻。真要换 veImageX，只需再写一个 provider，审核链路不动。

**请求**：`POST {VOLC_ARK_BASE}/chat/completions`，`Bearer VOLC_ARK_KEY`；system 提示词固定为内容安全审核员（涉黄/暴力/涉政/未成年人/违法违规/极度不适/大字广告），user 消息里带 3 帧 `data:image/jpeg;base64`。

**返回契约**：模型只输出 JSON `{"risk":"none|low|medium|high","labels":[...],"reason":"..."}`。映射：

| 模型判断 | 预审结论 |
| --- | --- |
| `none` / `low` | 通过 |
| `medium` | warn `moderation_review`（进人工复核，不直接拒） |
| `high` | major `moderation_blocked` |
| 输出不是 JSON / 网关异常 | 降 `medium` 或 warn `moderation_api_error`，**绝不当成通过** |

解析层做了脏输出兜底：代码块包裹、前后夹说明文字都能抽出来；实在解析不了按 `medium` 处理。

`/production/providers` 新增 `moderation` 段，一眼看出走的是哪条：

```json
{"provider": "none", "configured": false, "detail": "未配置审核模型，预审只做黑屏/纯色技术校验并记 unverified"}
```

配置（`.env` / `.env.example` 均已补）：

```ini
VOLC_ARK_BASE=https://ark.cn-beijing.volces.com/api/v3
VOLC_ARK_KEY=
VOLC_ARK_VISION_MODEL=
```

回归 `scripts/test_volc_moderation.py` **17/17**：用本地假网关把「请求构造（model/提示词/3 帧 data URI）→ 解析（纯 JSON/代码块/夹文字/不可解析）→ 映射（high→major、medium→warn、none→通过、网关不可达→warn 且 passed=None）→ 未配置→unverified」整条链路跑了一遍。

> 现状：**没有火山 key，所以线上仍走 unverified**。给一个方舟 API Key（以及要用的视觉模型 endpoint，例如 `doubao-seed-1-6-vision-250815` 之类在控制台「在线推理」里创建的那个 ID），我填进 `.env` 重启后就能真调一次，把一次 realized 的审核结果贴给你。

## 六、配置新增

```ini
# 本地数字人
VIDEO_LOCAL_MIN_FREE_GB=6.0
MUSETALK_USE_FLOAT16=true
MUSETALK_BATCH_SIZE=1
# 多轨时间轴
TIMELINE_EXPORT_COST_PER_MIN=1.0
# 画面级审核：火山方舟（key + 视觉模型 endpoint 都填才生效）
VOLC_ARK_BASE=https://ark.cn-beijing.volces.com/api/v3
VOLC_ARK_KEY=
VOLC_ARK_VISION_MODEL=
# 或换通用 HTTP 网关（二选一，火山优先）
MODERATION_API_BASE=
MODERATION_API_KEY=
MODERATION_MAX_SHOTS=3
MODERATION_UNVERIFIED_AS_MAJOR=false
```


## 七、验收

```powershell
cd E:\Project\ai_drama_saas\backend
& 'E:\Project\ai_drama_saas\.venv\Scripts\python.exe' scripts\test_timeline_moderation.py   # 26/26
& 'E:\Project\ai_drama_saas\.venv\Scripts\python.exe' scripts\test_production_v2.py         # 32/32
& 'E:\Project\ai_drama_saas\.venv\Scripts\python.exe' scripts\test_remaining_modules.py     # 34/34
& 'E:\Project\ai_drama_saas\.venv\Scripts\python.exe' scripts\test_volc_moderation.py       # 17/17
```

本轮实测：`26 / 32 / 34 / 17` 全通过；OpenAPI 153 → **155**（新增 timeline 三操作）；额度预扣 0.11 分钟后随导出结算，测试结束已恢复 20；测试数据（episode 98/99 的镜头、时间轴、林晚资产）已清理，`prod_shot=0、prod_timeline=0`。

## 八、遗留与待你拍板

1. **火山方舟要你给两个值**：`VOLC_ARK_KEY`（方舟 API Key）和 `VOLC_ARK_VISION_MODEL`（在线推理里创建的那个视觉模型 endpoint ID）。填完我重启跑一次真审，把真实返回贴给你；在那之前 `providers` 会显示 `configured:false`，预审记 unverified。
2. **本地 MuseTalk 的定位**：要么换 32GB 机器 / 出片前清内存，要么把 local 明确标成「仅演示环境、需 ≥6GB 空闲」的降级选项——现在是后者，`providers` 会如实报不可用。
3. **时间轴还能补的**：逐镜对齐（同一台词跨镜）、字幕断句换行、转场按镜指定类型、BGM 淡入淡出（`afade`）。这四项是体验项，不影响当前成片可用性。
4. **预审耗时**：每镜抽帧 + 3 帧 API 调用，`MODERATION_MAX_SHOTS=3` 下约 3~6 秒；剧目镜头多时建议异步化成独立审核任务（当前是同步在 submit-review 里）。
