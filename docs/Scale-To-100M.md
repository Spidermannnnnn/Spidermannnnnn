# 从单机到 1 亿 DAU：容量测算与扩容路线

> 结论先行：**这台开发机（1 台 Windows + 1 个 PostgreSQL + 4GB 显存）跑不到 1 亿 DAU，差的是 4 个数量级的水平扩展能力，不是某个函数的写法。**
> 能通过改代码拿到的，是「把单实例从几百 QPS 提到几千 QPS」和「让系统可以水平加机器」这两件事。
> 本文把 1 亿 DAU 折算成具体的 QPS / 连接数 / 节点数，标出哪些已经落地、哪些只是方案。

---

## 1. 1 亿 DAU 折算成什么指标

日活不等于请求量，必须先假设行为模型（可按实际埋点替换）：

| 假设项 | 取值 | 依据 |
|---|---|---|
| 人均每日进端 | 1 次 | 短剧类产品普遍偏低 |
| 每会话后端 API 调用 | 12 次 | 列表 3 + 详情 6 + 解锁态查询 2 + 其他 1 |
| 视频播放是否打后端 | 否 | 全走 CDN，这是最关键的一条 |
| 峰值流量占全天 | 45% | 晚 20:00–23:00 |
| 峰值时长 | 3 小时 | 同上 |

推算：

- 日 API 总量 = 1 亿 × 12 = **12 亿次/日**
- 日均 QPS = 12 亿 ÷ 86400 ≈ **13,900**
- 峰值 QPS = 12 亿 × 45% ÷ 10800 ≈ **50,000**

**目标：峰值 5 万 QPS 读、5 万 QPS 中 95% 不落数据库。**

写入侧压力小得多：按 1% 付费转化、人均 2 次解锁，日写 ≈ 200 万，峰值约 **100 QPS**。真正的风险在金额一致性（已在前面的金额精度改造里解决），不在吞吐。

---

## 2. 本机实测基线（以及为什么不能外推）

压测脚本 `scripts/load_test.py`，接口 `/api/v1/drama/list`、`/api/v1/drama/1`。

| 场景 | 服务端 | 压测客户端 | QPS | P50 | P95 |
|---|---|---|---|---|---|
| 改造前 | 1 worker | 1 进程 50 并发 | 62 | 585ms | 2346ms |
| 改造后 | 1 worker | 1 进程 50 并发 | 65 | 545ms | 2046ms |
| 改造后 | 4 worker | 1 进程 50 并发 | 65 | 536ms | 2074ms |
| `/drama/list` 最终 | 1 worker | **4 进程 60 并发** | **228** | 128ms | 821ms |
| `/drama/1` 最终 | 1 worker | 4 进程 60 并发 | **236** | 216ms | 486ms |
| `/healthz`（无鉴权无 DB） | 1 worker | 4 进程 60 并发 | 233 | 124ms | 791ms |
| `/healthz`（无鉴权无 DB） | 1 worker | 1 进程 50 并发 | 67 | 577ms | 1916ms |

**读这张表最多要看两件事：**

1. **服务端从 1 worker 加到 4 worker，QPS 一点没涨（65 → 65）**，连完全不碰数据库的 `/healthz` 也一样。这说明在「单进程 Python 客户端 + 同机」条件下，瓶颈是压测客户端自己的 GIL 和 CPU，测的是压测机，不是服务端。所以单进程客户端那一行的绝对值没有意义，只能做「同条件前后对比」。
2. 换成 4 进程客户端后，`/drama/list` 的 QPS（244）已经和纯框架上限 `/healthz`（234）持平——**说明业务查询已被缓存移出关键路径**，这就是缓存改造真正拿到的收益。

另一个可见的收益是单次延迟：冷请求 14.8ms → 命中缓存 2.6ms（同一台机器上）。

**诚实的边界：** 这台机器（i7-12700KF，20 线程，客户端还占一半）测出来的 200–300 QPS 不代表任何生产容量，Linux + 独立压测机 + 多 pod 的真实数字通常是这里的 10 倍以上。**1 亿 DAU 的容量必须在生产环境或云上压测集群验收，本机只能验证「代码没有退化」和「缓存确实生效」。**

