import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal
async def m():
    async with AsyncSessionLocal() as db:
        print("  -- 流水(user 35) --")
        for r in (await db.execute(text(
            "SELECT id,type,amount,balance_after,relate_order_no,created_at FROM wallet_record "
            "WHERE user_id=35 ORDER BY id"))).fetchall():
            print("   ", r)
        print("  -- 订单 --")
        for r in (await db.execute(text(
            "SELECT order_no,status,amount,pay_time,paid_at FROM recharge_orders "
            "WHERE order_no='IDEME2A9621A9FEF4F23'"))).fetchall():
            print("   ", r)
        print("  -- 钱包 --")
        print("   ", (await db.execute(text(
            "SELECT id,balance,total_recharge FROM wallet WHERE user_id=35"))).fetchone())
asyncio.run(m())
