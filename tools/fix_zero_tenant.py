import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

DRY = True

async def m():
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(text('''
            WITH r AS (
              SELECT task_id, SUM(consume_minutes) m, MAX(tenant_id) tid
              FROM billing_record
              WHERE consume_type IN ('render_reserve','cloud_reserve') GROUP BY task_id
            ),
            f AS (SELECT task_id, SUM(consume_minutes) m FROM billing_record
              WHERE consume_type LIKE '%refund' GROUP BY task_id),
            c AS (SELECT task_id, SUM(consume_minutes) m FROM billing_record
              WHERE consume_type IN ('render','cloud','render_adjust','cloud_adjust') GROUP BY task_id)
            SELECT r.tid, r.task_id, r.m, COALESCE(c.m,0), COALESCE(f.m,0)
            FROM r LEFT JOIN f ON r.task_id=f.task_id LEFT JOIN c ON r.task_id=c.task_id
            WHERE r.tid = 0 AND ABS(r.m + COALESCE(c.m,0) + COALESCE(f.m,0)) > 0.0001
        '''))).fetchall()
        print("  待补退 %d 条" % len(rows))
        for tid, tk, rv, cd, rf in rows:
            print("   tid=%s task=%s 预扣%s 消耗%s 退还%s" % (tid, tk[:12], rv, cd, rf))
        if DRY:
            print("\n   DRY RUN — 把 DRY 改成 False 才会真写")
        else:
            for tid, tk, rv, cd, rf in rows:
                gap = rv + cd + rf
                if gap <= 0: continue
                await s.execute(text('''
                    INSERT INTO billing_record (tenant_id, task_id, consume_type, consume_minutes, remark)
                    VALUES (0, :tk, 'render_refund', :g, '兜底补退：tenant_id=0 悬空预扣')
                '''), {"tk": tk, "g": -gap})
            await s.commit()
            print("   已补退")
asyncio.run(m())