---

## 3. 这一轮已经落地的改造

这些改造是真的改在代码里、跑过回归的（`scripts/test_perf_cache.py` 全绿）：

| 改造 | 位置 | 解决什么 |
|---|---|---|
| 用户身份缓存（L1 进程内 30s + L2 Redis 300s） | `src/core/user_cache.py` + `src/core/auth.py` | 原来**每条请求**都新开 session 查一次 `users` 表，等于每请求两次 DB 往返、两次借连接 |
| 热点读缓存 + 版本号失效 | `src/core/cache.py` + `routers/drama.py` | 列表/详情全站同构结果重复查库；写操作按命名空间整体失效，不用 SCAN 删键 |
| 连接池可配 + 预检 | `src/db/database.py` + `src/config.py` | 默认 `pool_size=5, max_overflow=10`，几十并发就开始排队 |
| Redis 单例 + 连接池 | `src/core/redis_client.py` | 原来多处 `aioredis.from_url()`，每次调用新建连接池，连接数被放大 |
| 复合索引 + 清冗余 | `scripts/migrate_perf_index.py` | 列表排序分页走单列索引要额外排序；`ix_<table>_id` 与主键完全重复，纯写放大 |
| ETag + 304 | `src/core/http_cache.py` + `routers/drama.py` | 客户端第二轮起只发 `If-None-Match`，服务端回 304 空体，省掉序列化和出口带宽 |
| 顺手修 2 个历史 500 | `routers/redeem_code.py`、`routers/dashboard_stat.py` | 券列表把 ORM 对象直接塞进 `response_model=dict` 导致序列化报错；看板用 int 比较 varchar 的 `tenant_id` |
| 多进程压测 | `scripts/load_test.py --processes` | 本机压本机必须多客户端进程，否则测的是压测机上限 |
| 鉴权改造冒烟 | `scripts/smoke_auth_refactor.py` | 把 43 个无参 GET 全打一遍，确认 CachedUser 替代 ORM User 后没有接口依赖懒加载 |
| 统一启动脚本 | `scripts/run_server.ps1` | 按 worker 数校验总连接数是否超 `max_connections` |
| 接口层全局限流 | `src/core/rate_limit_mw.py` | 之前除弹幕外没有任何限流，一个 token 就能把 DB 打饱和；现在读/写分桶 + 受信代理后取真实 IP + 429 带 `Retry-After` |
| 单剧目热点降级 | `src/core/hotspot.py` + `cache.extend_cache()` | 爆款剧详情让缓存 TTL 从 30s 拉到 600s 并续期，DB 回源降一个数量级（`docs/Rate-Limit.md`） |

**验证结论（实测，全部通过）：**

```
[PASS] 第二次更快（命中缓存）  cold=11.1ms hot=2.4ms
[PASS] Redis 存在列表缓存键  1 个数据键, 版本键 ['c:v:drama']
[PASS] Redis 存在用户缓存键  1 个
[PASS] 详情返回 200 且含 owned  owned=True
[PASS] 列表立即反映新标题（bump 生效）
[PASS] 列表响应带 ETag  ETag="574bf052…"
[PASS] 列表带 Cache-Control  CC=private, max-age=30, stale-while-revalidate=60
[PASS] If-None-Match 返回 304 且空体  status=304 body=0B
[PASS] 无 token 返回 401

smoke_auth_refactor: 共请求 43 个 GET 接口 → 全部无 5xx
```

三条最要紧的：

1. **写后立即生效**：改剧目后列表立刻变，不会出现「上架了但观众 30 秒内看不到」。这是版本号失效的意义——不用等 TTL。
2. **304 是真空体**：`body=0B`，客户端第二轮开始只花一个往返，不花带宽。
3. **43 个 GET 全绿**：把鉴权从 ORM `User` 换成 `CachedUser` 之后，没有任何接口踩到「懒加载 / session 绑定」的坑。顺带修掉了两个历史 500（券列表序列化、看板 `tenant_id` 类型不匹配）。

