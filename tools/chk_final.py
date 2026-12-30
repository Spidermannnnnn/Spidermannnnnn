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
    WHEN COALESCE(f.m,0) > 0 AND ABS(r.m + COALESCE(f.m,0)) < 0.0001 THEN 'failed_ok'
    WHEN COALESCE(c.m,0) >= r.m - 0.0001 THEN 'settled_ok'
    WHEN COALESCE(c.m,0) + COALESCE(f.m,0) >= r.m - 0.0001 THEN 'settled_ok'
    ELSE 'DANGLING'
  END AS st
FROM r LEFT JOIN c ON r.task_id=c.task_id LEFT JOIN f ON r.task_id=f.task_id
ORDER BY CASE WHEN COALESCE(c.m,0)+COALESCE(f.m,0) < r.m - 0.0001 THEN 0 ELSE 1 END, r.task_id
'''
async def m():
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(text(SQL))).fetchall()
        bad = [x for x in rows if x[4] == 'DANGLING']
        ok = [x for x in rows if x[4] != 'DANGLING']
        stuck = sum(x[1] - x[2] - x[3] for x in bad)
        print(f"   已闭环 {len(ok)} 个 ｜ 真悬空 {len(bad)} 个")
        print(f"   悬空净额 {round(stuck,2)} 分钟\n")
        for x in bad[:15]:
            print(f"   {str(x[0])[:30]:32} 预扣{x[1]:>6} 消耗{x[2]:>7} 退还{x[3]:>7} 缺口{round(x[1]-x[2]-x[3],3):>7}")
asyncio.run(m())