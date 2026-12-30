import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal
async def m():
    async with AsyncSessionLocal() as db:
        print("  -- IDEMF9B569035CF34B23 真实状态 --")
        print("   ", (await db.execute(text(
            "SELECT order_no,status,amount,created_at FROM recharge_orders "
            "WHERE order_no='IDEMF9B569035CF34B23'"))).fetchone())
        print("  -- 最近 5 单 --")
        for r in (await db.execute(text(
            "SELECT order_no,status,amount,created_at FROM recharge_orders "
            "ORDER BY id DESC LIMIT 5"))).fetchall():
            print("   ", r)
asyncio.run(m())