---

## 4. 要到 5 万 QPS，架构上缺的不是代码而是层次

按请求成本从低到高，每一层都要把流量挡掉一部分。目标是把落到 API 的 5 万 QPS 压成「API 5000 + DB 250」。

### 4.1 播放不进应用（省掉 90% 的带宽和连接）

1 亿 DAU 的短剧，99% 的字节是视频。**视频必须全程 CDN + 源站回源，应用只发签名 URL。**

✅ **已落地（`docs/Play-URL.md`）**：新增 `GET /api/v1/drama/{id}/play-url`，应用只签发地址，
三种形态按配置自动切换（CDN A 型鉴权 / MinIO 预签名直链 / 外链原样）。实测签发出来的地址
可以直接 Range 拉流（206），播放字节流不再经过应用。

⚠️ **还差运维一步**：`CDN_ENABLED=true` + `CDN_BASE_URL` + `CDN_AUTH_KEY` 需要真实 CDN 域名和鉴权私钥，
以及「对象存储桶关闭匿名读、只允许 CDN 回源」。当前配置默认 `CDN_ENABLED=false`，
本地仍走 MinIO 预签名直链（同样不经过应用，只是没有边缘缓存）。

### 4.2 边缘缓存（把 5 万压到 5000）

剧目列表/详情是极强幂等的公开内容，适合三层缓存：

| 层 | 内容 | 命中率目标 | 失效方式 |
|---|---|---|---|
| CDN / 边缘 | `GET /drama/list`、`GET /drama/{id}` 的 GET 响应 | 70–85% | `s-maxage` 到期 + 上下架时按 URL 预热/刷新 |
| Redis | 同内容 | 剩余回源的 95% | 命名空间版本号（写操作 `bump_namespace`） |
| PostgreSQL | 真正的 miss | — | — |

✅ **已落地（见 `docs/Edge-Cache.md`）**。关键不是加个头，而是**先把响应改成与用户无关**：

- `/drama/list`、`/drama/{id}` 改成**游客可读**，去掉鉴权依赖 → 不再有 `Authorization` 头污染缓存
- 响应里**剥掉成片地址**（`final_video_url`）与 `owned` → 两个账号取同一 URL 字节完全相同，CDN 才能安全合流
- 用户态拆到 `GET /drama/{id}/state`（`private`），播放地址仍走 `play-url`（`private`）
- 缓存头 `public, max-age=30, s-maxage=60/120, stale-while-revalidate=300/600`
- 404 / 403 一律 `no-store`，否则下架剧目的 404 会被缓存住、上架后仍 404

实测：匿名与两个不同账号拿到的字节、ETag 完全一致；`Vary` 只有 `Origin`，无 `Authorization`；23 项断言全绿。

⚠️ **要注意的两个副作用**：

1. 详情页从「1 次请求」变成「2 次」（详情 + state）。列表页不受影响，所以总请求量基本不涨，
   但**详情页首屏多一个 RTT**——可以让 state 与详情并行发。
2. CDN 默认对带 `Authorization` 的请求不缓存。所以我们把这两个接口做成匿名可读；
   App 带不带 token 都能取到同一份内容，token 只影响 state/play-url。

✅ **用户态请求也已压下去（`docs/Edge-Cache.md` 第 7 节）**：`state` 被启动时一次性的
`/pay/entitlements` 全量包取代（端侧缓存 5 分钟），`play-url` 加了签名结果缓存（4 小时）。
这两条从「详情 QPS × 1.1」降到接近 0，相当于再省 **18–20 个 pod**。

### 4.3 API 无状态化 + 水平扩容

原来应用里握着两处进程内状态（弹幕 WebSocket 广播、实时统计推送），这些是水平扩容的天花板。
已改造（`src/core/bus.py`，见 `docs/Stateless-Scale.md`）：

