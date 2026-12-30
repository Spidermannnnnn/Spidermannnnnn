# 双计量改造：本地出片「分钟」 与 云端出片「秒」

一句话：把原来一套「渲染分钟」拆成两套互不相通的额度，云端按秒单独卖，
否则云端成本（约 36 元/分钟）会把任何按月套餐的毛利吃穿。

## 1. 为什么必须拆

来自 `docs/Profit-Model.md` 的真实成本：

| 通道 | 成本 | 折算每分钟 |
|---|---|---|
| 本地 GPU（4×实时，乐观） | 0.14 元/分钟 | 0.14 元 |
| 本地 GPU（12×实时，保守） | 0.28 元/分钟 | 0.28 元 |
| 云端 Seedance 2.5 flash 720p | 0.99 元/秒 | 59.5 元 |
| 云端 2.0 mini 720p | 0.605 元/秒 | 36.4 元 |

套餐毛利（本地出片）：99 元 91%、299 元 86%、899 元 81%；全云端出片则是
−2083 / −10613 / −42750 元。99 元套餐的毛利只够买约 2.5 分钟云端成片（占额度 4%）。

所以：本地额度按分钟扣、云端额度按秒扣，两套账各自预扣、各自结算、各自退还。

## 2. 数据与常量

DB（`dh_saas`）：

- `user_subscription.remaining_cloud_seconds double precision DEFAULT 0`
- `plans.cloud_seconds integer DEFAULT 0`，回填：免费 0 / 基础 30 / 专业 120 / 企业 600
- `billing_record.consume_seconds double precision DEFAULT 0`
- `redeem_code.add_cloud_seconds double precision DEFAULT 0`

`src/config.py`：

```
CLOUD_COST_PER_SEC   = 0.605   # 火山 2.0 mini 720p 成本锚点
CLOUD_PRICE_PER_SEC  = 1.8     # 售价，毛利约 66%
CLOUD_MIN_PURCHASE_SEC = 10    # 单次起购
```

流水类型命名：`cloud_reserve`（预扣）/ `cloud`（结算）/ `cloud_refund`（退还）/
`cloud_adjust`（多退少补）/ `cloud_grant`（套餐或购买发放）。
meter 取值：`minutes`（本地）/ `cloud`（云端）。

## 3. 代码落点

- `src/core/billing.py`：`reserve_cloud_seconds / settle_cloud_seconds /
  release_cloud_seconds / add_cloud_seconds`，以及统一分派
  `reserve_for_meter / settle_for_meter / release_for_meter`；
  `billing_snapshot` 增加 `remaining_cloud_seconds / by_type_seconds / consumed_cloud_seconds`。
  秒数不足抛 `QuotaError`，文案里直接给出购买入口与单价。
- `src/routers/production.py`：`_enqueue` 先 `resolve_provider(payload.provider)`，
  失败即置镜头 failed 并返回 400（**在预扣前失败，不会白扣额度**）；
  `meter = METER_CLOUD if prov.name == "api" else METER_MINUTES`；
  云端取 `amount = max(1.0, duration_sec)`（秒），本地仍按分钟估算；
  返回体新增 `meter / estimate_minutes / estimate_cloud_seconds / charged_by`。
  `/production/providers` 的 `cost` 段暴露 `cloud_price_per_sec / cloud_cost_per_sec /
  cloud_margin / cloud_min_purchase_sec / charged_by`。
- `src/tasks/prod_shot_task.py`：`meter` 作为任务入参贯穿（默认 `minutes` 兼容旧任务），
  结算走 `settle_for_meter`、失败走 `release_for_meter`。
- `src/core/video_provider.py`：auto 顺序改为 `local → api`，云端只能显式
  `provider="api"` 触发（并显式按秒计费）。
- 购买入口（两处同口径）：`POST /api/v1/billing/cloud-seconds/buy`、
  `POST /api/v1/subscription/cloud-seconds/buy`；单价查询 `GET /api/v1/subscription/cloud-price`。
- 套餐发放同步写秒数：`routers/billing.py` 的 `buy`、`routers/subscription.py` 的 `buy`、
  `routers/plan_recharge.py` 的 `_grant_plan`（含管理员建套餐时的 `cloud_seconds`）、
  `routers/redeem.py` 与 `plan_recharge` 的兑换码发放。
- 前端：`frontend/src/views/Subscription.vue` 分两栏显示「本地出片额度（分钟）」与
  「云端出片额度（秒）」，并有「购买云端秒数」输入框 + 实时算价。

## 4. 验收（全部真跑）

`scripts/test_cloud_billing.py`（31 项，全过）：单价/下限/余额不足/买 10 秒=18 元/
秒数到账 + 幂等预扣 / 3 秒结算退回 2 秒 / 已结算不退 / 失败退还 / 重复退还 /
套餐开通送 30 秒 / 回滚干净。

`scripts/test_cloud_task.py`（19 项，全过）：真跑 Celery 任务体 ——
买 20 秒（36 元）→ 任务成功扣 5 秒且**分钟额度一分未动** → 写 `cloud` 流水；
预扣 4 秒后 provider=api 未配置导致失败 → 4 秒全额退回 + `cloud_refund` 流水。

接口级：`POST /production/shots/{id}/render`（provider=mock）返回
`meter=minutes / estimate_minutes=0.05 / charged_by=render-minutes`，
真出片 `status=ready`、`output_url=/storage/drama-assets/shots/....mp4`。

回归：`test_production_v2.py` 32/32、`test_timeline_moderation.py` 26/26、
`test_remaining_modules.py` 34/34、`test_volc_moderation.py` 21/21、`test_billing.py` ALL PASS。
改动过程中真实抓到并修掉一个回归：`production.py` 替换 import 时漏了
`reserve_render_minutes`，时间轴导出直接 500 —— 已补回，导出链恢复 26/26。

## 5. 还没做 / 做不了

- **真实云端链路未连通**：`VIDEO_API_BASE / VIDEO_API_KEY` 本机为空，
  显式 `provider="api"` 目前必然 400「没有可用出片通道」。上面云端任务级的验证
  用的是 mock provider 走 `meter="cloud"` 的结算路径，不是真实火山调用。
- 云端 1.8 元/秒是否被市场接受没有依据，只有成本侧硬数据。
- 免费体验版 `cloud_seconds=0`：想试云端必须先买秒数。
- 兑换码、代金券、CPS 分成的结算尚未把「云端秒数」纳入口径核算。
