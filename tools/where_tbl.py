import sys, asyncio
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import engine

async def m():
    async with engine.connect() as c:
        print("  dialect:", engine.dialect.name)
        print("  --- 当前连接 ---")
        r = await c.execute(text("SELECT current_database(), current_schema(), inet_server_addr(), inet_server_port()"))
        row = r.fetchone()
        print("    db=", row[0], "| schema=", row[1], "| host=", row[2], ":", row[3])

        print("  --- search_path ---")
        print("   ", (await c.execute(text("SHOW search_path"))).fetchone()[0])

        print("  --- recharge_order 在哪个 schema ---")
        rows = (await c.execute(text(
            "SELECT table_schema, table_name FROM information_schema.tables "
            "WHERE table_name IN ('recharge_order','wallet_record') "
            "ORDER BY table_schema, table_name"))).fetchall()
        for x in rows:
            print("    ", x[0], ".", x[1])
        if not rows:
            print("    !! 整个库里都没有这两个表 -> 连错库了")

        print("  --- 各 schema 里的表数 ---")
        for x in (await c.execute(text(
            "SELECT table_schema, COUNT(*) FROM information_schema.tables "
            "WHERE table_type='BASE TABLE' GROUP BY table_schema ORDER BY 2 DESC"))).fetchall():
            print("    ", x[0], "->", x[1], "张表")

asyncio.run(m())