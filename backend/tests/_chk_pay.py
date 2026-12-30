import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal
async def m():
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(text(
            "SELECT channel, status, count(*) FROM pay_order GROUP BY channel, status ORDER BY channel, status"
        ))).fetchall()
        for r in rows: print("   %-18s %-10s %s" % (r[0], r[1], r[2]))
        if not rows: print("   (空表)")
asyncio.run(m())
