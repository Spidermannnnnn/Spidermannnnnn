import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

async def m():
    async with AsyncSessionLocal() as s:
        print("  === 最近 5 条 task ===")
        rows = (await s.execute(text(
            "SELECT id, user_id, task_type, status, progress, created_at, finished_at, "
            "left(payload::text,260), left(result::text,160), left(log::text,200) "
            "FROM task ORDER BY created_at DESC LIMIT 5"
        ))).fetchall()
        for r in rows:
            print("  ---")
            print("   id=%s user=%s type=%s status=%s prog=%s" % (str(r[0])[:20], r[1], r[2], r[3], r[4]))
            print("   %s -> %s" % (r[5], r[6]))
            print("   payload=%s" % r[7])
            if r[8]: print("   result=%s" % r[8])
            if r[9]: print("   log=%s" % r[9])
        print("")
        print("  === 其他表里有没有这个 id ===")
        t = (await s.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname='public'"
        ))).fetchall()
        for (tn,) in t:
            try:
                n = (await s.execute(text(
                    "SELECT count(*) FROM " + tn +
                    " WHERE CAST(id AS text) LIKE '%0a994fe469%'"
                ))).scalar()
            except Exception:
                continue
            if n: print("   命中 %s: %s 行" % (tn, n))
asyncio.run(m())