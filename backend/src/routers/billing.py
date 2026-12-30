"""计费与套餐聚合接口（后台「计费与套餐」页的第二屏数据源）

原来后台有几个互不相通的老页面：
- ``views/Billing/index.vue`` 打 ``/billing/info``、``/billing/buy``
- ``views/Billing/PlanSubscribe.vue`` 打 ``/wallet/create``、``/wallet/status/{no}``、``/bill/list``
后端一个都没有，页面一进去就是 404。

这里把「余额 + 套餐列表 + 当前订阅 + 账单流水」压成一次请求，
并把购买动作放在后端同一处事务里（余额扣款 + 订阅开通 + 流水落库），
避免前端自己拼多条请求、掉一半就脏数据。
"""

from datetime import datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from src.core.billing import tenant_of
from src.core.auth import get_current_user
from src.core.pricing import get_pricing
from src.core.money import q2, to_float
from src.core.wallet_service import apply_wallet, InsufficientBalanceError
from src.db.database import AsyncSessionLocal
from src.models.bill import BillRecord
from src.models.plan import Plan
from src.models.subscription import BillingRecord, UserSubscription
from src.models.wallet import Wallet
from src.models.wallet_record import WalletRecord
from src.core.deps import dev_only   # 🔒 P0-1

router = APIRouter(prefix="/api/v1/billing", tags=["计费与套餐"])

# 钱包流水类型 → 中文说明（后台「消费明细」直接展示，不用前端再维护一份映射）
WALLET_TYPE_LABEL = {
    "recharge": "充值",
    "plan_purchase": "购买套餐",
    "render_consume": "渲染消费",
    "drama_purchase": "剧目解锁",
    "cloud_purchase": "购买云端秒数",
    "admin_adjust": "后台调整",
    "refund": "退款",
}


class PlanBuy(BaseModel):
    plan_id: int
    cycle: str = "month"  # month / year


def _plan_row(p: Plan) -> dict:
    return {
        "id": p.id,
        "name": p.name,
        "price": to_float(p.price_month),
        "price_month": to_float(p.price_month),
        "price_year": to_float(p.price_year),
        "render_minutes": p.render_minutes or 0,
        "cloud_seconds": p.cloud_seconds or 0,
        "ai_count": p.ai_count or 0,
        "storage_gb": p.storage_gb or 0,
        "sub_account_max": p.sub_account_max or 1,
        "is_free": bool(p.is_free),
    }


def _wallet_row(w: WalletRecord) -> dict:
    return {
        "id": w.id,
        "type": w.type,
        "type_label": WALLET_TYPE_LABEL.get(w.type or "", w.type or ""),
        "amount": to_float(w.amount),
        "balance_after": to_float(w.balance_after) if w.balance_after is not None else None,
        "remark": w.remark or "",
        "created_at": w.created_at.isoformat() if w.created_at else None,
        "time": w.created_at.strftime("%Y-%m-%d %H:%M") if w.created_at else "",
    }


