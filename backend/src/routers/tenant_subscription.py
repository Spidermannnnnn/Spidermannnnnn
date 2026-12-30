from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession
from src.db.database import AsyncSessionLocal
from src.models.tenant_subscription import TenantSubscription
from src.schemas.tenant_sub import TenantSubCreate, TenantSubOut
from src.core.auth import get_current_user
from src.core.scope import scope_ids
from typing import Optional

router = APIRouter()

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

@router.get("", response_model=dict)
async def get_tenant_sub_list(
    tenant_id: Optional[int] = None,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    tid, _ = scope_ids(user, tenant_id, None, "tenant_sub")
    stmt = select(TenantSubscription).where(TenantSubscription.tenant_id == tid)
    count_stmt = select(func.count(TenantSubscription.id)).where(
        TenantSubscription.tenant_id == tid
    )
    if status:
        stmt = stmt.where(TenantSubscription.status == status)
        count_stmt = count_stmt.where(TenantSubscription.status == status)
    total = await db.scalar(count_stmt)
    stmt = stmt.order_by(desc(TenantSubscription.created_at)).offset((page - 1) * size).limit(size)
    res = await db.execute(stmt)
    items = res.scalars().all()
    rows = [TenantSubOut.model_validate(i).model_dump(mode="json") for i in items]
    return {"list": rows, "total": total, "page": page, "size": size}

@router.post("", response_model=TenantSubOut)
async def create_tenant_sub(data: TenantSubCreate, db: AsyncSession = Depends(get_db), user = Depends(get_current_user)):
    payload = data.model_dump()
    payload["status"] = "active"
    obj = TenantSubscription(**payload)
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return TenantSubOut.model_validate(obj)
