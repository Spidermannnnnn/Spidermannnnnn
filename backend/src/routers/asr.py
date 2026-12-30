import uuid

from fastapi import APIRouter, Depends, UploadFile, File
from sqlalchemy import select

from src.core.auth import get_current_user
from src.core.serialize import row_to_dict, rows_to_dict
from src.core.storage import save_upload
from src.db.database import AsyncSessionLocal
from src.models.asr_task import AsrTask

router = APIRouter(prefix="/api/v1/asr", tags=["ASR语音转写"])


@router.get("/list")
async def list_asr(user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(AsrTask).order_by(AsrTask.id.desc()))
        return rows_to_dict(res.scalars().all())


@router.get("/{task_id}")
async def get_asr(task_id: str, user=Depends(get_current_user)):
    async with AsyncSessionLocal() as sess:
        res = await sess.execute(select(AsrTask).where(AsrTask.task_id == task_id))
        item = res.scalar_one_or_none()
        if not item:
            return {"code": 404, "msg": "任务不存在"}
        return row_to_dict(item)


@router.post("/create")
async def create_asr(file: UploadFile = File(...), user=Depends(get_current_user)):
    saved = save_upload(file, subdir="asr")
    new_task_id = uuid.uuid4().hex
    async with AsyncSessionLocal() as sess:
        db = AsrTask(
            task_id=new_task_id,
            status="pending",
            file_name=file.filename,
            audio_url=saved["url"],
            result_text="",
        )
        sess.add(db)
        await sess.commit()
        await sess.refresh(db)
        return row_to_dict(db)
