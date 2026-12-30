import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal

async def main():
    async with AsyncSessionLocal() as db:
        print("== search_path ==")
        print("  ", (await db.execute(text("SHOW search_path"))).scalar())
        print("== current_schema ==")
        print("  ", (await db.execute(text("SELECT current_schema()"))).scalar())
        print("== all tables (public + others) ==")
        rows = await db.execute(text(
            "SELECT table_schema, table_name FROM information_schema.tables "
            "WHERE table_type='BASE TABLE' ORDER BY table_schema, table_name"))
        for s, t in rows.fetchall():
            print("  {0}.{1}".format(s, t))
        print("== wallet-ish / recharge-ish ==")
        rows = await db.execute(text(
            "SELECT table_schema, table_name FROM information_schema.tables "
            "WHERE table_name ILIKE '%wallet%' OR table_name ILIKE '%recharge%' "
            "OR table_name ILIKE '%user%'"))
        for s, t in rows.fetchall():
            print("  {0}.{1}".format(s, t))
asyncio.run(main())
