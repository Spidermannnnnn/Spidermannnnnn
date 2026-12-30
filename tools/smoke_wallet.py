import asyncio, sys, uuid
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

U = "smoke_" + uuid.uuid4().hex[:8]

async def m():
    async with AsyncSessionLocal() as s:
        # 真字段: username / password_hash 必填, tenant_id / is_active 有默认值
        r = (await s.execute(text(
            "INSERT INTO users (username, password_hash, tenant_id, is_active) "
            "VALUES (:u, 'x', 2, true) RETURNING id"), {"u": U})).fetchone()
        uid = r[0]
        print("   建测试用户 id=%s tenant_id=2" % uid)
        await s.execute(text(
            "INSERT INTO wallet (tenant_id, user_id, balance) "
            "VALUES (CAST(:t AS integer), :uid, 0)"), {"t": 2, "uid": uid})
        await s.commit()
        w = (await s.execute(text(
            "SELECT tenant_id, user_id, balance FROM wallet WHERE user_id=:uid"),
            {"uid": uid})).fetchall()
        for x in w:
            print("   钱包 tid=%s user=%s 余额=%s  [%s]" % (
                x[0], x[1], x[2], "OK" if x[0] == 2 else "FAIL"))
        await s.execute(text("DELETE FROM wallet WHERE user_id=:uid"), {"uid": uid})
        await s.execute(text("DELETE FROM users WHERE id=:uid"), {"uid": uid})
        await s.commit()
        print("   已清理")
asyncio.run(m())