from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from src.core.billing import tenant_of
from src.db.database import AsyncSessionLocal
from src.models.plan import Plan
from src.models.subscription import UserSubscription, BillingRecord
from src.core.auth import get_current_user
from datetime import datetime, timedelta
from src.config import settings
from src.core.deps import dev_only   # 🔒 P0-1

router = APIRouter(prefix="/api/v1/subscription", tags=["套餐订阅&计费"])

class SubCreate(BaseModel):
    plan_id: int
    cycle: str # month / year


class CloudBuy(BaseModel):
    seconds: float


@router.get("/plan/list")
async def list_plan(user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(Plan).where(Plan.is_active == True))
        rows = res.scalars().all()
    # 显式转 dict：Plan 加了 cloud_seconds 后要保证前端一定拿得到
    return [{
        "id": p.id, "name": p.name, "price_month": float(p.price_month), "price_year": float(p.price_year),
        "render_minutes": p.render_minutes or 0, "cloud_seconds": p.cloud_seconds or 0,
        "storage_gb": p.storage_gb or 0, "ai_count": p.ai_count or 0, "is_free": bool(p.is_free),
    } for p in rows]

@router.post("/buy")
async def buy_plan(payload: SubCreate, user=Depends(get_current_user)):
    _ = await dev_only()   # 🔒 P0-1 绕支付开通额度, 非DEV态物理隐身
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        p_res = await sess.execute(select(Plan).where(Plan.id == payload.plan_id))
        plan = p_res.scalar_one_or_none()
        if not plan:
            raise HTTPException(status_code=404, detail="套餐不存在")
        now = datetime.utcnow()
        if payload.cycle == "month":
            expire = now + timedelta(days=30)
        else:
            expire = now + timedelta(days=365)
        sub = UserSubscription(
            tenant_id=tenant_id,
            plan_id=plan.id,
            remaining_render_minutes=plan.render_minutes,
            remaining_cloud_seconds=plan.cloud_seconds or 0,
            remaining_storage_gb=plan.storage_gb,
            expire_at=expire
        )
        sess.add(sub)
        await sess.commit()
    return {"msg":"套餐开通成功"}

@router.get("/my")
async def my_subscription(user=Depends(get_current_user)):
    """返回当前租户的有效订阅；没有则按免费档自动开通（兜底，防新号拿到 null）。

    与 /buy 同口径：额度取 plans 表，month=30 天。
    并发安全：tenant_id 无唯一约束，建号走 INSERT ... WHERE NOT EXISTS 单语句原子写。
    """
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    tenant_id = tenant_of(user)

    async with AsyncSessionLocal() as sess:
        res = await sess.execute(
            select(UserSubscription)
            .where(UserSubscription.tenant_id == tenant_id)
            .order_by(UserSubscription.id.desc())
            .limit(1)
        )
        sub = res.scalars().first()

        if sub is None:
            p_res = await sess.execute(
                select(Plan).where(Plan.is_free == True, Plan.is_active == True)
                .order_by(Plan.id).limit(1)
            )
            plan = p_res.scalar_one_or_none()
            if plan is not None:
                now = datetime.utcnow()
                stmt = (
                    pg_insert(UserSubscription)
                    .values(
                        tenant_id=tenant_id,
                        plan_id=plan.id,
                        remaining_render_minutes=plan.render_minutes or 0.0,
                        remaining_cloud_seconds=plan.cloud_seconds or 0,
                        remaining_storage_gb=plan.storage_gb or 0,
                        expire_at=now + timedelta(days=30),
                        created_at=now,
                    )
                    .on_conflict_do_nothing(index_elements=[UserSubscription.tenant_id])
                )
                try:
                    await sess.execute(stmt)
                    await sess.commit()
                except IntegrityError:
                    await sess.rollback()
                res2 = await sess.execute(
                    select(UserSubscription)
                    .where(UserSubscription.tenant_id == tenant_id)
                    .order_by(UserSubscription.id.desc())
                    .limit(1)
                )
                sub = res2.scalars().first()

    if sub is None:
        return None

    return {
        "id": sub.id, "plan_id": sub.plan_id,
        "remaining_render_minutes": float(sub.remaining_render_minutes or 0),
        "remaining_cloud_seconds": float(sub.remaining_cloud_seconds or 0),
        "remaining_storage_gb": float(sub.remaining_storage_gb or 0),
        "expire_at": sub.expire_at.isoformat() if sub.expire_at else None,
    }


@router.get("/cloud-price")
async def cloud_price():
    """云端秒数单价：成本 0.605 元/秒，售价 1.8 元/秒，与渲染分钟互不相通。"""
    return {"price_per_sec": settings.CLOUD_PRICE_PER_SEC,
            "cost_per_sec": settings.CLOUD_COST_PER_SEC,
            "min_purchase_sec": settings.CLOUD_MIN_PURCHASE_SEC}


@router.post("/cloud-seconds/buy")
async def buy_cloud_seconds(payload: CloudBuy, user=Depends(get_current_user)):
    _ = await dev_only()   # 🔒 P0-1 绕支付开通额度, 非DEV态物理隐身
    """本页快捷购买，逻辑与 /billing/cloud-seconds/buy 一致（同一口径，两处入口）。"""
    from src.routers.billing import buy_cloud_seconds as _buy
    return await _buy(payload, user)

@router.get("/billing/log")
async def billing_log(user=Depends(get_current_user), limit: int=30):
    tenant_id = tenant_of(user)
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(BillingRecord).where(BillingRecord.tenant_id == tenant_id).order_by(BillingRecord.id.desc()).limit(limit))
        return res.scalars().all()
