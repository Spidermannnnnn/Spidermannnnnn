import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

DRY = True          # ← 确认无误后改 False
KEEP_USER_IDS = (1, 2, 10, 11, 13)   # 现有真实账号，钱包/流水一律不动

async def m():
    async with AsyncSessionLocal() as s:
        # 1) 隔离区：只删测试标记 + 越界压测
        q1 = '''
          SELECT id, remark, amount, created_at FROM wallet_record_quarantine
          WHERE remark LIKE '自动化测试回滚%'
             OR remark IN ('verify','复验','gate','regress','回归','精度测试 8','重启前还账')
             OR ABS(amount) > 1000000
          ORDER BY id
        '''
        r1 = (await s.execute(text(q1))).fetchall()
        print("  [隔离区] 待删 %d 行" % len(r1))
        for x in r1[:6]:
            print("     id=%-5s %-22s %s" % (x[0], str(x[1])[:22], x[2]))

        # 2) 归档区：同一批测试痕迹
        q2 = '''
          SELECT id, remark, amount FROM wallet_record_archive
          WHERE remark LIKE '自动化测试回滚%'
             OR remark IN ('verify','复验','gate','regress','回归','精度测试 8','重启前还账')
             OR ABS(amount) > 1000000
          ORDER BY id
        '''
        try:
            r2 = (await s.execute(text(q2))).fetchall()
            print("  [归档区] 待删 %d 行" % len(r2))
        except Exception as e:
            r2 = []
            print("  [归档区] 跳过:", str(e).split(chr(10))[0][:70])

        # 3) 真钱包：确认不动
        w = (await s.execute(text(
            "SELECT tenant_id, user_id, balance FROM wallet ORDER BY user_id"))).fetchall()
        print("  [钱包] 保留 %d 行:" % len(w))
        for x in w:
            print("     tid=%s user=%s 余额=%s" % (x[0], x[1], x[2]))
        n_br = (await s.execute(text("SELECT count(*) FROM billing_record"))).scalar()
        print("  [计费流水] 保留 %s 行（本次不碰）" % n_br)

        if DRY:
            print("\n   DRY RUN — 没删任何东西。确认后把 DRY 改 False")
            return
        d1 = await s.execute(text("DELETE FROM wallet_record_quarantine WHERE id IN (" +
            ",".join(str(x[0]) for x in r1) + ")")) if r1 else None
        d2 = await s.execute(text("DELETE FROM wallet_record_archive WHERE id IN (" +
            ",".join(str(x[0]) for x in r2) + ")")) if r2 else None
        await s.commit()
        print("\n   已删 隔离区%s行 归档区%s行" % (
            d1.rowcount if d1 is not None else 0, d2.rowcount if d2 is not None else 0))
        print("   钱包与计费流水未改动")

asyncio.run(m())