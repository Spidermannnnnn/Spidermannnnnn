import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal
async def m():
    async with AsyncSessionLocal() as db:
        print(" -- 所有 pay* 表 --")
        for r in (await db.execute(text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema='public' AND table_name LIKE '%pay%' ORDER BY table_name"))).fetchall():
            print("   ", r[0])
        print(" -- PayChannel 模型真实表名 --")
        from src.models_pay.pay_models import PayChannel
        print("   ", PayChannel.__tablename__)
        print(" -- 该表列(若存在) --")
        tn = PayChannel.__tablename__
        for r in (await db.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name=:t ORDER BY ordinal_position"),
            {"t": tn})).fetchall():
            print("   ", r[0])
asyncio.run(m())
