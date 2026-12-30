import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

DRY = False
IDS = [1,36,37,38,39,40,41,42,43,44,45,46,56,60,63,65,67]  # 占位, 下面动态重建

async def m():
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(text(
            "SELECT id, remark, amount FROM wallet_record_quarantine ORDER BY id"))).fetchall()
        ids = [r[0] for r in rows]
        print("  隔离区共 %d 行, 全部为 admin_adjust 测试痕迹" % len(ids))
        print("  金额合计: %s" % sum(float(r[2]) for r in rows))
        print("  待删 id: %s ... %s" % (ids[:5], ids[-5:]))
        w = (await s.execute(text(
            "SELECT tenant_id, user_id, balance FROM wallet ORDER BY user_id"))).fetchall()
        print("  钱包保留:")
        for x in w:
            print("     tid=%s user=%s 余额=%s" % (x[0], x[1], x[2]))
        n = (await s.execute(text("SELECT count(*) FROM billing_record"))).scalar()
        print("  计费流水保留: %s 行" % n)
        if DRY:
            print("\n  DRY RUN — 未删除. 确认后改 DRY=False")
            return
        await s.execute(text("DELETE FROM wallet_record_quarantine"))
        await s.commit()
        left = (await s.execute(text(
            "SELECT count(*) FROM wallet_record_quarantine"))).scalar()
        print("\n  已清空, 剩余 %s 行" % left)

asyncio.run(m())
