from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from src.db.database import AsyncSessionLocal
from src.models.bill import BillRecord
from src.schemas.bill import BillCreate, BillOut
from src.core.auth import get_current_user
from typing import Optional

router = APIRouter()

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

@router.get("", response_model=dict)
async def get_bill_list(
    tenant_id: Optional[int] = None,
    type: Optional[str] = None,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    stmt = select(BillRecord)
    count_stmt = select(func.count(BillRecord.id))
    if tenant_id:
        stmt = stmt.where(BillRecord.tenant_id == tenant_id)
        count_stmt = count_stmt.where(BillRecord.tenant_id == tenant_id)
    if type:
        stmt = stmt.where(BillRecord.type == type)
        count_stmt = count_stmt.where(BillRecord.type == type)
    total = await db.scalar(count_stmt)
    stmt = stmt.offset((page - 1) * size).limit(size)
    res = await db.execute(stmt)
    items = [BillOut.model_validate(x).model_dump(mode="json") for x in res.scalars().all()]
    return {"list": items, "total": total}

@router.post("", response_model=BillOut)
async def create_bill(data: BillCreate, db: AsyncSession = Depends(get_db), user = Depends(get_current_user)):
    obj = BillRecord(**data.model_dump())
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return obj
