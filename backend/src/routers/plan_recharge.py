"""遗留套餐/充值路由（兼容老前端：/plan/plan/list、/plan/recharge/create）。

历史坑（已修）：
  - 旧版引用 Plan.max_render_count / RedeemCode.used / Tenant.plan_id 等不存在的列，必炸
  - 旧版 getattr(user, "is_admin") -> 真实字段是 is_superuser
  - 旧版 pay_success 把订单置成 "paid"，而正统链路用 "success" -> 状态机撕裂，轮询永远等不到
  - 旧版 pay_success 只开套餐不给 wallet 加钱 -> 资损口径不一致
本版：状态词统一 STATUS_SUCCESS="success"，补单同时 开套餐 + 加钱包 + 写流水，
     兑码走原子 UPDATE ... RETURNING 防重放，金额一律 Decimal 入库。

新代码请优先用 /api/v1/billing/* 与 /api/v1/recharge/*，本文件只是老页面兼容层。
"""
from __future__ import annotations
import random

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from src.core.deps import dev_only
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.auth import get_current_user
from src.core.billing import tenant_of
from src.core.money import D, q2, to_float
from src.core.wallet_service import credit_recharge
from src.db.database import AsyncSessionLocal
from src.models.plan import Plan
from src.models.recharge_order import RechargeOrder
from src.models.redeem_code import RedeemCode
from src.models.subscription import UserSubscription

router = APIRouter(tags=["遗留套餐/充值（兼容层）"])

STATUS_PENDING = "pending"
STATUS_SUCCESS = "success"          # ← 全项目唯一成功态，别再用 "paid"


async def get_db():
    async with AsyncSessionLocal() as sess:
        yield sess


def _is_admin(user) -> bool:
    return bool(getattr(user, "is_superuser", False))     # ← 不是 is_admin


def _now():
    return datetime.now(timezone.utc)                      # ← timezone-aware，别用 utcnow()


def _plan_row(p: Plan) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "price": to_float(p.price_month or 0),
        "price_month": to_float(p.price_month or 0),
        "price_year": to_float(p.price_year or 0),
        "render_minutes": to_float(p.render_minutes or 0),
        "cloud_seconds": int(p.cloud_seconds or 0),
        "storage_gb": to_float(p.storage_gb or 0),
        "sub_account_max": p.sub_account_max or 0,
        "is_free": bool(p.is_free),
        "is_active": bool(p.is_active),
    }


async def _grant_plan(sess: AsyncSession, tenant_id: int, plan: Plan) -> UserSubscription:
    """按 tenant 取订阅；同套餐续费叠加，换套餐重置。加锁防并发重复叠。"""
    sub = (
        await sess.execute(
            select(UserSubscription)
            .where(UserSubscription.tenant_id == tenant_id)
            .order_by(UserSubscription.id.desc())
            .with_for_update()
        )
    ).scalars().first()
    rm, cs, sg = float(plan.render_minutes or 0), float(plan.cloud_seconds or 0), float(plan.storage_gb or 0)
    if sub is None:
        sub = UserSubscription(tenant_id=tenant_id, plan_id=plan.id,
                               remaining_render_minutes=rm, remaining_cloud_seconds=cs,
                               remaining_storage_gb=sg)
        sess.add(sub)
        await sess.flush()
    elif sub.plan_id == plan.id:
        sub.remaining_render_minutes = float(sub.remaining_render_minutes or 0) + rm
        sub.remaining_cloud_seconds = float(sub.remaining_cloud_seconds or 0) + cs
        sub.remaining_storage_gb = float(sub.remaining_storage_gb or 0) + sg
    else:
        sub.plan_id = plan.id
        sub.remaining_render_minutes, sub.remaining_cloud_seconds, sub.remaining_storage_gb = rm, cs, sg
    return sub


async def _credit_wallet(sess: AsyncSession, tenant_id: int, user_id: int,
                         amount: Decimal, remark: str, order_no: str) -> float:
    """公共入账服务收口：原子加 + 写流水，返回变动后余额。"""
    nb = await credit_recharge(
        sess, tenant_id=tenant_id, user_id=user_id,
        amount=amount, order_no=order_no, remark=remark,
    )
    return float(nb)


