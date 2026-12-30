import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

TID = "0a994fe469f446f2811635017e4f90e1"

async def m():
    async with AsyncSessionLocal() as s:
        tabs = (await s.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' "
            "AND tablename IN ('job','jobs','task','tasks')"
        ))).fetchall()
        print("  可用表:", [t[0] for t in tabs])
        for t in tabs:
            tn = t[0]
            try:
                rows = (await s.execute(text(
                    "SELECT * FROM " + tn +
                    " WHERE id::text LIKE :p OR payload::text LIKE :p2"
                    " ORDER BY created_at DESC LIMIT 3"
                ), {"p": TID[:8] + "%", "p2": "%" + TID + "%"})).fetchall()
            except Exception as e:
                print("   " + tn + " 查询失败: " + str(e)[:80])
                continue
            for r in rows:
                d = r._mapping
                print("")
                print("   [%s] id=%s status=%s stage=%s attempt=%s" % (
                    tn, str(d.get('id'))[:14], d.get('status'),
                    d.get('stage'), d.get('attempt')))
                print("   err=" + str(d.get('err'))[:150])
                print("   payload=" + str(d.get('payload'))[:400])
asyncio.run(m())