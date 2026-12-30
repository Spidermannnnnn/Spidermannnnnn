import asyncio, sys
sys.path.insert(0, "backend")
from sqlalchemy import delete
from src.db.database import AsyncSessionLocal
from src.models.recharge_order import RechargeOrder
try:
    from src.models.wallet_record import WalletRecord
except Exception:
    from src.models.wallet import WalletRecord

ORDER = "RACE-TEST-001"

async def m():
    async with AsyncSessionLocal() as s:
        n1 = await s.execute(delete(WalletRecord).where(WalletRecord.relate_order_no == ORDER))
        n2 = await s.execute(delete(RechargeOrder).where(RechargeOrder.order_no == ORDER))
        await s.commit()
        print("  已清: 流水 %s 条, 订单 %s 条" % (n1.rowcount, n2.rowcount))

asyncio.run(m())