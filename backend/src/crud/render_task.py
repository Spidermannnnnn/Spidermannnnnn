from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.render_task import RenderTask
from src.schemas.render import RenderTaskReq

async def create_render_task(db: AsyncSession, req: RenderTaskReq, task_id: str):
    db_task = RenderTask(
        task_id=task_id,
        avatar_url=req.avatar_url,
        audio_url=req.audio_url,
        engine=req.engine,
        fps=req.fps,
        resolution=req.resolution,
        status="pending"
    )
    db.add(db_task)
    await db.commit()
    await db.refresh(db_task)
    return db_task

async def get_render_task_by_id(db: AsyncSession, task_id: str):
    stmt = select(RenderTask).where(RenderTask.task_id == task_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()

async def update_render_task_status(db: AsyncSession, task_id: str, status: str, output_url: str = None, error_msg: str = None):
    task = await get_render_task_by_id(db, task_id)
    if not task:
        return None
    task.status = status
    if output_url:
        task.output_url = output_url
    if error_msg:
        task.error_msg = error_msg
    await db.commit()
    await db.refresh(task)
    return task
