import asyncio, sys
sys.path.insert(0, ".")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

PUSH = "rtmp://dramapusher:Dr@maPush_8554_x9K2@127.0.0.1:8554/"   # 结尾拼 stream_key

async def m():
    async with AsyncSessionLocal() as s:
        sql = ("UPDATE live_stream SET rtmp_publish_url = :p || stream_key || '/' || stream_key "
               "WHERE rtmp_publish_url IS NULL")
        r = await s.execute(text(sql), {"p": PUSH})
        print("  补了", r.rowcount, "行历史 NULL")
        await s.commit()
        for x in (await s.execute(text(
                "SELECT id,name,substr(rtmp_publish_url,1,58),user_id,tenant_id "
                "FROM live_stream ORDER BY id DESC LIMIT 5"))).all():
            print("   ", tuple(x))

asyncio.run(m())
