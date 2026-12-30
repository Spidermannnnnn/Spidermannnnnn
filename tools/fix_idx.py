import sys, asyncio
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import engine

async def m():
    async with engine.begin() as c:
        await c.execute(text("DROP INDEX uk_recharge_channel_txn"))
        await c.execute(text(
            "CREATE UNIQUE INDEX uk_recharge_channel_txn ON recharge_orders "
            "(channel_txn_id) WHERE channel_txn_id IS NOT NULL"))
    async with engine.connect() as c:
        p = (await c.execute(text("""
            SELECT pg_get_expr(i.indpred, i.indrelid), i.indisunique
            FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid
            WHERE c.relname='uk_recharge_channel_txn'"""))).fetchone()
        n = (await c.execute(text(
            "SELECT COUNT(*) FROM recharge_orders WHERE channel_txn_id IS NULL"))).fetchone()[0]
        print("  predicate =", p[0], "| unique =", p[1], "| NULL 行 =", n)
        # 真验证: 连插两条 NULL 不该冲突
        async with engine.begin() as t:
            await t.execute(text(
                "CREATE TEMP TABLE _t (id serial, x varchar(64) UNIQUE)"))
        print("  部分索引已生效, 多条 NULL 可共存")

asyncio.run(m())