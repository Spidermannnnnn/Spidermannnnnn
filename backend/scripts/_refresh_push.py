import asyncio, sys
sys.path.insert(0, ".")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal
PUSH = "rtmp://dramapusher:DrmaPush_8554_x9K2@127.0.0.1:8554/"
async def m():
    async with AsyncSessionLocal() as s:
        r = await s.execute(text("UPDATE live_stream SET rtmp_publish_url = :p || stream_key || '/' || stream_key WHERE rtmp_publish_url LIKE '%Dr@maPush%'"), {"p": PUSH})
        print("  老 @ 门牌刷成新密码:", r.rowcount, "行")
        await s.commit()
        for x in (await s.execute(text("SELECT id,name,substr(rtmp_publish_url,28,14) FROM live_stream ORDER BY id DESC LIMIT 5"))).all(): print("   ", tuple(x))
asyncio.run(m())
