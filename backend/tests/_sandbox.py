import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal

async def m():
    async with AsyncSessionLocal() as db:
        print(" -- 全库 recharge 按 sandbox 拆 --")
        for r in (await db.execute(text("""
            SELECT r.is_sandbox, count(*), sum(r.amount)
            FROM wallet_record r WHERE r.type='recharge'
            GROUP BY r.is_sandbox
        """))).fetchall():
            print("   is_sandbox={} cnt={} sum={}".format(r[0], r[1], r[2]))
        print(" -- user=1 / 35 的订单真假 --")
        for r in (await db.execute(text("""
            SELECT o.user_id, o.order_no, o.amount, o.status, o.is_sandbox, o.created_at
            FROM recharge_orders o WHERE o.user_id IN (1,35) ORDER BY o.user_id, o.id
        """))).fetchall():
            print("   ", r)

asyncio.run(m())
