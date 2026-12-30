"""支付路由 - 个人收款人工核销版（异步版）"""
import random
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update, func as sa_func, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.auth import get_current_user
from src.core.money import q2
from src.core.wallet_service import credit_recharge, is_sandbox_channel
from src.db.database import AsyncSessionLocal
from src.models_pay.pay_models import PayOrder, PayChannel, PayReconcileLog

# 人工核销渠道 code: 唯一来源, 勿在别处再写字面量
PERSONAL_MANUAL_CHANNEL = "personal_manual"


def _now():
    return datetime.now(timezone.utc)


router = APIRouter(prefix="/api/v1/pay", tags=["pay"])
admin_router = APIRouter(prefix="/api/v1/admin/pay", tags=["admin-pay"])


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


def require_admin(user=Depends(get_current_user)):
    if not getattr(user, "is_superuser", False):
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def gen_order_no(prefix="PAY"):
    # 秒级时间戳 + uuid4 全量 hex(32) + 短随机, 杜绝同秒碰撞
    return f"{prefix}{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex}{random.randint(10, 99)}"


DEDUP_WINDOW = 60


class CreateOrderReq(BaseModel):
    amount: Decimal = Field(..., gt=0, le=5000)
    order_type: str = "recharge"
    meta: dict = {}
    idempotency_key: str | None = Field(None, max_length=64)


async def _active_channel(db, code: str | None = None) -> PayChannel:
    """取启用中的支付渠道; 未配置/已停用一律 503, 不静默降级到手工渠道."""
    if code:
        ch = await db.scalar(select(PayChannel).filter_by(code=code, is_active=True))
    else:
        ch = await db.scalar(
            select(PayChannel).filter_by(is_active=True).order_by(PayChannel.id.asc()).limit(1)
        )
    if ch is None:
        raise HTTPException(status_code=503, detail="支付渠道未配置，请联系管理员")
    return ch


async def _channel_qrcode(db) -> str:
    """🔒 走 _active_channel 同一套判定: 停用/缺配置一律 503, 不返回 '' 造出付不了款的订单."""
    ch = await _active_channel(db, PERSONAL_MANUAL_CHANNEL)
    url = (ch.config or {}).get("qrcode_url")
    if not url or not str(url).strip():
        raise HTTPException(status_code=503, detail="支付渠道未配置，请联系管理员")
    return url


def _order_resp(o: PayOrder, reused: bool = False) -> dict:
    # qrcode_url 恒为占位, 由调用方覆盖; 勿直接依赖本字段
    return {"order_no": o.order_no, "amount": float(o.amount),
            "pay_tail": float((o.meta or {}).get("pay_tail") or 0),
            "qrcode_url": "", "status": o.status, "reused": reused}


