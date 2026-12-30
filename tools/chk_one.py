import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal
NAME = "smoke_reg_01"
async def m():
    async with AsyncSessionLocal() as s:
        r = (await s.execute(text(
            "SELECT u.id, u.username, u.tenant_id, w.tenant_id, w.balance "
            "FROM users u LEFT JOIN wallet w ON w.user_id=u.id "
            "WHERE u.username = :n"), {"n": NAME})).fetchall()
        if not r:
            print("   (没找到用户, 注册可能没成功)")
        for x in r:
            print("   id=%s %s 用户tid=%s 钱包tid=%s 余额=%s  [%s]" % (
                x[0], x[1], x[2], x[3], x[4],
                "OK" if x[2] == x[3] else "FAIL"))
asyncio.run(m())