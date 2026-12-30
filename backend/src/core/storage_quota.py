from fastapi import HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from datetime import datetime
from src.db.database import get_db
from src.models.tenant_subscription import TenantSubscription
from src.models.asset import Asset

async def check_storage_quota(
    tenant_id: int,
    add_size_bytes: int,
    db: AsyncSession
):
    # 拿到有效订阅
    sub_res = await db.execute(
        select(TenantSubscription)
        .where(TenantSubscription.tenant_id == tenant_id)
        .where(TenantSubscription.expire_at > datetime.utcnow())
        .order_by(TenantSubscription.expire_at.desc())
    )
    sub = sub_res.scalars().first()
    if not sub:
        raise HTTPException(status_code=403, detail="无有效订阅套餐，无法上传素材")

    # 统计该租户已使用存储（单位字节）
    used = await db.scalar(
        select(func.sum(Asset.size))
        .where(Asset.tenant_id == tenant_id)
    ) or 0

    limit_bytes = sub.storage_quota * 1024 * 1024 * 1024
    if (used + add_size_bytes) > limit_bytes:
        raise HTTPException(
            status_code=403,
            detail=f"存储容量不足！上限 {sub.storage_quota}GB，已用 {used/1024/1024/1024:.2f}GB"
        )
    return {
        "ok": True,
        "used_gb": round(used / 1024 / 1024 / 1024, 2),
        "limit_gb": sub.storage_quota,
        "remain_gb": round((limit_bytes - used - add_size_bytes) / 1024 / 1024 / 1024, 2)
    }

async def storage_quota_depends(
    tenant_id: int,
    add_size_bytes: int,
    db: AsyncSession = Depends(get_db)
):
    return await check_storage_quota(tenant_id, add_size_bytes, db)
