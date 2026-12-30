import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal

SQL_SUMMARY = """
SELECT w.id AS wid, w.user_id, w.balance, w.total_recharge, w.total_consume,
       coalesce(sum(r.amount) FILTER (WHERE r.type='recharge'), 0) AS rec_sum
FROM wallet w LEFT JOIN wallet_record r ON r.wallet_id = w.id
GROUP BY w.id, w.user_id, w.balance, w.total_recharge, w.total_consume
ORDER BY w.user_id
"""
SQL_TAIL = """
SELECT DISTINCT ON (wallet_id) wallet_id, balance_after, type, created_at
FROM wallet_record ORDER BY wallet_id, created_at DESC
"""

async def m():
    async with AsyncSessionLocal() as db:
        tails = {t[0]: t for t in (await db.execute(text(SQL_TAIL))).fetchall()}
        print(" -- balance 应 = 流水末条 balance_after --")
        for r in (await db.execute(text(SQL_SUMMARY))).fetchall():
            wid, uid, bal, total, tcons, rec_sum = r
            t = tails.get(wid)
            tail = t[1] if t else None
            ok_bal = (tail is not None and bal == tail)
            ok_tot = (total == rec_sum)
            print("   user={:<4} bal={:<9} tail={:<9} {} | total={:<9} rec_sum={:<9} {}".format(
                uid, bal, tail if tail is not None else "无流水", "OK" if ok_bal else "!!MISMATCH",
                total, rec_sum, "OK" if ok_tot else "!!MISMATCH"))

asyncio.run(m())
