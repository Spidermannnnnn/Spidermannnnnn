import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

DRY = False

async def m():
    async with AsyncSessionLocal() as s:
        print("  === 现状：每人几个钱包 ===")
        r = (await s.execute(text(
            "SELECT w.user_id, u.username, w.tenant_id AS w_tid, u.tenant_id AS u_tid, w.balance "
            "FROM wallet w LEFT JOIN users u ON u.id=w.user_id ORDER BY w.user_id, w.tenant_id"))).fetchall()
        for x in r:
            flag = "  <-- 租户不符" if x[2] != x[3] else ""
            print("   user=%-3s %-10s 钱包tid=%-3s 用户tid=%-3s 余额=%s%s" % (x[0], x[1], x[2], x[3], x[4], flag))

        print("")
        print("  === 缺钱包的账号 ===")
        miss = (await s.execute(text(
            "SELECT u.id, u.username, u.tenant_id FROM users u "
            "WHERE NOT EXISTS (SELECT 1 FROM wallet w WHERE w.user_id=u.id AND w.tenant_id=u.tenant_id)"))).fetchall()
        for x in miss:
            print("   user=%-3s %-10s 需补建 tenant_id=%s" % (x[0], x[1], x[2]))

        print("")
        print("  === 租户不符的钱包（改到用户真租户）===")
        bad = (await s.execute(text(
            "SELECT w.id, w.user_id, w.tenant_id, u.tenant_id, w.balance FROM wallet w "
            "JOIN users u ON u.id=w.user_id WHERE w.tenant_id <> u.tenant_id AND w.balance = 0"))).fetchall()
        for x in bad:
            print("   wallet_id=%s user=%s: %s -> %s (余额0, 安全)" % (x[0], x[1], x[2], x[3]))

        if DRY:
            print("\n   DRY RUN — 未改动。只迁移余额=0 的行，有钱的一律不动")
            return
        for x in bad:
            await s.execute(text("UPDATE wallet SET tenant_id=:t WHERE id=:id"),
                            {"t": x[3], "id": x[0]})
        for x in miss:
            await s.execute(text(
                "INSERT INTO wallet (tenant_id, user_id, balance) VALUES (:t, :u, 0) "
                "ON CONFLICT DO NOTHING"), {"t": x[2], "u": x[0]})
        await s.commit()
        print("\n   已迁移 %s 行、补建 %s 个钱包" % (len(bad), len(miss)))
asyncio.run(m())
