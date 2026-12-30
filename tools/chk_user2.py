import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

async def one(sql, **kw):
    async with AsyncSessionLocal() as s:
        try:
            return (await s.execute(text(sql), kw)).fetchall()
        except Exception as e:
            return ("ERR", str(e).split(chr(10))[0][:90])

async def m():
    print("  === users tenant_id 分布 ===")
    r = await one("SELECT id, username, tenant_id, is_superuser FROM users ORDER BY id")
    if isinstance(r, tuple):
        print("   ERR:", r[1]); r = []
    for x in r:
        print("   id=%-4s user=%-12s tenant_id=%-4s super=%s" % (x[0], x[1], x[2], x[3]))

    print("")
    print("  === 各 tenant_id 的流水汇总 ===")
    r = await one("SELECT tenant_id, count(*), ROUND(SUM(consume_minutes)::numeric,2) "
                  "FROM billing_record GROUP BY tenant_id ORDER BY tenant_id")
    if isinstance(r, tuple):
        print("   billing_record ERR:", r[1])
    else:
        for x in r:
            print("   tid=%-4s 流水%-6s 净额%s" % (x[0], x[1], x[2]))

    print("")
    print("  === 租户相关表 ===")
    tabs = await one("SELECT tablename FROM pg_tables WHERE schemaname='public' "
                     "AND (tablename LIKE '%subscription%' OR tablename LIKE '%wallet%') "
                     "ORDER BY tablename")
    names = [] if isinstance(tabs, tuple) else [t[0] for t in tabs]
    print("   ", names or "(无)")
    for tn in names:
        n = await one("SELECT count(*) FROM " + tn + " WHERE tenant_id=1")
        print("     %-22s tid=1 有 %s 行" % (tn, n[0][0] if not isinstance(n, tuple) else "ERR"))

    print("")
    print("  === 0a994fe469 预扣归属 ===")
    r = await one("SELECT id, tenant_id, consume_type, consume_minutes FROM billing_record "
                  "WHERE task_id='0a994fe469f446f2811635017e4f90e1' ORDER BY id")
    for x in r if not isinstance(r, tuple) else []:
        print("   id=%s tid=%s %s %s" % (x[0], x[1], x[2], x[3]))

asyncio.run(m())