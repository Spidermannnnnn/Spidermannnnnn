import sys, asyncio
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import engine

async def m():
    async with engine.connect() as c:
        rows = (await c.execute(text("""
            SELECT o.id, o.tenant_id, o.user_id, o.order_no, o.amount, o.status,
                   o.pay_method, o.pay_time, o.created_at, o.channel_txn_id,
                   (SELECT COUNT(*) FROM wallet_record w
                     WHERE w.relate_order_no = o.order_no) AS txn_cnt,
                   (SELECT SUM(w.amount) FROM wallet_record w
                     WHERE w.relate_order_no = o.order_no) AS txn_sum
            FROM recharge_orders o
            WHERE o.status='success' AND o.channel_txn_id IS NULL
            ORDER BY o.id
        """))).fetchall()
        cols = ["id","tenant_id","user_id","order_no","amount","status","pay_method",
                "pay_time","created_at","channel_txn_id","流水条数","流水合计"]
        for r in rows:
            print("-" * 72)
            for k, v in zip(cols, r):
                print(f"  {k:14}: {v}")
        print("-" * 72)
        print(f"  共 {len(rows)} 条")

asyncio.run(m())