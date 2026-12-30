# 实时并发量与容量基线（本机实测）

采集时间：2026-11-24，栈 = 单机 Windows + `drama-api`(8100，1 进程) +
`drama-api-8101`(2 workers) + `drama-celery` + `drama-web`(5173) +
Postgres(:5434，`max_connections=100`) + Redis(:6379) + MinIO。

## 1. 当前实时并发（空载）

| 指标 | 实测值 |
|---|---|
| 到 API 的在途 TCP 连接（8100/8101/5173） | 0 |
| Postgres 连接 | 34（active 1 / idle 33），上限 100 |
| Redis 客户端连接 | 119（`connected_clients`），ops ≈ 1/s |
| Celery 队列积压 | 0（`celery`/`default` 队列长度 0） |
| 正在跑的渲染任务 | 0 |

结论：现在没有人访问，业务并发 = 0；留下的全是连接池的常驻空闲连接。

## 2. 实测容量（混合 3 个只读接口）

脚本：`backend/scripts/bench_concurrency.py`（每档 150 请求，混合
`/production/providers`、`/billing/info`、`/dashboard/overview`）。

| 并发 | QPS | p50 | p90 | p99 | 成功率 |
|---|---|---|---|---|---|
| 5 | 96.7 | 24.7ms | 51.5ms | 196ms | 100% |
| 10 | **108.6（峰值）** | 46.6ms | 98.7ms | 370ms | 100% |
| 20 | 107.1 | 100.5ms | 185.9ms | 418ms | 100% |
| 40 | 89.1 | 212.7ms | 652ms | 731ms | 100% |

拐点在 **10 并发上下**；到 40 并发开始排队（p50 翻到 200ms+）但不出错。
这是只读接口的上限，写接口（下单/扣款/建任务）会更早饱和。

## 3. 压测中抓到的两个真问题

### 3.1 `/production/providers` 每次阻塞事件循环 4~6 秒（已修）

根因：`LocalProvider.available()` 会起子进程 `import torch` + 初始化 CUDA，
单次实测 `check_env()` 5.8~7.0 秒；而它在 async 端点里是**同步**跑的，
等于每个请求把事件循环焊死 5 秒。80 并发时整站退化成单请求超时（已复现：
`httpx.ReadTimeout`，同期 Redis 报 `Timeout connecting to server`）。

修法（已生效）：

- `src/core/video_provider.py`：`provider_health()` 加 30 秒 TTL 缓存，冷调用才探测；
- `src/routers/production.py`：`await asyncio.to_thread(provider_health)`，不再占事件循环。

效果：首次 4.9s（缓存未命中），之后 **3~5ms**。回归 `test_production_v2.py` 32/32、
`test_cloud_billing.py` 31/31 均通过。

### 3.2 连接池算术超过 Postgres 上限

- DB：`DB_POOL_SIZE=20` + `DB_MAX_OVERFLOW=20` = 每进程最多 40 条；
  进程共 3 个（8100 一个 + 8101 两个 worker）→ 峰值 **120 > max_connections=100**。
  40 并发档没打满所以没炸，但真高峰会出现 `too many clients` 排队。
- Redis：`REDIS_MAX_CONNECTIONS=50` × 3 进程 = 150 条上限，现在已常驻 119 条。

建议（未改，属于容量取舍）：`DB_POOL_SIZE=15 / DB_MAX_OVERFLOW=10`（每进程 25，
合计 75），`REDIS_MAX_CONNECTIONS=20`；或保留现状把 `max_connections` 提到 150。

## 4. 复跑方式

```
cd E:\Project\ai_drama_saas\backend
..\.venv\Scripts\python.exe scripts\bench_concurrency.py --conc 5,10,20,40 --total 150
```

另附一条随时可看的实时快照命令（Windows）：

```
D:\Dowload\postgresql\bin\psql.exe -h 127.0.0.1 -p 5434 -U postgres -d dh_saas \
  -c "select state,count(*) from pg_stat_activity where datname='dh_saas' group by state;"
```

## 5. 没测到的

- 写接口 / 扣款事务 / 渲染任务入队在高并发下的表现（本轮只压只读）。
- 真实云端 provider（`VIDEO_API_BASE/KEY` 为空）的网络耗时与并发上限。
- 多机水平扩容后的数字：以上全部是单机。

## 6. 容量隐患修复（2026-11-24 晚，已落地并实测）

### 6.1 连接池按预算收敛，不再是「算术运气」

| 项 | 修复前 | 修复后 |
|---|---|---|
| DB 单进程池 | 20 + 20 overflow = 40 | 15 + 5 = 20（`_pool_budget()` 按预算自动收敛） |
| DB 最坏合计 | 40 × 3 = 120 > 100 | 20 × 4 = 80 ≤ 预算 90 < 100 |
| Redis 单进程 | 50 | 50（`worst_case_all_processes=200`，运维可见） |

- `DB_TOTAL_CONNECTION_BUDGET=90`、`DB_PROCESS_COUNT=4`（api 主 + 2 worker + celery）。
  进程数写多比写少安全：算出来只会更紧。
- 池等待超时由「500」改为 **503 + `Retry-After: 2`**：客户端能区分「过载请稍后」和「服务坏了」，
  不会盲目重试打穿。

### 6.2 新增容量观测端点

```
GET /healthz/capacity      # 8100 / 8101 都可用，实测 134ms
```

实测回包（当前现网）：

