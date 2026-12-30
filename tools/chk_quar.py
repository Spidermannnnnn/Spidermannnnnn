import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

async def one(sql):
    async with AsyncSessionLocal() as s:
        try:
            return (await s.execute(text(sql))).fetchall()
        except Exception as e:
            return ("ERR", str(e).split(chr(10))[0][:100])

async def m():
    print("  === quarantine 表结构 ===")
    r = await one("SELECT column_name, data_type FROM information_schema.columns "
                  "WHERE table_name='wallet_record_quarantine' ORDER BY ordinal_position")
    if isinstance(r, tuple): print("   ERR:", r[1]); return
    cols = [x[0] for x in r]
    print("   ", ", ".join(cols))

    print("")
    print("  === 隔离原因分布 ===")
    for c in ('reason', 'quarantine_reason', 'fail_reason', 'err', 'note', 'remark', 'status'):
        if c not in cols: continue
        rr = await one("SELECT %s, count(*), MIN(created_at), MAX(created_at) "
                       "FROM wallet_record_quarantine GROUP BY %s ORDER BY 2 DESC LIMIT 10" % (c, c))
        if isinstance(rr, tuple): continue
        print("   [按 %s]" % c)
        for x in rr:
            print("      %-40s %s 行  %s ~ %s" % (str(x[0])[:40], x[1], str(x[2])[:10], str(x[3])[:10]))

    print("")
    print("  === 金额合计 ===")
    for c in ('amount', 'balance', 'delta', 'change_amount'):
        if c not in cols: continue
        rr = await one("SELECT tenant_id, count(*), SUM(%s) FROM wallet_record_quarantine "
                       "GROUP BY tenant_id" % c)
        if isinstance(rr, tuple): continue
        for x in rr:
            print("   tid=%s  %s 行  合计 %s" % (x[0], x[1], x[2]))

    print("")
    print("  === 最近 8 条样本 ===")
    sel = [c for c in ('id','tenant_id','user_id','amount','type','reason','status','created_at') if c in cols]
    rr = await one("SELECT " + ",".join(sel) + " FROM wallet_record_quarantine ORDER BY id DESC LIMIT 8")
    if not isinstance(rr, tuple):
        for x in rr:
            print("   ", " | ".join(str(v)[:26] for v in x))

    print("")
    print("  === wallet 表当前余额 ===")
    rr = await one("SELECT tenant_id, user_id, balance FROM wallet ORDER BY tenant_id, user_id")
    for x in rr if not isinstance(rr, tuple) else []:
        print("   tid=%s user=%s 余额=%s" % (x[0], x[1], x[2]))

asyncio.run(m())