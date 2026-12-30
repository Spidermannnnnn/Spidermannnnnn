from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.models.tenant import Tenant
from src.models.plan import Plan

async def check_tenant_render_quota(db: AsyncSession, tenant_id: int):
    res = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
    tenant = res.scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="租户不存在")
    if not tenant.plan_id:
        raise HTTPException(status_code=403, detail="租户未订购套餐")
    p_res = await db.execute(select(Plan).where(Plan.id == tenant.plan_id))
    plan = p_res.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=403, detail="套餐不存在")
    if tenant.used_render >= plan.max_render_count:
        raise HTTPException(status_code=403, detail="渲染配额耗尽，请升级套餐或充值")
    return True
