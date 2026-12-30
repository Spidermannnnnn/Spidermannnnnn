from fastapi import APIRouter, Depends, Query
from src.db.database import AsyncSessionLocal
from sqlalchemy import select, desc, delete
from src.models.danmaku import Danmaku
from src.core.auth import get_current_user
from pydantic import BaseModel
from fastapi import HTTPException
from datetime import datetime

router = APIRouter(prefix="/api/v1/danmaku", tags=["弹幕管理"])

class DanmakuOut(BaseModel):
    id: int
    stream_id: str
    username: str
    text: str
    color: str
    created_at: datetime
    class Config:
        from_attributes = True

@router.get("/history", response_model=list[DanmakuOut])
async def get_danmaku_history(
    stream_id: str = Query(...),
    limit: int = Query(50, ge=1, le=200),
    user=Depends(get_current_user)
):
    async with AsyncSessionLocal() as sess:
        stmt = select(Danmaku)\
            .where(Danmaku.stream_id == stream_id)\
            .order_by(desc(Danmaku.created_at))\
            .limit(limit)
        res = await sess.execute(stmt)
        return res.scalars().all()

@router.delete("/{danmaku_id}")
async def delete_danmaku(danmaku_id: int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        stmt = delete(Danmaku).where(Danmaku.id == danmaku_id)
        res = await sess.execute(stmt)
        await sess.commit()
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="弹幕不存在")
        return {"msg": "删除成功"}

@router.delete("/batch")
async def batch_delete_danmaku(stream_id: str, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        stmt = delete(Danmaku).where(Danmaku.stream_id == stream_id)
        await sess.execute(stmt)
        await sess.commit()
        return {"msg": "该直播间弹幕全部清空"}
