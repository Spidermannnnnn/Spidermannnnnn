import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

SQL = '''
WITH r AS (
  SELECT task_id, SUM(consume_minutes) m FROM billing_record
  WHERE consume_type IN ('render_reserve','cloud_reserve') GROUP BY task_id
),
c AS (
  SELECT task_id, SUM(consume_minutes) m FROM billing_record
  WHERE consume_type IN ('render','cloud','render_adjust','cloud_adjust') GROUP BY task_id
),
f AS (
  SELECT task_id, SUM(consume_minutes) m FROM billing_record
  WHERE consume_type IN ('render_refund','cloud_refund') GROUP BY task_id
)
SELECT r.task_id, r.m, COALESCE(c.m,0), COALESCE(f.m,0),
  CASE
    WHEN ABS(r.m + COALESCE(c.m,0) + COALESCE(f.m,0)) < 0.0001 THEN 'ok_zero'
    WHEN COALESCE(c.m,0) >= r.m - 0.0001 THEN 'settled_ok'
    WHEN ABS(r.m + COALESCE(f.m,0)) < 0.0001 THEN 'failed_ok'
    ELSE 'DANGLING'
  END AS st
FROM r LEFT JOIN c ON r.task_id=c.task_id LEFT JOIN f ON r.task_id=f.task_id
'''
async def m():
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(text(SQL))).fetchall()
        bad = [x for x in rows if x[4] == 'DANGLING']
        ok = [x for x in rows if x[4] != 'DANGLING']
        print(f"   闭环 {len(ok)} ｜ 真悬空 {len(bad)} ｜ 净额 {round(sum(x[1]+x[2]+x[3] for x in bad),2)} 分")
        for x in bad:
            print(f"   {x[0]} 预扣{x[1]} 消耗{x[2]} 退还{x[3]}")
asyncio.run(m())