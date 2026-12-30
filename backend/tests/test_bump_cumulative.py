import asyncio, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
from decimal import Decimal as D
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from src.core.database import AsyncSessionLocal
import src.core.wallet_service as ws
from src.core.wallet_service import _bump_cumulative

FAKE_UID = 909090001
FAKE_TENANT = 1
ok_cnt = tot_cnt = 0

def _chk(name, got, want):
    global ok_cnt, tot_cnt
    tot_cnt += 1
    good = (got == want)
    if good: ok_cnt += 1
    print("   {} {} : got={} want={}".format("PASS" if good else "FAIL", name, got, want))

async def _step(label, coro):
    try:
        return await coro
    except DBAPIError as e:
        print("   !! SQL [{}]: {}".format(label, str(e)[:260].replace("\n", " "))); raise
    except Exception as e:
        print("   !! {} [{}]: {}".format(type(e).__name__, label, str(e)[:180])); raise

async def _cols(db):
    """NOT NULL 且无默认值的列 -> 自动填占位, 以后加列也不炸"""
    rows = (await db.execute(text(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_name='wallet' AND is_nullable='NO' AND column_default IS NULL"))).fetchall()
    m = {}
    for name, typ in rows:
        if name in ("id",): continue
        if name == "user_id":    m[name] = FAKE_UID
        elif name == "tenant_id":m[name] = FAKE_TENANT
        elif "decimal" in typ or "numeric" in typ: m[name] = 0
        elif "timestamp" in typ or "date" in typ:  m[name] = None   # 交给 DB default/触发器
        elif "bool" in typ: m[name] = False
        else: m[name] = "test"
    return m

async def _mk_wallet(db):
    vals = await _cols(db)
    cols = ", ".join(vals.keys())
    ph   = ", ".join(":" + k for k in vals.keys())
    r = await _step("INSERT", db.execute(text(
        f"INSERT INTO wallet ({cols}, balance, total_recharge, total_consume) "
        f"VALUES ({ph}, 0, 0, 0) RETURNING id"), vals))
    return r.scalar_one()

class _W:                      # 最小 Wallet 替身, 只给 .id
    def __init__(self, i): self.id = i

async def case(name, fn):
    global tot_cnt
    print(""); print(" --- {} ---".format(name))
    async with AsyncSessionLocal() as db:
        try:
            await fn(db)
        except Exception:
            tot_cnt += 1; print("   FAIL (未跑完)")
        finally:
            await db.rollback()

async def rd(db, wid, *cs):
    q = ", ".join(cs)
    return (await db.execute(text(f"SELECT {q} FROM wallet WHERE id=:id"), {"id": wid})).first()

async def c1(db):
    wid = await _mk_wallet(db)
    await _step("bump", _bump_cumulative(db, _W(wid), "recharge", D("10.00")))
    r = await rd(db, wid, "balance", "total_recharge", "total_consume")
    _chk("recharge 累加 total_recharge", r[1], D("10.00"))
    _chk("recharge 不动 balance",       r[0], D("0.00"))
    _chk("recharge 不碰 total_consume", r[2], D("0.00"))

async def c2(db):
    wid = await _mk_wallet(db)
    for a in ("10.00", "5.50", "0.01"):
        await _step("bump", _bump_cumulative(db, _W(wid), "recharge", D(a)))
    _chk("多次累加叠加", (await rd(db, wid, "total_recharge"))[0], D("15.51"))

async def c3(db):
    wid = await _mk_wallet(db)
    await _step("bump", _bump_cumulative(db, _W(wid), "recharge", D("10.00")))
    await _step("bump", _bump_cumulative(db, _W(wid), "consume",  D("3.00")))
    r = await rd(db, wid, "balance", "total_recharge", "total_consume")
    _chk("consume 累加 total_consume",   r[2], D("3.00"))
    _chk("consume 不影响 total_recharge", r[1], D("10.00"))
    _chk("consume 不动 balance",         r[0], D("0.00"))

async def c4(db):
    wid = await _mk_wallet(db)
    await _step("bump", _bump_cumulative(db, _W(wid), "recharge", D("10.00")))
    await _step("bump", _bump_cumulative(db, _W(wid), "admin_adjust", D("999")))
    r = await rd(db, wid, "total_recharge", "total_consume")
    _chk("未知类型不改任何列", (r[0], r[1]), (D("10.00"), D("0.00")))

async def c5(db):
    wid = await _mk_wallet(db)
    await _step("bump", _bump_cumulative(db, _W(wid), "recharge", D("-100")))
    r = await rd(db, wid, "total_recharge")
    _chk("负数/0 直接 return, 不倒退", r[0], D("0.00"))

async def c6(db):
    """防御性: 传裸 id 不该炸整个充值事务"""
    wid = await _mk_wallet(db)
    try:
        await _bump_cumulative(db, 999999999, "recharge", D("1.00"))
        print("   PASS 裸 int 静默 (已加防御)")
    except AttributeError:
        print("   WARN 裸 int 抛 AttributeError —— 建议加 hasattr 防御")
        global tot_cnt; tot_cnt += 1
    r = await rd(db, wid, "total_recharge")
    _chk("上一步失败不得污染本事务 wallet", r[0], D("0.00"))

async def main():
    for n, f in [("case1 recharge", c1), ("case2 叠加", c2), ("case3 consume", c3),
                 ("case4 未知类型", c4), ("case5 负数", c5), ("case6 类型防御", c6)]:
        await case(n, f)
    print("")
    print(" === {} / {} 通过 ===".format(ok_cnt, tot_cnt))

asyncio.run(main())