@router.post("/order/create")
async def create_order(req: CreateOrderReq, db: AsyncSession = Depends(get_db),
                       user=Depends(get_current_user)):
    amount = q2(req.amount)
    # 🔒 用户级咨询锁：同一用户建单串行化，堵同秒双建
    await db.execute(text("select pg_advisory_xact_lock(hashtext(:k))"),
                     {"k": f"create_order:{user.id}:{req.order_type}:{amount}"})
    # 🔒 ① 幂等键精确命中
    if req.idempotency_key:
        hit = await db.scalar(
            select(PayOrder).where(PayOrder.user_id == user.id,
                                   PayOrder.meta["idem_key"].astext == req.idempotency_key)
            .order_by(PayOrder.id.desc()).limit(1)
        )
        if hit:
            return {**_order_resp(hit, True), "qrcode_url": await _channel_qrcode(db)}
    # 🔒 ② 时间窗兜底
    dup = await db.scalar(
        select(PayOrder).where(PayOrder.user_id == user.id, PayOrder.order_type == req.order_type,
                               PayOrder.amount == amount, PayOrder.status == "pending",
                               PayOrder.created_at > datetime.now(timezone.utc) - timedelta(seconds=DEDUP_WINDOW))
        .order_by(PayOrder.id.desc()).limit(1)
    )
    if dup:
        return {**_order_resp(dup, True), "qrcode_url": await _channel_qrcode(db)}

    ch = await _active_channel(db)
    order_no = gen_order_no()
    _tail = Decimal(random.randint(1, 99)) / Decimal("100")
    _pay_tail = (amount + _tail).quantize(Decimal("0.01"))
    _meta = dict(req.meta or {})
    _meta["pay_tail"] = str(_pay_tail)
    if req.idempotency_key:
        _meta["idem_key"] = req.idempotency_key
    db.add(PayOrder(order_no=order_no, tenant_id=getattr(user, "tenant_id", 0),
                    user_id=user.id, channel=ch.code,
                    order_type=req.order_type, amount=amount, meta=_meta))
    try:
        await db.commit()
    except IntegrityError:
        # 极端: order_no 撞唯一键 -> 换号重试一次
        await db.rollback()
        db.add(PayOrder(order_no=gen_order_no(), tenant_id=getattr(user, "tenant_id", 0),
                        user_id=user.id, channel=ch.code,
                        order_type=req.order_type, amount=amount, meta=_meta))
        try:
            await db.commit()
        except DBAPIError as e:
            await db.rollback()
            raise HTTPException(500, f"建单失败: {type(e).__name__}")
    except DBAPIError as e:
        await db.rollback()
        raise HTTPException(500, f"建单失败: {type(e).__name__}")
    return {"order_no": order_no, "amount": float(amount), "pay_tail": float(_pay_tail),
            "qrcode_url": await _channel_qrcode(db), "status": "pending", "reused": False}


@router.get("/order/{order_no}")
async def query_order(order_no: str, db: AsyncSession = Depends(get_db),
                      user=Depends(get_current_user)):
    o = await db.scalar(
        select(PayOrder).where(PayOrder.order_no == order_no,
                               PayOrder.tenant_id == getattr(user, "tenant_id", 0))
    )
    if not o:
        raise HTTPException(404, "订单不存在")
    return {"order_no": o.order_no, "status": o.status, "amount": float(o.amount),
            "confirmed_at": o.confirmed_at.isoformat() if o.confirmed_at else None}


class ProofReq(BaseModel):
    order_no: str
    transfer_screenshot: str = ""
    external_trade_no: str = ""


@router.post("/order/submit-proof")
async def submit_proof(req: ProofReq, db: AsyncSession = Depends(get_db),
                       user=Depends(get_current_user)):
    # 🔒 条件更新: 只认 pending, 堵「核销后还能改凭证」
    res = await db.execute(
        update(PayOrder)
        .where(PayOrder.order_no == req.order_no, PayOrder.user_id == user.id,
               PayOrder.status == "pending")
        .values(transfer_screenshot=req.transfer_screenshot,
                external_trade_no=req.external_trade_no)
        .returning(PayOrder.id)
    )
    if res.scalar_one_or_none() is None:
        await db.rollback()
        raise HTTPException(404, "订单不存在或状态不允许")
    await db.commit()
    return {"msg": "凭证已提交，等待核销"}


@router.get("/channels")
async def list_channels(db: AsyncSession = Depends(get_db)):
    r = await db.execute(select(PayChannel).filter_by(is_active=True))
    return [{"code": c.code, "name": c.name} for c in r.scalars().all()]


@admin_router.get("/pending")
async def pending_orders(page: int = 1, page_size: int = 20,
                         db: AsyncSession = Depends(get_db),
                         admin=Depends(require_admin)):
    from sqlalchemy import desc
    page_size = min(max(page_size, 1), 100)          # 防 page_size 被打爆
    page = max(page, 1)
    r = await db.execute(
        select(PayOrder).filter(PayOrder.status == "pending")
        .order_by(desc(PayOrder.created_at)).offset((page - 1) * page_size).limit(page_size)
    )
    items = r.scalars().all()
    count = await db.scalar(
        select(sa_func.count()).select_from(PayOrder).filter(PayOrder.status == "pending")
    ) or 0
    return {"total": count, "page": page, "page_size": page_size,
            "items": [{"order_no": o.order_no, "amount": float(o.amount), "user_id": o.user_id,
                       "tenant_id": o.tenant_id,
                       "created_at": o.created_at.isoformat() if o.created_at else None,
                       "screenshot": o.transfer_screenshot,
                       "trade_no": o.external_trade_no} for o in items]}


