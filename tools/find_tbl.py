import sys, asyncio
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import engine

async def m():
    print("  --- ORM 模型声明的真实表名 ---")
    from src.models.recharge_order import RechargeOrder
    print("    RechargeOrder ->", RechargeOrder.__tablename__)
    try:
        from src.models.wallet_record import WalletRecord
        print("    WalletRecord  ->", WalletRecord.__tablename__)
    except Exception as e:
        print("    WalletRecord 导入失败:", e)

    async with engine.connect() as c:
        print("")
        print("  --- 库里名字带 order/recharge/pay 的表 ---")
        rows = (await c.execute(text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema='public' AND table_type='BASE TABLE' "
            "AND (table_name LIKE '%order%' OR table_name LIKE '%recharge%' "
            "OR table_name LIKE '%pay%' OR table_name LIKE '%trade%') "
            "ORDER BY table_name"))).fetchall()
        for x in rows:
            print("    ", x[0])
        if not rows:
            print("     (无)")

        print("")
        print("  --- 那张真实订单表的列(有没有 channel_txn_id) ---")
        for (t,) in rows:
            cols = (await c.execute(text(
                "SELECT column_name, is_nullable, data_type "
                "FROM information_schema.columns "
                "WHERE table_schema='public' AND table_name=:t "
                "AND column_name IN ('order_no','channel_txn_id','pay_method','status','amount') "
                "ORDER BY column_name"), {"t": t})).fetchall()
            if any("order_no" in x[0] for x in cols):
                print("    >>", t)
                for x in cols:
                    print("       ", x[0], "| nullable=", x[1], "|", x[2])

        print("")
        print("  --- 这库里 RACE-TEST-001 落在哪张表 ---")
        for (t,) in rows:
            try:
                n = (await c.execute(text(
                    f"SELECT COUNT(*) FROM public.{t} WHERE order_no='RACE-TEST-001'"))).fetchone()[0]
                if n:
                    print("    ★", t, "->", n, "条")
            except Exception:
                pass

asyncio.run(m())