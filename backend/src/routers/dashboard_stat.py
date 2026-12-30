from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func, cast, Date
from sqlalchemy.orm import aliased
from src.core.billing import tenant_of
from src.db.database import AsyncSessionLocal
from src.models.drama_render import DramaRenderTask
from src.models.subscription import BillingRecord
from src.models.redeem_code import RedeemCode
from src.models.user import User
from src.core.auth import get_current_user
from src.core.money import to_float
from src.models.wallet import Wallet
from src.models.subscription import UserSubscription
from src.models.plan import Plan
from datetime import datetime, timedelta

router = APIRouter(prefix="/api/v1/dashboard", tags=["数据看板统计"])

@router.get("/overview")
async def overview(user=Depends(get_current_user)):
    tenant_id = tenant_of(user)
    # drama_render_task.tenant_id 是 varchar（模型定义 String(64)），
    # billing_record.tenant_id 是 integer —— 传错类型 PG 会直接报
    # 「操作符不存在: character varying = integer」，接口 500。
    tid_str = str(tenant_id)
    tid_int = int(tenant_id)
    async with AsyncSessionLocal() as sess:
        # 渲染任务统计
        total_task = await sess.execute(select(func.count(DramaRenderTask.id)).where(DramaRenderTask.tenant_id == tid_str))
        success_task = await sess.execute(select(func.count(DramaRenderTask.id)).where(
            DramaRenderTask.tenant_id == tid_str, DramaRenderTask.status == "success"
        ))
        failed_task = await sess.execute(select(func.count(DramaRenderTask.id)).where(
            DramaRenderTask.tenant_id == tid_str, DramaRenderTask.status == "failed"
        ))
        # 总消耗时长
        consume_sum = await sess.execute(select(func.sum(BillingRecord.consume_minutes)).where(
            BillingRecord.tenant_id == tid_int, BillingRecord.consume_type == "render"
        ))
        recharge_sum = await sess.execute(select(func.sum(BillingRecord.consume_minutes)).where(
            BillingRecord.tenant_id == tid_int, BillingRecord.consume_type == "recharge"
        ))
        # 首页要一起显示「余额 / 当前套餐」，顺手查掉，省一次往返
        wallet = await sess.scalar(
            select(Wallet).where(Wallet.tenant_id == tid_int, Wallet.user_id == user.id)
        )
        sub = await sess.scalar(
            select(UserSubscription).where(UserSubscription.tenant_id == tid_int).order_by(UserSubscription.id.desc())
        )
        plan = await sess.scalar(select(Plan).where(Plan.id == sub.plan_id)) if sub and sub.plan_id else None

    return {
        "total_task": total_task.scalar() or 0,
        "success_task": success_task.scalar() or 0,
        "failed_task": failed_task.scalar() or 0,
        "total_consume_minutes": consume_sum.scalar() or 0.0,
        "total_recharge_minutes": recharge_sum.scalar() or 0.0,
        "balance": to_float(wallet.balance) if wallet else 0.0,
        "plan_name": plan.name if plan else ("免费体验版" if sub else "未订阅"),
        "plan_expire_at": sub.expire_at.isoformat() if sub and sub.expire_at else None,
        "remaining_render_minutes": (sub.remaining_render_minutes or 0) if sub else 0,
        "remaining_cloud_seconds": (sub.remaining_cloud_seconds or 0) if sub else 0,
    }

@router.get("/chart/render_daily")
async def chart_render_daily(user=Depends(get_current_user), days:int=7):
    tenant_id = str(tenant_of(user))  # varchar 列，见 /overview 里的说明
    start = datetime.utcnow() - timedelta(days=days)
    async with AsyncSessionLocal() as sess:
        stmt = select(
            cast(DramaRenderTask.created_at, Date).label("day"),
            func.count(DramaRenderTask.id).label("cnt")
        ).where(
            DramaRenderTask.tenant_id == tenant_id,
            DramaRenderTask.created_at >= start
        ).group_by("day").order_by("day")
        res = await sess.execute(stmt)
    data = []
    for row in res.all():
        data.append({
            "date": row.day.isoformat(),
            "count": row.cnt
        })
    return data

@router.get("/chart/billing_daily")
async def chart_billing_daily(user=Depends(get_current_user), days:int=7):
    tenant_id = tenant_of(user)
    start = datetime.utcnow() - timedelta(days=days)
    async with AsyncSessionLocal() as sess:
        stmt = select(
            cast(BillingRecord.created_at, Date).label("day"),
            BillingRecord.consume_type,
            func.sum(BillingRecord.consume_minutes).label("val")
        ).where(
            BillingRecord.tenant_id == tenant_id,
            BillingRecord.created_at >= start
        ).group_by("day", BillingRecord.consume_type).order_by("day")
        res = await sess.execute(stmt)
    data = []
    for row in res.all():
        data.append({
            "date": row.day.isoformat(),
            "type": row.consume_type,
            "minutes": row.val
        })
    return data

# 管理员全局看板
@router.get("/admin/overview")
async def admin_overview(user=Depends(get_current_user)):
    if not user.is_admin: raise HTTPException(403, "admin only")
    async with AsyncSessionLocal() as sess:
        user_cnt = await sess.execute(select(func.count(User.id)))
        task_cnt = await sess.execute(select(func.count(DramaRenderTask.id)))
        consume_all = await sess.execute(select(func.sum(BillingRecord.consume_minutes)).where(BillingRecord.consume_type=="render"))
    return {
        "user_total": user_cnt.scalar() or 0,
        "task_total": task_cnt.scalar() or 0,
        "total_render_minutes": consume_all.scalar() or 0.0
    }
