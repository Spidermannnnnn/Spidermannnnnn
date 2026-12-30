import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

SQL = '''
WITH r AS (
  SELECT task_id, SUM(consume_minutes) m FROM billing_record
  WHERE consume_type IN ('render_reserve','cloud_reserve') GROUP BY task_id
),
s AS (
  SELECT task_id, SUM(consume_minutes) m FROM billing_record
  WHERE consume_type IN ('render','render_refund','render_adjust','cloud','cloud_refund','cloud_adjust')
  GROUP BY task_id
)
SELECT r.task_id, r.m AS reserved, COALESCE(s.m,0) AS settled, (r.m + COALESCE(s.m,0)) AS stuck
FROM r LEFT JOIN s ON r.task_id = s.task_id
WHERE ABS(r.m + COALESCE(s.m,0)) > 0.0001
ORDER BY ABS(r.m + COALESCE(s.m,0)) DESC
'''
async def m():
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(text(SQL))).fetchall()
        tot = sum(abs(x[3]) for x in rows)
        for x in rows[:15]:
            print(f"  {str(x[0])[:30]:32} 预扣{x[1]:>7} 结算{x[2]:>8} 卡住{x[3]:>7}")
        print(f"\n   悬空任务 {len(rows)} 个，合计卡住 {round(tot,2)} 分钟")
asyncio.run(m())