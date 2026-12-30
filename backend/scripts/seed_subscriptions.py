# -*- coding: utf-8 -*-
"""
租户订阅初始化（幂等，可反复执行）

用法:
  python scripts/seed_subscriptions.py                # 只给没有订阅的租户补
  python scripts/seed_subscriptions.py --plan 1       # 指定套餐 id
  python scripts/seed_subscriptions.py --days 365     # 有效期天数
  python scripts/seed_subscriptions.py --overwrite    # 覆盖已有订阅（慎用）
"""
import sys, asyncio, argparse
sys.path.insert(0, ".")
from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

DEFAULT_DAYS = 365


async def pick_plan(sess, plan_id):
    """优先免费档；指定了就用指定的。"""
    if plan_id:
        r = await sess.execute(text("select id, name from plans where id=:i"), {"i": plan_id})
        hit = r.first()
        if not hit:
            raise SystemExit("!! 套餐 id=%s 不存在" % plan_id)
        return hit[0], hit[1]
    r = await sess.execute(text(
        "select id, name from plans where is_free=true and is_active=true "
        "order by id limit 1"))
    hit = r.first()
    if hit:
        return hit[0], hit[1]
    r2 = await sess.execute(text(
        "select id, name from plans where is_active=true order by price_month asc, id limit 1"))
    hit2 = r2.first()
    if not hit2:
        raise SystemExit("!! plans 表里没有可用套餐")
    return hit2[0], hit2[1]


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", type=int, default=None)
    ap.add_argument("--days", type=int, default=DEFAULT_DAYS)
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

    async with AsyncSessionLocal() as sess:
        pid, pname = await pick_plan(sess, args.plan)
        print("使用套餐: id=%s %s （%s 天）\n" % (pid, pname, args.days))

        tenants = (await sess.execute(text(
            "select id, name from tenants where is_active=true order by id"))).fetchall()

        now = datetime.now(timezone.utc)
        end = now + timedelta(days=args.days)
        made, kept = 0, 0

        for tid, tname in tenants:
            r = await sess.execute(text(
                "select id, plan_id, status, end_at from tenant_subscriptions "
                "where tenant_id=:t order by id desc limit 1"), {"t": tid})
            hit = r.first()
            if hit:
                if not args.overwrite:
                    print("  = 租户%s %s 已有订阅(plan=%s status=%s)，保留" % (
                        tid, tname, hit[1], hit[2]))
                    kept += 1
                    continue
                await sess.execute(text("delete from tenant_subscriptions where tenant_id=:t"),
                                   {"t": tid})
                print("  ~ 租户%s 旧订阅已清" % tid)

            await sess.execute(text(
                "insert into tenant_subscriptions "
                "(tenant_id, plan_id, start_at, end_at, status, created_at) "
                "values (:t, :p, :s, :e, 'active', now())"),
                {"t": tid, "p": pid, "s": now, "e": end})
            print("  + 租户%s %-8s -> %s 至 %s" % (
                tid, tname, now.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")))
            made += 1

        await sess.commit()

        print("\n" + "=" * 52)
        print("新建 %s 条，保留 %s 条" % (made, kept))
        print("\n-- 对账")
        r2 = await sess.execute(text(
            "select ts.tenant_id, t.name, p.name as 套餐, ts.status, "
            "ts.start_at::date, ts.end_at::date "
            "from tenant_subscriptions ts "
            "join tenants t on t.id=ts.tenant_id "
            "join plans p on p.id=ts.plan_id order by ts.tenant_id"))
        for row in r2.mappings():
            print("  ", dict(row))

        # 漏网检查：有用户/钱包却没订阅的租户
        r3 = await sess.execute(text(
            "select distinct tenant_id from users where tenant_id not in "
            "(select tenant_id from tenant_subscriptions)"))
        miss = [x[0] for x in r3.fetchall()]
        print("\n%s" % ("✅ 所有租户都有订阅" if not miss
                        else "❌ 这些租户还没订阅: %s" % miss))

asyncio.run(main())
