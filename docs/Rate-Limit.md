# 接口层限流与热点降级（4.6）

> 目标：让「单个客户端 / 单个爆款剧」这两个最容易打崩服务的输入，不会穿透到 DB 和 Redis 热路径；
> 同时在 Redis 故障时**不新增故障点**（限流组件自身必须 fail-open）。

## 1. 改造前的问题

| 问题 | 现状 |
|---|---|
| 除弹幕外没有任何接口层限流 | 谁拿到一个 token 就能把 `/drama/list`、`/drama/{id}` 打到 DB 饱和 |
| 429 语义不完整 | 没有 `Retry-After`、没有配额头，客户端只能盲目重试，反而加剧雪崩 |
| 爆款剧没有降级 | 一部剧被推上热门，详情接口 QPS 瞬时变成全站第一，缓存 TTL 仍是 30s，DB 回源固定 2 次/分钟 |
| 潜伏 ImportError | `routers/scheduler.py`、`tasks/render_task_pri.py` 早就 `import check_tenant_limit`，但函数不存在 |

## 2. 落地的两个模块

| 文件 | 作用 |
|---|---|
| `src/core/rate_limit.py` | `ApiRateLimiter`（固定窗口计数，读/写/全局三桶）+ `check_tenant_limit` / `release_tenant_task` / `tenant_task_usage`（补上调度与渲染任务的租户并发配额，顺手消掉那个 ImportError） |
| `src/core/rate_limit_mw.py` | 纯 ASGI 中间件 `RateLimitMiddleware`，最后一道兜底，新路由无法绕过 |
| `src/core/hotspot.py` | 单剧目热点识别（`hot:drama:<id>:<窗口>`），配合 `cache.extend_cache()` 做快照续期 |
| `src/main.py` | `app.add_middleware(RateLimitMiddleware)` 注册在 CORS **之前**（Starlette 后注册的在外层），所以 429 也带 CORS 头 |
| `src/config.py` / `.env.example` | `RATE_LIMIT_*` 七个、`HOTSPOT_*` 三个配置项 |

### 2.1 为什么是中间件而不是 slowapi / fastapi-limiter

- 这两个都靠「每路由装饰器」，本项目路由分散在十几个模块里挂载，逐个加装饰器必然漏；中间件是兜底，**新加的接口自动被覆盖**。
- 纯 ASGI 实现，请求体零拷贝、成功响应只透传、热路径上只多一条 Redis pipeline。

### 2.2 身份怎么取（只分桶，不验签）

- `Authorization: Bearer xxx` → `u:<token 的 sha1 前 16 位>`：不把 token 明文写进 Redis key；同一账号多端共享配额。
- 否则 → `ip:<客户端地址>`，优先 `X-Forwarded-For` 第一跳。
- **XFF 不是白给的**：只有「直接连过来的对端是可信代理」才认 XFF。
  - 配了 `RATE_LIMIT_TRUSTED_PROXIES`（支持 CIDR）→ 只信这些对端；
  - 没配 → 退化为「对端是回环/内网才信」，公网客户端手写 `X-Forwarded-For: 1.2.3.4` 换身份会被忽略（否则一条 curl 就能绕过全部 IP 限流）。

### 2.3 三个桶

| 桶 | 键 | 默认上限 | 说明 |
|---|---|---|---|
| 读 | `rl:read:<identity>:<window>` | 600 / 60s | GET / HEAD / OPTIONS |
| 写 | `rl:write:<identity>:<window>` | 60 / 60s | 其余方法 |
| 全局读/写 | `rl:g:read:<window>` / `rl:g:write:<window>` | 6000 / 600 | **单实例**口径，兜住「攻击者换 IP 刷」的场景；真正上限应由入口层分摊 |

`window = int(now / RATE_LIMIT_WINDOW)`，键 TTL = window + 10s，不会残留。

实现是固定窗口（`INCR` + `EXPIRE` 一条 pipeline），不是滑动窗口。取舍：固定窗口在窗口边界最多放过 2 倍流量，但省一次往返；限流在这里的作用是「防打崩」，不是「精确计费」，边界抖动可以接受（正文里也不假装它是精确的）。

### 2.4 豁免与降级

- 豁免前缀：`/healthz`、`/openapi.json`、`/docs`、`/redoc`、`/storage`、`/uploads`、`/ws`、`/sse`、`/task/stream`、`/metrics`；`OPTIONS` 预检一律放行（否则预检把读取配额吃光）。
- Redis 异常 → 记 warning 并**放行**。限流器挂了绝不能变成全站 429。

## 3. 429 响应契约

```http
HTTP/1.1 429 Too Many Requests
Retry-After: 27
X-RateLimit-Limit: 600
X-RateLimit-Remaining: 0
X-RateLimit-Window: 60
Cache-Control: no-store
Access-Control-Allow-Origin: *      # 因为中间件在内侧，CORS 在外侧，所以这条仍然有
Content-Type: application/json

{"detail":"请求过于频繁（read 桶），请 27 秒后重试","bucket":"read","limit":600,"window":60,"retry_after":27}
```

`X-RateLimit-Remaining` 只在 429 上带（成功路径不包装响应，避免为了加一个头把热路径变成「复制整个响应体」）。

## 4. 单剧目热点降级

限流按「身份」算，挡不住「几十万真实用户同时看同一部剧」——那是合法流量，只能降级不能拒绝。