```json
{"db":{"size":15,"checked_out":0,"max_this_process":20,"processes":4,
       "worst_case_all_processes":80,"budget_per_process":22,"clamped":""},
 "db_budget":{"total":90,"processes":4,"worst_case_all_processes":80,"ok":true},
 "redis":{"connected_clients":84,"max_per_process":50,"worst_case_all_processes":200}}
```

### 6.3 修复后重压（每档 300 请求，成功率 100%）

| 并发 | QPS | p99 |
|---|---|---|
| 20 | 45.1 | 5.8s（providers 冷缓存那一档） |
| 40 | 115.6 | 790ms |
| 80 | 82.6 | 1.27s |

`watch_capacity.py` 采样 217 次：DB 连接峰值 **21**（预算 90），Redis 峰值 127。
读路径有缓存，所以真实压力还没到池上限——这也说明预算是「兜底」而不是「瓶颈」。

### 6.4 附带修掉的四个「挂死」类故障（都是真故障，不是感觉）

1. **`/production/providers` 每请求 4~6 秒并阻塞事件循环**：`LocalProvider.available()`
   每次 `import torch` + CUDA 探测。已加 30 秒 TTL 缓存 + `asyncio.to_thread`，
   修复后首请求 4.9s、后续 3~5ms。
2. **MinIO 上传卡 300 秒**：默认 urllib3 在 503 上按 `Retry-After` 睡眠重试。
   现在所有 MinIO 客户端统一走 `make_minio_client()`（connect 2s / read 10s / 重试 1 次、
   忽略 `Retry-After`），实测失败回落本地 **0.57s**（原 120~300s）。
   项目里 9 处历史裸 `Minio(...)` 构造已全部替换。
3. **导出/审核读不到本地兜底文件**：`fetch_object_to` 现在认 `/uploads/...`，
   导出「素材无法获取」、预审「画面未审」两处真失败链随之消失。
4. **TTS 合成挂死**：edge-tts 的 aiohttp 连接不响应取消，`wait_for` 到点也返回不了
   （实测挂 90 秒+）。改为**子进程 + 超时 kill**，实测 2.59s 返回 200。

### 6.5 新增「镜头超时回收」

`prod_shot` 卡在 `queued/generating` 超过 30 分钟（`PROD_SHOT_TIMEOUT_SECONDS=1800`）
由调度器回收成 `failed` 并退预扣额度（分钟/秒两套都试，幂等）。
没有它：worker 一崩，这条镜头永远 generating —— 预审永远 `shot_not_ready`、重拍永远 409。
实测播种一条 3 小时前的假镜头，`reap_stuck_prod_shots` 返回 1，状态转 `failed` 并写入回收原因。

### 6.6 回归（当轮在 MinIO 降级态下跑通；切回真 MinIO 后已复核，见第 7 节）

`test_production_v2.py` 32/32、`test_timeline_moderation.py` 26/26、
`test_remaining_modules.py` 34/34、`test_volc_moderation.py` 21/21、
`test_cloud_billing.py` 31/31、`test_billing.py` ALL PASS、`test_scheduler.py` ALL PASS。

### 6.7 当前环境遗留（需要人工决定）

- `ai_drama_minio` 容器 `Up (unhealthy)`，写入一律 503、`docker` CLI 调用挂分钟级
  （`docker restart` / `docker logs` 都超时）。**已改走宿主原生 MinIO，见第 7 节**；
  该容器现在不参与任何链路，docker 恢复后可删。
- ~~Postgres 现由 `pg_ctl` 托管（Windows 服务处于 Stopped 且当前权限起不来），机器重启不会自动起库~~
  **已解决（2026-11-25 13:04）**：`postgresql-x64-16` 服务已由用户以管理员身份启动，
  `Status=Running`、`StartType=AUTO_START`，`postmaster.pid` 指向 `D:/Dowload/postgresql/data`、端口 5434，
  即服务实例本身在跑（不再是手工 `pg_ctl`），重启后自动起库。
  `scripts\start_postgres.cmd` + `Postgres5434.lnk` 保留作兜底（`pg_isready` 通过就立即退出，不会二次起实例）。

## 7. 存储与启动链路改造（2026-11-25）

### 7.1 为什么不修 Docker

根因是 WSL 虚拟机僵尸，不是 MinIO 本身：`D:\DockerData\DockerDesktopWSL\main\ext4.vhdx`
被 `vmwp.exe` / `vmmemWSL` 独占（`ERROR_SHARING_VIOLATION`），`sc stop WSLService` 成功、
`taskkill /f /im vmwp.exe` 返回"无法终止进程"、`wsl --shutdown` 退出码 0 但 VM 不退。
hypervisor 层僵尸只能整机重启，重启这条路当时没有生效（`LastBootUpTime` 未变）。
所以存储改成**宿主原生 MinIO**，让对象存储不再依赖 Docker。

### 7.2 现在的事实状态

