from fastapi import APIRouter, Depends, Form, UploadFile, File
from pydantic import BaseModel
from sqlalchemy import select

from src.core.auth import get_current_user
from src.core.serialize import row_to_dict, rows_to_dict
from src.core.storage import save_upload
from src.db.database import AsyncSessionLocal
from src.models.avatar import Avatar

router = APIRouter(prefix="/api/v1/avatar", tags=["数字人Avatar"])


class AvatarCreate(BaseModel):
    name: str
    cover: str | None = None
    tts_voice: str | None = None
    asr_model: str | None = None


@router.get("/list")
async def list_avatar(user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(Avatar).order_by(Avatar.id.desc()))
        return rows_to_dict(res.scalars().all())


@router.post("/create")
async def create_avatar(item: AvatarCreate, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        db = Avatar(
            name=item.name,
            cover=item.cover,
            tts_voice=item.tts_voice,
            asr_model=item.asr_model,
        )
        sess.add(db)
        await sess.commit()
        await sess.refresh(db)
        return row_to_dict(db)


@router.post("/upload")
async def upload_avatar(
    file: UploadFile = File(...),
    name: str = Form(""),
    user=Depends(get_current_user),
):
    saved = save_upload(file, subdir="avatar")
    async with AsyncSessionLocal() as sess:
        db = Avatar(name=name or file.filename or "未命名形象", cover=saved["url"])
        sess.add(db)
        await sess.commit()
        await sess.refresh(db)
        return row_to_dict(db)


@router.delete("/{avatar_id}")
async def delete_avatar(avatar_id: int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(Avatar).where(Avatar.id == avatar_id))
        item = res.scalar_one_or_none()
        if not item:
            return {"code": 404, "msg": "形象不存在"}
        await sess.delete(item)
        await sess.commit()
        return {"code": 200, "msg": "删除成功"}
