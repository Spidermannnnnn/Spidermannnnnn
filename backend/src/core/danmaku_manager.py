import asyncio
from typing import Dict, Set
import uuid

class DanmakuRoom:
    def __init__(self):
        self.connections: Set = set()
        self.msg_queue = asyncio.Queue(maxsize=200)

    async def broadcast(self, data: dict):
        for ws in list(self.connections):
            try:
                await ws.send_json(data)
            except Exception:
                pass

class DanmakuManager:
    def __init__(self):
        self.rooms: Dict[int, DanmakuRoom] = {}

    def get_or_create(self, live_id: int) -> DanmakuRoom:
        if live_id not in self.rooms:
            self.rooms[live_id] = DanmakuRoom()
        return self.rooms[live_id]

danmaku_mgr = DanmakuManager()
