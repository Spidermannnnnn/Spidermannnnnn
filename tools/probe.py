import asyncio, sys, json, urllib.request
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

async def m():
    async with AsyncSessionLocal() as s:
        print("  === users 表真实字段 ===")
        cols = (await s.execute(text(
            "SELECT column_name, data_type, is_nullable, column_default "
            "FROM information_schema.columns WHERE table_name='users' "
            "ORDER BY ordinal_position"))).fetchall()
        for c in cols:
            print("   %-22s %-10s null=%-3s default=%s" % (c[0], c[1], c[2], c[3]))
        print("")
        print("   NOT NULL 且无默认值(插入必填): %s" % [
            c[0] for c in cols if c[2] == 'NO' and c[3] is None])
    for port in (8100, 8080, 8199):
        url = "http://127.0.0.1:%d/openapi.json" % port
        try:
            with urllib.request.urlopen(url, timeout=4) as r:
                spec = json.load(r)
        except Exception as e:
            print("  [openapi :%d] 打不开: %s" % (port, str(e)[:60]))
            continue
        print("")
        print("  === openapi :%d 里 auth/wallet/register 相关路由 ===" % port)
        for path, methods in sorted(spec.get("paths", {}).items()):
            if any(k in path.lower() for k in ("auth", "register", "login", "wallet", "signup")):
                print("   %-42s %s" % (path, ",".join(m.upper() for m in methods)))
        break

asyncio.run(m())