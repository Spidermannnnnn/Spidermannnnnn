import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

async def m():
    async with AsyncSessionLocal() as s:
        print("  === users 表 tenant_id 分布 ===")
        rows = (await s.execute(text(
            "SELECT id, username, tenant_id, is_superuser FROM users ORDER BY id LIMIT 15"
        ))).fetchall()
        for r in rows:
            print("   id=%-4s user=%-14s tenant_id=%-4s super=%s" % (r[0], r[1], r[2], r[3]))
        print("")
        print("  === tenant_id=1 名下有哪些东西 ===")
        for tb in ('users','subscription','user_subscription','wallet','billing_record'):
            try:
                n = (await s.execute(text(
                    "SELECT count(*) FROM " + tb + " WHERE tenant_id=1"))).scalar()
                if n: print("   %s: %s 行" % (tb, n))
            except Exception:
                pass
        print("")
        print("  === 各 tenant_id 的流水汇总 ===")
        for r in (await s.execute(text(
            "SELECT tenant_id, count(*), SUM(consume_minutes) FROM billing_record "
            "GROUP BY tenant_id ORDER BY tenant_id"))).fetchall():
            print("   tid=%-4s 流水%-5s 净额%s" % (r[0], r[1], round(float(r[2] or 0),2)))
asyncio.run(m())