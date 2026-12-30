import asyncio, sys
sys.path.insert(0, ".")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal
async def m():
    async with AsyncSessionLocal() as s:
        r = await s.execute(text("DELETE FROM live_stream WHERE name IN ('', '<script>alert(1)</script>', '穿刺间') OR name LIKE '%啊%'"))
        print("  脏直播间清了", r.rowcount, "行")
        await s.commit()
        for x in (await s.execute(text("SELECT id,name,substr(stream_key,1,10),user_id,tenant_id FROM live_stream ORDER BY id DESC LIMIT 5"))).all():
            print("   ", tuple(x))
asyncio.run(m())
