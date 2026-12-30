import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal

COMMIT = True

async def m():
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(text("""
            SELECT order_no, amount, status FROM recharge_orders
            WHERE is_sandbox = true AND status <> 'cancelled' ORDER BY amount DESC
        """))).fetchall()
        print(" -- 待标 cancelled: {} 笔 --".format(len(rows)))
        for r in rows: print("   ", r)
        if not COMMIT:
            print("   [DRY-RUN]"); return
        r = await db.execute(text("""
            UPDATE recharge_orders SET status='cancelled'
            WHERE is_sandbox = true AND status <> 'cancelled'
        """))
        await db.commit()
        print("   已取消 {} 笔".format(r.rowcount))

asyncio.run(m())
