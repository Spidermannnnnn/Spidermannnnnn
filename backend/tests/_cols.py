import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal

async def m():
    async with AsyncSessionLocal() as db:
        print(" -- wallet_record 列 --")
        for r in (await db.execute(text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name='wallet_record' ORDER BY ordinal_position"))).fetchall():
            print("   ", r[0], r[1])
        print(" -- wallet 列 --")
        for r in (await db.execute(text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name='wallet' ORDER BY ordinal_position"))).fetchall():
            print("   ", r[0], r[1])
        print(" -- wallet_record 外键 --")
        for r in (await db.execute(text(
            "SELECT kc.column_name, ccu.table_name AS ref_table, ccu.column_name AS ref_col "
            "FROM information_schema.table_constraints tc "
            "JOIN information_schema.key_column_usage kc ON kc.constraint_name=tc.constraint_name "
            "JOIN information_schema.constraint_column_usage ccu ON ccu.constraint_name=tc.constraint_name "
            "WHERE tc.table_name='wallet_record' AND tc.constraint_type='FOREIGN KEY'"))).fetchall():
            print("   ", r)

asyncio.run(m())
