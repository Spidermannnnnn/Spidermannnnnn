# -*- coding: utf-8 -*-
"""充值订单 —— 下单 / 列表 / 轮询 / 开发沙箱 / 支付回调

修复清单:
  🔒1 router 钉 prefix="/recharge", 治 /api/v1/recharge/mock-pay 404 套娃
  🔒2 列表+状态口 挂租户&本人隔离 (原来无票 200 全表吐)
  🔒3 total 改 count(), 不再全表捞出来 len()
  🔒4 create 不再信任前端传的 user_id/tenant_id/status/order_no
  🔒5 金额闸 RECHARGE_MAX, 99999 进门就 400
  🔒6 order_no 撞唯一索引自重掷, 不 500
  🔒7 mock_pay / pay_callback 订单行 + 钱包行 双 with_for_update, 堵并发双花
  🔒8 回调金额用 Decimal(str()) 比, 不让 float 0.1+0.2 飘过去
  🔒9 utcnow() -> datetime.now(timezone.utc)
"""
import hmac
import random
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.core.auth import get_current_user
from src.core.deps import dev_only, dev_token_guard, mock_gate   # 🔒 按 config 真字段
from src.core.money import D, q2, to_float  # noqa: F401  (D 留着给别处 import)
from src.core.payment_gateway import (
    PaymentConfigError,
    PaymentGatewayError,
    create_payment,
    mock_enabled,
)
from src.db.database import AsyncSessionLocal
from src.models.recharge_order import RechargeOrder
from src.core.wallet_service import credit_recharge
from src.schemas.recharge import RechargeCreate, RechargeOut, ProofIn

# 🔒1 前缀由 main.py include(prefix="/api/v1/recharge") 统一给, 内部不再写 /recharge, 避免双段套娃
router = APIRouter(tags=["recharge"])

RECHARGE_MAX = float(getattr(settings, 'RECHARGE_MAX', 10000) or 10000)   # 🔒 钉成 float, 118行 Decimal>str 不再炸
RECHARGE_MIN = float(getattr(settings, 'RECHARGE_MIN', 0.01) or 0.01)   # 🔒 钉成 float, 118行 Decimal>str 不再炸


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def _scope(stmt, user):
    """🔒2 租户 + 本人 作用域; 超管放行"""
    stmt = stmt.where(RechargeOrder.tenant_id == getattr(user, "tenant_id", 0))
    if not getattr(user, "is_superuser", False):
        stmt = stmt.where(RechargeOrder.user_id == user.id)
    return stmt


def _new_order_no() -> str:
    return f"R{uuid.uuid4().hex[:16].upper()}"


