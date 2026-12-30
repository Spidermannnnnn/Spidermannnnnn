import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal
async def m():
    async with AsyncSessionLocal() as db:
        print("  before:", (await db.execute(text(
            "SELECT balance,total_recharge FROM wallet WHERE user_id=35"))).fetchone())
        await db.execute(text("SELECT wallet_allow_direct(true)"))
        try:
            await db.execute(text("""
                UPDATE wallet SET total_recharge = coalesce((
                    SELECT sum(amount) FROM wallet_record
                    WHERE user_id=35 AND type='recharge'), 0)
                WHERE user_id=35
            """))
        finally:
            await db.execute(text("SELECT wallet_allow_direct(false)"))
        await db.commit()
        print("  after :", (await db.execute(text(
            "SELECT balance,total_recharge FROM wallet WHERE user_id=35"))).fetchone())
asyncio.run(m())
