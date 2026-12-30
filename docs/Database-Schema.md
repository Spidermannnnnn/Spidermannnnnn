# AI短剧 SaaS · PostgreSQL 数据库结构

- 生成时间：2026-11-24 00:33:12
- 数据库：`dh_saas` @ `127.0.0.1:5434`
- 表数量：**49** 张（与 `src/models` 声明完全一致）
- 字段总数：**370** 个

## 一、表清单

| 表名 | 字段数 | 当前行数 | 主键 | 外键 |
|---|---|---|---|---|
| `asr_task` | 7 | 0 | id | - |
| `asset` | 7 | 1 | id | - |
| `audit_log` | 4 | 0 | id | - |
| `avatar` | 6 | 0 | id | - |
| `bgm` | 6 | 0 | id | - |
| `bill` | 5 | 0 | id | - |
| `bill_records` | 7 | 0 | id | ['tenant_id']→tenants; ['user_id']→users |
| `billing_record` | 8 | 2 | id | - |
| `canvas` | 9 | 0 | id | - |
| `canvas_share` | 7 | 0 | id | - |
| `canvas_snapshot` | 6 | 0 | id | - |
| `cps_link` | 6 | 1 | id | ['promoter_id']→cps_promoter |
| `cps_order_record` | 7 | 1 | id | ['link_id']→cps_link |
| `cps_promoter` | 6 | 1 | id | - |
| `cps_withdraw` | 6 | 0 | id | ['promoter_id']→cps_promoter |
| `danmaku` | 6 | 0 | id | - |
| `danmaku_blacklist` | 3 | 0 | id | - |
| `danmaku_preset` | 8 | 0 | id | - |
| `drama` | 16 | 3 | id | - |
| `drama_purchase` | 7 | 4 | id | ['drama_id']→drama |
| `drama_render_task` | 11 | 0 | id | - |
| `gift_record` | 8 | 0 | id | - |
| `live_audit_log` | 10 | 0 | id | - |
| `live_branch_log` | 9 | 0 | id | - |
| `live_config` | 6 | 0 | id | - |
| `live_interactive_node` | 11 | 0 | id | - |
| `live_stream` | 10 | 0 | id | - |
| `material` | 11 | 0 | id | - |
| `package_plan` | 4 | 0 | id | - |
| `plans` | 11 | 4 | id | - |
| `recharge_orders` | 10 | 5 | id | ['plan_id']→plans; ['tenant_id']→tenants; ['user_id']→users |
| `redeem_code` | 9 | 2 | id | - |
| `render_task` | 19 | 0 | id | - |
| `roles` | 5 | 2 | id | ['tenant_id']→tenants |
| `rtmp_relay` | 6 | 0 | id | - |
| `script` | 9 | 0 | id | - |
| `script_branch` | 5 | 0 | id | - |
| `script_gen_task` | 5 | 0 | id | - |
| `sensitive_words` | 4 | 0 | id | - |
| `stream_room` | 6 | 0 | id | - |
| `task` | 10 | 0 | id | - |
| `task_record` | 8 | 0 | id | - |
| `tenant_subscriptions` | 7 | 0 | id | ['plan_id']→plans; ['tenant_id']→tenants |
| `tenants` | 5 | 1 | id | - |
| `user_roles` | 3 | 2 | id | ['role_id']→roles; ['user_id']→users |
| `user_subscription` | 7 | 1 | id | ['plan_id']→plans |
| `users` | 5 | 2 | id | - |
| `wallet` | 9 | 2 | id | - |
| `wallet_record` | 10 | 4 | id | ['wallet_id']→wallet |

## 二、字段差异

| 表 | 问题 | 字段 |
|---|---|---|
| `wallet` | 库多列 | frozen, total_consume, total_recharge |
