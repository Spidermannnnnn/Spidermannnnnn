import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal
async def m():
    async with AsyncSessionLocal() as db:
        for t in ("wallet_record","recharge_orders","wallet"):
            print(f"  -- {t} --")
            r = (await db.execute(text(
                "SELECT column_name,data_type FROM information_schema.columns "
                "WHERE table_schema='public' AND table_name=:t ORDER BY ordinal_position"), {"t": t})).fetchall()
            print("   ", ", ".join(f"{x[0]}:{x[1]}" for x in r))
asyncio.run(m())
