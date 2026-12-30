import asyncio, sys
sys.path.insert(0, ".")
from src.db.database import AsyncSessionLocal
from sqlalchemy import text


async def m():
    async with AsyncSessionLocal() as s:
        cols = [tuple(x) for x in (await s.execute(text(
            "select column_name, data_type from information_schema.columns "
            "where table_name='users' order by ordinal_position"))).all()]
        print("  users 列:", cols)
        for x in (await s.execute(text("select id,username,password_hash,is_superuser,tenant_id from users"))).all():
            v = str(x[2])
            print(f"    id={x[0]:<3} user={x[1]:<8} hash={v[:24]}{'...' if len(v) > 24 else ''}  len={len(v)}  root={x[3]} t={x[4]}")


asyncio.run(m())
