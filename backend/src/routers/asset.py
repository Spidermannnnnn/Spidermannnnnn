from fastapi import APIRouter, Depends, Form, UploadFile, File
from sqlalchemy import select
from src.core.auth import get_current_user
from src.core.serialize import row_to_dict, rows_to_dict
from src.core.storage import save_upload
from src.models.asset import Asset
from src.db.database import AsyncSessionLocal

router = APIRouter(prefix="/api/v1/asset", tags=["素材管理"])


@router.get("/list")
async def list_asset(user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(Asset).order_by(Asset.id.desc()))
        return rows_to_dict(res.scalars().all())


@router.post("/upload")
async def upload_asset(
    file: UploadFile = File(...),
    name: str = Form(""),
    asset_type: str = Form("image"),
    user=Depends(get_current_user),
):
    saved = save_upload(file, subdir="material")
    async with AsyncSessionLocal() as sess:
        item = Asset(
            name=name or file.filename or saved["file_key"],
            asset_type=asset_type,
            url=saved["url"],
            bucket=saved["bucket"],
            file_key=saved["file_key"],
        )
        sess.add(item)
        await sess.commit()
        await sess.refresh(item)
        return row_to_dict(item)


@router.delete("/{asset_id}")
async def delete_asset(asset_id: int, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(Asset).where(Asset.id == asset_id))
        item = res.scalar_one_or_none()
        if not item:
            return {"code": 404, "msg": "素材不存在"}
        await sess.delete(item)
        await sess.commit()
        return {"code": 200, "msg": "删除成功"}
