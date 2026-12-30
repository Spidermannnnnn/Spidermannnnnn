import sys, asyncio, uuid
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import engine
from src.models.recharge_order import RechargeOrder

K = "IDXCHK-" + uuid.uuid4().hex[:10]

# 从模型自动构造一行合法数据: 把所有 NOT NULL 且无默认值的列填上占位
def build_vals():
    vals = {}
    for col in RechargeOrder.__table__.columns:
        if col.primary_key:
            continue
        if not col.nullable and col.default is None and col.server_default is None:
            t = str(col.type).upper()
            if "INT" in t:
                vals[col.name] = 1
            elif "NUMERIC" in t or "DECIMAL" in t or "FLOAT" in t:
                vals[col.name] = 1
            elif "BOOL" in t:
                vals[col.name] = False
            elif "JSON" in t:
                vals[col.name] = {}
            else:
                vals[col.name] = "pending" if col.name == "status" else "x"
    return vals

async def m():
    base = build_vals()
    print("  自动填充非空列:", {k: v for k, v in base.items() if k != "order_no"})

    async with engine.connect() as c:
        r = (await c.execute(text(
            "SELECT tenant_id, user_id FROM recharge_orders "
            "WHERE tenant_id IS NOT NULL AND user_id IS NOT NULL LIMIT 1"))).fetchone()
        if r:
            base["tenant_id"], base["user_id"] = r[0], r[1]
        print("  沿用真实 tenant_id/user_id =", base.get("tenant_id"), base.get("user_id"))

    async def ins(no, txn):
        v = dict(base)
        v["order_no"] = no
        v["channel_txn_id"] = txn
        cols = ", ".join(v.keys())
        ph = ", ".join(":" + k for k in v.keys())
        async with engine.begin() as cc:
            await cc.execute(text(f"INSERT INTO recharge_orders ({cols}) VALUES ({ph})"), v)

    await ins(K + "-A", None)
    await ins(K + "-B", None)
    print("  两条 NULL 同插: OK")

    await ins(K + "-C", K)
    try:
        await ins(K + "-D", K)
        print("  !! 重复 txn 没被挡住")
    except Exception as e:
        print("  重复 txn 被挡:", type(e).__name__)

    async with engine.begin() as cc:
        await cc.execute(text("DELETE FROM recharge_orders WHERE order_no LIKE :p"), {"p": K + "%"})
    print("  测试数据已清")

asyncio.run(m())