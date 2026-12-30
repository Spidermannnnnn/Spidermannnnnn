import sys, asyncio
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import engine

REAL_CHANNELS = ("wxpay", "alipay")

async def m():
    async with engine.connect() as c:
        pend = (await c.execute(text(
            "SELECT COUNT(*) FROM recharge_orders "
            "WHERE status='pending' AND created_at < now() - interval '10 min'"
        ))).fetchone()[0]
        dup = (await c.execute(text(
            "SELECT COUNT(*) FROM (SELECT channel_txn_id FROM recharge_orders "
            "WHERE channel_txn_id IS NOT NULL GROUP BY channel_txn_id HAVING COUNT(*)>1) x"
        ))).fetchone()[0]
        # 只查真渠道: mock/sandbox 没有渠道单号, 缺失是正常的
        null = (await c.execute(text(
            "SELECT COUNT(*) FROM recharge_orders "
            "WHERE status='success' AND channel_txn_id IS NULL "
            "AND pay_method IN ('wxpay','alipay')"
        ))).fetchone()[0]
        mock = (await c.execute(text(
            "SELECT COUNT(*) FROM recharge_orders "
            "WHERE status='success' AND channel_txn_id IS NULL "
            "AND (pay_method NOT IN ('wxpay','alipay') OR pay_method IS NULL)"
        ))).fetchone()[0]
    print(f"  超时pending={pend} 重复txn={dup} 真渠道缺单号={null} (mock/sandbox缺单号={mock}, 不计异常)")
    if dup or null:
        print("  !! 资金异常, 立即查")
        raise SystemExit(1)
    print("  资金自检 OK")

asyncio.run(m())