| 项 | 值 |
|---|---|
| 二进制 | `tools\minio\minio.exe`（从 `dl.minio.org.cn` 下载，`dl.min.io` 该路径 410） |
| 监听 | `127.0.0.1:9005`，console `127.0.0.1:9006` |
| 数据 | `.data\minio\`（日志同目录 `minio.log`） |
| 凭据 | `drama / Drama@2026` |
| 桶 | `drama-assets / drama-audio / drama-bgm / drama-output / drama-script / drama-video / dh-saas / material`，**8 个全部匿名只读** |
| 应用开关 | `.env` 的 `MINIO_ENABLED=true` |

桶策略踩过一个坑：一个 Statement 里混写多个桶的 Resource 会 `MalformedPolicy`，
**必须逐桶单独设**（`s3:GetObject` + `Principal: *`）。`drama-audio` 当时漏设，
表现为 TTS 产物 `urllib3 -> 503` 重试失败、镜头渲染 400（"没有可用出片通道" 的上游是取不到音频）。

### 7.3 `/storage/...` 反向代理

宿主直跑没有 nginx，`MINIO_PUBLIC_BASE=/storage` 拼出来的地址原本 404。
`src/main.py` 新增 `GET /storage/{bucket}/{key:path}`：白名单桶 + `MINIO_ENABLED` 关闭时 404 +
`make_minio_client().get_object` 走线程池 + `StreamingResponse`(64KB 分块) + `Cache-Control: max-age=86400` + ETag。
实测 `save_local_file` 0.44s 落 `drama-assets`、`save_bytes` 0.01s、`GET /storage/...` 读回内容正确。

### 7.4 compose 收口

`docker-compose.yml` 里 `postgres / redis / fastapi / frontend` 都加了 `profiles: ['full']`，
默认 `docker compose up -d` 只起 `minio`；完整容器栈要 `--profile full`。
目的：宿主已有 5434 的 PostgreSQL，容器那套是重复实例，之前 `ai_drama_pg` 一直 CrashLoop。

### 7.5 自启链条

**三层，按可靠性从高到低：**

1. **PostgreSQL**：Windows 服务 `postgresql-x64-16`，`AUTO_START`，开机即起，无需登录。
2. **MinIO + pm2 应用栈**：`scripts\stack_supervisor.ps1` —— 常驻守护进程，每 30 秒探一次
   `9005` / `8100`，不通就拉：MinIO 直接起进程，pm2 走 `resurrect`，还不行再 `pm2 start all`。
   日志 `logs\stack_supervisor.log`。由计划任务 `AIDrama-Stack` 以 SYSTEM 身份在开机 +20 秒拉起
   （`ExecutionTimeLimit=0` 不限时、失败每分钟重启、最多 3 次）。
   **注册需要管理员权限**：`scripts\install_autostart.cmd` 双击即可（脚本内部自动申请 UAC）。
3. **登录兜底**：启动目录的 `MinIO9005.lnk`、`PM2Resurrect.lnk`、`Postgres5434.lnk`，
   对应脚本全部幂等（端口通就退出），即使第 2 层没注册也不会重复起进程。

**冷启动演练（已实测通过，2026-11-25）**：

- 强杀 minio.exe（pid 30812）→ 守护 2 秒内把 9005 拉回（日志 `minio: ready`）
- `pm2 kill`（8100 立刻断）→ 守护 12 秒内 `resurrect` + `start all`，5 个进程全 online，`/healthz/capacity` 正常

**注册状态（2026-11-25）**：任务 `AIDrama-Stack` 已注册。注意 **该任务对非提权令牌不可见**——
`schtasks /query` 报「找不到」、`Test-Path C:\Windows\System32\Tasks\...` 报拒绝访问，
实际原因是权限，不是任务没建。只有管理员窗口能查询。

**身份踩坑：SYSTEM 会把 pm2 从你手里抢走**。第一版用 `/ru SYSTEM` 注册，冷启动演练 PASS
（13:28，SYSTEM 守护 12 秒内把 minio + 5 个 pm2 进程全拉回来）。但副作用立刻暴露：
SYSTEM 起的那只 pm2 daemon 独占命名管道 `\\.\pipe\rpc.sock`，普通用户的 `pm2 list` /
`pm2 restart` / `pm2 logs` 全部 `connect EPERM`，日常运维直接残废。
（`C:\Users\HP\.pm2` 上 SYSTEM 是 `(F)`，读 dump 没问题；问题出在管道 ACL，不在文件权限。）

**改法的实证结论（S4U 也不行）**：改用 S4U 后，任务确实以 HP 身份跑起来、pm2 list 里
user 列显示 HP，演练在管理员的提权窗口里也 PASS。**但在普通（非提权）终端里仍然
`connect EPERM \\.\pipe\rpc.sock`**，而且 `Win32_Process` 数不到那些进程——
因为任务在**服务会话（session 0）**里起进程，管道与进程对桌面会话不可见/不可连。
结论：**只要 pm2 daemon 不是桌面会话起的，你就没法用 `pm2` 命令管它**，SYSTEM、S4U 都一样。

**v1 架构（职责按会话切开，已被 v2 取代）**：

| 层 | 由谁拉起 | 管什么 | 何时 |
|---|---|---|---|
| PostgreSQL | Windows 服务 `postgresql-x64-16` | 数据库 | 开机即起，无需登录 |
| MinIO | 计划任务 `AIDrama-Stack` → `stack_supervisor.ps1 -MinioOnly`（S4U，session 0） | 只看 MinIO(9005) | 开机 +20 秒，无需登录 |
| pm2 应用栈 | 登录启动项 `StackSupervisorUser.lnk` → `stack_supervisor.ps1`（无参数） | MinIO + pm2(8100) | 你登录后 |

v1 的代价：**无人登录时只有 PG + MinIO 在线，业务 API（8100）要等登录后才起**。
这是 pm2 跨会话 IPC 的硬限制，不是配置疏忽。

**v2 架构（生产化，2026-11-25 全部服务化，当前生效）**：

| 层 | 由谁拉起 | 管什么 | 何时 |
|---|---|---|---|
| PostgreSQL | Windows 服务 `postgresql-x64-16` | 数据库 5434 | 开机即起，无需登录 |
| MinIO | Windows 服务 `AIDramaMinio`（NSSM，服务化于 2026-11-25 晚） | MinIO 9005 / 9006 | 开机即起，无需登录 |
| 业务 API | Windows 服务 `AIDramaApi`（8100）、`AIDramaApi8101`（8101） | FastAPI | 开机即起，无需登录 |
| 异步任务 | Windows 服务 `AIDramaCelery` | Celery worker | 开机即起，无需登录 |
| Web 前门 | Windows 服务 `AIDramaWebProxy`（nginx 1.28.0） | 8080：`frontend\dist` + `/api/` + `/ws` + `/sse` + `/storage/` | 开机即起，无需登录 |
| 直播媒体 | Windows 服务 `AIDramaMediaMtx`（MediaMTX v1.21.4） | 1935 RTMP 收流 / 8888 HLS / 8889 WebRTC / 9997 控制 API | 开机即起，无需登录 |
| pm2 | **已退役**（dump 备份 `C:\Users\HP\.pm2\dump.pm2.bak_pre_services`） | —— | 不再使用 |
| 登录启动项 | `StackSupervisorUser.lnk` / `PM2Resurrect.lnk` / `MinIO9005.lnk` 均已改名 `.disabled` | —— | —— |

四个应用服务全部 `Running / Automatic`、进程 `SessionId=0`、`DependOnService=postgresql-x64-16`，
所以「无人登录业务不可用」这个 v1 的取舍已经消失：开机后没有会话也能直接访问 8080。
MinIO 仍在计划任务里（`SessionId=0`，同样与登录无关），改成服务是可选优化，不是必需。

两个守护实例用不同互斥量（`Global\AIDramaStackSupervisor` / `...Minio`），可以并存不打架；
两者都各看各的端口，不会重复拉起。

**端到端验证（2026-11-25 13:50，已通过）**：任务注册串是
`powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "<脚本>" -MinioOnly`
（注意 `-MinioOnly` 必须写在 `-File` **之后**，写在前面 powershell.exe 报未知参数直接退出，
任务管理器仍显示"已运行"，日志里却什么都没有——这个坑踩过一次）。
验证方法：先确认 `powershell.exe` 有 Session 0 实例，然后强杀用户会话里的 minio（Session 7），
service-session 守护在 13:50:12 检测到、13:50:14 就绪，重启后的 minio **落在 Session 0**，
即已脱离登录会话，注销/重启都不会掉。

**真冷重启怎么验**：重启后跑
`powershell -ExecutionPolicy Bypass -File E:\Project\ai_drama_saas\scripts\check_stack.ps1 -ExpectBoot`
自动取本机 `LastBootUpTime` 当基准，要求最后一条 `stack supervisor boot` 时间不早于开机时刻
（等于任务真的在开机阶段触发了），并额外断言 `minio.exe` 的 Session# 为 0（归任务所有、不随登录走）。
输出形如 `[PASS] supervisor booted after startup last=... ref=... delta=...s` 与
`[PASS] minio owned by service session session=0`；任一条不满足则 RESULT 变红、退出码 1。
要手给基准时间用 `-BootAfter "2026-11-25 14:30"`。不加参数时这两条只做 INFO 展示、不计入失败。

**真冷重启实测（2026-11-25，已通过，这是最终判决）**：13:59:33 系统开机（无人登录），
`AIDrama-Stack` 在 13:59:33 + 20s 延迟后 **14:00:12 触发 `-MinioOnly` 守护**，
14:00:14 拉起 minio、14:00:16 ready（开机后约 43 秒 MinIO 可用，全程无人登录）；
14:02:13 用户登录触发启动项 `StackSupervisorUser.lnk`（全模式），pm2 resurrect 把
8100/8101/5173 拉起。最终 `minio.exe` Session# = 0（Services 会话），归任务所有。
`check_stack.ps1 -ExpectBoot` 跑出三条 PASS：
`supervisor booted after startup delta=160s` / `boot task fired after startup delta=38s` /
`minio owned by service session session=0`。

**顺带修掉的坑**：初版用 `tasklist /fo csv` 取 `'Session#'` 列，中文 Windows 下表头是「会话#」，
取值静默为 `$null`，导致重启后误报 `[FAIL] minio owned by service session`（其实 minio 明明在 session 0）。
已改为 `Get-Process.SessionId`，与系统语言无关；并把"开机任务是否触发"单独拆成一条
`boot task fired after startup`（只认 `(minio only)` 那条 boot 行，避免被登录启动项的全模式 boot 行顶替）。

**一键自检**：`scripts\check_stack.ps1` —— 检查 PG 服务 / 6 个端口 / `/healthz` /
`/healthz/capacity` / MinIO live / 任务可见性 / 守护实例数 / 应用进程数，输出 PASS/FAIL，
退出码 0 表示全绿。非提权运行会把任务项标为 `unchecked (needs admin)` 而不是 FAIL。

**不重启也能验证自愈**：`scripts\test_autostart.ps1`（必须管理员运行）——
杀守护 → 杀 minio → `pm2 kill` → 强杀残留 node/python → `schtasks /run AIDrama-Stack`
→ 轮询 150 秒 → 额外检查 `pm2 jlist` 是否不再 EPERM，四项全过才 PASS；
失败会自动用当前管理员账号起兜底守护，不会把环境留在死的状态。

### 7.6 踩到的坑：pm2 重启会丢 PATH

`pm2 restart --update-env` 会继承**当前 shell 的 PATH**。一次重启后 `ffmpeg` 从 PATH 消失，
`provider_health` 直接报 `mock: ffmpeg 不可用`、`local: 内存不足`，所有出片请求 400。
现在 `.env` 里把 `FFMPEG_BIN` / `FFPROBE_BIN` 写死为绝对路径
（`D:/Dowload/MSYS/ucrt64/bin/ffmpeg.exe`、`ffprobe.exe`），不再依赖 PATH。

### 7.7 又踩到一个：11 个 py 文件出现双 BOM

PG 服务起来后跑回归，`test_moderation_gate.py` 直接爆 `SyntaxError: invalid non-printable character U+FEFF`
（`src/models/user.py` 第 1 行）。查字节发现文件头是 `EF BB BF EF BB BF` —— 被写了两次 UTF-8 BOM，
时间戳 `2026/11/25 12:58`。运行中的老进程不受影响（模型早就加载好了），**但下一次重启就会全线起不来**。

全量扫描 `src/` + `scripts/`：11 个文件命中（`core/minio_client.py`、`core/sensitive_filter.py`、
`models/canvas.py`、`models/user.py`、`routers/canvas|danmaku|live|stream|wallet|wallet_record.py`、
`schemas/canvas.py`）。统一剥成无 BOM 的 UTF-8，`import src.main` 与关键链路回归复跑通过。
排查建议：写文件时别用 `utf-8-sig` 追加式写入，或改用编辑器「保存为 UTF-8（无 BOM）」。

### 7.8 生产化三件套：服务化 / nginx 前门 / MediaMTX（2026-11-25 实测）

**1. 应用栈服务化（NSSM 2.24）**

`scripts\install_services.ps1`（+ 自提权 `install_services.cmd`）注册
`AIDramaApi` / `AIDramaApi8101` / `AIDramaCelery` / `AIDramaWeb`，账号 `LocalSystem`，
显式注入 `USERPROFILE/HOME/TEMP/TMP/PYTHONUNBUFFERED/PYTHONUTF8/PYTHONIOENCODING/PATH`
（服务环境没有用户环境变量，缺哪个都会在启动瞬间报错）。日志 `logs\services\<name>.out/err.log`，
10MB 轮转，崩溃 15 秒重拉。回滚 `rollback_services.cmd`（删服务 + 还原 pm2 dump）。
踩到两个坑：① 端口一监听就去读服务状态会拿到 `StartPending`，必须 `WaitForStatus('Running', 90s)` 再判；
② python stdout 非 tty 时是块缓冲，日志 0 字节 → 必须 `PYTHONUNBUFFERED=1`。

**2. nginx 前门（1.28.0，服务 `AIDramaWebProxy`）**

`scripts\nginx\nginx.conf` 跑 8080：`root frontend\dist` + SPA fallback、`/api/` → 8100、
`/ws` 带 Upgrade、`/sse` 与 `/task/stream` 关 buffering、`/storage/` → 9005 剥前缀、
gzip、`/assets/` 30 天 immutable、`client_max_body_size 64m`、`server_tokens off`。
实测 `/` 200、`/production` 200（fallback）、`/assets/*` 带 `max-age=2592000, immutable`、
`/healthz` 200、`/api/v1/production/providers` 401（反代通）、`/storage/does-not-exist/x` 403（到 MinIO 了）。
坑：`worker_processes auto` 在这台 20+ 核机器上起 20+ 进程，反复启停泄漏过 26 个 nginx.exe，已改 `worker_processes 2`（3 个进程）。
装完后 Vite dev（5173）由 `install_web_proxy.ps1` 自动退役。

**3. 直播媒体：MediaMTX v1.21.4 取代 nginx-rtmp 1.14.1**

原来的 `D:\Dowload\nginx\nginx-rtmp-win32-dev` 是 2018 年构建（nginx/1.14.1 + rtmp 模块），
不能当前门（版本太旧、且和 8080 冲突），也不适合对外。改用单文件 MediaMTX，
服务名 `AIDramaMediaMtx`，配置 `tools\mediamtx\mediamtx.yml`：

| 端口 | 用途 | 绑定 |
|---|---|---|
| 1935 | RTMP 收流 `rtmp://<host>:1935/live/<stream_key>` | 全部网卡 |
| 8888 | HLS 播放 `http://<host>:8888/live/<key>/index.m3u8` | 全部网卡 |
| 8889 | WebRTC 播放页 `http://<host>:8889/live/<key>` | 全部网卡 |
| 8554 | RTSP（内网拉流） | 127.0.0.1 |
| 9997 / 9998 | 控制 API / Prometheus 指标 | 127.0.0.1 |

关掉了 `srt`、`moq`（省掉 8890/8892/8893 和自动生成证书）。开 `api: true`（默认是 **false**，
不开就拿不到 `/v3/paths/list`）、`hlsAlwaysRemux: true`。

实测（服务态，非手工进程）：ffmpeg `-re` 推 `testsrc` 到 `rtmp://127.0.0.1:1935/live/svc_test`
→ `/v3/paths/list` 显示 `online=true`、`tracks=["H264"]` 854x480、`state=publish`、`inboundBytes` 持续增长；
`/live/svc_test` WebRTC 播放页 200；m3u8 与切片可下载（见下条关于关键帧）。服务日志
`logs\services\AIDramaMediaMtx.out.log` 有 `is publishing to path` + `is converting into HLS`。

两个必须记住的坑：

1. **`http://127.0.0.1:8889/` 返回 404 是正常的**（站点根没有页面），要探路径播放页 `/live/<key>`，
   自检脚本已按这个写，别再拿根路径判红。
2. **HLS 起播慢/404 的根因是关键帧间隔，不是 MediaMTX**。第一次测试用 ffmpeg 默认 GOP=250 帧，
   25fps 下 10 秒才一个关键帧，于是段切不出来、前几次 m3u8 请求一直挂到超时；
   加上 `-g 25 -keyint_min 25 -sc_threshold 0` 后 **3 秒内 m3u8 就 200**，切片也能拉到（6880 字节）。
   生产推流（OBS）必须把关键帧间隔设成 ≤ 2 秒，默认 2s 就是对的。

后端对得上：`worker_relay.py` 的源地址写死 `rtmp://127.0.0.1:1935/live/{stream_key}`，
正好是 MediaMTX 的路径名，不用改代码；`worker_live.py` 用 `stream.rtmp_publish_url`，
所以后台配推流地址就填 `rtmp://<IP>:1935/live/<stream_key>`。

**统一自检**：`scripts\check_stack.ps1` 已跟随服务清单动态变化——装了 `AIDramaWebProxy` 才查 8080，
装了 `AIDramaMediaMtx` 才查 1935/8888/8889/9997 并额外探测 `mediamtx api /v3`、WebRTC 播放页、
`paths/list`；装了 `AIDramaRtmp`（老 nginx-rtmp）才查 1935。

`-ExpectBoot` 的硬检查分两代（判据是「有没有 `AIDramaMinio` 服务」）：

- 任务+守护代：`supervisor booted after startup`、`boot task fired after startup`（只认 `(minio only)` 那行）
- 全服务代：上面两条降级为 `[INFO] skipped`，改用 `tier processes started after boot`
  （8100/8101/8080/1935/9005 五个监听进程的创建时间都必须晚于本次开机）
- 两代共用：`minio` / `nginx` / `mediamtx` / `api 8100` 四条 `owned by service session`（`SessionId` 必须为 0）

当前全绿基线：

```
[PASS] postgresql-x64-16 / 5434 / 6379 / 9005 / 8100 / 8101 / 8080 / 1935 / 8888 / 8889 / 9997
[PASS] api /healthz + /healthz/capacity, minio health/live
[PASS] web proxy / 、/healthz 、SPA fallback
[PASS] service AIDramaApi/Api8101/Celery/WebProxy/MediaMtx  Running / Automatic
[PASS] mediamtx api /v3 (rtmp=:1935 hls=True webrtc=True) / webrtc portal / paths
RESULT: ALL GREEN  exit=0
```

### 7.9 MinIO 也服务化（2026-11-25 晚，v2 收尾）

v2 里最后一个还挂在「计划任务 + 守护脚本」上的就是 MinIO。现在是
Windows 服务 `AIDramaMinio`（NSSM），`scripts\install_minio_service.ps1` + `.cmd` 一键装：

- 参数：`server E:\Project\ai_drama_saas\.data\minio --address 127.0.0.1:9005 --console-address 127.0.0.1:9006`
- 凭据：从 `backend\.env` 读 `MINIO_ROOT_USER/PASSWORD`，走 `AppEnvironmentExtra` 注入，
  **两个变量必须写在同一次 `nssm set` 调用里**——它是 multi-string，第二次单值调用会把第一次覆盖掉。
- 日志 `logs\services\AIDramaMinio.out/err.log`（10MB 轮转），崩溃 15 秒重启（`AppRestartDelay`）。
- 旧计划任务 `AIDrama-Stack` **禁用而不删除**，XML 先备份到 `logs\backup\AIDrama-Stack.task.xml`；
  回滚 = 启用任务 + `nssm remove AIDramaMinio confirm`。

必须按顺序做，否则会打架：**先禁用任务 → 再杀 `stack_supervisor` → 再杀 `minio.exe` → 才装服务**。
反过来的话，守护每 30 秒探一次 9005，杀完 minio 它立刻重拉，服务启动就抢不到端口。

自检跟着改了两处：

- 服务清单新增 `AIDramaMinio`；`-ExpectBoot` 里区分两代启动链——装了 `AIDramaMinio` 就把
  「supervisor booted / boot task fired」两条降级为 `[INFO] skipped`（任务已禁用，日志不会再长），
  没装则照旧硬检查。
- 新增最强的一条：`tier processes started after boot`，要求 8100 / 8101 / 8080 / 1935 / 9005 的
  监听进程**创建时间都在本次开机之后**，即确实是开机链拉起来的、不是重启前的残留。
  实现上必须用 `Get-CimInstance Win32_Process` 的 `CreationDate`——`Get-Process.StartTime`
  对 session 0 进程在非提权调用下返回空值，五个 tier 会全部误报 `start=`（这个坑当场踩了）。

取舍说清楚：启用服务后**丢掉了 supervisor 那套「端口探活 + 拉起」**，NSSM 只在进程退出时重启；
如果 minio 进程活着但端口假死，NSSM 不管。要做到这层得另加外部探活（HTTP 探 `/minio/health/live`），
当前不装——MinIO 至今没出现过假死。

**实跑结果（2026-11-25 17:37，`logs\elevated_20261125_173713.log`）**：
任务已 `Disabled`（XML 备份 1577 字节），旧 pid 13556 守护 + pid 15468 minio 被清掉，
新 minio `pid=9580 session=0`（17:37:19 创建）；`AppEnvironmentExtra` 里
`MINIO_ROOT_USER=drama` 与 `MINIO_ROOT_PASSWORD=***` 两条都在（一次 multi-string 写入没有互相覆盖），
`Start=2` 自动、`ObjectName=LocalSystem`、`AppRestartDelay=15000`。
数据零丢失：8 个桶 `dh-saas / drama-assets / drama-audio / drama-bgm / drama-output / drama-script / drama-video / material`
全在，`drama-assets` 31 个对象可正常列举。
`check_stack.ps1 -ExpectBoot` 已切到全服务代：`tier processes started after boot 5/5`、
四条 `owned by service session` 全 PASS、`boot task / supervisor` 显示 `[INFO] skipped`，`RESULT: ALL GREEN`。

## 8. 审核失效关闸（fail-closed，2026-11-25）

### 8.1 改之前的语义是反的

之前：`moderation_unverified`（没配审核端点）、`moderation_api_error`（调不通）、
`moderation_fetch_failed`（素材取不到）都只是 `warn`，预审照样给 `approved`。
等于**审核不可用就默认放行**，短剧/AI 生成内容平台这样上架必被驳回。

### 8.2 现在的三态

| 判定 | 条件 | 结果 |
|---|---|---|
| `approved` | 无 major | 镜头置 `approved`，可上架 |
| `pending` | 只有 `moderation_unverified / moderation_api_error / moderation_fetch_failed` | **挂起待人工复核，不放行**，`note` 写明原因 |
| `rejected` | 有真实内容违规（`moderation_rejected`、`sensitive_text`）或规则类（`no_shot` / `shot_not_ready` / `no_ai_label`） | 拒绝 |

开关 `MODERATION_FAIL_CLOSED`（`config.py`，默认 `True`）；关掉就退回旧的放行语义，只作应急回滚。
分类时必须把"没审成"和"内容违规"分开判——第一版把它们混在一起，导致没配 key 时
明明只有 unverified 也被判 `rejected`，回归直接抓出来了。

### 8.3 新增接口

- `GET /production/reviews/pending` → 挂起队列（运营每天看这个，而不是翻剧目详情）
- `POST /production/reviews/{id}/decide` → 人工复核结论（只允许对 `pending` 操作，重复裁决 409，非 approved/rejected 400）
- 提交预审的响应新增 `requires_manual_review` / `publishable`

### 8.4 验证

新增 `scripts\test_moderation_gate.py`（13 项全绿）：自建干净剧目 → 提交预审得 `pending`
→ 队列可见 → 镜头未放行 → 人工复核 `approved` → 镜头放行 → 二次裁决 409。

全量回归（真 MinIO 态）：`test_production_v2.py` 34/34（+2 条新语义断言）、
`test_timeline_moderation.py` 26/26、`test_remaining_modules.py` 34/34、
`test_volc_moderation.py` 21/21、`test_cloud_billing.py` / `test_billing.py` / `test_scheduler.py` /
`test_cloud_task.py` 全通过。
`test_production_v2.py` 原来断言"没 key 也 approved"，属于旧语义，已改成断言 `pending`。

## 9. `/production/providers` 冷缓存 7~120 秒：预热 + TTL 300s + 后台刷新（2026-11-25 晚，实测）

第 3.1 节当时只把阻塞挪进了 `asyncio.to_thread` + 30 秒 TTL，治的是「每次请求都堵事件循环」，
没治「第一次要等」：重启后首个请求实测 12 秒超时，命中缓存 3.1 秒。

### 9.1 根因是一条子进程链

`production.py:list_providers` → `asyncio.to_thread(provider_health)` → `LocalProvider.available()`
→ `src/infer/musetalk.check_env()` → `subprocess.run([python, "-c", probe], timeout=120)`。
那个子进程要 import torch 并初始化 CUDA，实测 4.7~7.1 秒（冷盘更慢）。
所以冷缓存的代价不是一个常数，而是 **7~120 秒之间任意值**（120 是子进程自身的上限）；
配上 30 秒 TTL 且无预热，等于每 30 秒就可能让人干等一次。

### 9.2 改了两处

`backend\src\core\video_provider.py`

- TTL `30` → `300`，并走环境变量 `PROVIDER_HEALTH_TTL_SEC`（改节奏不用改代码，重启即生效）
- `provider_health()` 改成 stale-while-revalidate：新鲜→直接返回；过期→**立刻返回旧值**并起后台线程刷新；从没探过→当场同步探一次
- 新增 `_probe_all()` / `_refresh_async()` / `warm_health_async()`：后台刷新带日志（`provider 健康探测开始/完成 X.Xs`），并做防重入（同时只允许一个刷新线程）

`backend\src\main.py` 的 `startup_event`：调 `warm_health_async()`，启动不等它。

### 9.3 实测数据

进程内（不动服务，直接打函数）：

| 场景 | 耗时 | 结果 |
|---|---|---|
| 无缓存首次 | 4.72s | 返回 `mock=True / local=True / api=False` |
| 缓存新鲜 | 0.00s | 同上 |
| 缓存过期（伪造成 10^6 秒前） | 0.00s | 立刻返回旧值，`warming=True`，5 秒后缓存刷新完成 |

服务态（`scripts\restart_api_services.ps1` 重启 Api / Api8101 / Celery 后）：

- 启动日志：8100 `provider 健康探测开始` → `探测完成 3.6s {'mock': True, 'local': True, 'api': False}`；8101 `4.2s`
- `GET /api/v1/production/providers`（带 token）：8100 连打三次 **0.014 / 0.004 / 0.003 秒**；经 nginx 8080 **0.01 秒**；8101 **0.014 秒**

对比修复前同一端点：冷 12 秒超时、命中缓存 3.1 秒 → 现在稳态 **<20ms**。

### 9.4 剩下的边界（不粉饰）

- 重启后头 3~5 秒（预热线程还在跑）如果正好有人点开页面，仍会等那一次同步探测。
  没做成"返回 checking"，因为前端 schema 里 `available` 只有 bool，塞 `null` 会让前端判断变脏；宁可保留一次性的等待。
- 缓存是**进程内**的：8100 / 8101 / 多 worker 各自预热一份。跨进程共享要上 Redis，当前规模不值。
- `check_env()` 的 `timeout=120` 没动：它是真实环境自检（要验 torch/权重/显存），改小会误报"环境不可用"，只把它挪出了请求路径。

### 9.5 顺手新增的运维脚本

`scripts\restart_api_services.ps1` + `.cmd`（提权）：只重启 python 应用层（Api / Api8101 / Celery），
不动 PG / MinIO / nginx / MediaMTX，改完后端代码用它就行，比 `restart_all_services.ps1` 轻得多。
脚本自带端口探活 + `/healthz` 复验，末尾输出 `RESULT: ALL GREEN / PROBLEMS`。

### 9.6 冷重启验收（2026-11-25 18:12 真重启，已通过）

重启前发现一个会咬人的缺口：服务启动依赖里只有 `postgresql-x64-16`，**没有 Memurai(Redis) 和 MinIO**。
开机时 API 完全可能先起、Redis 还没监听，启动即失败，然后靠 NSSM 的 15 秒重拉兜底，
而 `AIDrama-BootCheck` 正好在开机 +60 秒跑——很容易撞到这段空窗，验收本身就会误报 FAIL。

补法（`scripts\finalize_reboot.ps1`，`sc config <svc> depend= a/b`）：

| 服务 | 现在的依赖 |
|---|---|
| `AIDramaApi` / `AIDramaApi8101` / `AIDramaCelery` | `postgresql-x64-16` + `Memurai` + `AIDramaMinio` |
| `AIDramaWebProxy` | `AIDramaApi` + `AIDramaApi8101`（前门最后开） |

预检（`logs\finalize_reboot_20261125_180641.log`）：8 个服务全 `Automatic / Running`；
`AIDrama-BootCheck` `state=Ready`、`MSFT_TaskBootTrigger:Enabled`、`SYSTEM`、动作指向 `boot_check.ps1`
→ `PREFLIGHT: ALL GREEN`。系统事件 1074 确认排程，18:12:28 完成重启（uptime 清零）。

**开机后由任务自己写下的事实**（`logs\boot_check.latest.log`，`boot_check exit=0 at=2026-11-25 18:14:10`）：

- 11 个端口全通（5434/6379/9005/8100/8101/8080/1935/8888/8889/9997）
- 6 个服务全 `Running / Automatic`
- 4 条硬检查全 PASS：`minio / nginx / mediamtx / api 8100 owned by service session (session=0)`
- `tier processes started after boot 5/5`（8100/8101/8080/1935/9005 的进程创建时间都晚于本次开机）
- `RESULT: ALL GREEN`

人肉复验（开机 4 分钟后）：

| 项 | 结果 |
|---|---|
| `check_stack.ps1` 现场跑 | `RESULT: ALL GREEN` |
| 启动预热日志 | 8100/8101 各一次 `provider 健康探测开始` → `探测完成 6.7s`（冷盘比平时慢，仍不阻塞请求） |
| `GET /production/providers` | **0.018 / 0.004 / 0.004 秒**（local=true） |
| `GET /drama/list` | 0.056 秒，3 部剧目 |
| 前门 `GET :8080/production` | 200，0.00 秒 |
| Postgres | drama=3 / roles=2 / asset=1 / users=2 |
| MinIO | 8 桶、31 对象（`drama-assets` 31），零丢失 |
| Celery | 关机时一条 `Connection to broker lost` 警告，18:12:58 `celery@... ready.`，单次干净启动，无崩溃重拉 |

**又踩一个坑（值得写进规矩）**：`Write` 产出的 `.ps1` 默认**不带 BOM**，
而 `.cmd` 用 Windows PowerShell 5.1 执行时会按 ANSI 读 UTF-8 文件，中文变乱码、连引号都被吃掉
→ 解析失败 → 脚本静默退出，连日志都不留（第一次提权跑就这么白跑了一次，依赖也没改成）。
现在规矩是：**给 5.1 跑的脚本必须存成 UTF-8 带 BOM，并且自己 `Start-Transcript` 落盘**——
提权窗口一关，控制台输出就没了，不落盘等于没跑。
