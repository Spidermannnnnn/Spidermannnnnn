import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal
async def m():
    async with AsyncSessionLocal() as db:
        print("  -- 当前连接身份 --")
        print("  ", (await db.execute(text("SELECT current_user, current_database(), session_user"))).fetchone())
        print("  -- wallet_flags 权限 --")
        r = (await db.execute(text(
            "SELECT grantee, privilege_type FROM information_schema.table_privileges "
            "WHERE table_schema='public' AND table_name='wallet_flags' ORDER BY grantee"))).fetchall()
        for x in r: print("   ", x)
        if not r: print("    (无记录)")
        print("  -- 表里有什么 --")
        print("  ", (await db.execute(text("SELECT k,v FROM wallet_flags ORDER BY k"))).fetchall())
        print("  -- 对比 wallet 表的权限 --")
        for t in ("wallet","wallet_record"):
            q = (await db.execute(text(
                "SELECT string_agg(privilege_type,',') FROM information_schema.table_privileges "
                "WHERE table_schema='public' AND table_name=:t"), {"t": t})).scalar()
            print(f"    {t:14} = {q}")
asyncio.run(m())
