import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal

async def m():
    async with AsyncSessionLocal() as db:
        for u in (2, 35, 1):
            print(" ==== user_id=%s ==== " % u)
            rows = (await db.execute(text(
                "SELECT id, type, amount, balance_after, relate_order_no, is_sandbox, created_at "
                "FROM wallet_record WHERE user_id=:u ORDER BY id"), {"u": u})).fetchall()
            for r in rows:
                print("   ", r)
            types = {}
            for r in rows:
                types[r[1]] = types.get(r[1], 0) + (r[2] or 0)
            print("    -- 按 type 汇总:", types)

asyncio.run(m())