class ActionReq(BaseModel):
    order_no: str
    reason: str = ""


@admin_router.post("/confirm")
async def confirm_order(req: ActionReq, db: AsyncSession = Depends(get_db),
                        admin=Depends(require_admin)):
    o = await db.scalar(select(PayOrder).where(PayOrder.order_no == req.order_no))
    if not o:
        raise HTTPException(404, "订单不存在")
    if o.status == "confirmed":
        raise HTTPException(409, "订单已核销，勿重复提交")
    amt = q2(o.amount)
    res = await db.execute(
        update(PayOrder).where(PayOrder.id == o.id, PayOrder.status == "pending")
        .values(status="confirmed", manual_operator_id=admin.id,
                manual_reason=req.reason, confirmed_at=_now())
        .returning(PayOrder.id)
    )
    if res.scalar_one_or_none() is None:
        await db.rollback()
        raise HTTPException(409, "订单已被处理，勿重复核销")
    db.add(PayReconcileLog(order_no=o.order_no, action="confirm", operator_id=admin.id,
                           reason=req.reason, amount=amt))
    remark = f"人工核销到账（操作员:{admin.id}）" + (f"·{req.reason}" if req.reason else "")
    new_bal = await credit_recharge(
        db, tenant_id=o.tenant_id if o.tenant_id is not None else 0,
        user_id=o.user_id, amount=amt, order_no=o.order_no,
        remark=remark, is_sandbox=is_sandbox_channel()
    )
    try:
        await db.commit()
    except (DBAPIError, IntegrityError) as e:
        # 🔒 入账或提交失败 -> 订单回退 pending, 否则会出现「已入账但订单非 confirmed」的不一致
        await db.rollback()
        try:
            async with AsyncSessionLocal() as rb:
                await rb.execute(
                    update(PayOrder).where(PayOrder.id == o.id, PayOrder.status == "confirmed")
                    .values(status="pending", manual_operator_id=None,
                            manual_reason=None, confirmed_at=None)
                )
                await rb.commit()
        except Exception:
            pass
        raise HTTPException(500, f"核销入库失败: {type(e).__name__}: {str(e)[:200]}")
    return {"msg": "核销成功，余额已到账", "order_no": o.order_no,
            "amount": float(amt), "balance": float(new_bal)}


@admin_router.post("/reject")
async def reject_order(req: ActionReq, db: AsyncSession = Depends(get_db),
                       admin=Depends(require_admin)):
    """🔒 改条件更新，与 confirm 同套，堵「驳回覆盖已到账」"""
    o = await db.scalar(select(PayOrder).where(PayOrder.order_no == req.order_no))
    if not o:
        raise HTTPException(404, "订单不存在")
    if o.status != "pending":
        raise HTTPException(409, f"订单当前状态为 {o.status}，不可驳回")
    res = await db.execute(
        update(PayOrder).where(PayOrder.id == o.id, PayOrder.status == "pending")
        .values(status="cancelled", manual_operator_id=admin.id,
                manual_reason=req.reason).returning(PayOrder.id)
    )
    if res.scalar_one_or_none() is None:
        await db.rollback()
        raise HTTPException(409, "订单已被处理，勿重复驳回")
    db.add(PayReconcileLog(order_no=o.order_no, action="reject",
                           operator_id=admin.id, reason=req.reason))
    try:
        await db.commit()
    except DBAPIError as e:
        await db.rollback()
        raise HTTPException(500, f"驳回入库失败: {type(e).__name__}: {str(e)[:200]}")
    return {"msg": "已驳回"}


@admin_router.get("/reconcile")
async def reconcile(db: AsyncSession = Depends(get_db), admin=Depends(require_admin)):
    r = await db.execute(
        select(PayOrder.status, sa_func.count(PayOrder.id),
               sa_func.sum(PayOrder.amount)).group_by(PayOrder.status)
    )
    return [{"status": s[0], "count": s[1],
             "total_amount": float(s[2]) if s[2] is not None else 0.0} for s in r.all()]