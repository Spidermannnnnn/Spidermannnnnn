import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

SQL = '''
WITH r AS (
  SELECT task_id, SUM(consume_minutes) m FROM billing_record
  WHERE consume_type IN ('render_reserve','cloud_reserve') GROUP BY task_id
),
c AS (   -- 真实消耗：结算 + 补差（adjust 是补差，不是独立消耗）
  SELECT task_id, SUM(consume_minutes) m FROM billing_record
  WHERE consume_type IN ('render','cloud','render_adjust','cloud_adjust') GROUP BY task_id
),
f AS (   -- 退还：应等于预扣
  SELECT task_id, SUM(consume_minutes) m FROM billing_record
  WHERE consume_type IN ('render_refund','cloud_refund') GROUP BY task_id
)
SELECT r.task_id, r.m AS reserved, COALESCE(c.m,0) AS consumed, COALESCE(f.m,0) AS refunded,
       (r.m + COALESCE(c.m,0) + COALESCE(f.m,0)) AS net
FROM r LEFT JOIN c ON r.task_id=c.task_id LEFT JOIN f ON r.task_id=f.task_id
WHERE ABS(r.m + COALESCE(c.m,0) + COALESCE(f.m,0)) > 0.0001
ORDER BY ABS(r.m + COALESCE(c.m,0) + COALESCE(f.m,0)) DESC
'''
async def m():
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(text(SQL))).fetchall()
        over = [x for x in rows if x[4] > 0]
        under = [x for x in rows if x[4] < 0]
        print(f"   未闭环 {len(rows)} 个")
        print(f"   ├ 钱卡住(预扣未退) {len(over)} 个，合计 {round(sum(x[4] for x in over),2)} 分钟")
        print(f"   └ 多退给用户 {len(under)} 个，合计 {round(-sum(x[4] for x in under),2)} 分钟")
        print()
        for x in rows[:12]:
            tag = "卡住" if x[4]>0 else "多退"
            print(f"   {str(x[0])[:30]:32} 预扣{x[1]:>6} 消耗{x[2]:>7} 退还{x[3]:>7} → {tag}{abs(x[4]):>6}")
asyncio.run(m())