1. 每次详情读对 `hot:drama:<id>:<60s 窗口>` 打一次 `INCR`（顺带 `EXPIRE 180`）；
2. 计数 > `HOTSPOT_DRAMA_QPM`（默认 500/min/实例）判定为热点；
3. 热点期间该剧详情快照 TTL 从 `READ_CACHE_TTL`(30s) 拉到 `HOTSPOT_CACHE_TTL`(600s)，且**每次命中都 `EXPIRE` 续期** → DB 回源从 2 次/分钟降到 0.1 次/分钟；
4. 响应头带 `X-Hotspot: 1`，给入口层/CDN 做二次决策的钩子；
5. **不会读到旧数据**：剧目编辑后 `bump_namespace("drama")` 会让整命名空间版本号 +1，旧快照立刻失效（比 TTL 更可靠）。

未做：4.6 里写的「热点剧目 302 到预生成静态快照」。快照要能代表用户可见内容（价格/合规标识），还要处理下架，强行做出来比现在这套缓存续期更容易出错，所以先不做假实现。

## 5. 实测（本机，8100，pm2 托管单进程后端）

### 5.1 限流是否真拦住

单身份（同一 token，60 并发 × 4 进程，15s）：

| 总数 | 放行 | 429 | 429 占比 |
|---|---|---|---|
| 3179 | 1036 | 2143 | 67.4% |

1036 次放行 ≈ 一个窗口的 600 配额 + 跨窗口后的下一段，符合「每 60s 重置 600」的语义。**没有降级成 5xx，只有 429。**

### 5.2 限流对正常流量的代价

多客户端（每 worker 独立身份，60 并发 × 4 进程，20s，`--xff-random`）：

| 指标 | 加限流前基线 | 加限流后 | 变化 |
|---|---|---|---|
| QPS | 211 | 202.2 | -4.2% |
| P50 | 136ms | 146.3ms | +7.6% |
| 错误率 | 0% | 0% | — |

代价就是每条请求多一条 Redis pipeline（`INCR` + `EXPIRE` × 读桶 + 全局桶）。要抹掉这 4% 应该在入口层做（Nginx/网关的 `limit_req` 成本更低），而不是继续在应用里抠。

⚠️ 压测注意：限流按 token 分桶，`load_test.py` 原来 4 个进程共用一个 admin token，等于一个身份 → 会被 600/min 截断（实测 68.6 QPS、67% 429）。所以新增 `--xff-random`，**它同时会切成匿名请求**（公开读接口不需要登录），这样每个 worker 是独立身份，测的才是服务端容量而不是限流阈值。

### 5.3 热点降级是否生效

`scripts/test_hotspot.py`：700 次 `/drama/1`（阈值 500/min）

| 断言 | 结果 |
|---|---|
| 阈值后出现 `X-Hotspot: 1` | 201 次命中 |
| 快照 TTL | 30s → **600s** |
| payload 与冷态一致 | 一致（不是空壳） |
| 计数键 | `hot:drama:1:<窗口>` = 702，带 TTL |
| 延迟 | 冷态 P50 224ms / 热点态 P50 221ms（没退化） |

## 6. 回归脚本

```powershell
# CWD = E:\Project\ai_drama_saas\backend
& ..\.venv\Scripts\python.exe scripts\test_rate_limit.py --base http://127.0.0.1:8100
& ..\.venv\Scripts\python.exe scripts\test_hotspot.py   --base http://127.0.0.1:8100

# 顺带验证没有把老能力改坏（三个脚本默认端口已统一到 8100）
& ..\.venv\Scripts\python.exe scripts\test_edge_cache.py
& ..\.venv\Scripts\python.exe scripts\test_play_url.py
& ..\.venv\Scripts\python.exe scripts\test_entitlements.py
```

`test_rate_limit.py` 覆盖 6 组：读桶打满 → 429（且头齐全、`no-store`）、换身份不误伤、写桶同样生效（401/422 都算「放行到业务层」，只有 429 算拦住）、白名单豁免、Redis 键结构与 TTL、**公网对端伪造 XFF 不换身份**（后三条是纯本地判定，不发请求）。脚本只用编造的 `203.0.113.x` 身份，跑完自己删键，不影响真实客户端配额。

## 7. 边界（别把这些当成已完成）

1. **按 token 分桶 = 一个账号多端共享配额**：用户 A 在两台手机上刷列表会互相挤。要更细就得上「token + 设备指纹」，但那是登录态体系的事。
2. **全局桶是单实例口径**：`rl:g:read` 按进程各算各的；多实例部署后真正的全局上限必须在入口层做。
3. **Redis 是限流单点**：它挂了就 fail-open（等于没有限流）。所以限流不是安全边界，只是过载保护；安全边界仍是鉴权 + 边缘缓存规则。
4. **写桶没有分路由**：登录、支付回调、购买和「改个昵称」共用 60/min。真要防刷，购买/登录应该单列更严的桶。
5. **没有熔断**：本项只做了限流 + 热点降级，没有做「依赖连续失败就断开」的 circuit breaker。DB/Redis 客户端超时与 `pool_timeout` 是现成的，但没有熔断状态机。
6. **热点只覆盖详情**：`/drama/list`、`/pay/entitlements` 没有做热点降级（前者已被边缘缓存覆盖，后者是用户态、按用户分桶天然分散）。
7. **热点统计本身花一条 pipeline**：热点判定和限流是两次 Redis 往返，可以合并成一条（读请求的读桶 `INCR` + 剧目 `INCR`），但会牺牲「限流模块可以单独关掉」的清晰度，暂不合并。
