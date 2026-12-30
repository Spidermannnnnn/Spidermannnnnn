import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal

async def m():
    async with AsyncSessionLocal() as db:
        print(" -- 大额 / 异常状态单 (金额 >= 1000 或 状态可疑) --")
        for r in (await db.execute(text("""
            SELECT user_id, order_no, amount, status, is_sandbox, channel, created_at
            FROM recharge_orders
            WHERE amount >= 1000 OR (status='closed' AND is_sandbox=true)
            ORDER BY amount DESC
        """))).fetchall():
            print("   ", r)
        print(" -- 状态分布 --")
        for r in (await db.execute(text(
            "SELECT status, is_sandbox, count(*), sum(amount) FROM recharge_orders GROUP BY status, is_sandbox ORDER BY status"))).fetchall():
            print("   ", r)

asyncio.run(m())
