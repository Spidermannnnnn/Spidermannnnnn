import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import text
from src.db.database import AsyncSessionLocal

APPLY = True   # 先 DRY，确认后改 True

async def m():
    async with AsyncSessionLocal() as s:
        for name, sql in [
            ("金额上限", "ALTER TABLE wallet_record_quarantine "
                        "ADD CONSTRAINT chk_quar_amount "
                        "CHECK (ABS(amount) <= 1000000) NOT VALID"),
            ("余额上限", "ALTER TABLE wallet_record_quarantine "
                        "ADD CONSTRAINT chk_quar_balance "
                        "CHECK (ABS(balance_after) <= 100000000) NOT VALID"),
        ]:
            ex = (await s.execute(text(
                "SELECT conname FROM pg_constraint WHERE conname=:n"),
                {"n": sql.split("ADD CONSTRAINT ")[1].split(" ")[0]})).fetchall()
            if ex:
                print("  [跳过] %s 已存在" % name); continue
            if not APPLY:
                print("  [DRY] 将添加 %s" % name); continue
            await s.execute(text(sql))
            print("  [OK] %s 已添加 (NOT VALID, 不锁表)" % name)
        if APPLY:
            await s.commit()
            print("\n  已提交。历史行未校验，新写入受约束。")
        else:
            print("\n  DRY RUN — 未改动。确认后改 APPLY=True")
asyncio.run(m())
