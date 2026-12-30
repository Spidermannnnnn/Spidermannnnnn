import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal
async def m():
    async with AsyncSessionLocal() as db:
        print(" -- 迁移残留对象 --")
        for r in (await db.execute(text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema='public' AND (table_name LIKE '%\\_old' OR table_name LIKE '%\\_bak' "
            "OR table_name LIKE 'tmp\\_%' OR table_name LIKE '%migrat%')"))).fetchall():
            print("   残留表:", r[0])
        print(" -- wallet 表总量(确认测试数据没落进来) --")
        print("   ", (await db.execute(text("SELECT count(*) FROM wallet"))).scalar())
asyncio.run(m())
