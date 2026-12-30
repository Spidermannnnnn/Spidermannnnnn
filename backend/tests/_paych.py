import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from sqlalchemy import text
from src.core.database import AsyncSessionLocal
async def m():
    async with AsyncSessionLocal() as db:
        print(" -- pay_channel 全表 --")
        for r in (await db.execute(text(
            "SELECT id, code, name, is_active, created_at FROM pay_channel ORDER BY id"))).fetchall():
            print("   ", r)
        print(" -- personal_manual 是否启用 --")
        print("   ", (await db.execute(text(
            "SELECT code, is_active, config FROM pay_channel WHERE code='personal_manual'"))).fetchone())
        print(" -- 近 30 天 personal_manual 真实单 (非沙箱) --")
        for r in (await db.execute(text(
            "SELECT count(*), coalesce(sum(amount),0) FROM recharge_orders "
            "WHERE channel='personal_manual' AND is_sandbox IS NOT TRUE "
            "AND created_at > now() - interval '30 days'"))).fetchall():
            print("   ", r)
        print(" -- 各渠道用量分布 --")
        for r in (await db.execute(text(
            "SELECT channel, is_sandbox, count(*), coalesce(sum(amount),0) "
            "FROM recharge_orders GROUP BY channel, is_sandbox ORDER BY channel"))).fetchall():
            print("   ", r)
asyncio.run(m())
