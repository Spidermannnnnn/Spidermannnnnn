import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal

COLS = """
SELECT column_name, data_type, is_nullable, column_default
FROM information_schema.columns WHERE table_schema='public' AND table_name=:t
ORDER BY ordinal_position"""

async def main():
    async with AsyncSessionLocal() as db:
        for t in ("wallet", "recharge_orders", "wallet_record"):
            print("==", t, "==")
            rows = await db.execute(text(COLS), {"t": t})
            for r in rows.fetchall():
                print("  {0:<20} {1:<18} null={2} def={3}".format(r[0], r[1], r[2], r[3]))
            print()
        print("== wallet rows for user 35 ==")
        r = await db.execute(text("SELECT * FROM wallet WHERE user_id=:u"), {"u": 35})
        rows = r.fetchall()
        if not rows:
            print("  NONE")
        else:
            for x in rows:
                print("  ", dict(x._mapping))
        print()
        print("== views (reconcile) ==")
        for v in ("v_wallet_reconcile", "v_recharge_real"):
            try:
                n = await db.execute(text("SELECT count(*) FROM " + v))
                print("  {0}: {1} rows".format(v, n.scalar()))
            except Exception as e:
                print("  {0}: ERR {1}".format(v, str(e)[:60]))
asyncio.run(main())
