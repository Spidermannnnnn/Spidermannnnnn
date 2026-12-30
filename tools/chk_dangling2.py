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
SELECT r.task_id, r.m AS reserved, COALESCE(s.m,0) AS actual,
       (r.m - COALESCE(s.m,0)) AS gap
FROM r LEFT JOIN s ON r.task_id = s.task_id
WHERE ABS(r.m - COALESCE(s.m,0)) > 0.0001
ORDER BY ABS(r.m - COALESCE(s.m,0)) DESC
'''
async def m():
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(text(SQL))).fetchall()
        tot = sum(abs(x[3]) for x in rows)
        for x in rows[:15]:
            print(f"  {str(x[0])[:30]:32} 预扣{x[1]:>7} 实际{x[2]:>8} 缺口{x[3]:>7}")
        print(f"\n   真悬空 {len(rows)} 个，净缺口 {round(tot,2)} 分钟")
        print("   （负数缺口 = 多收了用户）")
asyncio.run(m())