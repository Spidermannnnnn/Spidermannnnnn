import asyncio, sys, inspect
sys.path.insert(0, "backend")
from types import SimpleNamespace
from fastapi import HTTPException
from src.routers.wallet import adjust_wallet
from src.schemas.wallet import WalletAdjust

class FakeDB:
    async def scalar(self, *a, **k): return None
    async def commit(self): pass

def build_args():
    try:
        return WalletAdjust(amount=100, remark="exploit test")
    except Exception:
        return WalletAdjust(**{"amount": 100, "remark": "exploit test"})

async def call(user, type_):
    sig = inspect.signature(adjust_wallet)
    kw = {"data": build_args(), "db": FakeDB(), "user": user}
    if "type" in sig.parameters: kw["type"] = type_
    if "tenant_id" in sig.parameters: kw["tenant_id"] = None
    if "user_id" in sig.parameters: kw["user_id"] = None
    if "relate_order_no" in sig.parameters: kw["relate_order_no"] = None
    return await adjust_wallet(**kw)

async def m():
    normal = SimpleNamespace(id=11, tenant_id=1, is_superuser=False)
    root = SimpleNamespace(id=13, tenant_id=1, is_superuser=True)
    res = []
    for name, u, t in (("普通用户 admin_adjust", normal, "admin_adjust"),
                       ("普通用户 type=recharge", normal, "recharge"),
                       ("超管 admin_adjust", root, "admin_adjust")):
        try:
            await call(u, t)
            res.append((name, "FAIL", "竟然放行了"))
        except HTTPException as e:
            ok = e.status_code in (400, 403) if "普通" in name else (e.status_code != 403)
            res.append((name, "OK" if ok else "FAIL", "HTTP %s %s" % (e.status_code, e.detail)))
        except Exception as e:
            if "超管" in name:
                res.append((name, "OK", "过了403关卡, 后续被 %s 挡下" % type(e).__name__))
            else:
                res.append((name, "FAIL", "%s: %s" % (type(e).__name__, e)))
    print("")
    print("  === adjust_wallet 鉴权验证 ===")
    for n, s, i in res:
        print("  [%-4s] %-22s %s" % (s, n, i))
    print("")
    print("  三条全过 —— 印钞口已封住" if all(r[1]=="OK" for r in res) else "  有 FAIL, 见上")

asyncio.run(m())
