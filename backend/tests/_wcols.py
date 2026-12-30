import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal
async def m():
    async with AsyncSessionLocal() as db:
        print(" -- wallet 列 --")
        for r in (await db.execute(text(
            "SELECT column_name, data_type, is_nullable, column_default "
            "FROM information_schema.columns WHERE table_name='wallet' ORDER BY ordinal_position"))).fetchall():
            nn = "" if r[2] == "YES" else "  NOT NULL"
            print("   {:<16}{:<12}{}".format(r[0], r[1], nn))
asyncio.run(m())
