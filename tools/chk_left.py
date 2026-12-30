import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

async def m():
    async with AsyncSessionLocal() as s:
        print("  === 未被判据覆盖的行 ===")
        r = (await s.execute(text('''
          SELECT id, tenant_id, user_id, amount, balance_after, type,
                 relate_order_no, remark, created_at
          FROM wallet_record_quarantine
          WHERE NOT (remark LIKE '自动化测试回滚%'
             OR remark IN ('verify','复验','gate','regress','回归','精度测试 8','重启前还账')
             OR ABS(amount) > 1000000)
          ORDER BY id
        '''))).fetchall()
        print("   共 %d 行" % len(r))
        for x in r:
            print("   ---")
            print("     id=%s tid=%s user=%s type=%s" % (x[0], x[1], x[2], x[5]))
            print("     amount=%s balance_after=%s" % (x[3], x[4]))
            print("     order=%r remark=%r" % (x[6], x[7]))
            print("     %s" % x[8])
        print("")
        print("  === 按 type 汇总全表 ===")
        for x in (await s.execute(text(
            "SELECT type, count(*), SUM(amount) FROM wallet_record_quarantine "
            "GROUP BY type ORDER BY 2 DESC"))).fetchall():
            print("     %-18s %s 行  合计 %s" % (x[0], x[1], x[2]))
asyncio.run(m())