from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from src.db.database import AsyncSessionLocal
from src.models.wallet_record import WalletRecord
from src.schemas.wallet_record import WalletRecordOut
from src.core.auth import get_current_user
from src.core.scope import scope_ids
from typing import Optional

router = APIRouter()

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

@router.get("", response_model=dict)
async def list_wallet_record(
    tenant_id: int | None = None,
    user_id: int | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    tenant_id, user_id = scope_ids(user, tenant_id, user_id, "wallet_record")   # ★ 补闸
    stmt = select(WalletRecord).where(
        WalletRecord.tenant_id == tenant_id,
        WalletRecord.user_id == user_id
    ).order_by(desc(WalletRecord.created_at))
    total_stmt = select(WalletRecord).where(
        WalletRecord.tenant_id == tenant_id,
        WalletRecord.user_id == user_id
    )

    res = await db.execute(stmt.offset((page - 1) * size).limit(size))
    total_res = await db.execute(total_stmt)
    items = res.scalars().all()
    total = len(total_res.scalars().all())
    # ORM 对象不能直接被 FastAPI 序列化，转成可 JSON 的结构
    rows = [WalletRecordOut.model_validate(i).model_dump(mode="json") for i in items]
    return {"list": rows, "total": total, "page": page, "size": size}