@router.get("/info")
async def billing_info(user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        plans = (
            await sess.execute(select(Plan).where(Plan.is_active == True).order_by(Plan.id))  # noqa: E712
        ).scalars().all()
        wallet = await sess.scalar(
            select(Wallet).where(Wallet.tenant_id == tenant_id, Wallet.user_id == user.id)
        )
        sub = await sess.scalar(
            select(UserSubscription)
            .where(UserSubscription.tenant_id == tenant_id)
            .order_by(UserSubscription.id.desc())
        )
        records = (
            await sess.execute(
                select(WalletRecord)
                .where(WalletRecord.tenant_id == tenant_id, WalletRecord.user_id == user.id)
                .order_by(WalletRecord.id.desc())
                .limit(20)
            )
        ).scalars().all()
        usage = (
            await sess.execute(
                select(BillingRecord)
                .where(BillingRecord.tenant_id == tenant_id)
                .order_by(BillingRecord.id.desc())
                .limit(20)
            )
        ).scalars().all()

    from src.config import settings
    pricing = await get_pricing(tenant_id)

    return {
        "balance": to_float(wallet.balance) if wallet else 0.0,
        "cloud": {"price_per_sec": pricing["cloud_price_per_sec"],
                  "min_purchase_sec": pricing["cloud_min_purchase_sec"]},
        "packages": [_plan_row(p) for p in plans],
        "subscription": {
            "id": sub.id,
            "plan_id": sub.plan_id,
            "remaining_render_minutes": sub.remaining_render_minutes or 0,
            "remaining_cloud_seconds": sub.remaining_cloud_seconds or 0,
            "remaining_storage_gb": sub.remaining_storage_gb or 0,
            "expire_at": sub.expire_at.isoformat() if sub.expire_at else None,
        }
        if sub
        else None,
        "bills": [_wallet_row(w) for w in records],
        "usage": [
            {
                "id": b.id,
                "consume_type": b.consume_type,
                "consume_minutes": b.consume_minutes or 0,
                "consume_seconds": b.consume_seconds or 0,
                "consume_gb": b.consume_gb or 0,
                "remark": b.remark or "",
                "created_at": b.created_at.isoformat() if b.created_at else None,
            }
            for b in usage
        ],
    }


@router.post("/buy")
async def buy_plan(payload: PlanBuy, user=Depends(get_current_user)):
    _ = await dev_only()   # 🔒 P0-1 绕支付开通额度, 非DEV态物理隐身
    """购买套餐：扣余额 → 开订阅 → 落钱包流水 + 账单，同一个事务里完成。"""
    cycle = (payload.cycle or "month").lower()
    if cycle not in ("month", "year"):
        raise HTTPException(status_code=400, detail="cycle 只能是 month 或 year")

    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        plan = await sess.scalar(select(Plan).where(Plan.id == payload.plan_id))
        if not plan or not plan.is_active:
            raise HTTPException(status_code=404, detail="套餐不存在或已下架")

        price = q2(plan.price_month if cycle == "month" else plan.price_year)
        now = datetime.utcnow()
        expire_at = now + timedelta(days=30 if cycle == "month" else 365)

        wallet = await sess.scalar(
            select(Wallet).where(Wallet.tenant_id == tenant_id, Wallet.user_id == user.id)
        )
        new_bal = None
        if price > Decimal("0.00"):
            try:
                new_bal = await apply_wallet(
                    sess, tenant_id=tenant_id, user_id=user.id,
                    amount=-price, record_type="plan_purchase",
                    remark=f"购买套餐：{plan.name}（{cycle}）",
                )
            except InsufficientBalanceError:
                have = to_float(wallet.balance) if wallet else 0.0
                raise HTTPException(
                    status_code=400,
                    detail=f"余额不足：套餐 {price} 元，当前余额 {have} 元，请先充值",
                )
            sess.add(
                BillRecord(
                    tenant_id=tenant_id,
                    user_id=user.id,
                    type="consume",
                    amount=price,
                    remark=f"购买套餐：{plan.name}（{cycle}）",
                )
            )

        sub = await sess.scalar(
            select(UserSubscription)
            .where(UserSubscription.tenant_id == tenant_id)
            .order_by(UserSubscription.id.desc())
        )
        if sub is None:
            sub = UserSubscription(tenant_id=tenant_id, plan_id=plan.id)
            sess.add(sub)
        # 续费叠加：同一套餐续费累加额度，切换套餐则按新套餐重置额度
        if sub.plan_id == plan.id:
            sub.remaining_render_minutes = float(sub.remaining_render_minutes or 0) + float(plan.render_minutes or 0)
            sub.remaining_storage_gb = float(sub.remaining_storage_gb or 0) + float(plan.storage_gb or 0)
            sub.remaining_cloud_seconds = float(sub.remaining_cloud_seconds or 0) + float(plan.cloud_seconds or 0)
        else:
            sub.plan_id = plan.id
            sub.remaining_render_minutes = float(plan.render_minutes or 0)
            sub.remaining_storage_gb = float(plan.storage_gb or 0)
            sub.remaining_cloud_seconds = float(plan.cloud_seconds or 0)
        sub.expire_at = expire_at

        await sess.commit()
        balance = to_float(new_bal) if new_bal is not None else (to_float(wallet.balance) if wallet else 0.0)

    return {
        "msg": "套餐开通成功",
        "plan_id": plan.id,
        "plan_name": plan.name,
        "cycle": cycle,
        "price": to_float(price),
        "balance": balance,
        "expire_at": expire_at.isoformat(),
        "remaining_cloud_seconds": float(sub.remaining_cloud_seconds or 0),
    }


class CloudBuy(BaseModel):
    seconds: float


@router.post("/cloud-seconds/buy")
async def buy_cloud_seconds(payload: CloudBuy, user=Depends(get_current_user)):
    _ = await dev_only()   # 🔒 P0-1 绕支付开通额度, 非DEV态物理隐身
    """购买云端出片秒数：成本 0.605 元/秒、售价 1.8 元/秒，与渲染分钟互不相通。

    为什么单独卖：云端成本约 36 元/分钟，任何「按分钟」套餐都会被云端吃穿。
    """
    from src.config import settings

    tenant_id = tenant_of(user)
    pricing = await get_pricing(tenant_id)
    sec = round(float(payload.seconds or 0), 2)
    if sec <= 0:
        raise HTTPException(status_code=400, detail="秒数必须为正")
    if sec < pricing["cloud_min_purchase_sec"]:
        raise HTTPException(status_code=400,
                            detail=f"单次至少购买 {pricing['cloud_min_purchase_sec']} 秒")
    price = q2(Decimal(str(pricing["cloud_price_per_sec"])) * Decimal(str(sec)))

    async with AsyncSessionLocal() as sess:
        sub = await sess.scalar(
            select(UserSubscription)
            .where(UserSubscription.tenant_id == tenant_id)
            .order_by(UserSubscription.id.desc())
        )
        if sub is None:
            raise HTTPException(status_code=400, detail="请先购买套餐，再购买云端秒数")
        if sub.expire_at and sub.expire_at < datetime.utcnow():
            raise HTTPException(status_code=400, detail=f"订阅已过期（{sub.expire_at:%Y-%m-%d}），请先续费")

        wallet = await sess.scalar(
            select(Wallet).where(Wallet.tenant_id == tenant_id, Wallet.user_id == user.id)
        )
        try:
            new_bal = await apply_wallet(
                sess, tenant_id=tenant_id, user_id=user.id,
                amount=-price, record_type="cloud_purchase",
                remark=f"购买云端秒数：{sec:g} 秒",
            )
        except InsufficientBalanceError:
            have = to_float(wallet.balance) if wallet else 0.0
            raise HTTPException(
                status_code=400,
                detail=f"余额不足：{sec:g} 秒需 {to_float(price):.2f} 元，当前余额 {have:.2f} 元",
            )
        sess.add(BillRecord(
            tenant_id=tenant_id, user_id=user.id, type="consume", amount=price,
            remark=f"购买云端秒数：{sec:g} 秒",
        ))
        sub.remaining_cloud_seconds = round(float(sub.remaining_cloud_seconds or 0) + sec, 2)
        await sess.commit()
        balance = to_float(new_bal)
        remain = float(sub.remaining_cloud_seconds)

    return {
        "msg": "云端秒数已到账",
        "seconds": sec,
        "price": to_float(price),
        "unit_price": pricing["cloud_price_per_sec"],
        "balance": balance,
        "remaining_cloud_seconds": remain,
    }
