# 金额精度改造说明（Decimal + NUMERIC(12,2)）

> 改造时间：2026-11-24 · 影响：全站金额读写链路
> 起因：`wallet.balance` 用 double 存储，20.1 扣 19.9 得到 `0.200000000000003`，后台对账与导出会带出浮点尾巴。

## 1. 改了什么

### 数据库

15 个金额列由 `double precision` 改为 `NUMERIC(12,2)`：

| 表 | 列 |
|---|---|
| `wallet` | `balance` / `frozen` / `total_recharge` / `total_consume` |
| `wallet_record` | `amount` / `balance_after` |
| `recharge_orders` | `amount` |
| `drama` | `price` |
| `drama_purchase` | `amount` |
| `bill` / `bill_records` | `amount` |
| `gift_record` | `price` |
| `package_plan` | `price` |
| `plans` | `price_month` / `price_year` |

非金额的 double 列（配额、时长、进度、音量、字幕坐标）保持不变。

迁移脚本：`backend/scripts/migrate_money_numeric.py`（幂等，带 `--dry-run`）。执行前会把 10 张受影响表的原值快照到 `backend/backup/money_<时间戳>.json`。

### 代码

- 新增 `src/core/money.py`：`D()` 任意输入转 Decimal、`q2()` 四舍五入到分、`to_float()` 仅用于 JSON 输出、`fmt()` 文本展示。
- SQLAlchemy 模型：金额列 `Float → Numeric(12, 2)`，读出来的值就是 `Decimal`。
- 所有金额运算改为 Decimal：
  - `routers/drama.py` 解锁扣款：`q2(balance - price)`
  - `routers/recharge_order.py` 模拟支付 / 回调入账：`q2(wallet.balance) + q2(order.amount)`
  - `core/payment.py` `credit_recharge_order`：同上，金额比对改为 `q2(a) != q2(b)`
  - `routers/wallet.py` 手工调整
  - `services/cps_service.py` 佣金：`q2(D(price) * COMMISSION_RATE)`，佣金不再 `int()` 截断
- 输出侧统一 `to_float()`，前端拿到的仍是数字（`140.1` 而不是字符串），展示层继续 `toFixed(2)`。

## 2. 验证结果

`backend/scripts/test_money_precision.py`（实测脚本，保留可重跑）：

| 用例 | 结果 |
|---|---|
| admin 余额 140.1，连续 `+0.1` 十次 | 141.1，与期望**逐位相等**（旧实现会得到 141.09999999999997） |
| 再 `-1.00` 回滚 | 回到 140.1 精确一致 |
| viewer 充 10 元 → 模拟支付 | 余额 10.20，返回 `10.2` 无尾巴 |
| 解锁 ¥0.33 剧目 | 余额 9.87，精确 |
| 钱包流水 | `amount` / `balance_after` 均为两位小数 |

账实一致性工具：`backend/scripts/check_wallet_consistency.py`
- 校验 `wallet.balance` == 最后一条流水 `balance_after`
- 校验流水 `sum(amount)` == 余额
- 扫描负余额、超两位小数、订单/剧目金额异常

实测输出（当前库）：

```
用户    余额     末条流水   流水累计   结论
1      140.10   140.10    140.10    OK
2      0.20     0.20      0.20      OK
结论：全部一致（退出码 0）
```

## 3. 后续注意事项

1. **不要再写 `wallet.balance += float(x)`**：Decimal + float 会抛 `TypeError`，必须走 `q2()` 包装。
2. 前端仍以 float 接收金额（`to_float` 保证），展示统一 `toFixed(2)`；新增金额字段时同样只在出口转 float。
3. 建库口径以 `docs/schema.sql` 为准，已重新导出并空库回放验证（49 表 / 367 字段）。
4. 本次改造修复了历史脏数据：原 `0.200000000000003` 在迁移时按 `round(x, 2)` 归一到 `0.20`。
