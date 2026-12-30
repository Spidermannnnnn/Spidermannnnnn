import asyncio, re, sys
sys.path.insert(0, r"E:\Project\ai_drama_saas\backend")
import aiohttp
from sqlalchemy import text
from src.core.database import AsyncSessionLocal

BASE = "http://127.0.0.1:8100"
ONO  = sys.argv[1] if len(sys.argv) > 1 else "IDEME2A9621A9FEF4F23"
UID  = 35
_cfg = open(r"E:\Project\ai_drama_saas\backend\.env", encoding="utf-8").read()
TOKEN = re.search(r"^CALLBACK_SECRET=(.+)$", _cfg, re.M).group(1).strip()
print("  token head =", TOKEN[:3], "len =", len(TOKEN))

async def snap(tag):
    async with AsyncSessionLocal() as db:
        b = (await db.execute(text("SELECT balance,total_recharge FROM wallet WHERE user_id=:u"), {"u": UID})).fetchone()
        n = (await db.execute(text(
            "SELECT count(*),coalesce(sum(amount),0) FROM wallet_record WHERE user_id=:u AND type='recharge'"),
            {"u": UID})).fetchone()
        o = (await db.execute(text("SELECT status FROM recharge_orders WHERE order_no=:o"), {"o": ONO})).fetchone()
    print(f"  {tag}: balance={b[0]} total={b[1]} rec_cnt={n[0]} rec_sum={n[1]} status={o[0] if o else '?'}")

async def fire(session, url, token):
    try:
        async with session.post(url, headers={"X-Callback-Token": token}, json={},
                                timeout=aiohttp.ClientTimeout(total=25)) as r:
            return r.status
    except Exception as e:
        return f"ERR:{type(e).__name__}"

async def main():
    await snap("BEFORE")
    cb  = f"{BASE}/api/v1/recharge/pay_callback?order_no={ONO}&amount=10.00"
    cbB = f"{BASE}/api/v1/recharge/pay_callback?order_no={ONO}&amount=999.99"
    async with aiohttp.ClientSession() as s:
        print("\n  ---- T1 concurrent x5 ----")
        res = await asyncio.gather(*[fire(s, cb, TOKEN) for _ in range(5)])
        for i, c in enumerate(res, 1):
            print(f"    #{i} = {c}")
        print("\n  ---- T2..T4 ----")
        print(f"  T2 replay    : {await fire(s, cb, TOKEN)}")
        print(f"  T3 tamper    : {await fire(s, cbB, TOKEN)}")
        print(f"  T4 bad token : {await fire(s, cb, 'wrong')}")
    await asyncio.sleep(2)
    await snap("AFTER ")
    print("\n  EXPECT: balance +10, rec_cnt +1, status success")

asyncio.run(main())
