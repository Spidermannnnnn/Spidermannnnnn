import sys, asyncio
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import engine

COL_PG = """
SELECT column_name, is_nullable, data_type
FROM information_schema.columns
WHERE table_schema = current_schema() AND table_name='recharge_order'
  AND column_name IN ('channel_txn_id','pay_method')
ORDER BY column_name
"""
COL_MY = COL_PG.replace("current_schema()", "DATABASE()")
IDX_PG = "SELECT indexname, indexdef FROM pg_indexes WHERE tablename='recharge_order'"
IDX_MY = "SHOW INDEX FROM recharge_order"
DUP = """
SELECT channel_txn_id, COUNT(*) c FROM recharge_order
WHERE channel_txn_id IS NOT NULL AND channel_txn_id <> ''
GROUP BY channel_txn_id HAVING COUNT(*) > 1
"""

async def m():
    async with engine.connect() as c:
        dialect = engine.dialect.name
        is_pg = dialect.startswith("postgresql")
        print("  dialect:", dialect)

        print("  --- 列 ---")
        got = list(await c.execute(text(COL_PG if is_pg else COL_MY)))
        for r in got:
            print("   ", r.column_name, "| nullable=", r.is_nullable, "|", r.data_type)
        if not got:
            print("    !! channel_txn_id / pay_method 都不存在")

        print("  --- 索引 ---")
        irows = list(await c.execute(text(IDX_PG if is_pg else IDX_MY)))
        names = []
        for r in irows:
            if is_pg:
                names.append(r.indexname)
                print("   ", r.indexname, "|", str(r.indexdef)[:110])
            else:
                names.append(r.Key_name)
                print("   ", r.Key_name, "| col=", r.Column_name,
                      "| non_unique=", r.Non_unique)
        if not any("channel_txn" in n for n in names):
            print("    !! 没有 channel_txn 相关索引")

        print("  --- 现存重复(会挡住建 UNIQUE) ---")
        d = list(await c.execute(text(DUP)))
        print("    ", d if d else "无重复, 可以安全建 UNIQUE")

asyncio.run(m())