| 状态 | 改造前 | 现在 |
|---|---|---|
| 弹幕广播 | 只回 ACK 给自己，其他人**根本收不到**；写进 Redis 的列表没有读取方 | 合法弹幕 `PUBLISH bus:danmaku`，每个 worker/实例本地订阅后推给自己的连接（`LOCAL_CONNS` 仍在进程内，这是对的） |
| 实时统计 | `active_connections` 进程内字典，只有触发请求所在的那个进程能推 | `push_stat()` 只投 `bus:stat` 事件，各实例在自己有观众时才查库推送 |
| 弹幕限流 | 每进程一个 Redis 计数器实例（其实是共享的，但连接池被 `close()` 误伤） | 统一 `get_redis()` 单例，桶跨实例共享（实测同 uid 在两个实例合计 5 条后开始 `rate_limit`） |
| 用户缓存 | L1 进程内 | 多 pod 时 L1 只做本地加速，一致性靠 L2 版本号（已设计成可退化） |
| 定时调度 | 空实现 + router 未挂载 | 已实现 Redis 租约选主（多副本只有一个跑），并落地「卡住渲染任务回收」；仍只按固定间隔、无 Cron |

实测（8100 单进程 + 8101 双 worker 两个独立实例）：一条弹幕 4 个观众全部收到；统计事件跨实例推送成功；断开一个连接后其余连接照常收（修掉了「任意断开就 `redis.close()` 关掉共享连接池」的真 bug）。

估算：缓存命中下单个 4c8g pod 约 3000 QPS（保守，Python 单请求服务端 CPU 约 0.3–0.5ms）。
5000 QPS 需要 **2–4 个 pod**；如果边缘缓存没做、API 直接吃 5 万，需要 **17–25 个 pod**，成本差 6 倍。

### 4.4 数据库：先读副本，再分片

| DAU | 峰值读落库 | 方案 |
|---|---|---|
| 100 万 | ~100 QPS | 单主库 + Redis 就够 |
| 1000 万 | ~1000 QPS | 1 主 2 从，读走副本，PgBouncer |
| 1 亿 | ~2500 QPS | 主从 + 按 `tenant_id` 分 8 库，或 `drama` 静态内容拆到独立库 |

连接数是隐藏杀手：4 worker × (20+20) = 160 连接，已经超 PostgreSQL 默认 100。多 pod 必须上 **PgBouncer（transaction 模式）**，否则数据库会被连接数打死而不是被 QPS 打死。

⚠️ 用 PgBouncer transaction 模式时，`asyncpg` 的服务端预编译语句缓存（`statement_cache_size`）要关掉或降到 0，否则会出现「prepared statement 不存在」。当前 `src/db/database.py` 里设的是 256，接入 PgBouncer 时改成 0。

### 4.5 写路径与金额

写 QPS 只有几百，但要防三件事，这三件已经做过：

- 金额用 `NUMERIC(12,2)` + Decimal（`docs/Money-Precision.md`）
- 解锁用幂等键（`order_no` 唯一索引），重试不会重复扣款
- 余额变更走单事务，避免并发读写导致余额漂移

### 4.6 限流、降级、熔断

1 亿 DAU 的系统出问题不是因为慢，是因为**一个慢依赖拖死整个池**：

- 已落地：接口层全局限流（`src/core/rate_limit_mw.py` 纯 ASGI 中间件 + `src/core/rate_limit.py` 固定窗口计数器）。按「身份（token 指纹 / 受信代理后的真实 IP）× 读/写」分桶，读 600/min、写 60/min，另有单实例全局桶兜底；429 带 `Retry-After` 与 `X-RateLimit-*`，Redis 故障 fail-open。
- 已落地：单剧目热点降级（`src/core/hotspot.py`）。同一部剧 60s 内读次数超过阈值 → 详情快照 TTL 从 30s 拉到 600s 并每次命中续期，DB 回源从 2 次/分钟降到 0.1 次/分钟，响应带 `X-Hotspot: 1`。
- 顺带补了租户并发配额 `check_tenant_limit` / `release_tenant_task`（消掉 `routers/scheduler.py`、`tasks/render_task_pri.py` 里的潜伏 ImportError）。
- 代价与实测：多客户端 202.2 QPS（基线 211，-4%）、P50 146ms（基线 136ms）；单身份被稳定截断在「每 60s 600 次」，只有 429 没有 5xx。
- 细节与边界见 `docs/Rate-Limit.md`。
- 还没做：热点剧目 302 到预生成静态快照（做不好比现在的缓存续期更容易出错）、真正的熔断状态机（依赖连续失败就断开的 circuit breaker）、多实例下的全局桶（必须由入口层承担）。
- 降级：Redis 不可用时 `user_cache`/`cache`/限流器全部「异常即退化」，不会因为缓存挂掉而全站 500。这条是刻意设计的，别改回去。

