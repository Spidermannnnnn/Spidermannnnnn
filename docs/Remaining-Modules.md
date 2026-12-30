# 剩余模块补齐（2026-11-24）

本轮把「1 亿 DAU」主线里**已知但没做完的应用层模块**补完，并全部回归验证。原则：
**能跑通 + 不糊弄**——跑不通的地方要么修，要么明确返回「已下线/未配置」，不留假接口。

---

## 一、渲染额度两段式计费（预扣 → 结算 / 退还）

### 为什么必须改
旧逻辑是「提交只校验、成功才扣、失败不扣」：

- 用户在余额够跑 **一次** 的情况下并发提交 N 个任务，全部跑成功再扣 → 扣不动就是**白嫖算力**；
- 调度器回收超时任务时不退额度（因为本来没预扣），但用户看到的是「任务失败、钱没少」的错觉；
- Celery 重试会让同一任务多次进入扣费路径。

### 现在的模型
| 阶段 | 函数 | 流水 `consume_type` | 额度动作 |
|---|---|---|---|
| 提交 | `reserve_render_minutes` | `render_reserve` | `-estimate` |
| 成功 | `settle_render_minutes` | `render`（信息）+ `render_adjust`（差额） | `-(actual - reserve)` |
| 失败/回收 | `release_render_minutes` | `render_refund`（负数） | `+reserve` |

幂等靠 `(task_id, consume_type)` 判断：reserve 查 `render_reserve`；settle 查 `render`；
release 先查 `render`（已结算不退）再查 `render_refund`（已退不重退）。

对账口径：`billing_snapshot()` 里 **`consumed_minutes = Σreserve + Σadjust + Σrefund`**，
不要直接拿 `render` 加总（`render` 只是「实际用量」的信息记录，额度在预扣那一刻就动了）。

### 接线位置
- `src/routers/drama_render.py::create` —— 先落库（pending）+ 写 `tenant_id`，再预扣；预扣失败把任务标 `failed` 并 400，**不留悬空 pending、不产生黑账**。
- `src/tasks/drama_render_task.py` —— 成功 `settle`；异常分支 `release`（退款失败不掩盖原始异常）；节点进度/成功/失败都会 `publish_task_event`。
- `src/core/task_scheduler.py::reap_stuck_render_tasks` —— 回收后先 `release`（已结算自动跳过），再广播 `failed` 事件。

### 顺手修掉的真 bug
1. `drama_render` 落库时**没写 `tenant_id`**，导致任务行 tenant 为 NULL，回收/退款找不到租户 → 现在写成字符串租户号。
2. `tenant_of(user)`：`users` 表没有 `tenant_id` 列，`User.tenant_id` 恒为 0，旧代码把 0 直接当租户去查，**有订阅也查不到订阅**（`/billing/info` 返回 `subscription: null`）。现在统一走 `DEFAULT_TENANT_ID`（现网历史数据都在租户 0）。
3. Celery 里 `asyncio.run()` 每任务一个新 loop，而 asyncpg 连接池是模块级单例 → 第二个任务开始报
   `AttributeError: 'NoneType' object has no attribute 'send'`，表现为「第一个任务成功、后面全部卡住」。
   现在每个任务结束 `await engine.dispose()`（`_render_with_clean_engine`）。

---

## 二、SSE 实时推送（前端两个 EventSource 从 404 变成可用）

前端早就写好了消费端，后端一直没有实现：

| 前端 | 端点 | 期望格式 |
|---|---|---|
| `components/DramaCanvas.vue` | `GET /task/stream/{task_id}` | 默认 `message` 事件，`{progress, status}`，`status==='done'` 可关 |
| `components/TaskNotify.vue` | `GET /sse/tenant/{tenant_id}` | `event: task_update`，`{task_id,status,name,...}` |
| `api/canvas.ts` | `/canvas-batch/..._stream`（另一个接口，未在本次范围内） | — |

实现（`src/routers/sse.py` + `src/core/task_events.py`）：

- **跨进程**：连接表留在进程内（`_TASK_SUBS` / `_TENANT_SUBS`），事件走 Redis 总线
  `bus:task` / `bus:tenant`，所以 Celery worker 里的进度能推到任意一个 API worker。
- 连上立刻推一次**数据库快照**（不是干等）；之后 15s 一次 DB 兜底 + `: ping` 保活；
  总线丢事件也不影响终态。
- 终态（success/failed/cancelled）自动结束流；不存在的 task_id 立刻 `status=not_found` 关流。
- 租户流连上先补最近 20 条历史，否则刚打开的铃铛是空的。
- 鉴权取舍：浏览器原生 `EventSource` 不能带 `Authorization`，这两个端点匿名放行，只吐最小字段
  （task 通过 32 位 uuid hex 不可枚举）。`RateLimitMiddleware` 已把 `/sse`、`/task/stream` 列入豁免（长连接）。
- `GET /sse/_stats` 返回本进程订阅数，用来判断连接是否集中在某个 worker。

---

## 三、9 个未挂载 router：逐个核过再挂

