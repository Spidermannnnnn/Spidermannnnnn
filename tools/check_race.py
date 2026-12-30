import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import select, func
from src.db.database import AsyncSessionLocal
try:
    from src.models.wallet_record import WalletRecord
except Exception:
    from src.models.wallet import WalletRecord

ORDER = "RACE-TEST-001"

async def m():
    async with AsyncSessionLocal() as s:
        n = await s.scalar(
            select(func.count()).select_from(WalletRecord)
            .where(WalletRecord.relate_order_no == ORDER)
        )
        print("  流水条数:", n, "(应为 1)")
        rows = (await s.execute(
            select(WalletRecord).where(WalletRecord.relate_order_no == ORDER)
        )).scalars().all()
        for r in rows:
            print("    - id=%s type=%s amount=%s balance_after=%s sandbox=%s %s" % (
                r.id, r.type, r.amount, r.balance_after, r.is_sandbox, r.created_at))
        print("")
        print("  ★ 钱没翻倍" if n == 1 else "  !! 有重复入账, 双花漏洞仍在")

asyncio.run(m())