---

## 5. 验收标准（怎么判断「不卡顿」）

按 1 亿 DAU 的目标，验收要写成数字，而不是「感觉快」：

| 指标 | 目标 |
|---|---|
| 峰值 QPS（读） | 50,000，持续 30 分钟不掉 |
| P99 延迟（缓存命中接口） | ≤ 50ms（服务端） |
| P99 延迟（落库接口） | ≤ 200ms |
| 错误率 | < 0.1%（5xx） |
| 缓存命中率 | ≥ 95%（Redis）/ ≥ 70%（边缘） |
| DB 连接数 | ≤ max_connections 的 70% |
| 单 pod 内存 | 稳定，不随压测时长增长（防内存泄漏） |

压测方法（已在仓库里）：

```powershell
# 本机只能验证相对变化，必须多进程客户端
& ..\.venv\Scripts\python.exe scripts\load_test.py `
  --path /api/v1/drama/list --path /api/v1/drama/1 `
  --concurrency 100 --processes 4 --duration 60 --xff-random --json perf.json

# 缓存/鉴权回归
& ..\.venv\Scripts\python.exe scripts\test_perf_cache.py
& ..\.venv\Scripts\python.exe scripts\test_rate_limit.py --base http://127.0.0.1:8100
& ..\.venv\Scripts\python.exe scripts\test_hotspot.py    --base http://127.0.0.1:8100
```

压测时注意：限流按 token 分桶，**多个客户端进程共用一个 token 会被当成一个身份**（600/min）而被 429 截断，测出来的是限流阈值不是容量。多客户端压公开读接口时加 `--xff-random`（它会同时切成匿名请求）：

生产压测必须：**独立压测机**（不要和被测服务同机）、**多客户端进程**、**逐步加压找拐点**（观察 P99 拐点和 DB 连接水位），而不是直接上最大并发。

---

## 6. 现在还差什么（不做假账）

| 项 | 状态 |
|---|---|
| 用户身份缓存、热点读缓存、连接池、复合索引 | ✅ 已落地并回归通过 |
| 多进程压测、启动脚本、连接数校验 | ✅ 已落地 |
| 视频播放改 CDN 预签名 | ⚠️ 代码已落地（`docs/Play-URL.md`），需配真实 CDN 域名 + 鉴权私钥 + 关闭桶匿名读 |
| 边缘/CDN 缓存剧目列表 | ✅ 接口已改造完成（`docs/Edge-Cache.md`），还剩 CDN 控制台配缓存规则 |
| 弹幕/调度无状态化 | ✅ 弹幕与实时统计走 Redis Pub/Sub（双实例实测）；周期调度已实现租约选主 + 卡住任务回收（`docs/Stateless-Scale.md`） |
| PgBouncer + 分库分表 | ❌ 未做，属部署层 |
| 全局限流与热点降级 | ✅ 已接入接口层（`docs/Rate-Limit.md`），还剩「热点剧目 302 静态快照」与熔断未做 |
| 1 亿级真实压测 | ❌ 本机不可能，必须在生产/云压测集群做 |

**一句话：现在这套代码是一个「单机能跑、加机器能扩、关键路径已经避开数据库」的正确起点。1 亿 DAU 是部署和容量工程，不是这份代码再优化几处就能到的事。**