| router | 挂载前缀 | 结论 |
|---|---|---|
| `script_gen` | `/api/v1` | 重写：`AsyncOpenAI` 流式（原同步 client 阻塞事件循环）；补 `save` / `ai-gen` / `tts`；`render` 明确 410 指路异步任务 |
| `h5` | `/api/v1` | 重写：显式字段 dict（原直接回 ORM 对象）+ `click_count` 原子自增 |
| `render` | `/api/v1/render` | 重写：**原实现引用 `RenderTask.tenant_id`，而表里没这列，每个请求必 500**；并且原有 IDOR（用客户端传的 user_id 过滤）→ 现在只认 token |
| `material` | `/api/v1` | 修：`audioread.audio_open(BytesIO)` 必崩（只接受文件路径）→ 临时文件；MinIO 同步调用改线程池；桶不存在先建；列表/上传回显改 dict |
| `tts` | `/api/v1` | 重写：火山凭证缺失时降级 `edge-tts`（本机可跑通）；同步 SDK 进线程池；补 `GET /tts/voices`；桶自动创建 |
| `avatar_rtc` | `/api/v1` | 原样挂载（WS `/api/v1/avatar/rtc`），依赖外部 LivePortrait `:9870`，未启动时不可用（见遗留） |
| `cdn_security` | `/api/v1` | 修：原来**完全匿名可签任意路径** → 现在要登录 + `cdn:sign` 权限 + `expire_sec` 钳到 60~86400 + 路径穿越拦截 |
| `plan_recharge` | `/api/v1/plan` | **重写整份**：原文件引用的列（`Plan.max_render_count/price`、`RedeemCode.used/give_render_count`、`Tenant.plan_id`）**一张表都对不上**，且 `is_admin` 真实字段叫 `is_superuser` → 按真实模型重写为兼容层（`/plan/plan/list` 正是老前端调的路径） |
| `audit` | `/api/v1` | 修：`page/size` 形同虚设 → 真分页 + `total`；ORM 对象改 dict；保留 `audit:read` 权限校验 |

挂载后 openapi 路径数从 117 → **144**，`/api/v1/plan/plan/plan/list` 这类重复前缀已去掉。

---

## 四、验收（全部实跑，不是估计）

| 脚本 | 覆盖 | 结果 |
|---|---|---|
| `scripts/test_render_billing.py` | reserve/settle/release 幂等 + 净额守恒（7 组） | **21/21 通过** |
| `scripts/test_sse.py` | 快照、跨进程总线、终态收口、not_found、租户历史+新事件、`_stats` | **8/8 通过** |
| `scripts/test_remaining_modules.py` | 新挂载 9 个 router + 权限 + 预扣 400 | **34/34 通过** |
| `scripts/test_render_refund_e2e.py` | 真走 Celery：提交即预扣 3 分钟 → 失败 → 全额退回 + `render_refund` 流水 | **连跑两次 6/6 通过** |
| 既有回归 | `test_billing.py`(ALL PASS)、`test_edge_cache.py`、`test_play_url.py`、`test_entitlements.py`、`test_perf_cache.py`、`test_rate_limit.py`(ALL PASS)、`test_scheduler.py --skip-failover`(ALL PASS)、`test_hotspot.py`(ALL PASS，首轮 P50 抖动复跑通过) | 全绿 |
| `scripts/check_wallet_consistency.py` | 余额 vs 流水 | 用户 1/2 均 OK，订单金额无异常 |

关键实测数字：提交即 `20.0 → 17.0`（预扣生效），失败后 `17.0 → 20.0`（全额退回）；
SSE 在「订阅后才 publish」的场景下能收到 `progress=55` 的运行事件，`failed` 后流自动结束。

---

## 五、仍然没做 / 明确留着的口子

1. `bill_records` 表仍 0 行（历史只写 `billing_record` / `wallet_record`），口径没回填。
2. 套餐购买不校验 `sub_account_max`（子账号数没落地）。
3. `PAY_PROVIDER=mock` 之外的真实支付分支没有渲染二维码；CDN 签名算法是占位（`*.drama-saas-cdn.com` 是假域名）。
4. `avatar_rtc` 依赖外部 LivePortrait 服务，未启动即不可用；`services/sse_broadcast.py`、`tasks/render_task_pri.py` 是无人引用的残留。
5. 前端三份死代码（`views/Billing/PlanSubscribe.vue`、`views/Billing.vue`、`views/Dashboard/index.vue`）未删（不擅自删用户文件）。
6. 安全债不变：`SECRET_KEY` 是 dev 值、admin 密码在 README、DB 用 `postgres/root`、MinIO 桶匿名只读。
7. uniapp 观众端仍是 HBuilderX 工程（命令行起不来），未接 WS 弹幕 / SSE。

---

## 六、怎么复跑

```powershell
Set-Location E:\Project\ai_drama_saas\backend
$py = "E:\Project\ai_drama_saas\.venv\Scripts\python.exe"

& $py scripts\test_render_billing.py           # 两段式计费（纯 core 层）
& $py scripts\test_sse.py                      # SSE（打 8100）
& $py scripts\test_remaining_modules.py        # 新挂载路由 + 权限 + 预扣
& $py scripts\test_render_refund_e2e.py        # 真 Celery 预扣→退款（约 20s）
```

前置：`drama-api`(8100)、`drama-api-8101`(8101)、`drama-celery` 三个 pm2 进程在线；
改了 `src/tasks/*` 必须 `pm2 restart drama-celery`，改了路由必须 `pm2 restart drama-api`。

> 注意：`test_billing.py` 会**重置演示订阅的额度**（它是按需求自建/自改租户数据的）。
> 现在租户解析统一落 `DEFAULT_TENANT_ID=0`，也就是演示账号共用的那条订阅；
> 跑完如果发现额度不是 20，执行
> `update user_subscription set remaining_render_minutes=20 where tenant_id=0` 恢复即可。

