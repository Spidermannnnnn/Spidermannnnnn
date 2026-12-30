# 边缘缓存：把 5 万 QPS 压成 5000

> 目标：剧目列表/详情这类「全站共用一份」的读请求，不再打到应用。
> 状态：**接口侧已完成并回归通过**；剩 CDN 控制台配缓存规则（第 5 节）。

---

## 1. 为什么不是「加个响应头」那么简单

CDN 只有三个条件下才会缓存一份响应：

| 条件 | 我们原来的状态 | 结果 |
|---|---|---|
| 请求 URL 与响应内容一一对应（与用户无关） | ❌ 列表/详情都要登录，响应含 `owned`（当前用户是否已解锁） | 每个用户一份缓存，等于没缓存 |
| 响应里没有 `Set-Cookie` | ✅ 本来就没有 | — |
| 请求不带 `Authorization`（或 CDN 侧显式忽略） | ❌ App 每个请求都带 token | CDN 默认**不缓存**带鉴权头的请求 |

所以真正的工作量是**把「公共内容」和「用户态」拆开**，加头只是最后一步。

## 2. 拆分方案

| 接口 | 可见性 | 内容 | 缓存策略 |
|---|---|---|---|
| `GET /api/v1/drama/list` | 游客可读 | 剧目卡片列表（无成片地址） | `public, max-age=30, s-maxage=60, stale-while-revalidate=300` |
| `GET /api/v1/drama/{id}` | 游客可读 | 标题/封面/简介/价格/试看时长/AI 标识，**不含 `final_video_url`、不含 `owned`** | `public, max-age=30, s-maxage=120, stale-while-revalidate=600` |
| `GET /api/v1/drama/{id}/state` | 需登录 | `{owned, price, free_preview_sec, ai_generated}` | `private, max-age=10`（端侧短缓存，不进 CDN） |
| `GET /api/v1/drama/{id}/play-url` | 需登录 | 签名后的播放地址 | `private, max-age=60` |

### 为什么必须剥掉 `final_video_url`

详情接口一旦对游客开放，响应里如果还带成片地址，等于**把全站付费剧的直链公开给任何人**——
付费墙瞬间失效，而且 CDN 还会把这份「含直链」的响应复制到全国边缘节点。
所以公开投影里只有展示字段，播放地址只能通过 `play-url` 签发（它会校验解锁状态）。

### 为什么要单独拆 `state`

`owned` 是用户态。混在详情里有两个后果：详情不能缓存；
如果硬用 `Vary: Authorization` 区分，CDN 会按每个 token 各缓存一份，命中率归零。
拆开后详情是全国共用一份，`state` 只有一条按 `(user_id, drama_id)` 复合索引的查询。

**代价**：详情页从 1 次请求变成 2 次，首屏多一个 RTT。建议客户端并行发这两个请求
（uniapp 的 `player.vue` 目前是顺序发的，可再优化）。

## 3. 缓存时长的取值理由

| 参数 | 值 | 理由 |
|---|---|---|
| 列表 `s-maxage=60` | 1 分钟 | 新剧上架最迟 1 分钟出现在全国列表，运营可接受 |
| 列表 `stale-while-revalidate=300` | 5 分钟 | 源站抖动时边缘继续用旧副本，同时后台异步回源刷新，**这是命中率的关键** |
| 详情 `s-maxage=120` | 2 分钟 | 详情几乎不变；下架依赖 404 `no-store` 兜底 |
| `max-age=30` | 30 秒 | 端侧缓存，比 s-maxage 短，避免 App 长期不刷新 |

写操作（新建/改剧目/上下架）仍然会 `bump_namespace("drama")` 立刻让 **Redis** 失效，
但 **CDN 上的副本只能等 s-maxage 到期**——这一点无法用版本号解决。

## 4. 实测（本机 8100，`scripts/test_edge_cache.py`，23 项断言全绿）

| 验证项 | 结果 |
|---|---|
| 匿名读列表 / 详情 | 200，无需 token |
| 两个不同账号（admin / viewer）取同一 URL | **字节完全相同**（1146/1146/1146），ETag 相同 |
| 列表 `Cache-Control` | `public, max-age=30, s-maxage=60, stale-while-revalidate=300` |
| 详情 `Cache-Control` | `public, max-age=30, s-maxage=120, stale-while-revalidate=600` |
| `Vary` | 只有 `Origin`，**不含 `Authorization`** |
| `Set-Cookie` | 无 |
| 公开详情字段 | `ai_generated, ai_label_text, cover, desc, description, filing_no, free_preview_sec, id, price, status, title` |
| `state` / `play-url` | 401（匿名）、`private`，不进共享缓存 |
| 404 | `Cache-Control: no-store` |
| 下架剧目（status=draft） | 详情 404，公众无法枚举；还原后恢复 200 |
| 播放地址 & ETag 全量回归 | `scripts/test_play_url.py` 13 项全绿 |

