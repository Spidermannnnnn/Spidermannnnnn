from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, desc
from src.db.database import AsyncSessionLocal
from src.models.danmaku_preset import DanmakuPreset
from src.core.auth import get_current_user

router = APIRouter(prefix="/danmaku/preset", tags=["弹幕快捷短语"])


class PresetReq(BaseModel):
    content: str
    color: str = "#ffffff"
    emoji: str = ""
    sort: int = 0


@router.get("/list")
async def list_preset(user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        stmt = select(DanmakuPreset).order_by(DanmakuPreset.sort.asc(), desc(DanmakuPreset.id))
        res = await session.execute(stmt)
        return {"items": res.scalars().all()}


@router.post("")
async def create_preset(req: PresetReq, user=Depends(get_current_user)):
    if not req.content.strip():
        raise HTTPException(status_code=400, detail="短语内容不能为空")
    async with AsyncSessionLocal() as session:
        obj = DanmakuPreset(
            content=req.content.strip(),
            color=req.color,
            emoji=req.emoji,
            sort=req.sort,
            user_id=user.id,
            tenant_id=getattr(user, "tenant_id", None),
        )
        session.add(obj)
        await session.commit()
        await session.refresh(obj)
        return obj


@router.put("/{preset_id}")
async def update_preset(preset_id: int, req: PresetReq, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        obj = await session.scalar(select(DanmakuPreset).where(DanmakuPreset.id == preset_id))
        if not obj:
            raise HTTPException(status_code=404, detail="短语不存在")
        obj.content = req.content.strip()
        obj.color = req.color
        obj.emoji = req.emoji
        obj.sort = req.sort
        await session.commit()
        return {"msg": "更新成功"}


@router.delete("/{preset_id}")
async def delete_preset(preset_id: int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as session:
        obj = await session.scalar(select(DanmakuPreset).where(DanmakuPreset.id == preset_id))
        if not obj:
            raise HTTPException(status_code=404, detail="短语不存在")
        await session.delete(obj)
        await session.commit()
        return {"msg": "删除成功"}
