import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal

COMMIT = True
SKIP_USERS = {2}

async def m():
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(text("""
            SELECT w.id, w.user_id, w.total_recharge,
                   coalesce(sum(r.amount) FILTER (WHERE r.type='recharge'), 0) AS rec_sum
            FROM wallet w
            LEFT JOIN wallet_record r ON r.wallet_id = w.id
            GROUP BY w.id, w.user_id, w.total_recharge ORDER BY w.user_id
        """))).fetchall()
        plan = [(wid, uid, tot, rs) for wid, uid, tot, rs in rows
                if uid not in SKIP_USERS and tot != rs]
        print(" -- 预演: {} 条待修 (跳过 user={}) --".format(len(plan), SKIP_USERS))
        for wid, uid, tot, rs in plan:
            print("   wallet_id={} user={}  total {} -> {}".format(wid, uid, tot, rs))
        if not COMMIT:
            print("   [DRY-RUN] 未写入"); return
        for wid, uid, tot, rs in plan:
            await db.execute(text("SELECT wallet_allow_direct(true)"))
            try:
                await db.execute(text("UPDATE wallet SET total_recharge=:v WHERE id=:id"),
                                 {"v": rs, "id": wid})
            finally:
                await db.execute(text("SELECT wallet_allow_direct(false)"))
        await db.commit()
        print("   已提交 {} 条".format(len(plan)))

asyncio.run(m())
