# 后台「计费与套餐」与首页看板对齐说明

> 目标：后台登录后能真实看到「余额 / 套餐 / 账单」，而不是一堆 404 和硬编码假数据。
> 本文记录改前状态、改动、接口契约、金额规则和验证结果。

---

## 1. 改前到底是什么状态

后台真正的路由表（`frontend/src/router/index.ts`）里只有 `/dashboard`、`/wallet`、`/recharge-order` 等，
**没有 `/billing`**。但仓库里存着两份"计费页"：

| 文件 | 调的接口 | 后端是否有 | 是否被路由 |
|---|---|---|---|
| `views/Billing/index.vue` | `/billing/info`、`/billing/buy` | 无 | 否 |
| `views/Billing/PlanSubscribe.vue` | `/wallet/create`、`/wallet/status/{no}`、`/bill/list` | 无 | 否 |
| `views/Billing.vue` | `/billing/order`、`/billing/order/list` | 无 | 否 |
| `views/Dashboard/index.vue` | `/dashboard/stat` | 无 | 否 |
| `views/Dashboard.vue`（**唯一在用的**） | `/dashboard/overview`、`/dashboard/chart/*` | 有 | 是 `/dashboard` |

结论：**首页看板本身是能跑的**（走的接口一直存在）；真正缺的是计费页——三份实现全打在不存在的接口上，
而且没有任何一份挂到路由和侧边栏，所以"计费"这块在后台压根不可达。

另外还有个隐藏坑：`views/Billing/*`、`Dashboard/index.vue` 用的是 `@/api`（`api/index.js`），
它的响应拦截器已经把 `res.data` 脱过一层，页面里再写 `res.data.balance` 就是 `undefined`——
即使接口补上了，页面照样白屏。这次统一改成 `@/utils/request`（`/api/v1` + token + 401 跳登录 + 脱壳）。

---

## 2. 这轮做了什么

**后端**

1. 新增 `backend/src/routers/billing.py`，挂 `prefix="/api/v1/billing"`，两个接口：
   - `GET /api/v1/billing/info`
   - `POST /api/v1/billing/buy`
2. `dashboard_stat.py::/overview` 追加 4 个字段（只加不改，旧调用方不受影响）：
   `balance`、`plan_name`、`plan_expire_at`、`remaining_render_minutes`，这样首页一次请求
   就把「余额 / 套餐 / 剩余额度」拿到，不用前端再发两次。
3. `schemas/recharge.py`：`RechargeCreate` 的 `tenant_id` / `user_id` / `pay_method` 从必填改为可空，
   留空按当前登录用户补齐（`recharge_order.create_recharge` 里兜底）。原来少传一个就是 422，
   而前端拿不到 `User.tenant_id`（多租户字段没迁移，`property` 恒为 0）。

**前端**

4. 重写 `views/Billing/index.vue` 为完整页面：余额 / 当前套餐 / 剩余额度三张卡 + 套餐表（月付/年付）
   + 消费明细（钱包流水）+ 额度记录（billing_record）+ 充值弹窗 + 兑换码弹窗。
5. `router/index.ts` 增加 `{ path: "/billing", component: "@/views/Billing/index.vue" }`；
   `components/SideMenu.vue` 增加 `💳 计费与套餐` 菜单项（放在「充值订单」之前）。
6. `views/Dashboard.vue` 增加一行 4 张卡：账户余额、当前套餐、剩余渲染额度、累计充值时长，
   数据全部来自 `/dashboard/overview` 的同一次响应。

---

## 3. 接口契约

### GET /api/v1/billing/info

```json
{
  "balance": 140.1,
  "packages": [
    {"id": 2, "name": "基础创作者版", "price": 99.0, "price_month": 99.0, "price_year": 950.0,
     "render_minutes": 60, "ai_count": 2000, "storage_gb": 30, "sub_account_max": 5, "is_free": false}
  ],
  "subscription": {"id": 1, "plan_id": 2, "remaining_render_minutes": 60,
                   "remaining_storage_gb": 30, "expire_at": "2026-12-24T11:01:17"},
  "bills": [
    {"id": 46, "type": "plan_purchase", "type_label": "购买套餐", "amount": -99.0,
     "balance_after": 241.1, "remark": "购买套餐：基础创作者版（month）",
     "created_at": "2026-11-24T11:01:17", "time": "2026-11-24 11:01"}
  ],
  "usage": [{"id": 2, "consume_type": "recharge", "consume_minutes": 10, "consume_gb": 5,
             "remark": "兑换码充值：…", "created_at": "2026-11-23T13:27:38"}]
}
```

- `bills` 取 `wallet_record`（真实资金流水，限 20 条），`type_label` 由后端维护中文映射
  （`recharge`/`plan_purchase`/`render_consume`/`drama_purchase`/`admin_adjust`/`refund`），
  前端不再维护第二份字典。
- `usage` 取 `billing_record`（额度变动），与资金流水分开两栏展示，避免混在一起看不出是钱还是分钟。

### POST /api/v1/billing/buy

