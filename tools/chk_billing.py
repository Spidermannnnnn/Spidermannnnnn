import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import select
from src.db.database import AsyncSessionLocal
from src.models.subscription import BillingRecord as R

async def m():
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(select(R).order_by(R.id.desc()).limit(15))).scalars().all()
        for x in rows:
            print(x.id, x.consume_type, x.consume_minutes, x.consume_seconds, "|", x.task_id, "|", x.remark)

asyncio.run(m())