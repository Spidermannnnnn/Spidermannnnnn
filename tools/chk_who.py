import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

TID = "0a994fe469f446f2811635017e4f90e1"

async def m():
    async with AsyncSessionLocal() as s:
        print("  === 这条 task_id 的全部流水（含 tenant_id）===")
        rows = (await s.execute(text(
            "SELECT id, tenant_id, consume_type, consume_minutes, created_at, remark "
            "FROM billing_record WHERE task_id = :t ORDER BY id"
        ), {"t": TID})).fetchall()
        for r in rows:
            print("   id=%s tid=%s %s %s  %s" % (r[0], r[1], r[2], r[3], str(r[4])[:19]))
        print("")
        print("  === 按 tenant_id 汇总该任务净额 ====")
        r2 = (await s.execute(text(
            "SELECT tenant_id, SUM(consume_minutes) FROM billing_record WHERE task_id=:t GROUP BY tenant_id"
        ), {"t": TID})).fetchall()
        for x in r2:
            print("   tenant_id=%s 净额=%s" % (x[0], x[1]))
        print("")
        print("  === episode=999999 真实归属（找真租户）===")
        try:
            e = (await s.execute(text(
                "SELECT id, user_id FROM episode WHERE id=999999"
            ))).fetchall()
            print("   episode 行: %s" % (e if e else "无此 episode"))
        except Exception as ex:
            print("   episode 表查询失败: %s" % str(ex)[:100])
asyncio.run(m())