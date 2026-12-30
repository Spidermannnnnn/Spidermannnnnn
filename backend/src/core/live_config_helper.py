from src.models.live_config import LiveConfig
from src.db.database import AsyncSessionLocal
from sqlalchemy import select

async def get_live_cfg(key: str, default: int) -> int:
    async with AsyncSessionLocal() as sess:
        stmt = select(LiveConfig).where(LiveConfig.key == key)
        r = (await sess.execute(stmt)).scalar_one_or_none()
        if not r:
            return default
        try:
            return int(r.value)
        except:
            return default