顺带修的坑：`test_perf_cache.py` / `test_play_url.py` 直接用 `python scripts\x.py` 跑时
`sys.path[0]` 是 `scripts\` 而不是 `backend\`，`import src` 必失败 → 两个脚本都加了
`sys.path.insert(0, parents[1])`。

### 压测（本机，**不代表生产**）

| 场景 | QPS | P50 |
|---|---|---|
| `/drama/list` 匿名，1 worker，60 并发 4 进程 | 211.0 | 136ms |
| `/drama/1` 匿名，1 worker | 210.7 | 136ms |
| `/drama/1/state`（需登录），1 worker | 201.7 | 287ms |
| `/drama/list` 匿名，**4 worker** | **179.8** ← 反而更低 | 187ms |

4 worker 比 1 worker 更慢，说明瓶颈在**本机 CPU 争抢**（压测客户端与 4 个 worker 抢同一颗 i7），
不是应用本身。所以这组数字只能看相对变化，不能外推。

## 5. CDN 控制台要配的 6 步

1. **回源域名**：指向应用（要求源站保留 `Host` 与路径）。
2. **缓存规则**（按路径前缀）：
   - `/api/v1/drama/list` → 遵循源站 `Cache-Control`，缓存 key = 完整 URL（含 query）
   - `/api/v1/drama/*`（详情，**不含** `/state`、`/play-url`）→ 同上
   - `/api/v1/drama/*/state`、`/api/v1/drama/*/play-url` → **不缓存**
3. **忽略参数**：只保留 `status`、`page`、`size` 三个业务参数；其余（`_t` 时间戳、埋点参数）从缓存 key 里剔除，
   否则每次冷启动都会被当成新 URL。
4. **忽略请求头**：对上述两条路径忽略 `Authorization`（内容已与用户无关，见第 4 节实测）。
5. **`Vary` 处理**：源站会带 `Vary: Origin`（CORS 中间件自动加）。如果 App 固定一个 Origin，
   影响可忽略；若多端多 Origin，建议在 CDN 侧忽略 `Origin` 参与缓存 key，否则命中率按 Origin 数除。
6. **刷新**：运营上架/下架后，除等 `s-maxage` 到期外，可调 CDN 的 URL 刷新 API 立即预热：
   `POST /api/v1/drama/list`（各分页）+ `GET /api/v1/drama/{id}`。

目录刷新也可用，但会把 `/state`、`/play-url` 一起刷新——它们本来就不缓存，无害。

## 6. 容量：5 万 QPS 需要几个 pod

```
原始 5 万 QPS（大概率命中列表/详情）
   ↓ CDN 命中 85%（保守 70%）
源站 7,500（保守 15,000）
   ↓ Redis 命中 95%
落库 ~375–750 QPS  ← 单主库 + 连接池完全扛得住
```

按 4c8g pod ≈ 3000 QPS（缓存命中场景，保守估计）：

| 方案 | 所需 pod |
|---|---|
| 有边缘缓存 | **2–3 个** |
| 无边缘缓存 | **17–25 个** |

`state` 与 `play-url` 不可缓存，但它们**不等于详情 QPS**：

| 接口 | 真实请求量 | 说明 |
|---|---|---|
| `state` | ≈ 详情 PV | 每进一集查一次（曾经的写法） |
| `play-url` | ≈ **播放次数** | 只有点了播放才调；短剧列表页大量滑过不播，转化通常 10–20% |

所以详情 5 万 QPS 时，`state` 5 万 + `play-url` 0.5–1 万 ≈ 5.5–6 万额外 QPS，按 3000 QPS/pod 需 18–20 个 pod。
**第二轮改造后（第 7 节）这个数字降到接近 0**：`state` 被启动时一次性的 `entitlements` 取代，
`play-url` 加了结果缓存。

## 7. 第二轮：把「不可缓存」的用户态请求也压下去

第 6 节的结论是：`state` 和 `play-url` 不能上 CDN，它们才是真正的成本项。第二轮的处理思路不是让它们可缓存，
而是**让它们不被调用**。

### 7.1 用户态合并成一个「启动包」

新增 `GET /api/v1/pay/entitlements`：

```json
{ "user_id": 1, "username": "admin",
  "owned_drama_ids": [1, 2],
  "purchased_drama_ids": [2],
  "free_drama_ids": [1] }
```

- `private, max-age=300`：App 启动取一次，本地存 5 分钟
- 单集「是否解锁」从此是**纯本地数组判断**，不再产生请求
- 购买成功后客户端主动清缓存 + 重新拉一次

`/drama/{id}/state` 保留，但降级为兜底（本地没有全量包时的单集查询），并在服务端与 `play-url`
共用同一个 Redis 键 `c:owned:<ver>:own:<uid>:<did>`，两条接口重复访问同一部剧只查一次库。

### 7.2 播放地址结果缓存

`play-url` 的签名结果按 `(user, drama, 原始地址指纹, CDN 配置指纹)` 缓存：

- TTL = `PLAY_URL_EXPIRE - 300`（默认 4 小时减 5 分钟），保证返回出去的地址至少还能用 5 分钟
- 短剧用户反复进同一部剧是高频行为，重复播放从此零查库、零签名
- 改 CDN 配置（`CDN_ENABLED` / `CDN_BASE_URL`）会自动换 key，不需要手动 flush

### 7.3 客户端

`uniapp-client/pages/player/player.vue`：

- `loadUnlocked()`：本地 `dh_entitlements`（5 分钟）→ 远端全量包 → 单集 `state` → `/pay/owned` 四级兜底
- `readPlayUrl()` / `writePlayUrl()`：按 `dh_play_url_<id>` 存签名地址与 `expires_at`，
  **提前 60 秒失效**，有效期内重复进剧不再请求
- 购买成功后清掉该剧的地址缓存与全量包，强制重签

### 7.4 实测（`scripts/test_entitlements.py`，17 项断言全绿）

| 验证项 | 结果 |
|---|---|
| `entitlements` 匿名 | 401 |
| 登录后返回全量包 | `owned=[1,2]`、`free=[1]` |
| 缓存指令 | `private, max-age=300, stale-while-revalidate=600` |
| 幂等 + ETag / 304 | 字节一致，`304` 空体 |
| Redis | `c:owned:*:ent:*` 存在 |
| `play-url` 两次 | **返回同一地址**：首次 28.5ms → 二次 **5.4ms** |
| 签名缓存 TTL | `14100s`（= 14400 − 300），不会返回已过期地址 |
| 购买后 bump | 缓存立即重算，ETag 不变（客户端不会白刷） |

压测（本机上限约 210–230 QPS，收益被机器天花板掩盖，只能证明没变慢）：

| 接口 | 改造前 | 改造后 |
|---|---|---|
| `/drama/{id}/play-url` | 213.7 | 220.2 |
| `/pay/entitlements` | — | 228.2 |

真正的收益是**调用次数**：`state` 从「每集一次」变成「每用户每 5 分钟最多一次」，
`play-url` 从「每次进详情一次」变成「每 4 小时一次」。按详情 5 万 QPS 算，
这两条从 5.5–6 万 QPS 降到接近 0，**省下的 18–20 个 pod**。

### 7.5 这一轮的边界

1. **免费剧目变化靠 bump**：后台改价格/上下架/新建/删除剧目时，除 `drama` 外现在也会 bump
   `owned` 与 `playurl`，所以「免费剧自动解锁」的集合会立即刷新；绕过接口直接改库不会。
2. **端侧缓存意味着解锁状态最多滞后 5 分钟**：购买后靠客户端主动清缓存兜住，
   如果用户在两台设备上买，另一台最长 5 分钟后才同步。
3. **签名缓存 4 小时**：同一用户同剧反复播都拿同一地址，这是刻意的；但如果做「单次播放一签」的水印追踪，
   就得关掉这层缓存。
4. **购买后失效只验证了链路**：`pay_create` 的 bump 已验证生效，但没有做真实扣款购买（避免动钱包数据）。

## 8. 已知边界（不做假账）

1. **下架生效有延迟**：CDN 副本要等 `s-maxage`（列表 60s / 详情 120s）。紧急下架必须调 CDN 刷新 API。
2. **`Vary: Origin`** 会让边缘按 Origin 分桶，命中率下降。要么 CDN 忽略该头，要么收敛端上 Origin。
3. **详情页多一次请求**：列表页不受影响；详情页首次进（本地没有 entitlements 时）多一个 RTT，
   稳态后是纯本地数组判断。这一条只影响首屏，不影响服务端容量。
4. **试看限制仍是客户端 `#t=0,N`**：抓包拿完整地址仍可看完，与边缘缓存无关，属另一笔技术债（HLS AES-128）。
5. **404 依赖 `no-store`**：如果 CDN 侧配置了「忽略源站 Cache-Control 强制缓存 4xx」，剧目上架后会继续 404。
6. **本机压测不可信**：多 worker 反而降速，说明测的是机器不是服务。要真实数字必须独立压测机 + 逐级加压找拐点。

## 9. 复跑

```powershell
# CWD = E:\Project\ai_drama_saas\backend
& ..\.venv\Scripts\python.exe scripts\test_edge_cache.py --base http://127.0.0.1:8100   # 23 项
& ..\.venv\Scripts\python.exe scripts\test_entitlements.py --base http://127.0.0.1:8100 # 17 项
& ..\.venv\Scripts\python.exe scripts\test_perf_cache.py --base http://127.0.0.1:8100   # 21 项
& ..\.venv\Scripts\python.exe scripts\test_play_url.py --base http://127.0.0.1:8100     # 13 项
& ..\.venv\Scripts\python.exe scripts\smoke_auth_refactor.py --base http://127.0.0.1:8100
```

`test_edge_cache.py` 会临时把一部剧改成 `draft` 验证 404，**结束时会还原**（`try/finally`）。
若中途 Ctrl+C 打断，请手动 SQL 改回 `status='published'`。
