from fastapi import APIRouter, Depends, Form, UploadFile, File
from pydantic import BaseModel
from sqlalchemy import select
from src.core.auth import get_current_user
from src.core.serialize import row_to_dict, rows_to_dict
from src.core.storage import save_upload
from src.models.bgm import Bgm
from src.db.database import AsyncSessionLocal

router = APIRouter(prefix="/api/v1/bgm", tags=["BGM库"])


class BgmCreate(BaseModel):
    name: str
    url: str | None = None
    duration: int | None = None
    remark: str | None = None


@router.get("/list")
async def list_bgm(user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(Bgm).order_by(Bgm.id.desc()))
        return rows_to_dict(res.scalars().all())


@router.post("/create")
async def create_bgm(item: BgmCreate, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        db = Bgm(name=item.name, url=item.url, duration=item.duration, remark=item.remark)
        sess.add(db)
        await sess.commit()
        await sess.refresh(db)
        return row_to_dict(db)


@router.post("/upload")
async def upload_bgm(
    file: UploadFile = File(...),
    name: str = Form(""),
    duration: int = Form(0),
    remark: str = Form(""),
    user=Depends(get_current_user),
):
    saved = save_upload(file, subdir="bgm")
    async with AsyncSessionLocal() as sess:
        db = Bgm(
            name=name or file.filename or saved["file_key"],
            url=saved["url"],
            duration=duration or None,
            remark=remark or None,
        )
        sess.add(db)
        await sess.commit()
        await sess.refresh(db)
        return row_to_dict(db)


@router.delete("/{bgm_id}")
async def delete_bgm(bgm_id: int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(Bgm).where(Bgm.id == bgm_id))
        item = res.scalar_one_or_none()
        if not item:
            return {"code": 404, "msg": "BGM不存在"}
        await sess.delete(item)
        await sess.commit()
        return {"code": 200, "msg": "删除成功"}
