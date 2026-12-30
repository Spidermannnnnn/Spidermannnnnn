from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from src.models.asr_task import ASRTask
from src.schemas.asr import ASRTaskCreate, ASRTaskUpdate

async def create_asr_task(db: AsyncSession, obj_in: ASRTaskCreate, user_id: int):
    db_obj = ASRTask(
        user_id=user_id,
        audio_url=obj_in.audio_url,
        status=obj_in.status
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj

async def get_asr_task(db: AsyncSession, task_id: int, user_id: int):
    stmt = select(ASRTask).where(ASRTask.id == task_id, ASRTask.user_id == user_id)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()

async def list_asr_tasks(db: AsyncSession, user_id: int):
    stmt = select(ASRTask).where(ASRTask.user_id == user_id).order_by(ASRTask.id.desc())
    res = await db.execute(stmt)
    return res.scalars().all()

list_asr_task = list_asr_tasks

async def update_asr_task(db: AsyncSession, task_id: int, user_id: int, obj_in: ASRTaskUpdate):
    stmt = select(ASRTask).where(ASRTask.id == task_id, ASRTask.user_id == user_id)
    res = await db.execute(stmt)
    item = res.scalar_one_or_none()
    if not item:
        return None
    if obj_in.audio_url is not None:
        item.audio_url = obj_in.audio_url
    if obj_in.text_result is not None:
        item.text = obj_in.text_result
    if obj_in.status is not None:
        item.status = obj_in.status
    await db.commit()
    await db.refresh(item)
    return item

async def delete_asr_task(db: AsyncSession, task_id: int, user_id: int):
    stmt = delete(ASRTask).where(ASRTask.id == task_id, ASRTask.user_id == user_id)
    await db.execute(stmt)
    await db.commit()
    return True
