from collections import defaultdict
import asyncio

danmaku_streams = defaultdict(set)

async def push_danmaku(drama_id: int, msg: dict):
    for q in danmaku_streams[drama_id]:
        await q.put(msg)