@router.get("", response_model=dict)
async def get_recharge_list(
    order_no: Optional[str] = None,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    base = _scope(select(RechargeOrder), user)
    cnt = _scope(select(func.count()).select_from(RechargeOrder), user)
    if order_no:
        base = base.where(RechargeOrder.order_no == order_no)
        cnt = cnt.where(RechargeOrder.order_no == order_no)
    if status:
        base = base.where(RechargeOrder.status == status)
        cnt = cnt.where(RechargeOrder.status == status)

    total = (await db.execute(cnt)).scalar_one()          # 🔒3
    res = await db.execute(
        base.order_by(RechargeOrder.id.desc()).offset((page - 1) * size).limit(size)
    )
    rows = [RechargeOut.model_validate(i).model_dump(mode="json") for i in res.scalars().all()]
    return {"list": rows, "total": total, "page": page, "size": size}


@router.post("")
async def create_recharge(
    data: RechargeCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """创建充值订单并直接向支付通道下单。

    pay_params.provider = mock | wxpay | alipay
    """
    payload = data.model_dump()

    # 🔒4 前端塞啥都不认, 服务端钉死
    for k in ("user_id", "tenant_id", "status", "order_no", "pay_time"):
        payload.pop(k, None)
    payload["tenant_id"] = getattr(user, "tenant_id", 0)
    payload["user_id"] = user.id
    payload["status"] = "pending"
    payload["pay_method"] = payload.get("pay_method") or (settings.PAY_PROVIDER or "mock")

    # 🔒5 金额闸
    amt = Decimal(str(payload.get("amount") or "0")).quantize(Decimal("0.01"))
    if amt < RECHARGE_MIN or amt > RECHARGE_MAX:
        raise HTTPException(status_code=400, detail=f"amount 越界（{RECHARGE_MIN}~{RECHARGE_MAX}）")
    payload["amount"] = amt

    obj = RechargeOrder(**payload)
    if getattr(obj, "pay_tail", None) is None:
        obj.pay_tail = (amt + Decimal(random.randint(1, 99)) / Decimal(100)).quantize(Decimal("0.01"))
    obj.order_no = _new_order_no()

    db.add(obj)
    try:
        await db.commit()                                   # 🔒6 撞唯一索引就重掷一次
    except Exception:
        await db.rollback()
        obj.order_no = _new_order_no()
        db.add(obj)
        await db.commit()
    await db.refresh(obj)

    order = RechargeOut.model_validate(obj).model_dump(mode="json")
    try:
        pay_params = await create_payment(
            order_no=obj.order_no,
            amount=to_float(obj.amount),
            description=f"短剧服务充值 ¥{float(obj.amount):.2f}",
        )
    except PaymentConfigError as exc:
        # 订单已落 pending, 只是没拿到支付参数 —— 503 是对的形状, 别改 200
        raise HTTPException(status_code=503, detail=f"支付通道未就绪：{exc}")
    except PaymentGatewayError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    order["pay_params"] = pay_params
    return order


@router.get("/{order_no}/status")
async def recharge_status(
    order_no: str,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """前端轮询支付结果。🔒2 别人的单号一律 404, 不给探测空间。"""
    order = await db.scalar(_scope(select(RechargeOrder), user).where(RechargeOrder.order_no == order_no))
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    return {
        "order_no": order.order_no,
        "status": order.status,
        "amount": to_float(order.amount),
        "pay_time": order.pay_time.isoformat() if order.pay_time else None,
    }


@router.post("/{order_no}/proof")
async def submit_proof(
    order_no: str,
    data: ProofIn,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """提交个人付款凭证（截图 + 平台流水号）。仅 pending 可改；流水号走唯一约束幂等。"""
    if data.order_no and data.order_no != order_no:
        raise HTTPException(status_code=400, detail="订单号不一致")
    order = await db.scalar(_scope(select(RechargeOrder), user).where(RechargeOrder.order_no == order_no))
    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status != "pending":
        raise HTTPException(status_code=400, detail=f"订单状态不可提交凭证：{order.status}")

    order.proof_url = data.proof_url or None
    if data.channel_txn_id:
        order.channel_txn_id = data.channel_txn_id
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=400, detail="流水号已被占用或入库失败")
    await db.refresh(order)
    return RechargeOut.model_validate(order).model_dump(mode="json")


# @router.post("/mock-pay", dependencies=[Depends(dev_only)])
# async def mock_pay(
#     order_no: str,
#     db: AsyncSession = Depends(get_db),
#     x_dev_token: Optional[str] = Header(default=None, alias="X-Dev-Token"),
# ):
#     """开发沙箱: pending -> success 并入账。生产环境由 dev_only 直接 404。"""
#     if not mock_enabled():
#         raise HTTPException(status_code=403, detail="模拟支付在当前环境已关闭")
#     if (settings.PAY_PROVIDER or "mock").lower() != "mock":
#         raise HTTPException(status_code=403, detail="当前支付通道不是 mock，禁止调用模拟支付")
#     dev_token = getattr(settings, "DEV_TOKEN", "")
#     if dev_token and not hmac.compare_digest(x_dev_token or "", dev_token):
#         raise HTTPException(status_code=401, detail="dev token 不对")

#     async with db.begin():
#         # 🔒7 锁订单: 并发第二个进来瞅见已是 success
#         order = await db.scalar(
#             select(RechargeOrder).where(RechargeOrder.order_no == order_no).with_for_update()
#         )
#         if not order:
#             raise HTTPException(status_code=404, detail="订单不存在")
#         if order.status == "success":
#             return {"msg": "已处理", "status": "success"}
#         if order.status != "pending":
#             raise HTTPException(status_code=400, detail=f"订单状态不可支付：{order.status}")

#         order.status = "success"
#         order.pay_time = datetime.now(timezone.utc)          # 🔒9

#         new_bal = await credit_recharge(
#             db, tenant_id=order.tenant_id, user_id=order.user_id,
#             amount=order.amount, order_no=order.order_no,
#             remark="模拟支付到账（开发沙箱）",
#         )

#     return {"msg": "模拟支付成功", "status": "success", "balance": to_float(new_bal)}


@router.post("/pay_callback")
async def pay_callback(
    order_no: str,
    amount: float,
    x_callback_token: Optional[str] = Header(default=None, alias="X-Callback-Token"),
    db: AsyncSession = Depends(get_db),
):
    """支付网关回调 —— 不登录, 但必须持 CALLBACK_SECRET 且金额精确一致。"""
    secret = getattr(settings, "CALLBACK_SECRET", "")
    if not secret:
        raise HTTPException(status_code=503, detail="支付回调未配置")
    if not x_callback_token or not hmac.compare_digest(x_callback_token, secret):
        raise HTTPException(status_code=401, detail="回调签名校验失败")

    # 🔒8 float 先进 Decimal(str) 再量化, 别拿 0.1+0.2 跟库里比
    try:
        got = Decimal(str(amount)).quantize(Decimal("0.01"))
    except Exception:
        raise HTTPException(status_code=400, detail="金额参数非法")

    async with db.begin():
        order = await db.scalar(
            select(RechargeOrder).where(RechargeOrder.order_no == order_no).with_for_update()
        )
        if not order:
            raise HTTPException(status_code=404, detail="订单不存在")
        if order.status == "success":
            return {"msg": "已处理"}                          # 🔒 幂等落在锁后面
        if order.status != "pending":
            raise HTTPException(status_code=400, detail=f"订单状态不可回调：{order.status}")
        if q2(order.amount) != got:
            raise HTTPException(status_code=400, detail="订单金额不一致")

        order.status = "success"
        order.pay_time = datetime.now(timezone.utc)
        await credit_recharge(
            db, tenant_id=order.tenant_id, user_id=order.user_id,
            amount=order.amount, order_no=order.order_no,
            remark="充值订单自动到账",
        )

    return {"msg": "success"}