# ---------------- 套餐 ----------------
@router.get("/plan/list")
async def list_plan(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    rows = (await db.execute(select(Plan).where(Plan.is_active == True))).scalars().all()  # noqa: E712
    data = [_plan_row(p) for p in rows]
    return {"data": data, "items": data}


class PlanCreateReq(BaseModel):
    name: str
    render_minutes: float = 0
    cloud_seconds: int = 0
    storage_gb: float = 0
    price_month: float = 0
    price_year: float = 0
    sub_account_max: int = 0
    is_free: bool = False


@router.post("/plan/create")
async def create_plan(req: PlanCreateReq, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    if not _is_admin(user):
        raise HTTPException(403, "仅管理员可创建套餐")
    plan = Plan(name=req.name,
                render_minutes=float(req.render_minutes),
                cloud_seconds=req.cloud_seconds,
                storage_gb=float(req.storage_gb),
                price_month=q2(req.price_month), price_year=q2(req.price_year),
                sub_account_max=req.sub_account_max, is_free=req.is_free, is_active=True)
    db.add(plan)
    await db.commit()
    await db.refresh(plan)
    return _plan_row(plan)


# ---------------- 充值订单 ----------------
class RechargeReq(BaseModel):
    plan_id: int
    cycle: str = Field(default="month", pattern="^(month|year)$")


@router.post("/recharge/create")
async def create_recharge(req: RechargeReq, db: AsyncSession = Depends(get_db),
                          user=Depends(get_current_user)):
    plan = await db.scalar(select(Plan).where(Plan.id == req.plan_id))
    if not plan:
        raise HTTPException(404, "套餐不存在")
    price = plan.price_month if req.cycle == "month" else plan.price_year
    amount = q2(price if price is not None else 0)          # ← Decimal 入库，别塞 float
    order = RechargeOrder(
        order_no=f"PL{uuid.uuid4().hex[:20].upper()}", pay_tail=(q2(amount) + D(str(random.randint(1, 99))) / D("100")).quantize(D("0.01")),
        tenant_id=tenant_of(user),
        user_id=user.id,
        plan_id=plan.id,
        amount=amount,
        pay_method="mock",
        status=STATUS_PENDING,
    )
    db.add(order)
    await db.commit()
    await db.refresh(order)
    return {"order_id": order.id, "order_no": order.order_no,
            "amount": to_float(order.amount), "status": order.status}


@router.post("/recharge/{order_id}/pay_success", dependencies=[Depends(dev_only)], include_in_schema=False)
async def pay_success(order_id: int, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    """运维补单：置 success + 开套餐 + 钱包加钱 + 写流水（三件事一个事务）。

    真实支付走 /api/v1/recharge/mock-pay 与回调；这里只给老后台对账用。
    """
    if not _is_admin(user):
        raise HTTPException(403, "仅管理员可修正订单支付状态")

    order = await db.scalar(select(RechargeOrder).where(RechargeOrder.id == order_id))
    if not order or order.status == STATUS_SUCCESS:
        raise HTTPException(400, "订单无效或已处理")
    # 老数据里可能是 "paid"，也放行，但统一改写成 success
    plan = await db.scalar(select(Plan).where(Plan.id == order.plan_id))
    if not plan:
        raise HTTPException(404, "订单关联的套餐不存在")

    # 1) 订单状态（原子，防重复补单）
    res = await db.execute(
        update(RechargeOrder)
        .where(RechargeOrder.id == order.id, RechargeOrder.status != STATUS_SUCCESS)
        .values(status=STATUS_SUCCESS, pay_time=_now(), pay_method="admin_manual")
        .returning(RechargeOrder.id)
    )
    if res.scalar_one_or_none() is None:
        await db.rollback()
        raise HTTPException(400, "订单已被处理，勿重复补单")

    # 2) 开套餐
    sub = await _grant_plan(db, order.tenant_id, plan)

    # 3) 钱包加钱 + 流水（金额 0 的免费套餐跳过，但不报错）
    bal = None
    if q2(order.amount) > 0:
        bal = await _credit_wallet(db, order.tenant_id, order.user_id, order.amount,
                                   f"运维补单到账（操作员:{user.id}）", order.order_no)

    await db.commit()
    return {"msg": "充值成功，套餐已生效", "plan_id": plan.id, "tenant_id": order.tenant_id,
            "status": STATUS_SUCCESS,
            "wallet_balance": bal,
            "remaining_render_minutes": to_float(sub.remaining_render_minutes or 0)}


# ---------------- 兑换码 ----------------
class RedeemReq(BaseModel):
    code: str = Field(..., min_length=1, max_length=64)


@router.post("/redeem/use")
async def redeem_use(req: RedeemReq, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    """原子核销兑换码：UPDATE ... WHERE is_used=false RETURNING，抢不到的直接 400。"""
    code = (req.code or "").strip()
    if not code:
        raise HTTPException(400, "兑换码不能为空")
    tenant_id = tenant_of(user)

    # ← 原子抢占：两条并发请求只有一条能拿到行
    rc = (await db.execute(
        update(RedeemCode)
        .where(RedeemCode.code == code, RedeemCode.is_used == False)  # noqa: E712
        .values(is_used=True, used_by_tenant_id=tenant_id, used_at=_now())
        .returning(RedeemCode)
    )).scalars().first()
    if rc is None:
        raise HTTPException(400, "兑换码无效或已使用")

    sub = (await db.execute(
        select(UserSubscription)
        .where(UserSubscription.tenant_id == tenant_id)
        .order_by(UserSubscription.id.desc())
        .with_for_update()
    )).scalars().first()
    if sub is None:
        await db.rollback()
        raise HTTPException(400, "当前账号没有订阅记录，无法兑换")

    sub.remaining_render_minutes = round(float(sub.remaining_render_minutes or 0) + float(rc.add_render_minutes or 0), 2)
    sub.remaining_cloud_seconds  = round(float(sub.remaining_cloud_seconds  or 0) + float(rc.add_cloud_seconds  or 0), 2)
    sub.remaining_storage_gb     = round(float(sub.remaining_storage_gb     or 0) + float(rc.add_storage_gb     or 0), 2)
    await db.commit()

    return {"msg": "兑换成功",
            "add_render_minutes": to_float(rc.add_render_minutes or 0),
            "add_cloud_seconds": to_float(rc.add_cloud_seconds or 0),
            "remaining_render_minutes": sub.remaining_render_minutes,
            "remaining_cloud_seconds": sub.remaining_cloud_seconds}





