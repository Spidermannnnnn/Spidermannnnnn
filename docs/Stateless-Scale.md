# 弹幕 / 实时统计 / 周期调度：无状态化与单副本（4.7–4.8）

> 目标：把「广播」从进程内状态里拿出来，让同一套代码在 **1 进程、4 worker、多实例** 三种部署下行为一致。
> 连接注册表**必须**留在进程内——WebSocket 对象不能跨进程搬，这一点不叫有状态缺陷；
> 真正的缺陷是「广播依赖进程内集合」。

## 1. 改造前的三个硬伤

| # | 现象 | 后果 |
|---|---|---|
| 1 | `ws_danmaku` 收到合法弹幕后只 `send_json({"type":"ok"})` 给发送方，**没有任何广播** | 观众互相看不见弹幕；写进 `live:<id>:danmaku` 的列表也没有读取方 |
| 2 | `finally: await redis.close()` —— 模块级 `aioredis.from_url()` 建的是共享客户端 | **任意一个观众断开就把全局连接池关掉**，之后所有弹幕写入报错，直到进程重启 |
| 3 | `ws_stat_push.active_connections` 是进程内字典，`push_stat()` 直接遍历本进程连接 | 4 worker 的实例里一半观众收不到统计；多实例部署后彻底失效（触发者和订阅者不在一个进程） |

## 2. 改造后的切分

```
                 ┌──────────── instance A (uvicorn, 127.0.0.1:8100) ────────────┐
 ws:/danmaku/1 ──┤ LOCAL_CONNS[1] = {ws_a1, ws_a2}                               │
                 │  收弹幕 → 校验/限流/脱敏 → PUBLISH bus:danmaku ──┐              │
                 │  PSUBSCRIBE bus:* → 本进程连接逐条推送            │              │
                 └─────────────────────────────────────────────────┼──────────────┘
                                                                   │  Redis Pub/Sub
                 ┌──────────── instance B (uvicorn --workers 2, 8101) ──────────┐  │
 ws:/danmaku/1 ──┤ 每个 worker 各自 PSUBSCRIBE，各自持有 LOCAL_CONNS            │◄─┘
                 │ → 收到总线消息后推给自己进程里的观众                            │
                 └───────────────────────────────────────────────────────────────┘
```

要点：

1. **连接留在本地**：`LOCAL_CONNS: dict[stream_id, set[WebSocket]]`，进程内独占，加锁只在增删时。
2. **广播走总线**：`src/core/bus.py` 一个 `PSUBSCRIBE bus:*` 的后台协程，按 channel 分发到注册的处理函数。每个进程只占 **1 条** Redis 连接（不是每条 WS 一条订阅）。
3. **统计事件而不是统计结果**：`push_stat()` 只 `PUBLISH bus:stat {stream_id}`；各实例收到后**先看自己有没有观众**，有才查库 + 推送。N 个实例最多 N 次聚合查询/触发，比「把统计结果塞进消息体广播」更省且口径一致。
4. **弹幕限流桶本来就是 Redis**：现在跨实例天然共享。实测同一个 `uid` 在 8100 发 4 条、8101 发 4 条，第 6 条开始 `rate_limit`（默认 5 条/10s）。

## 3. 可用性设计

| 场景 | 行为 |
|---|---|
| Redis 发布失败 | `publish()` 记 warning 返回 False，**不抛给发弹幕的请求**（丢一条弹幕远好于 500） |
| 订阅断线 | 1→2→4…最大 30s 退避重连；重连成功后自动 `PSUBSCRIBE` 全量 channel |
| Redis 全程不可用 | 弹幕仍写历史列表（失败静默）、仍回 ACK，只是不广播；统计不刷新。功能降级，不雪崩 |
| 历史列表增长 | 每次 `RPUSH` 后 `LTRIM -500..-1` + `EXPIRE 600`，不会无限长 |

**不持久化、接受丢消息**：Pub/Sub 没有堆积能力，订阅者掉线期间的消息会丢。弹幕是对实时性要求高于完整性的数据，掉线重连拿最近 500 条历史补上就够；如果将来要做「不许丢」的礼物/付费弹幕，那是另一条队列（Stream/持久化），不能和这个混。

## 4. 实测（两个独立实例：8100 单进程 + 8101 双 worker）

`scripts/test_ws_bus.py` 全绿：

| 断言 | 结果 |
|---|---|
| 同实例两个观众收到同一条弹幕 | ✅（改造前**一条都收不到**） |
| 8100 的 2 个连接 + 8101 的 2 个连接全部收到 | ✅ 跨进程/跨实例 |
| 消息带 `via`（来源实例标识） | ✅ `hostname:pid` 或 `INSTANCE_ID` |
| 断开 1 个连接后其余连接继续收 | ✅（修掉 `redis.close()` 关共享池的 bug） |
| 弹幕写入 `live:<id>:danmaku` 且末条正确 | ✅ |
| 统计：连上即推 + 跨实例事件投递 | ✅ 两个实例的跨进程订阅者都收到 |
| 同 uid 跨实例合计限流 | ✅ 8 发里 5 `ok` + 3 `rate_limit` |