请求 `{"plan_id": 2, "cycle": "month"}`，`cycle ∈ {month, year}`。

一个事务里完成三件事：

1. **扣余额**：`wallet.balance = q2(balance) - q2(price)`，价格来自 `plans.price_month/price_year`（`numeric(12,2)`）。
   免费套餐（price = 0）不扣款、不写流水。
2. **写流水**：`wallet_record`（`type=plan_purchase`、`amount=-price`、`balance_after`）+ 一条 `bill_records`（`type=consume`）。
3. **开/续订阅**：同一套餐续费 → 额度累加；换套餐 → 额度按新套餐重置；`expire_at` 按月 30 天、按年 365 天重算。

失败分支：`cycle` 非法 400、套餐不存在/下架 404、余额不足 400（detail 里带套餐价与当前余额，例如
`余额不足：套餐 899.00 元，当前余额 140.1 元，请先充值`）。**任何失败分支都不扣款**（先校验再改钱包）。

---

## 4. 充值链路为什么改了 schema

`POST /api/v1/recharge` 原来必须收 `{tenant_id, user_id, amount, pay_method}` 四个字段；
后台拿不到可信的 tenant，于是必然 422。现在只传 `{"amount": 200}`：

1. 后端按登录用户补齐 `tenant_id/user_id`，`pay_method` 默认取 `PAY_PROVIDER`；
2. 下单返回 `pay_params`：`mock` 给 `pay_url`（`/api/v1/recharge/mock-pay?order_no=...`），
   `wxpay` 给 `code_url`，`alipay` 给 `qr_code`；
3. 前端轮询 `GET /api/v1/recharge/{order_no}/status` 直到 `success`。

**注意一个坑**：mock 的 `pay_url` 是 **POST** 接口，老代码直接 `window.open(pay_url)` 会 405。
新页面判断 `pay_params.provider === 'mock'` 时直接 `POST /recharge/mock-pay`，到账后刷新整页数据。

---

## 5. 验证记录

`backend/scripts/test_billing.py`（25 项断言，跑完自动把资金调回原值）：

```
== 1. billing/info ==        info 200 / 余额数字 / 套餐 4 条 / 月年价 / 流水中文类型 / 额度可取
== 2. buy 拦截分支 ==        非法 cycle 400 / 套餐不存在 404 / 余额不足 400 / 提示含金额 / 失败不扣款
== 3. recharge 下单 ==       200 / 单号 / pay_params=mock / 支付前 pending
== 4. mock 支付到账 ==       200 / 到账金额 = 起始 + 200 / 支付后 success
== 5. 免费套餐 ==            200 / price=0 / plan_id 生效 / 不扣款
== 6. 回滚 ==                余额回到 140.10
ALL PASS
```

手工链路（截图口径，已回滚）：

| 步骤 | 结果 |
|---|---|
| 充值 200（mock） | `pending` → `mock-pay` → `success`，balance 140.10 → 340.10 |
| 买基础创作者版 99/月 | 200，balance 241.10，订阅 plan_id=2、60 分钟 / 30 GB、expire 2026-12-24 |
| `/billing/info` 复盘 | 最新两条流水 `购买套餐 -99 → 241.1`、`充值 200 → 340.1` |
| 回滚后 | balance 140.10、plan_id NULL、wallet_record 15 条、bill_records 0 条，`check_wallet_consistency.py` 退出码 0 |

前端：

- `npm run build` ✓ 21.09s，产出 `Billing-DFaj6Vll.js 7.75 kB`。
- 经 5173 代理：`/billing` 200、`/dashboard` 200、`/api/v1/billing/info` 200（3890 B）、
  `/api/v1/dashboard/overview` 200（207 B）。
- 浏览器只验证到登录页（本地开发账号密码不宜由我代填，认证后的视觉走查留给你）。

---

## 6. 遗留 / 已知边界

1. `views/Billing/PlanSubscribe.vue`、`views/Billing.vue`、`views/Dashboard/index.vue` 现在是**死代码**
   （无路由、接口也从未存在过）。这次没有删你的文件，需要清理时可以三个一起删。
2. 真实支付通道仍未接：`PAY_PROVIDER=mock`，微信/支付宝商户参数全空，所以「非 mock」分支只是把
   `code_url` / `qr_code` 文本显示出来，**没有渲染二维码**（需要引 `qrcode` 依赖）。
3. 套餐购买**只扣余额**，不校验子账号上限（`sub_account_max` 目前仅展示）。
4. `bill_records` 表长期 0 行（历史充值/兑换只写 `billing_record` 与 `wallet_record`）。
   后台「消费明细」读的是 `wallet_record`，所以数据是真实的；但"账单表"这条线仍是空的，
   要统一口径得回填一次历史数据。
5. 多租户没迁移：`users` 表没有 `tenant_id` 列，`User.tenant_id` 恒为 0，所有账务都落在租户 0。
6. `/billing/*` 未做缓存头（都是 `private` 用户态数据，默认不缓存），也没做限流；
   如果以后要给它加速，只能走"客户端缓存 + 版本号失效"，不能像剧目读接口那样公开。
