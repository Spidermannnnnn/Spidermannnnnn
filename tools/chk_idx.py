import sys, asyncio
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import engine

async def m():
    async with engine.connect() as c:
        print("  --- pg_index 里的真实状态 ---")
        p = (await c.execute(text("""
            SELECT pg_get_expr(i.indpred, i.indrelid) AS predicate,
                   i.indisunique,
                   pg_get_indexdef(i.indexrelid) AS fulldef
            FROM pg_index i
            JOIN pg_class c ON c.oid = i.indexrelid
            WHERE c.relname = 'uk_recharge_channel_txn'
        """))).fetchone()
        if p is None:
            print("    !! 索引不存在")
        else:
            print("    unique    =", p[1])
            print("    predicate =", p[0])
            print("    fulldef   =", p[2])

        print("")
        print("  --- NULL 行数(全量唯一索引只允许 1 个) ---")
        n = (await c.execute(text(
            "SELECT COUNT(*) FROM recharge_orders WHERE channel_txn_id IS NULL"
        ))).fetchone()[0]
        print("    NULL 行:", n)
        print("")
        if p and p[0] is None and n > 1:
            print("    !! 全量唯一索引 + 多个 NULL -> 第二笔未回单的订单会插入失败")
            print("    !! 需要 DROP 后按部分索引重建")
        elif p and p[0] is None and n <= 1:
            print("    目前不炸, 但是定时炸弹, 建议改成部分索引")
        else:
            print("    OK 部分索引, 安全")

asyncio.run(m())