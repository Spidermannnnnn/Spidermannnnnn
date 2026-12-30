from fastapi import APIRouter, Depends, Query
from src.db.database import AsyncSessionLocal
from sqlalchemy import select, desc
from src.models.gift import GiftRecord
from src.core.auth import get_current_user
from pydantic import BaseModel
from datetime import datetime

router = APIRouter(prefix="/api/v1/gift", tags=["礼物"])

class GiftOut(BaseModel):
    id: int
    stream_id: str
    username: str
    gift_name: str
    gift_icon: str
    count: int
    price: float
    created_at: datetime
    class Config:
        from_attributes = True

@router.get("/list", response_model=list[GiftOut])
async def get_gift_list(
    stream_id: str = Query(...),
    limit: int = Query(50, ge=1, le=200),
    user=Depends(get_current_user)
):
    async with AsyncSessionLocal() as sess:
        stmt = select(GiftRecord)\
            .where(GiftRecord.stream_id == stream_id)\
            .order_by(desc(GiftRecord.created_at))\
            .limit(limit)
        res = await sess.execute(stmt)
        return res.scalars().all()
