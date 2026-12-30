import asyncio, sys, uuid
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal

TENANT, USER, AMOUNT = 8, 35, "10.00"

async def m():
    ono = "IDEM" + uuid.uuid4().hex.upper()[:16]
    async with AsyncSessionLocal() as db:
        exists = (await db.execute(text("SELECT 1 FROM users WHERE id=:u"), {"u": USER})).first()
        if not exists:
            print("  !! user 35 不存在, 先造账号"); return
        await db.execute(text("""
            INSERT INTO recharge_orders
              (order_no, tenant_id, user_id, plan_id, amount, pay_method, status,
               currency, order_type, created_at)
            VALUES
              (:ono, :t, :u, 1, :amt, 'manual', 'pending', 'CNY', 'recharge', now())
        """), {"ono": ono, "t": TENANT, "u": USER, "amt": AMOUNT})
        await db.commit()
        r = (await db.execute(text(
            "SELECT order_no,status,amount,tenant_id,user_id FROM recharge_orders WHERE order_no=:o"),
            {"o": ono})).fetchone()
    print("  NEW ORDER:", r)
    print("  " + ono)
asyncio.run(m())
