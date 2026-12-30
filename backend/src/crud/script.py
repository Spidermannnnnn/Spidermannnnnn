from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from src.models.script import Script, ScriptTask
from src.schemas.script import ScriptCreate, ScriptUpdate, ScriptTaskCreate, ScriptTaskUpdate

async def create_script(db: AsyncSession, obj_in: ScriptCreate, user_id: int):
    db_obj = Script(
        user_id=user_id,
        title=obj_in.title,
        content=obj_in.content,
        summary=obj_in.summary
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj

async def get_script(db: AsyncSession, script_id: int, user_id: int):
    stmt = select(Script).where(Script.id == script_id, Script.user_id == user_id)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()

async def list_scripts(db: AsyncSession, user_id: int):
    stmt = select(Script).where(Script.user_id == user_id).order_by(Script.id.desc())
    res = await db.execute(stmt)
    return res.scalars().all()

list_script = list_scripts

async def update_script(db: AsyncSession, script_id: int, user_id: int, obj_in: ScriptUpdate):
    stmt = select(Script).where(Script.id == script_id, Script.user_id == user_id)
    res = await db.execute(stmt)
    item = res.scalar_one_or_none()
    if not item:
        return None
    if obj_in.title is not None:
        item.title = obj_in.title
    if obj_in.content is not None:
        item.content = obj_in.content
    if obj_in.summary is not None:
        item.summary = obj_in.summary
    await db.commit()
    await db.refresh(item)
    return item

async def delete_script(db: AsyncSession, script_id: int, user_id: int):
    stmt = delete(Script).where(Script.id == script_id, Script.user_id == user_id)
    await db.execute(stmt)
    await db.commit()
    return True

# ScriptTask
async def create_script_task(db: AsyncSession, obj_in: ScriptTaskCreate, user_id: int):
    db_obj = ScriptTask(
        user_id=user_id,
        script_id=obj_in.script_id,
        prompt=obj_in.prompt,
        status=obj_in.status
    )
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj

async def get_script_task(db: AsyncSession, task_id: int, user_id: int):
    stmt = select(ScriptTask).where(ScriptTask.id == task_id, ScriptTask.user_id == user_id)
    res = await db.execute(stmt)
    return res.scalar_one_or_none()

async def list_script_tasks(db: AsyncSession, user_id: int):
    stmt = select(ScriptTask).where(ScriptTask.user_id == user_id).order_by(ScriptTask.id.desc())
    res = await db.execute(stmt)
    return res.scalars().all()

async def update_script_task(db: AsyncSession, task_id: int, user_id: int, obj_in: ScriptTaskUpdate):
    stmt = select(ScriptTask).where(ScriptTask.id == task_id, ScriptTask.user_id == user_id)
    res = await db.execute(stmt)
    item = res.scalar_one_or_none()
    if not item:
        return None
    if obj_in.script_id is not None:
        item.script_id = obj_in.script_id
    if obj_in.prompt is not None:
        item.prompt = obj_in.prompt
    if obj_in.status is not None:
        item.status = obj_in.status
    if obj_in.result is not None:
        item.result = obj_in.result
    await db.commit()
    await db.refresh(item)
    return item

async def delete_script_task(db: AsyncSession, task_id: int, user_id: int):
    stmt = delete(ScriptTask).where(ScriptTask.id == task_id, ScriptTask.user_id == user_id)
    await db.execute(stmt)
    await db.commit()
    return True
