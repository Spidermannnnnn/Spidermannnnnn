import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from src.core.config import settings

async def m():
    # 用超管/建表账号连, 绕过 app 账号的权限盲区
    u = settings.DATABASE_URL if hasattr(settings, "DATABASE_URL") else None
    print("  app dsn host/db:", (str(u).split("@")[-1] if u else "?"))
    async with AsyncSessionLocal() as db:
        print("  -- 触发器长什么样 --")
        r = (await db.execute(text(
            "SELECT tgname, pg_get_triggerdef(oid) FROM pg_trigger "
            "WHERE tgrelid='wallet'::regclass AND NOT tgisinternal"))).fetchall()
        for x in r: print("   ", x[0], "\n      ", x[1])
        if not r: print("    (wallet 上无触发器!)")
        print("  -- allow_direct 历史 --")
        print("   ", (await db.execute(text("SELECT k,v FROM wallet_flags"))).fetchall())
        print("  -- 谁的余额跟流水对不上(快照漂移) --")
        q = (await db.execute(text("""
            SELECT w.user_id, w.balance,
                   coalesce((SELECT balance_after FROM wallet_record r
                             WHERE r.wallet_id=w.id ORDER BY r.id DESC LIMIT 1),0) AS chain
            FROM wallet w
            WHERE w.balance IS DISTINCT FROM
                  coalesce((SELECT balance_after FROM wallet_record r
                            WHERE r.wallet_id=w.id ORDER BY r.id DESC LIMIT 1),0)
            LIMIT 10"""))).fetchall()
        for x in q: print("    DRIFT", x)
        if not q: print("    (无漂移)")
from src.core.database import AsyncSessionLocal
asyncio.run(m())