启动第二个实例（已验证可用；pm2 配置里已加 `drama-api-8101`）：

```powershell
$py = "E:\Project\ai_drama_saas\.venv\Scripts\python.exe"
& "C:\Users\HP\AppData\Roaming\npm\pm2.cmd" start $py --name drama-api-8101 `
  --cwd "E:\Project\ai_drama_saas\backend" -- -m uvicorn src.main:app --host 127.0.0.1 --port 8101 --workers 2
```

回归：

```powershell
# CWD = backend
& ..\.venv\Scripts\python.exe scripts\test_ws_bus.py --a http://127.0.0.1:8100 --b http://127.0.0.1:8101
```

## 5. 边界（别把这里当成"已经无状态了"）

1. **连接注册表仍是进程内**：进程重启，那部分观众需要重连；这是 WebSocket 的固有属性，不是缺陷。要「重启不掉线」得上连接网关（如 Nginx/Envoy 保持连接 + 后端重连）。
2. **`ws_stat_push` 的触发点只有一个**：互动分支命中（`routers/danmaku_branch.py`）。如果将来有别的统计源（礼物、投票），记得也走 `push_stat()`，不要再直接遍历 `active_connections`。
3. **N 实例 = N 次聚合查询**：每个实例只在自己有观众时查，但如果 50 个实例都有人，一次触发就是 50 次 `GROUP BY`。真到量级要把统计做成「定时快照」而不是「事件驱动实时算」。
4. **弹幕广播没有背压**：一个 10 万人直播间的一条弹幕就是 10 万次 `send_json`，广播会占满事件循环。要做万人直播间必须先做「按观众端拉取的时间片合并」或干脆转 SSE/轮询快照，这不是 Pub/Sub 能解决的。
5. **调度（`routers/scheduler.py`）已挂载并实现租约选主**（见第 6 节）；`tasks/render_task_pri.py` 仍是 dramatiq 的残留 stub（实际渲染走 Celery），没被引用，也没删。
6. **CDN/网关要支持 WS 升级**：多实例部署后 `/api/v1/live/*` 不能走只支持 HTTP 的缓存层，需要 LB 支持 WS 且保持连接（sticky 不是必须，因为广播靠总线）。

## 6. 周期任务调度：租约选主 + 卡住任务回收

「调度」这条以前是**空实现**（`core/task_scheduler.py` 里两个 `pass`），而且 `routers/scheduler.py`
没挂载、里面还有 `k.decode()` 在 `decode_responses=True` 下必崩的写法。

现在：

| 能力 | 实现 |
|---|---|
| 多副本只有一个跑定时任务 | `SET sched:leader <instance> NX EX 45`，已是自己就 `EXPIRE` 续约；每 15s 挑一次主 |
| leader 死掉能快速接管 | 另写一个短 TTL 心跳 `sched:leader:hb`（EX 35）。竞争者发现「锁还在但心跳没了」→ Lua 原子 compare-and-delete 清锁再抢，避免干等整个租约周期 |
| job 跨实例去重 | `SET sched:job:<name> ts NX EX interval`，防止 leader 切换瞬间两个实例都跑 |
| 卡住的渲染任务回收 | `pending` 超 30 分钟（worker 没接活）、`running` 超 2 小时（worker 崩了）→ 标 `failed` + 写 `error_msg` + `finished_at` |
| 运维入口 | `GET /api/v1/scheduler/status`（谁是 leader、心跳是否活着、tick、回收数）、`POST /api/v1/scheduler/tick?force=true`（手动跑一轮） |
| 权限 | `scheduler:read` / `scheduler:write`（admin 有 `*`，viewer 403） |

**真接管实测**（两次，不是"删键重新抢"那种弱验证）：

```
① 停掉 8100（leader）→ 等心跳过期
   8101 在 30.6s 成为 leader（holder 换成 8101 的 instance），恢复 8100 后它自动降为 follower
② 伪造死锁：sched:leader=STALE-TEST EX 600，同时删掉心跳
   两个实例在下一轮 tick 内用 Lua 清锁并重新选主，新 leader 心跳立刻恢复
```

回收实测（`scripts/test_scheduler.py`）：造两条假任务（running 超 3 小时、pending 超 1 小时），
leader 手动 tick → `reap_stuck_render_tasks: 2`，两条都变 `failed`，`error_msg` 分别是「执行超时（worker 失联）」和「排队超时（worker 未取任务）」，`finished_at` 已写；非 leader 用 `force=false` 直接被拒（`leader: false`）。

**仍然没有的**：
- 没有真正需要「定时跑」的业务 job（目前只有回收这一类）。要做日报、订阅到期提醒、套餐降级，就往 `tick_once` 里加 job + `_job_due(name, interval)` 去重。
- 没有 Cron 表达式（Celery beat 也没接）。现在只按固定间隔。
- 回收只写库不退款：`running` 超时的任务如果已经预扣了渲染时长，这里**没有**回补额度——因为现在的渲染链根本没用 `check_tenant_limit` / 计费预扣那套，扣费发生在成功之后（`deduct_render_minutes`）。真要接预扣，回收时必须配对释放。

