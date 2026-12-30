import uuid
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from src.db.database import AsyncSessionLocal
from src.models.redeem_code import RedeemCode
from src.schemas.redeem import RedeemCreate, RedeemOut
from src.core.auth import get_current_user
from typing import Optional

router = APIRouter()

async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

@router.get("", response_model=dict)
async def get_redeem_list(
    code: Optional[str] = None,
    is_active: Optional[bool] = None,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)
):
    stmt = select(RedeemCode)
    count_stmt = select(func.count(RedeemCode.id))
    if code:
        stmt = stmt.where(RedeemCode.code == code)
        count_stmt = count_stmt.where(RedeemCode.code == code)
    if is_active is not None:
        stmt = stmt.where(RedeemCode.is_active == is_active)
        count_stmt = count_stmt.where(RedeemCode.is_active == is_active)
    total = await db.scalar(count_stmt)
    stmt = stmt.offset((page - 1) * size).limit(size)
    res = await db.execute(stmt)
    items = res.scalars().all()
    # 直接返回 ORM 对象会让 pydantic 报 Unable to serialize unknown type，
    # 这里按列名摊平成 dict（时间字段由 FastAPI 统一转 ISO 字符串）。
    rows = [{c.name: getattr(i, c.name) for c in RedeemCode.__table__.columns} for i in items]
    return {"list": rows, "total": total}

@router.post("", response_model=RedeemOut)
async def create_redeem(data: RedeemCreate, db: AsyncSession = Depends(get_db), user = Depends(get_current_user)):
    payload = data.model_dump()
    payload["code"] = uuid.uuid4().hex[:12].upper()
    payload["used"] = 0
    payload["is_active"] = True
    obj = RedeemCode(**payload)
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return obj
