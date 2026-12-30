import asyncio, sys, datetime as dt
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal

ONO = "IDEME2A9621A9FEF4F23"

async def m():
    async with AsyncSessionLocal() as db:
        o = (await db.execute(text(
            "SELECT order_no,status,amount,tenant_id,user_id,created_at "
            "FROM recharge_orders WHERE order_no=:o"), {"o": ONO})).fetchone()
        if not o:
            print("  NOT FOUND"); return
        age = dt.datetime.now(dt.timezone.utc) - o[5]
        print(f"  status={o[1]} amount={o[2]} tenant={o[3]} user={o[4]} age={age}")

asyncio.run(m())
