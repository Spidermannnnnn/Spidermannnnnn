import os, asyncio, sys
# ★ 在 import src.* 之前占位, 避免 pydantic_settings 去读被锁的 .env
os.environ.setdefault("ENV", "test")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

# 若 .env 仍读不到, 用临时空文件顶替(dotenv 只读得存在的文件)
try:
    from src.db.database import AsyncSessionLocal  # noqa
except PermissionError as e:
    print("  .env 仍不可读:", e)
    print("  -> 先跑: icacls .\\.env /grant \"%s:R\" /inheritance:e" % os.environ.get("USERNAME"))
    raise SystemExit(1)

from sqlalchemy import select, func
from src.models.recharge_order import RechargeOrder
from src.core.payment import credit_recharge_order

ORDER = "RACE-TEST-001"

async def setup():
    async with AsyncSessionLocal() as s:
        if await s.scalar(select(RechargeOrder).where(RechargeOrder.order_no == ORDER)):
            await s.execute(RechargeOrder.__table__.delete().where(RechargeOrder.order_no == ORDER))
            await s.commit()
        s.add(RechargeOrder(order_no=ORDER, tenant_id=1, user_id=1,
                            amount=10, status="pending", pay_method=None))
        await s.commit()

async def m():
    await setup()
    print("  并发打 20 发 ...")
    await asyncio.gather(*[credit_recharge_order(ORDER, 10, "wxpay") for _ in range(20)],
                         return_exceptions=True)
    async with AsyncSessionLocal() as s:
        st = await s.scalar(select(RechargeOrder.status).where(RechargeOrder.order_no == ORDER))
        n = await s.scalar(select(func.count()).select_from(RechargeOrder).where(RechargeOrder.order_no == ORDER))
    print("  订单终态:", st, "| 订单条数:", n)
    print("  ★ 幂等生效" if st == "success" and n == 1 else "  !! 异常")

asyncio.run(m())