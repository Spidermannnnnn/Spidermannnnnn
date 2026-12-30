import asyncio, sys
sys.path.insert(0, ".")
from src.db.database import AsyncSessionLocal
from sqlalchemy import text

# 跟项目里同一套算法，别引入新依赖
try:
    from passlib.hash import pbkdf2_sha256
    def mk(p): return pbkdf2_sha256.hash(p, rounds=29000)
except Exception:
    from hashlib import pbkdf2_hmac
    import base64, os
    def mk(p):
        salt = base64.b64encode(os.urandom(12)).decode()
        dk = base64.b64encode(pbkdf2_hmac("sha256", p.encode(), salt.encode(), 29000)).decode()
        return f"$pbkdf2-sha256$29000${salt}${dk}"

NEW = "Viewer_119!"

async def m():
    async with AsyncSessionLocal() as s:
        old = (await s.execute(text("select password_hash from users where id=2"))).scalar()
        await s.execute(text("update users set password_hash=:h where id=2"), {"h": mk(NEW)})
        await s.commit()
        print("  viewer 口令已重置 ->", NEW, "（原串前12位", str(old)[:12], "，要还原拿 _peek_user.py 抄）")

asyncio.run(m())
