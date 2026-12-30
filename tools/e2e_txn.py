import sys, asyncio, uuid
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import engine
from src.core.payment import credit_recharge_order

K = "E2E-" + uuid.uuid4().hex[:12]
TXN = "4200001" + uuid.uuid4().hex[:14]

async def m():
    async with engine.begin() as c:
        r = (await c.execute(text(
            "SELECT tenant_id, user_id FROM recharge_orders "
            "WHERE tenant_id IS NOT NULL AND user_id IS NOT NULL LIMIT 1"))).fetchone()
        tid, uid = r[0], r[1]
        await c.execute(text(
            "INSERT INTO recharge_orders (tenant_id,user_id,order_no,amount,status,pay_method,currency) "
            "VALUES (:t,:u,:o,10,'pending','wxpay','CNY')"), {"t": tid, "u": uid, "o": K})

    print("  订单:", K, "| txn:", TXN)
    a = await credit_recharge_order(K, 10, "wxpay", TXN)
    print("  第 1 次回调:", a, "(应 True)")
    b = await credit_recharge_order(K, 10, "wxpay", TXN)
    print("  第 2 次同 txn:", b, "(应 True, 幂等)")

    async with engine.connect() as c:
        o = (await c.execute(text("SELECT status, channel_txn_id FROM recharge_orders WHERE order_no=:o"), {"o": K})).fetchone()
        print("  订单状态:", o[0], "| channel_txn_id:", o[1])
        n = (await c.execute(text("SELECT COUNT(*) FROM wallet_record WHERE relate_order_no=:o"), {"o": K})).fetchone()[0]
        print("  流水条数:", n, "(应为 1)")
        print("")
        print("  ★ 通过" if n == 1 and o[0] == "success" and o[1] == TXN else "  !! 异常")
        await c.execute(text("DELETE FROM wallet_record WHERE relate_order_no=:o"), {"o": K})
        await c.execute(text("DELETE FROM recharge_orders WHERE order_no=:o"), {"o": K})
        print("  测试数据已清")

asyncio.run(m())