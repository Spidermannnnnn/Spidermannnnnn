import sys, asyncio
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import engine

T = "recharge_orders"

async def m():
    async with engine.connect() as c:
        print("  --- 1) 现存重复(非空 channel_txn_id) ---")
        d = (await c.execute(text(f"""
            SELECT channel_txn_id, COUNT(*) c FROM {T}
            WHERE channel_txn_id IS NOT NULL AND channel_txn_id <> ''
            GROUP BY channel_txn_id HAVING COUNT(*) > 1
            ORDER BY c DESC LIMIT 20
        """))).fetchall()
        if d:
            print("    !! 有重复, 先别建索引:")
            for x in d:
                print("      ", x[0], "->", x[1], "条")
        else:
            print("     无重复, 可安全建 UNIQUE")

        print("")
        print("  --- 2) 空串统一成 NULL ---")
        r = await c.execute(text(f"""
            UPDATE {T} SET channel_txn_id = NULL
            WHERE channel_txn_id = ''
        """))
        print("     受影响:", r.rowcount)

    print("")
    print("  --- 3) 建部分唯一索引 ---")
    async with engine.begin() as c:
        await c.execute(text(f"""
            CREATE UNIQUE INDEX IF NOT EXISTS uk_recharge_channel_txn
            ON {T} (channel_txn_id)
            WHERE channel_txn_id IS NOT NULL
        """))
    print("     OK")

    async with engine.connect() as c:
        print("")
        print("  --- 4) 校验 ---")
        r = (await c.execute(text("""
            SELECT indexname, indexdef FROM pg_indexes
            WHERE tablename = :t AND indexname = 'uk_recharge_channel_txn'
        """), {"t": T})).fetchall()
        for x in r:
            print("    ", x[0])
            print("    ", x[1])
        if not r:
            print("     !! 没建上")

asyncio.run(m())